#!/usr/bin/env python3
"""Reproduce a limited RO ECA scope draft; never emit a receipt or bundle."""
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'pipeline'))
import ro_ei_ordered_delta as ordered
import ro_ei_ordered_scope as scope_module
from validate_artifact import validators


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def run():
    read = lambda key: (ROOT / ordered.PINS[key][0]).read_bytes()
    before_raw, manifest_raw = read('adapter'), read('base')
    if sha(before_raw) != ordered.PINS['adapter'][1] or sha(manifest_raw) != ordered.BASE:
        raise ValueError('input pin mismatch')
    before, manifest = json.loads(before_raw), json.loads(manifest_raw)
    after = ordered.apply_reviewed(ROOT)
    proposal = (ROOT / 'docs/evidence/ro-ei-p74-p97-correction-20261105/ordered-source-proposal-v2.json').read_bytes()
    part = next(p for p in manifest['parts'] if p['path'].endswith('/items-00050.jsonl.gz'))
    compressed = (ROOT / part['path']).read_bytes()
    if sha(compressed) != part['sha256'] or len(compressed) != part['bytes']:
        raise ValueError('shard mismatch')
    decoded = gzip.decompress(compressed)
    lines = decoded.splitlines()
    if sha(decoded) != part['decoded_sha256'] or len(decoded) != part['decoded_bytes'] or len(lines) != part['records']:
        raise ValueError('decoded shard mismatch')
    rows = [item for line in lines if (item := json.loads(line)).get('source_id') == scope_module.SOURCE]
    source = next(s for s in manifest['sources'] if s['id'] == scope_module.SOURCE)
    scope = {'base_manifest_sha256': ordered.BASE, 'target_source_ids': [scope_module.SOURCE],
             'context_source_ids': ['br-synthetic'], 'sources': [source, {'id': 'br-synthetic', 'uf': 'BR'}],
             'items': rows, 'relations': [],
             'samples': [s for s in manifest.get('verification', {}).get('samples', [])
                         if s.get('source_id') == scope_module.SOURCE]}
    result = scope_module.prepare_ro_ei(scope, before, after, proposal, {r['id'] for r in rows})
    changed = {row['id']: row for row in result['scope']['items'] if row['id'] in result['changed_item_ids']}
    if len(changed) != 6:
        raise ValueError('unexpected postimage count')
    validator = validators(ROOT)['Learning']
    for row in changed.values():
        validator.validate(row)
    return {'kind': 'ro-ei-eca-scope-local-diagnostic-not-receipt', 'base_manifest_sha256': ordered.BASE,
            'source_id': scope_module.SOURCE, 'source_pdf_sha256': scope_module.PDF_SHA,
            'source_shard_sha256': part['sha256'], 'source_shard_decoded_sha256': part['decoded_sha256'],
            'ordered_proposal_sha256': scope_module.RESULT_SHA, 'source_item_count_before': len(rows),
            'source_item_count_after': len(result['scope']['items']),
            'historical_sample_count': len(scope['samples']),
            'invalidated_samples': result['invalidated_samples'],
            'retained_sample_count_pending_revalidation': len(result['scope']['samples']),
            'postimages': [{'id': key, 'sha256': sha(canonical(changed[key]))} for key in sorted(changed)],
            'schema': '1.1.0 Learning', 'relations': 'synthetic_empty', 'national_context': 'synthetic_empty',
            'global_identity_inventory': 'only_the_source_shard',
            'limitations': ['No receipt, publication, successor or approved sample was produced.',
                            'Caller must authenticate complete BR context, source scope, global IDs and affected relations.',
                            'P98 printed-code/age conflict and other 19 age conflicts remain unresolved.',
                            'SourceWhole, release gates and unaffected-scope preservation remain unverified.']}


if __name__ == '__main__':
    output = Path(__file__).with_name('eca-scope-local-diagnostic-v2-20261105.json')
    if output.exists():
        raise SystemExit('refusing to overwrite prior report')
    output.write_text(json.dumps(run(), ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'path': str(output.relative_to(ROOT)), 'sha256': sha(output.read_bytes())}))
