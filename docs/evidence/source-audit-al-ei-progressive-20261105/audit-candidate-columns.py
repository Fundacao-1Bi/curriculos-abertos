#!/usr/bin/env python3
"""Diagnóstico delimitado do shard AL EI; não altera o candidato nem resolve ambiguidades."""
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PDF = ROOT / 'data/raw/AL/al-recal-ei-2019.pdf'
MANIFEST_HASH = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
PDF_HASH = '2725a4d1ec2f423bbc8770d41316dee27047bd61797324fc881e1025cbd2ec11'
INVENTORY = ROOT / 'docs/evidence/source-audit-al-ei-progressive-20261105/native-marker-inventory.json'
INVENTORY_HASH = '22fd165e437123837c4ccbe8b73fe1dfc918b5189f8cd2b5b9d25189db6a2792'
SOURCE = 'al-recal-ei-2019'

def sha(data): return hashlib.sha256(data).hexdigest()

def audit():
    raw = MANIFEST.read_bytes()
    assert sha(raw) == MANIFEST_HASH and sha(PDF.read_bytes()) == PDF_HASH
    manifest = json.loads(raw)
    part = next(p for p in manifest['parts'] if p['path'].endswith('/items-00004.jsonl.gz'))
    compressed = (ROOT / part['path']).read_bytes()
    assert sha(compressed) == part['sha256']
    decoded = gzip.decompress(compressed)
    assert sha(decoded) == part['decoded_sha256']
    rows = [json.loads(line) for line in decoded.splitlines()]
    assert len(rows) == part['records']
    items = [x for x in rows if x.get('source_id') == SOURCE and x.get('kind') == 'objetivo_aprendizagem']
    inventory_bytes = INVENTORY.read_bytes()
    assert sha(inventory_bytes) == INVENTORY_HASH
    inventory = json.loads(inventory_bytes)
    native = Counter((page['page'], code) for page in inventory['pages'] for code in page['codes'])
    candidate = Counter((x['evidence'][0]['page'], x['code']) for x in items)
    def differences(c):
        return [{'page': page, 'code': code, 'count': count} for (page, code), count in sorted(c.items())]
    anomalies = []
    for item in items:
        context = item.get('source_context') or {}
        column = context.get('source_column_index')
        code = item.get('code') or ''
        if not isinstance(column, int) or len(code) < 4 or code[2:4] != f'{column + 1:02}':
            anomalies.append({'item_id': item['id'], 'code': code, 'column': column,
                              'page': item['evidence'][0]['page'], 'bbox': item['evidence'][0]['bbox'],
                              'text_sha256': sha(item['text'].encode()), 'text_bytes': len(item['text'].encode()),
                              'age_group': item['positions'][0].get('age_group')})
    return {'schema': 'al-ei-column-risk-audit-v1', 'manifest_sha256': MANIFEST_HASH,
            'pdf_sha256': PDF_HASH, 'source_id': SOURCE, 'part_path': part['path'],
            'compressed_sha256': part['sha256'], 'decoded_sha256': part['decoded_sha256'],
            'shard_records': len(rows), 'objectives': len(items),
            'inventory_sha256': INVENTORY_HASH, 'candidate_extra_page_codes': differences(candidate - native),
            'native_missing_page_codes': differences(native - candidate),
            'occurrences_per_code': dict(sorted(Counter(x.get('code') for x in items).items())),
            'column_code_mismatches': anomalies,
            'sample_references': [s for s in manifest.get('verification', {}).get('samples', [])
                                  if s.get('item_id') in {a['item_id'] for a in anomalies}],
            'limitations': ['Only one shard; not a global ID or relation census',
                            'Column index is table-relative; tables with fewer than three columns need separate interpretation',
                            'No visual or pedagogical approval; source ambiguities remain unresolved']}

if __name__ == '__main__':
    print(json.dumps(audit(), ensure_ascii=False, indent=2, sort_keys=True))
