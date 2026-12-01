#!/usr/bin/env python3
"""Rehearse RR's reviewed delta against the two verified ECA shards, no writes to the bundle."""
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'pipeline'))
from rr_ei_age_delta_apply import BASE_SHA, DELTA_SHA, SOURCE, apply_source, _canonical

manifest_path = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
delta_path = Path(__file__).with_name('rr-ei-age-label-source-delta-20261105.json')
sha = lambda data: hashlib.sha256(data).hexdigest()
manifest_bytes = manifest_path.read_bytes()
delta_bytes = delta_path.read_bytes()
if sha(manifest_bytes) != BASE_SHA or sha(delta_bytes) != DELTA_SHA: raise ValueError('input pin changed')
manifest = json.loads(manifest_bytes)
parts = [p for p in manifest['parts'] if p['kind'] == 'items' and Path(p['path']).name in {'items-00050.jsonl.gz','items-00051.jsonl.gz'}]
if len(parts) != 2: raise ValueError('RR source shards missing')
items, proofs = [], []
for part in parts:
    path = (ROOT / part['path']).resolve()
    if not path.is_relative_to(ROOT / 'data/bundles'): raise ValueError('unsafe shard path')
    data = path.read_bytes()
    if len(data) != part['bytes'] or sha(data) != part['sha256']: raise ValueError('compressed shard mismatch')
    checksum = hashlib.sha256(); count = size = 0
    with gzip.open(path, 'rb') as stream:
        for line in stream:
            checksum.update(line); count += 1; size += len(line)
            item = json.loads(line)
            if item.get('source_id') == SOURCE: items.append(item)
    if (checksum.hexdigest(), count, size) != (part['decoded_sha256'], part['records'], part['decoded_bytes']): raise ValueError('decoded shard mismatch')
    proofs.append({'path':part['path'], 'sha256':part['sha256'], 'decoded_sha256':part['decoded_sha256'], 'records':count})
result = apply_source(items, manifest_bytes, delta_bytes)
changed = [before['id'] for before, after in zip(items, result) if _canonical(before) != _canonical(after)]
if len(changed) != 32: raise ValueError('unexpected delta size')
bad = json.loads(_canonical(items)); next(item for item in bad if item['id'] == changed[0])['text'] += '!'
try: apply_source(bad, manifest_bytes, delta_bytes)
except ValueError: pass
else: raise ValueError('modified source passed')
report = {'kind':'rr-ei-age-delta-real-preimage-rehearsal/1', 'base_sha256':BASE_SHA,
 'delta_sha256':DELTA_SHA, 'script_sha256':sha(Path(__file__).read_bytes()),
 'transformer_sha256':sha((ROOT/'pipeline/rr_ei_age_delta_apply.py').read_bytes()),
 'source':SOURCE, 'parts':proofs, 'source_count':len(items), 'changed_count':len(changed),
 'before_sha256':sha(_canonical(items)), 'after_sha256':sha(_canonical(result)),
 'negative_modified_source':'rejected', 'limits':['Two source shards only; no proof of global uniqueness or other-source/relationship preservation.', 'No receipt, successor, schema-wide validation or production write.']}
print(json.dumps(report, ensure_ascii=False, indent=2))
