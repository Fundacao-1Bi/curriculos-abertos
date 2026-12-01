#!/usr/bin/env python3
"""Read-only exact-ID relation search against all pinned relation shards."""
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
OUTPUT = ROOT / 'docs/evidence/source-audit-df/progressive-ei-20261105/page100-relation-references-20261105.json'
MID = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
ID = 'ca:df-cm-ei-2018:ae98ad1d10b9dd8a5702'


def sha(b): return hashlib.sha256(b).hexdigest()


def main():
    mbytes = MANIFEST.read_bytes()
    if sha(mbytes) != MID or OUTPUT.exists():
        raise SystemExit('Manifest mismatch or output exists')
    parts = [p for p in json.loads(mbytes)['parts'] if p['kind'] == 'relations']
    if len(parts) != 12:
        raise SystemExit('Unexpected relation shard count')
    checks, matches = [], []
    for part in parts:
        b = (ROOT / part['path']).read_bytes()
        if len(b) != part['bytes'] or sha(b) != part['sha256']:
            raise SystemExit('Compressed shard mismatch')
        decoded = gzip.decompress(b)
        lines = decoded.splitlines()
        if len(decoded) != part['decoded_bytes'] or sha(decoded) != part['decoded_sha256'] or len(lines) != part['records']:
            raise SystemExit('Decoded shard mismatch')
        matches.extend({'shard': part['path'], 'relation': json.loads(line)} for line in lines if ID.encode() in line)
        checks.append({'path': part['path'], 'sha256': part['sha256'], 'decoded_sha256': part['decoded_sha256'], 'records': len(lines)})
    report = {'schema': 'df-ei-page100-relation-reference-audit/1', 'manifest_sha256': MID, 'item_id': ID,
              'method': 'Verified compressed and decoded checksums and record counts, then searched all relation JSONL bytes for the full item ID.',
              'parts': checks, 'matching_records': matches,
              'limitations': ['Does not inspect references in items, metadata, external databases, exports or other artifacts.',
                              'Does not prove the proposed ID is collision-free, validate hierarchy or authorize replacing the item.']}
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'sha256': sha(OUTPUT.read_bytes()), 'parts': len(parts), 'records': sum(p['records'] for p in checks), 'matches': len(matches)}))


if __name__ == '__main__': main()
