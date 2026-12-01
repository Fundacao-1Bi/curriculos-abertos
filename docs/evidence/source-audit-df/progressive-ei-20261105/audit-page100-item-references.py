#!/usr/bin/env python3
"""Bounded read-only audit of both IDs against ECA manifest and item shards."""
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
OUTPUT = Path(__file__).with_name('page100-item-reference-audit-v2-20261105.json')
MID = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
IDS = ['ca:df-cm-ei-2018:ae98ad1d10b9dd8a5702', 'ca:df-cm-ei-2018:b9b533e11dda3abfaafa']

def hash_file(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        while b := f.read(1024 * 1024): h.update(b)
    return h.hexdigest()

def hits(value, path='$'):
    if isinstance(value, dict):
        for k, v in value.items(): yield from hits(v, f'{path}.{k}')
    elif isinstance(value, list):
        for i, v in enumerate(value): yield from hits(v, f'{path}[{i}]')
    elif isinstance(value, str):
        for needle in IDS:
            if needle in value: yield {'field': path, 'id': needle, 'exact': value == needle}

def main():
    if OUTPUT.exists(): raise SystemExit('Immutable output already exists')
    if hash_file(MANIFEST) != MID: raise SystemExit('Manifest mismatch')
    m = json.loads(MANIFEST.read_bytes())
    metadata = {k: v for k, v in m.items() if k != 'parts'}
    parts, matches = [], []
    for part in (p for p in m['parts'] if p['kind'] == 'items'):
        p = ROOT / part['path']
        if p.stat().st_size != part['bytes'] or hash_file(p) != part['sha256']:
            raise SystemExit(f'Compressed checksum mismatch: {part["path"]}')
        decoded_hash, size, count = hashlib.sha256(), 0, 0
        with gzip.open(p, 'rb') as f:
            for line in f:
                decoded_hash.update(line); size += len(line); count += 1
                row = json.loads(line)
                row_hits = list(hits(row))
                if row_hits:
                    matches.append({'shard': part['path'], 'record_id': row.get('id'), 'hits': row_hits})
        if (decoded_hash.hexdigest(), size, count) != (part['decoded_sha256'], part['decoded_bytes'], part['records']):
            raise SystemExit(f'Decoded checksum or count mismatch: {part["path"]}')
        parts.append({'path': part['path'], 'sha256': part['sha256'], 'decoded_sha256': part['decoded_sha256'], 'records': count})
    report = {'schema': 'df-ei-page100-item-reference-audit/1', 'manifest_sha256': MID, 'ids': IDS,
              'method': 'Stream and parse all item JSONL records and check both compressed and decoded identity; recursively inspect every object and manifest metadata.',
              'parts': parts, 'item_matches': matches, 'manifest_metadata_matches': list(hits(metadata)),
              'limitations': ['Does not inspect databases, exports, other publications or external artifacts.',
                'No inferred editorial intent, hierarchy validation, candidate change or release approval.']}
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'sha256':hash_file(OUTPUT), 'parts':len(parts),'records':sum(p['records'] for p in parts),
                      'item_matches':len(matches),'metadata_matches':len(report['manifest_metadata_matches'])}))

if __name__ == '__main__': main()
