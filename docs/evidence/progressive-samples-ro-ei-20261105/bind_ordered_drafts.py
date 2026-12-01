#!/usr/bin/env python3
"""Rebind reviewed RO sample drafts to the proposed adapter, without writing it."""
import gzip
import copy
import hashlib
import json
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'pipeline'))
from ingest import evidence_check, normalize
from ro_ei_ordered_delta import apply_reviewed, canonical, PINS

PROPOSALS = 'docs/evidence/progressive-samples-ro-ei-20261105/proposals.json'
REVIEW = 'docs/evidence/progressive-samples-ro-ei-20261105/independent-review.json'
ORDERED = 'docs/evidence/ro-ei-p74-p97-correction-20261105/ordered-source-proposal-v2.json'
PINS_EXTRA = {
    PROPOSALS: '0a1d130c63584547bb5141e6d43608941e6970c614aae9437cf7d3b8d25a2f55',
    REVIEW: 'a65e8d9561ba0a34cfe01f789f5653610d562a1fea2ca8538fd56277cffcf039',
    ORDERED: 'fb6279607de66a15701804b0a988ea67ccd57a729dd23aec327bddabd13676df',
    'pipeline/ro_ei_ordered_delta.py': '6d8bc13f5c8bd641c6018af6c5f523ed51c6e2ce9c4cf4313220281398d70dad',
}
P74 = 'ca:ro-rcro-ei:section:code-p74-17-1'
P98 = 'ca:ro-rcro-ei:section:code-p98-3-1'
HEADING = 'ca:ro-rcro-ei:section:campo-eo-idade-03'

def normalized_delta(item, before, after):
    """Make search-text regeneration explicit without mutating the base item."""
    if item.get('text') != before['text'] or item.get('normalized_text') != normalize(before['text']):
        raise ValueError('normalized-text preimage mismatch')
    if before['text'] == after['text']:
        raise ValueError('expected reviewed text change')
    return {'item_id': item['id'], 'old_text_sha256': sha(before['text'].encode()),
            'new_text_sha256': sha(after['text'].encode()),
            'old_normalized_text': item['normalized_text'],
            'new_normalized_text': normalize(after['text']),
            'required_on_real_successor': True}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load_pin(path, digest):
    raw = (ROOT / path).read_bytes()
    if sha(raw) != digest:
        raise ValueError('pin mismatch: ' + path)
    return raw

def main():
    raw = {p: load_pin(p, digest) for p, digest in PINS_EXTRA.items()}
    proposals = json.loads(raw[PROPOSALS])
    ordered = json.loads(raw[ORDERED])
    adapter = apply_reviewed(ROOT)
    if canonical(adapter) != ordered['result_adapter_canonical_sha256']:
        raise ValueError('ordered adapter differs from reviewed output')
    original = json.loads(load_pin(*PINS['adapter']))
    manifest = json.loads(load_pin(*PINS['base']))
    shard = next(p for p in manifest['parts'] if p['path'].endswith('/items-00050.jsonl.gz'))
    compressed = load_pin(shard['path'], shard['sha256'])
    decoded = gzip.decompress(compressed)
    if len(compressed) != shard['bytes'] or len(decoded) != shard['decoded_bytes'] or sha(decoded) != shard['decoded_sha256']:
        raise ValueError('shard identity mismatch')
    lines = decoded.splitlines()
    if len(lines) != shard['records']:
        raise ValueError('shard record count mismatch')
    wanted = {s['item_id']: s for s in proposals['samples']}
    if len(wanted) != 20 or {P74, P98} - wanted.keys():
        raise ValueError('unexpected sample set')
    found = {}
    for line in lines:
        item = json.loads(line)
        if item['id'] in wanted or item['id'] == HEADING:
            if item['id'] in found:
                raise ValueError('duplicate selected ID in shard')
            found[item['id']] = item
    if found.keys() != wanted.keys() | {HEADING}:
        raise ValueError('sample absent from shard')
    before = {'ca:ro-rcro-ei:section:' + x['key']: x for x in original['items']}
    after = {'ca:ro-rcro-ei:section:' + x['key']: x for x in adapter['items']}
    source = next(s for s in manifest['sources'] if s['id'] == 'ro-rcro-ei')
    pdf_path = ROOT / source['local_path']
    if sha(pdf_path.read_bytes()) != source['sha256']:
        raise ValueError('PDF differs from manifest')
    rows = []
    with pymupdf.open(pdf_path) as doc:
        for item_id, proposal in wanted.items():
            item, old, updated = found[item_id], before[item_id], after[item_id]
            old_evidence = copy.deepcopy(old['evidence'])
            old_evidence[0]['locator'] = old['locator']
            parent = ('ca:ro-rcro-ei:section:' + old['parent_key']) if old.get('parent_key') else None
            if (item['text'] != old['text'] or item['code'] != old['code'] or
                item['positions'] != old['positions'] or item['source_id'] != 'ro-rcro-ei' or
                item['uf'] != 'RO' or item['code'] != proposal['code'] or
                item['evidence'] != old_evidence or item.get('parent_id') != parent or
                item.get('kind') != old.get('kind') or item.get('source_order') != old.get('source_order') or
                not any(p.get('stage') == proposal['stage'] and p.get('component') == proposal['component']
                        for p in item['positions']) or
                not any(e.get('source_id') == 'ro-rcro-ei' and e.get('page') == proposal['page']
                        for e in item['evidence']) or
                sha(item['text'].encode()) != proposal['text_sha256']):
                raise ValueError('base sample mismatch: ' + item_id)
            if item_id != P74 and updated != old:
                raise ValueError('unexpected selected item change: ' + item_id)
            pages = sorted({e['page'] for e in updated['evidence']})
            extracted = {'source_id': 'ro-rcro-ei', 'sha256': source['sha256'],
                         'pages': [{'page': p, 'text': doc[p - 1].get_text('text')} for p in pages]}
            if not evidence_check(updated, extracted, doc):
                raise ValueError('document evidence failed: ' + item_id)
            rows.append({'item_id': item_id, 'code': updated['code'], 'page': proposal['page'],
                         'component': proposal['component'], 'stratum': proposal['stratum'],
                         'original_text_sha256': proposal['text_sha256'],
                         'virtual_text_sha256': sha(updated['text'].encode()),
                         'base_fields_checked': ['id', 'text', 'code', 'positions', 'source_id', 'uf',
                                                 'evidence', 'parent_id', 'kind', 'source_order'],
                         'virtual_native_evidence_check': True,
                         'status': 'pending_editorial_age_conflict' if item_id == P98 else 'draft_not_bound_to_successor'})
    dependent_fields = [normalized_delta(found[key], before[key], after[key]) for key in (P74, HEADING)]
    return {'source_id': 'ro-rcro-ei', 'base_manifest_sha256': PINS['base'][1],
            'ordered_proposal_sha256': PINS_EXTRA[ORDERED], 'samples': rows,
            'dependent_normalized_text_updates': dependent_fields,
            'limits': ['Virtual adapter only; no receipt, successor or published sample was created.',
                       'Native evidence check applies normalization and is not byte-literal verification.',
                       'All position attestations and sample bindings must be revalidated against the successor.',
                       'The printed code and age position of the page 98 occurrence conflict; preserve the source and do not count it as approved.',
                       'The p.74 item and p.65 heading require normalized_text regeneration and review history preservation in the real producer.']}

if __name__ == '__main__':
    output = Path(__file__).with_name('ordered-draft-binding-v4.json')
    if output.exists():
        raise SystemExit('refusing to overwrite prior result')
    result = main()
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'samples': len(result['samples']), 'conflicts': sum(s['status'] == 'pending_editorial_age_conflict' for s in result['samples'])}))
