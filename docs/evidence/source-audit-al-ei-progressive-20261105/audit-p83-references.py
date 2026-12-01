#!/usr/bin/env python3
"""Inventário streaming de referências exatas ao item agregado AL, sem mutar bundle."""
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
MANIFEST_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
TARGET = 'ca:al-recal-ei-2019:4481ec5f003837ed8418'

def sha_file(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''): h.update(block)
    return h.hexdigest()

def hits(value, path='$'):
    if isinstance(value, str):
        return [path] if value == TARGET else []
    if isinstance(value, list):
        return [hit for i, child in enumerate(value) for hit in hits(child, f'{path}[{i}]')]
    if isinstance(value, dict):
        return [hit for key, child in value.items() for hit in (([f'{path}.<key>'] if key == TARGET else []) + hits(child, f'{path}.{key}'))]
    return []

def audit():
    raw = MANIFEST.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == MANIFEST_SHA
    manifest = json.loads(raw)
    matches, parts, counts = [], [], {'items': 0, 'relations': 0}
    for part in manifest['parts']:
        if part['kind'] not in counts: continue
        path = (ROOT / part['path']).resolve(strict=True)
        assert path.is_relative_to(ROOT.resolve())
        assert sha_file(path) == part['sha256']
        decoded, n = hashlib.sha256(), 0
        with gzip.open(path, 'rb') as f:
            for line in f:
                decoded.update(line); n += 1
                obj = json.loads(line)
                loc = hits(obj)
                if loc: matches.append({'part': part['path'], 'kind': part['kind'], 'record_id': obj.get('id'), 'locations': loc})
        assert n == part['records'] and decoded.hexdigest() == part['decoded_sha256']
        counts[part['kind']] += n
        parts.append({'path':part['path'],'kind':part['kind'],'records':n,'sha256':part['sha256'],'decoded_sha256':part['decoded_sha256']})
    metadata = {k:v for k,v in manifest.items() if k != 'parts'}
    return {'schema':'al-ei-p83-reference-audit-v1', 'manifest_sha256':MANIFEST_SHA,
            'target_id': TARGET, 'counts': counts, 'parts':parts,'record_hits':matches,
            'manifest_hits':hits(metadata),
            'limitations':['Matches only exact string values and object keys, not substrings or encoded references',
                           'Manifest parts list excluded from metadata search',
                           'Does not inspect databases, exports, other bundles or external files',
                           'Not authorization to delete or mutate any item']}

if __name__ == '__main__':
    print(json.dumps(audit(), ensure_ascii=False, indent=2, sort_keys=True))
