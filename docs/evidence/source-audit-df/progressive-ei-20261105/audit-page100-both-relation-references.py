#!/usr/bin/env python3
"""Inspect both IDs in all hash-verified ECA relation records."""
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('itemaudit', HERE / 'audit-page100-item-references.py')
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)
OUTPUT = HERE / 'page100-both-relation-references-20261105.json'

def main():
    if OUTPUT.exists() or a.hash_file(a.MANIFEST) != a.MID: raise SystemExit('Output exists or manifest mismatch')
    m = json.loads(a.MANIFEST.read_bytes())
    parts, matches = [], []
    for part in (p for p in m['parts'] if p['kind'] == 'relations'):
        p = a.ROOT / part['path']
        if p.stat().st_size != part['bytes'] or a.hash_file(p) != part['sha256']: raise SystemExit('Compressed mismatch')
        h, size, count = hashlib.sha256(), 0, 0
        with gzip.open(p, 'rb') as f:
            for line in f:
                h.update(line); size += len(line); count += 1
                row = json.loads(line); found = list(a.hits(row))
                if found: matches.append({'shard':part['path'], 'record_id':row.get('id'), 'hits':found})
        if (h.hexdigest(), size, count) != (part['decoded_sha256'], part['decoded_bytes'], part['records']): raise SystemExit('Decoded mismatch')
        parts.append({'path':part['path'], 'sha256':part['sha256'], 'decoded_sha256':part['decoded_sha256'], 'records':count})
    report={'schema':'df-ei-page100-both-relation-reference-audit/1', 'manifest_sha256':a.MID,
            'ids':a.IDS, 'parts':parts, 'matches':matches,
            'limitations':['Other publications, external artifacts, databases and caches are not inspected.',
                           'Not an editorial adjudication, candidate update or release approval.']}
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'sha256':a.hash_file(OUTPUT), 'parts':len(parts), 'records':sum(p['records'] for p in parts), 'matches':len(matches)}))

if __name__ == '__main__': main()
