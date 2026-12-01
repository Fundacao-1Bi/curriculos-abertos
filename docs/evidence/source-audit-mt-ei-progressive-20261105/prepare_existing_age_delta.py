#!/usr/bin/env python3
"""Prepare, but do not ingest, MT EI age-position corrections anchored in printed table headers."""
import copy
import gzip
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import fitz
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
BASE = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PDF = ROOT / 'data/raw/MT/mt-drc-ei-primario-2018.pdf'
TEXT_PROOF = HERE / 'existing-cells-binding-20261105.json'
SCHEMA = ROOT / 'data/schema/1.1.0.json'
PINS = {BASE: 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',
        PDF: '2e09792783f770cb97325ebf3acc92ad672988a168519de9d84bdd5ac20eb30c',
        TEXT_PROOF: '7a26a1794429d49d55f74c4000acaced67c7b7b34440440a347f83b4a7cfcd90'}
SOURCE = 'mt-drc-ei-primario-2018'
AGES = ['Bebês (zero a 1 ano e 6 meses)',
        'Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)',
        'Crianças pequenas (4 anos a 5 anos e 11 meses)']
AGE_GROUPS = ['Bebês', 'Crianças bem pequenas', 'Crianças pequenas']
# The column intervals are from the existing ruled-cell locators. Pages 50 and
# 58 continue the tables whose header is on the preceding physical page.
PAGES = {30: (30, [85.6, 236.3, 387.4, 538.3]),
         36: (36, [85.8, 241.2, 382.7, 552.4]),
         43: (43, [86.6, 236.6, 387.4, 538.3]),
         50: (49, [78.0, 232.0, 378.4, 532.6]),
         57: (57, [85.8, 241.3, 382.7, 552.4]),
         58: (57, [85.3, 241.1, 382.9, 553.0])}
HEADER_BOXES = {
    30: [[114, 358, 210, 380], [240, 358, 386, 380], [409, 358, 520, 380]],
    36: [[114, 391, 210, 413], [254, 386, 372, 419], [413, 391, 525, 413]],
    43: [[114, 225, 210, 247], [240, 225, 386, 247], [409, 225, 520, 247]],
    49: [[102, 729, 210, 754], [241, 723, 372, 759], [395, 729, 518, 754]],
    57: [[113, 555, 210, 578], [254, 555, 372, 589], [413, 555, 525, 578]],
}

def sha(value):
    return hashlib.sha256(value).hexdigest()

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()

def normalized(value):
    return ' '.join(unicodedata.normalize('NFC', value).casefold().split())

def postimage(item, header_texts):
    if item.get('source_id') != SOURCE or not re.fullmatch(r'EI0[123][A-Z]{2}\d{2}', item.get('code', '')):
        raise ValueError('unexpected source or code')
    evidence = item.get('evidence') or []
    if not evidence or any(e.get('source_id') != SOURCE for e in evidence):
        raise ValueError('missing source evidence')
    page = evidence[0]['page']
    if page not in PAGES:
        raise ValueError('unexpected physical page')
    header_page, boundaries = PAGES[page]
    bbox = evidence[0]['bbox']
    candidates = [i for i in range(3) if abs(bbox[0] - boundaries[i]) <= 1.0 and abs(bbox[2] - boundaries[i+1]) <= 1.0]
    if len(candidates) != 1:
        raise ValueError('cell column is ambiguous')
    col = candidates[0]
    if len(evidence) > 1:
        if len(evidence) != 2 or page != 57 or evidence[1].get('page') != 58 or not item.get('cross_page_continuation'):
            raise ValueError('unexpected continuation')
        next_bbox = evidence[1]['bbox']
        next_bounds = PAGES[58][1]
        if abs(next_bbox[0] - next_bounds[col]) > 1.0 or abs(next_bbox[2] - next_bounds[col+1]) > 1.0:
            raise ValueError('continuation column differs')
    # This agreement detects inconsistencies; the source of the position is
    # the printed column and header, never the code alone.
    if int(item['code'][2:4]) != col + 1:
        raise ValueError('code and printed column disagree')
    if [normalized(v) for v in header_texts] != [normalized(v) for v in AGES]:
        raise ValueError('printed headers differ')
    positions = item.get('positions')
    if not isinstance(positions, list) or len(positions) != 1 or positions[0].get('stage') != 'EI' or positions[0].get('age_group') is not None:
        raise ValueError('position preimage differs')
    result = copy.deepcopy(item)
    result['positions'][0].update(
        age_group=AGE_GROUPS[col],
        age_label=header_texts[col],
        position_origin='explicit_printed_table_header',
        position_note=(positions[0].get('position_note') or '') + ' Faixa etária conferida na coluna e no cabeçalho da tabela; hierarquia permanece pendente.',
        position_evidence={'source_id': SOURCE, 'page': header_page, 'section': 'Tabela de objetivos, cabeçalho de faixa etária',
                           'excerpt': header_texts[col], 'bbox': HEADER_BOXES[header_page][col]},
    )
    return result

def run():
    for path, expected in PINS.items():
        if sha(path.read_bytes()) != expected:
            raise ValueError('pin mismatch: ' + path.name)
    manifest = json.loads(BASE.read_bytes())
    proof = json.loads(TEXT_PROOF.read_bytes())
    part = next(p for p in manifest['parts'] if p['path'].endswith('items-00031.jsonl.gz'))
    compressed = (ROOT / part['path']).read_bytes()
    if len(compressed) != part['bytes'] or sha(compressed) != part['sha256']:
        raise ValueError('compressed shard mismatch')
    decoded = gzip.decompress(compressed)
    lines = decoded.splitlines(keepends=True)
    if len(decoded) != part['decoded_bytes'] or sha(decoded) != part['decoded_sha256'] or len(lines) != part['records']:
        raise ValueError('decoded shard mismatch')
    items = [row for line in lines if (row := json.loads(line)).get('source_id') == SOURCE and row.get('code')]
    proof_by_id = {row['id']: row for row in proof['rows']}
    if len(items) != 87 or len(proof_by_id) != 87 or {i['id'] for i in items} != set(proof_by_id):
        raise ValueError('item/proof scope mismatch')
    pdf = fitz.open(PDF)
    headers = {page: [' '.join(pdf[page-1].get_text('text', clip=fitz.Rect(box)).split()) for box in boxes]
               for page, boxes in HEADER_BOXES.items()}
    schema = json.loads(SCHEMA.read_bytes())
    validator = Draft202012Validator({'$ref': '#/$defs/Learning', '$defs': schema['$defs']})
    changes = []
    for item in sorted(items, key=lambda row: row['id']):
        p = proof_by_id[item['id']]
        if p['code'] != item['code'] or p['text_sha256'] != sha(item['text'].encode()):
            raise ValueError('text proof binding mismatch')
        new = postimage(item, headers[PAGES[item['evidence'][0]['page']][0]])
        validator.validate(new)
        changes.append({'id': item['id'], 'before_sha256': sha(canonical(item)), 'after_sha256': sha(canonical(new)), 'after': new})
    return {'schema': 'mt-ei-existing-age-delta-draft/1', 'status': 'draft_not_ingestible',
            'base_manifest_sha256': PINS[BASE], 'pdf_sha256': PINS[PDF], 'text_proof_sha256': PINS[TEXT_PROOF],
            'schema_sha256': sha(SCHEMA.read_bytes()), 'shard_sha256': part['sha256'],
            'changes': changes, 'limitations': ['Não comprova censo, omissões fora dos recortes ou hierarquia.',
                'Continuidade das tabelas nas páginas 49–50 e 57–58 requer revisão visual independente.',
                'Não calcula limites em meses nem preenche age_evidence: filtros em meses continuam sem prova.',
                'Não atualiza recibos, amostras, relações, sucessor ou publicação; preservação no writer não foi verificada.']}

if __name__ == '__main__':
    print(json.dumps(run(), ensure_ascii=False, sort_keys=True, indent=2))
