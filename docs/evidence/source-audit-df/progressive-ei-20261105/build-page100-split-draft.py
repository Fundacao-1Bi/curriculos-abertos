#!/usr/bin/env python3
"""Create a small, review-only split draft; never modify a bundle or receipt."""
import copy
import gzip
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import fitz
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[4]
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PDF = ROOT / 'data/raw/DF/df-cm-ei-2018.pdf'
OUTPUT = ROOT / 'docs/evidence/source-audit-df/progressive-ei-20261105/page100-split-delta-draft-v2-20261105.json'
MANIFEST_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
PDF_SHA = 'c87949b1e196a909301abeab92b816a8f8322675e3c79ea61749a71793ee2e4a'
PREIMAGE_SHA = '3ccf6e0be029204d17f1d940517f233549dd80b5f9ad412586c0cbd17457f321'
OLD_ID = 'ca:df-cm-ei-2018:ae98ad1d10b9dd8a5702'
NEW_ID = 'ca:df-cm-ei-2018:b9b533e11dda3abfaafa'
TEXTS = ('Observar e explorar a paisagem do entorno da instituição de Educação Infantil.',
         'Desenvolver atitudes de manutenção dos espaços públicos, privados, coletivos e do meio ambiente.')
LOCATORS = ('df-objective-column:2/bullet:8', 'df-objective-column:2/row:9-unmarked')
METHOD = 'df-ei-page100-cell-boundary-review-20261105'


def sha(data): return hashlib.sha256(data).hexdigest()
def canonical(obj): return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
def normalized(text):
    text = re.sub(r'\u00ad\s*', '', re.sub(r'(?<=[a-zà-ÿ])-\s+(?=[a-zà-ÿ])', '', text))
    return ' '.join(unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().casefold().split())


def build_postimages(item, cells):
    if sha(canonical(item)) != PREIMAGE_SHA or item.get('id') != OLD_ID or item.get('text') != ' '.join(TEXTS):
        raise ValueError('preimage mismatch')
    if len(cells) != 2 or [x['text'] for x in cells] != list(TEXTS) or [x['bullet'] for x in cells] != [True, False]:
        raise ValueError('cell text or bullet mismatch')
    if not cells[0]['bbox'][3] < cells[1]['bbox'][1] or not cells[0]['bbox'][1] < 402.48 < cells[1]['bbox'][3]:
        raise ValueError('cell geometry mismatch')
    token = f'df-cm-ei-2018|100|{LOCATORS[1]}|uncoded'.encode()
    if NEW_ID != 'ca:df-cm-ei-2018:' + sha(token)[:20]: raise ValueError('new ID mismatch')
    output = []
    for index, cell in enumerate(cells):
        row = copy.deepcopy(item)
        row['id'] = (OLD_ID, NEW_ID)[index]
        row['text'] = cell['text']; row['normalized_text'] = normalized(cell['text'])
        ev = row['evidence'][0]
        if len(row['evidence']) != 1 or ev['page'] != 100 or ev['excerpt'] != item['text']:
            raise ValueError('unexpected evidence preimage')
        ev['excerpt'] = cell['text']; ev['locator'] = LOCATORS[index]; ev['bbox'] = cell['bbox']; ev['method'] = METHOD
        row['source_context']['classification_basis'] = ('Célula de objetivo marcada por bullet na linha anterior.' if index == 0
            else 'Célula própria sem bullet, delimitada por linhas e alinhada à mesma linha das duas outras faixas etárias.')
        row['technical_validation_status'] = 'pending_documentary_review'
        row['pedagogical_review_status'] = 'not_reviewed'
        row['publication_status'] = 'extracted_candidate'
        # Old review concerned the merged preimage; preserve it in draft provenance,
        # never represent it as an approval of either changed postimage.
        row['review_events'] = [{'actor_type':'automated', 'actor_id':'agent:df-ei-page100-review',
            'method':METHOD, 'result':'pending_documentary_review', 'at':None}]
        output.append(row)
    return output


def read_cells():
    if sha(PDF.read_bytes()) != PDF_SHA: raise ValueError('PDF hash mismatch')
    with fitz.open(PDF) as doc:
        page = doc[99]
        if page.rotation: page.remove_rotation()
        words = page.get_text('words')
        cells = []
        for y0, y1 in ((370, 400), (400, 430)):
            selected = [w for w in words if 550 < (w[0] + w[2]) / 2 < 790 and y0 < (w[1] + w[3]) / 2 < y1]
            selected.sort(key=lambda w: (round(w[1], 1), w[0]))
            if not selected: raise ValueError('empty cell')
            text = ' '.join(w[4] for w in selected); bullet = text.startswith(('•', '\uf0b7'))
            text = re.sub(r'^[•\uf0b7]\s*', '', text)
            bbox = [min(w[0] for w in selected), min(w[1] for w in selected), max(w[2] for w in selected), max(w[3] for w in selected)]
            cells.append({'text':text, 'bullet':bullet, 'bbox':bbox})
        # The boundary must be a real horizontal drawing, not a gap inferred from text.
        lines = []
        for drawing in page.get_drawings():
            for op in drawing['items']:
                if op[0] == 'l' and abs(op[1].y - op[2].y) < .1:
                    lines.append((min(op[1].x, op[2].x), max(op[1].x, op[2].x), op[1].y))
        if not any(a < 560 and b > 775 and 400 < y < 405 for a,b,y in lines):
            raise ValueError('table boundary absent')
        return cells


def main():
    raw = MANIFEST.read_bytes()
    if sha(raw) != MANIFEST_SHA or OUTPUT.exists(): raise SystemExit('manifest mismatch or output already exists')
    manifest = json.loads(raw)
    part = next(p for p in manifest['parts'] if p['kind'] == 'items' and p['path'].endswith('/items-00012.jsonl.gz'))
    compressed = (ROOT / part['path']).read_bytes()
    if sha(compressed) != part['sha256'] or len(compressed) != part['bytes']: raise ValueError('compressed shard mismatch')
    decoded = gzip.decompress(compressed)
    if sha(decoded) != part['decoded_sha256'] or len(decoded) != part['decoded_bytes']: raise ValueError('decoded shard mismatch')
    found = [row for line in decoded.splitlines() if (row := json.loads(line)).get('id') == OLD_ID]
    if len(found) != 1: raise ValueError('preimage absent or duplicated')
    cells = read_cells(); postimages = build_postimages(found[0], cells)
    schema = json.loads((ROOT / 'data/schema/1.1.0.json').read_bytes())
    validator = Draft202012Validator({'$schema':schema['$schema'], '$ref':'#/$defs/Learning', '$defs':schema['$defs']})
    for item in postimages: validator.validate(item)
    report = {'kind':'source-level-split-draft-not-receipt', 'source_id':'df-cm-ei-2018',
        'base_manifest_sha256':MANIFEST_SHA, 'source_pdf_sha256':PDF_SHA, 'preimage_sha256':PREIMAGE_SHA,
        'preimage_id':OLD_ID, 'postimage_sha256':[sha(canonical(x)) for x in postimages],
        'preimage_review_events':found[0]['review_events'],
        'postimages':postimages, 'page':100, 'printed_page':'98', 'cells':cells,
        'limitations':['Draft only; no candidate, receipt, coverage or release is changed.',
            'Page evidence supports two distinct cells; no complete census or pedagogical approval is claimed.',
            'References in databases, external files, JSON keys and other bundles remain unverified.',
            'The previous sample must be invalidated and separately reanchored before integration.']}
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'draft_sha256':sha(OUTPUT.read_bytes()), 'postimages':report['postimage_sha256']}))


if __name__ == '__main__': main()
