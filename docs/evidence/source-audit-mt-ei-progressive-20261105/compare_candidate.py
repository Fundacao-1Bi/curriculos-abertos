#!/usr/bin/env python3
"""Confronta códigos nativos ao candidato fixado, sem gerar corpus ou alterar shards."""
import collections
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
SOURCE = 'mt-drc-ei-primario-2018'
HERE = Path(__file__).resolve().parent

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def main():
    if digest(MANIFEST) != SHA:
        raise ValueError('Candidate manifest differs from reviewed artifact')
    manifest = json.loads(MANIFEST.read_text())
    invpath = HERE / 'native-identifiers.json'
    inventory = json.loads(invpath.read_text())
    expected = {r['code'] for r in inventory['rows']}
    source = [s for s in manifest['sources'] if s['id'] == SOURCE]
    if len(source) != 1 or source[0]['sha256'] != inventory['pdf_sha256']:
        raise ValueError('Candidate source does not match input PDF')
    found = []
    parts = [p for p in manifest['parts'] if p['kind'] == 'items']
    for part in parts:
        path = (ROOT / part['path']).resolve(strict=True)
        if not path.is_relative_to(ROOT / 'data/bundles') or digest(path) != part['sha256']:
            raise ValueError('part checksum or location differs')
        h = hashlib.sha256()
        count = size = 0
        with gzip.open(path, 'rb') as f:
            for line in f:
                h.update(line); count += 1; size += len(line)
                item = json.loads(line)
                if item.get('source_id') == SOURCE:
                    found.append(item)
        if h.hexdigest() != part['decoded_sha256'] or count != part['records'] or size != part['decoded_bytes']:
            raise ValueError('decoded part mismatch')
    codes = collections.Counter(item.get('code') for item in found if item.get('code'))
    output = {'schema':'mt-ei-candidate-codes-diagnostic/1', 'candidate_manifest_sha256':SHA,
              'inventory_sha256':digest(invpath),'pdf_sha256':inventory['pdf_sha256'],
              'source_id':SOURCE, 'parts_checked':len(parts), 'records_checked':sum(p['records'] for p in parts),
              'source_items':len(found), 'code_occurrences':sum(codes.values()),'unique_codes':len(codes),
              'missing_codes':sorted(expected - set(codes)), 'extra_codes':sorted(set(codes) - expected),
              'duplicate_codes':{k:v for k,v in sorted(codes.items()) if v>1},
              'items': [{'id':i['id'],'code':i.get('code'),'kind':i.get('kind'),
                         'positions':i.get('positions'),'evidence':i.get('evidence'),
                         'text_sha256':hashlib.sha256(i.get('text','').encode()).hexdigest()} for i in found],
              'limitations':['Contagem de códigos não comprova conteúdo textual, vínculo, fidelidade, seções ou censo documental completo',
                             'Não examina relações, outros bundles, banco ou vigência oficial']}
    print(json.dumps(output, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
