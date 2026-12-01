#!/usr/bin/env python3
"""Relatório documental pequeno, sem mutar o bundle ou aprovar migração."""
import gzip
import hashlib
import json
import re
import unicodedata
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PDF = ROOT / 'data/raw/AL/al-recal-ei-2019.pdf'
MANIFEST_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
PDF_SHA = '2725a4d1ec2f423bbc8770d41316dee27047bd61797324fc881e1025cbd2ec11'
OLD = 'ca:al-recal-ei-2019:4481ec5f003837ed8418'
SECTION = 'ca:al-recal-ei-2019:dfef8467ce1aff8b7523'
BOXES = [('bebes', [20, 298, 140, 570]), ('criancas_bem_pequenas', [140, 298, 275, 570]), ('criancas_pequenas', [275, 298, 404, 570])]

def digest(b): return hashlib.sha256(b).hexdigest()
def canonical(obj): return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
def normal(s): return re.sub(r'\s+', '', unicodedata.normalize('NFKC', s).replace('\u00ad', ''))
def subsequence(needle, haystack):
    it = iter(haystack)
    return all(any(c == target for c in it) for target in needle)

def verify_texts(old, section, columns):
    old_n, section_n = normal(old), normal(section)
    if not old_n or section_n.count(old_n) != 1: raise ValueError('Aggregate not reproduced exactly once after normalization')
    for name, text in columns:
        if not text.strip() or not subsequence(normal(text), old_n) or not subsequence(normal(text), section_n):
            raise ValueError(f'Column is not an ordered subsequence: {name}')

def build():
    raw = MANIFEST.read_bytes()
    if digest(raw) != MANIFEST_SHA or digest(PDF.read_bytes()) != PDF_SHA: raise ValueError('Input pin mismatch')
    manifest = json.loads(raw)
    parts = [p for p in manifest['parts'] if p['path'].endswith('items-00004.jsonl.gz')]
    if len(parts) != 1: raise ValueError('Expected one item shard')
    part = parts[0]; compressed = (ROOT / part['path']).read_bytes()
    if digest(compressed) != part['sha256']: raise ValueError('Compressed shard mismatch')
    decoded = gzip.decompress(compressed)
    if digest(decoded) != part['decoded_sha256']: raise ValueError('Decoded shard mismatch')
    rows = [json.loads(line) for line in decoded.splitlines()]
    if len(rows) != part['records']: raise ValueError('Shard count mismatch')
    selected = {r['id']: r for r in rows if r.get('id') in (OLD, SECTION)}
    if len(selected) != 2: raise ValueError('Items missing')
    old, section = selected[OLD], selected[SECTION]
    if old['kind'] != 'objetivo_aprendizagem' or section['kind'] != 'secao_normativa': raise ValueError('Unexpected kinds')
    for r in (old, section):
        if r['source_id'] != 'al-recal-ei-2019' or r['uf'] != 'AL' or not any(e.get('page') == 83 for e in r['evidence']): raise ValueError('Source/page mismatch')
    with fitz.open(PDF) as document:
        page = document[82]
        if len(document) != 144 or page.rotation != 0: raise ValueError('Unexpected PDF identity')
        columns = [(name, page.get_text('text', clip=fitz.Rect(box), sort=True)) for name, box in BOXES]
    verify_texts(old['text'], section['text'], columns)
    return {'schema':'al-ei-p83-context-reconciliation-v1', 'status':'documentary_diagnostic_not_ingestible',
        'manifest_sha256':MANIFEST_SHA, 'pdf_sha256':PDF_SHA, 'page':83,
        'shard':{'path':part['path'], 'sha256':part['sha256'], 'decoded_sha256':part['decoded_sha256'], 'records':part['records']},
        'aggregate':{'id':OLD,'canonical_sha256':digest(canonical(old)),'text_sha256':digest(old['text'].encode())},
        'section':{'id':SECTION,'canonical_sha256':digest(canonical(section)),'text_sha256':digest(section['text'].encode())},
        'comparison':{'normalization':'NFKC, remove soft hyphen and all whitespace; case and punctuation preserved',
                      'aggregate_normalized_exactly_once_in_section':True,
                      'column_text_ordered_subsequence_of_aggregate_and_section':True},
        'columns':[{'name':name,'bbox':box,'text':text,'text_sha256':digest(text.encode())} for (name,box),(_,text) in zip(BOXES,columns)],
        'limitations':['Subsequence permits intervening material and whitespace removal can hide word boundaries',
          'The section preserves interleaved native reading order, not three readable column blocks',
          'Does not approve retirement, relations, sample migration, source completeness or successor',
          'PDF clips and bounding boxes require independent visual review']}

if __name__ == '__main__': print(json.dumps(build(), ensure_ascii=False, sort_keys=True, indent=2))
