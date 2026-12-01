#!/usr/bin/env python3
"""Build a small, non-ingestible RO age-position diagnostic on pinned ECA.

One authenticated shard is examined. No bundle, database or active data is
written; caller must separately authenticate the rest of the corpus, relations,
source applicability and the editorial interpretation of printed conflicts.
"""
import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'pipeline'))
from validate_artifact import validators

BASE = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
ADAPTER = 'data/manifests/uncoded/ro-ei-complete-primary.json'
HERE = Path(__file__).parent
PINS = {
    BASE: 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',
    ADAPTER: '614d26c2a9ef233ad290d0b879a934954a7eaa9be0eca209c31177b539e9d8a7',
    'docs/evidence/ro-ei-p74-p97-correction-20261105/delta-proposal.json': '50adf39f55efd34e2a3e221b32463047fc04ffc4941704c76f0bf494060478fd',
    'docs/evidence/ro-ei-p74-p97-correction-20261105/delta-page64-proposal.json': 'de2fb67d9d4740d6daa1cd3f1a2cf45bc2788d1dd3e6d8b6f10b4b0701f15a7b',
    'docs/evidence/ro-ei-p74-p97-correction-20261105/independent-review.json': '57886c48f8d77d7e5c9cec79ad06347778166a2a0ad022566d01f636e9d58df0',
    'docs/evidence/ro-ei-p74-p97-correction-20261105/page64-independent-review.json': '17253a3ce06477f183afd3e41f64b6258b5fdd3eabce6474ce1e47f7c54f8b6b',
}

def digest(data): return hashlib.sha256(data).hexdigest()
def canonical(value): return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
def require(condition, message):
    if not condition: raise ValueError(message)
def read_json(path):
    data = (ROOT / path).read_bytes()
    require(digest(data) == PINS[path], 'input pin mismatch: ' + path)
    return json.loads(data)

def run():
    manifest, adapter = read_json(BASE), read_json(ADAPTER)
    proposal = read_json('docs/evidence/ro-ei-p74-p97-correction-20261105/delta-proposal.json')
    proposal64 = read_json('docs/evidence/ro-ei-p74-p97-correction-20261105/delta-page64-proposal.json')
    review = read_json('docs/evidence/ro-ei-p74-p97-correction-20261105/independent-review.json')
    review64 = read_json('docs/evidence/ro-ei-p74-p97-correction-20261105/page64-independent-review.json')
    require(review['delta_sha256'] == PINS['docs/evidence/ro-ei-p74-p97-correction-20261105/delta-proposal.json'], 'review pin mismatch')
    require(review64['proposal_sha256'] == PINS['docs/evidence/ro-ei-p74-p97-correction-20261105/delta-page64-proposal.json'], 'page 64 review pin mismatch')
    changes = [c for c in proposal['changes'] if c['changed_fields'] == ['parent_key', 'positions[0].age_group']] + proposal64['changes']
    require(len(changes) == 19 and len({c['item_id'] for c in changes}) == 19, 'unexpected changes')
    part = next(p for p in manifest['parts'] if p['path'].endswith('/items-00050.jsonl.gz'))
    packed = (ROOT / part['path']).read_bytes()
    require(len(packed) == part['bytes'] and digest(packed) == part['sha256'], 'shard mismatch')
    decoded = gzip.decompress(packed); lines = decoded.splitlines()
    require(len(decoded) == part['decoded_bytes'] and digest(decoded) == part['decoded_sha256'] and len(lines) == part['records'], 'decoded shard mismatch')
    items = [r for line in lines if (r := json.loads(line)).get('source_id') == 'ro-rcro-ei']
    rows = {r['id']: r for r in items}; require(len(rows) == len(items) == 773, 'RO inventory mismatch')
    original = {r['key']: r for r in adapter['items']}; validator = validators(ROOT)['Learning']
    result = []
    for c in changes:
        item, before, after = rows[c['item_id']], original[c['key']], c['after']
        require(digest(canonical(before)) == c['before_sha256'] and digest(canonical(after)) == c['after_sha256'], 'adapter pre/post mismatch')
        require(item['code'] == before['code'] == after['code'] and item['text'] == before['text'] == after['text'], 'text/code mismatch')
        require(item['positions'] == before['positions'] and item['parent_id'] == 'ca:ro-rcro-ei:section:' + before['parent_key'], 'ECA preimage position mismatch')
        parent_id = 'ca:ro-rcro-ei:section:' + after['parent_key']; parent = rows[parent_id]
        require(parent['kind'] == 'grupo_etario' and parent['positions'] == after['positions'], 'parent position mismatch')
        new = copy.deepcopy(item); new['parent_id'] = parent_id; new['positions'] = copy.deepcopy(after['positions']); validator.validate(new)
        result.append({'id': item['id'], 'code': item['code'], 'page': before['page'],
                       'before_sha256': digest(canonical(item)), 'after_sha256': digest(canonical(new)),
                       'before_parent': item['parent_id'], 'after_parent': parent_id,
                       'before_age': item['positions'][0]['age_group'], 'after_age': new['positions'][0]['age_group']})
    changed = {r['id'] for r in result}; samples = manifest.get('verification', {}).get('samples', [])
    affected = [s for s in samples if s.get('item_id') in changed]
    return {'kind': 'ro-ei-age-position-eca-diagnostic-not-receipt', 'base_manifest_sha256': PINS[BASE],
            'shard': {'path': part['path'], 'sha256': part['sha256'], 'decoded_sha256': part['decoded_sha256'], 'records': part['records']},
            'inputs_sha256': PINS, 'source_items_examined': len(items), 'changed_count': len(result),
            'page_counts': {str(page): sum(r['page'] == page for r in result) for page in sorted({r['page'] for r in result})},
            'affected_samples': affected, 'postimages': result,
            'limitations': ['Physical section and printed age codes conflict; classification is interpretation pending editorial adjudication.',
                            'Only one item shard was read; relations, global IDs, hierarchy outside it and other bundles were not examined.',
                            'No receipt, candidate, approved sample or publication was created.']}

if __name__ == '__main__':
    output = HERE / 'age-position-eca-diagnostic-20261105.json'
    data = (json.dumps(run(), ensure_ascii=False, indent=2) + '\n').encode()
    if '--verify' in sys.argv:
        require(output.read_bytes() == data, 'report differs')
    else:
        require(not output.exists(), 'report already exists'); output.write_bytes(data)
    print(digest(data))
