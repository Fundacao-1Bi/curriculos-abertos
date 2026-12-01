#!/usr/bin/env python3
"""Triage SP sample anchors against pinned current-item inventory and PDFs.

This reads no bundle shards and emits no candidate or approval. The inventory
records were produced by a separate authenticated shard reading.
"""
import collections
import hashlib
import json
from pathlib import Path
import sys

import pymupdf

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'pipeline'))
from progressive_literal_text import exact_sample_fragments, exact_source_excerpt
from documentary_roles import documentary_role

PINS = {
 'manifest': ('data/bundles/common-base-20261105/snapshot.manifest.json', '03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'),
 'gate': ('docs/evidence/common-base-20261105/progressive-release-check.json', '134d7b7094d82b28a9262c5cf484e6ec5b0eaac84c8be2635c4b539b1ad80d3c'),
 'preservation': ('docs/evidence/common-base-20261105/sp-preservation.json', '17ee761e01e6a5d41d21171c66b2c567616a5869b29213d547d6db5271e8d7a8'),
 'inventory': ('docs/evidence/sp-ei-primary-review-20261105/legacy-sp-sample-inventory.json', 'af4071c8ed9fc3e437250d1d9c71aaed4ba270e17a3ee1f47d8d71bedabcb7a0'),
}


def sha(raw): return hashlib.sha256(raw).hexdigest()
def canonical(value): return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()


inputs = {}
for key, (path, expected) in PINS.items():
    raw = (ROOT / path).read_bytes()
    if sha(raw) != expected: raise ValueError(f'{key} pin mismatch')
    inputs[key] = json.loads(raw)
sources = {s['id']: s for s in inputs['manifest']['sources']}
samples = collections.defaultdict(list)
for sample in inputs['manifest']['verification']['samples']:
    samples[sample.get('item_id')].append(sample)
documents = {}
try:
    inventory = inputs['inventory']
    if inventory['manifest_sha256'] != PINS['manifest'][1] or inventory['missing_ids']:
        raise ValueError('current inventory base or coverage mismatch')
    for sid in ('sp-curriculo-eief-isbn', 'sp-curriculo-em-isbn'):
        pdf_path = (ROOT / sources[sid]['local_path']).resolve(strict=True)
        if not pdf_path.is_relative_to(ROOT) or sha(pdf_path.read_bytes()) != sources[sid]['sha256']:
            raise ValueError('PDF hash mismatch')
        documents[sid] = pymupdf.open(pdf_path)
    rows = []
    for error in inputs['gate']['errors']:
        ident = error.get('item_id', '')
        if error.get('issue') != 'sample_position_unverified' or not ident.startswith('ca:sp-'): continue
        if len(samples[ident]) != 1: raise ValueError('sample identity ambiguous')
        sample = samples[ident][0]
        sid = sample['source_id']
        preimage = inventory['preimages'].get(ident)
        item = preimage.get('item') if preimage else None
        if (not item or item.get('id') != ident or item.get('source_id') != sid or item.get('code') != sample.get('code')
                or sha(canonical(item)) != preimage.get('canonical_sha256')): raise ValueError('current item mismatch')
        text = item.get('text')
        evidence = item.get('evidence', [])
        doc = documents[sid]
        noncode = [e for e in evidence if e.get('evidence_role') != 'code_locator']
        fragments_ok = exact_sample_fragments(item)
        source_ok = bool(noncode) and all(
            type(e.get('page')) is int and 1 <= e['page'] <= len(doc)
            and exact_source_excerpt(e, doc[e['page'] - 1].get_text('text', sort=True), doc)
            for e in noncode)
        literal = fragments_ok and source_ok
        rows.append({'item_id': ident, 'source_id': sid, 'stage': sample['stage'], 'component': sample['component'],
                     'code': sample.get('code'), 'sample_page': sample['page'],
                     'sample_preimage_sha256': sha(canonical(sample)),
                     'current_item_sha256': sha(canonical(item)), 'current_raw_jsonl_sha256': preimage['raw_jsonl_sha256'],
                     'current_text_sha256': sha(text.encode()),
                     'sample_text_pin_matches_current': sample.get('text_sha256') == sha(text.encode()) if sample.get('text_sha256') else None,
                     'documentary_role': documentary_role(item),
                     'current_position_count': len(item.get('positions', [])),
                     'current_position_evidence_count': sum(len(p.get('position_evidence', [])) for p in item.get('positions', [])),
                     'current_fragment_check': fragments_ok, 'current_source_check': source_ok,
                     'current_literal_native_check': literal,
                     'decision': 'pending_independent_current_item_and_position_review'})
finally:
    for document in documents.values(): document.close()

counts = collections.Counter((r['stage'], r['current_literal_native_check']) for r in rows)
report = {'inputs': {key: {'path': pin[0], 'sha256': pin[1]} for key, pin in PINS.items()},
          'total': len(rows), 'rows': rows,
          'counts_by_stage_and_native_text': [{'stage': stage, 'native_text_passed': literal, 'count': count}
              for (stage, literal), count in sorted(counts.items())],
          'limits': ['Current payloads are taken from a separately pinned authenticated shard inventory.',
                     'A native text match does not establish column, position, completeness or human review.',
                     'No sample was invalidated, approved or installed; historical gate was not rerun.']}
output = Path(__file__).with_name('legacy-sample-triage-v2.json')
with output.open('x', encoding='utf-8') as stream:
    json.dump(report, stream, ensure_ascii=False, indent=2)
    stream.write('\n')
