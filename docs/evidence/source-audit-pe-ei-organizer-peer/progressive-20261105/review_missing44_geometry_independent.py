#!/usr/bin/env python3
"""Check proposed PE EI objectives against pinned PDF cells; not a census."""
from pathlib import Path
import hashlib
import json
import re
import sys
import fitz

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
PDF = ROOT / 'data/raw/PE/pe-curriculo-ei.pdf'
CENSUS = HERE.parent / 'primary-census.json'
DRAFT = HERE / 'missing-hierarchy-delta-draft-v2-20261105.json'
OUTPUT = ROOT / 'var/jobs/pe-ei-44-geometry-20261105/report.json'
PINS = {PDF:'a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3', CENSUS:'f7dd4d6d796172f36f808b717304a5064fea203b7f9aac9b350630739808ff00', DRAFT:'e0c48ea9eb55e8881948e6f9d81ab6c10214c10ee609796c37bc6f6eb5d5d7f9'}
BANDS = [(158.3,283.2),(283.9,418.0),(418.7,524.1),(524.8,651.7),(652.4,786.6)]
FIELDS = ['O eu, o outro e o nós','Corpo, gestos e movimentos','Traços, sons, cores e formas','Escuta, fala, pensamento e imaginação','Espaços, tempos, quantidades, relações e transformações']
AGES = ['Bebês (zero a um ano e seis meses)','Crianças bem pequenas (um ano e sete meses a três anos e onze meses)','Crianças pequenas (quatro anos a cinco anos e onze meses)']

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def text(s): return re.sub(r'\s+', ' ', s).strip()
def compact(s): return re.sub(r'\s+', '', s).strip('()')
def check(condition, message):
    if not condition: raise ValueError(message)

def main():
    for path, expected in PINS.items(): check(sha(path) == expected, 'pin mismatch: ' + str(path))
    census = json.loads(CENSUS.read_bytes())
    draft = json.loads(DRAFT.read_bytes())
    check(draft['status'] == 'draft_not_ingestible', 'unexpected draft status')
    pdf = fitz.open(PDF)
    rows, seen = [], set()
    for item in draft['items']:
        if item['role'] != 'missing_objective': continue
        post = item['postimage']; code = post['code']
        matches = [cell for cell in census['cells'] if cell['code'] == code]
        check(len(matches) == 1, 'nonunique census code: ' + code)
        cell = matches[0]; page_no = cell['page']; col = cell['physical_column']
        age = 1 if 87 <= page_no <= 95 else 2 if 96 <= page_no <= 106 else 3 if 107 <= page_no <= 117 else 0
        check(age and 1 <= col <= 5 and cell['age_group_from_table_heading'] == age, 'section mismatch: ' + code)
        pos = post['positions']
        check(len(pos) == 1 and pos[0]['component'] == FIELDS[col-1] and pos[0]['age_group'] == AGES[age-1], 'position mismatch: ' + code)
        check(compact(cell['identifier']['text']) == code, 'identifier mismatch: ' + code)
        check(text(' '.join(f['text'] for f in cell['body_lines'])) == text(post['text']), 'body mismatch: ' + code)
        check(any(e.get('page') == page_no and e.get('artifact_sha256') == PINS[PDF] for e in post['evidence']), 'evidence mismatch: ' + code)
        page = pdf[page_no-1]; lo, hi = BANDS[col-1]
        rectangles = [d['rect'] for d in page.get_drawings() if d['type'] == 'f' and abs(d['rect'].x0-lo) < 1.5 and abs(d['rect'].x1-hi) < 1.5 and d['rect'].height > 30]
        fragments = [cell['identifier']] + cell['body_lines']
        bounds = fitz.Rect(fragments[0]['bbox'])
        for fragment in fragments:
            check(fragment['page'] == page_no, 'fragment page mismatch: ' + code)
            rect = fitz.Rect(fragment['bbox']); bounds.include_rect(rect)
            check(compact(fragment['text']) in compact(page.get_textbox(rect + (-1,-1,1,1))), 'glyph mismatch: ' + code)
        containers = [r for r in rectangles if r.x0-2 <= bounds.x0 and r.x1+2 >= bounds.x1 and r.y0-2 <= bounds.y0 and r.y1+2 >= bounds.y1]
        check(bool(containers), 'no single vector cell contains all glyphs: ' + code)
        check(code not in seen, 'duplicate objective: ' + code); seen.add(code)
        rows.append({'item_id':item['item_id'],'code':code,'page':page_no,'column':col,'age_section':age,'glyph_union_bbox':list(bounds),'containing_vector_cell_bbox':list(min(containers, key=lambda r:r.get_area())),'body_fragments':len(cell['body_lines'])})
    check(len(rows) == 44, 'expected 44 objective proposals')
    result = {'version':'pe-ei-missing44-geometry-v1','pins':{str(p.relative_to(ROOT)):h for p,h in PINS.items()},'script_sha256':sha(Path(__file__)),'method':'Verify 44 draft objective code and body fragments against original PDF and require all fragments fit one original vector cell, in both dimensions. Ages use prior census section ranges, fields use physical columns.','count':len(rows),'rows':rows,'limitations':['Uses prior census and previously reviewed section headings; does not establish an independent census or source completeness.','Checks whitespace-normalized text and original PDF extraction, not independent human reading of every glyph.','Does not review the 16 ancestor nodes or approve, ingest, compose or publish the draft.']}
    data = (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode()
    if '--verify' in sys.argv: check(OUTPUT.read_bytes() == data, 'report differs on recomputation')
    else:
        with OUTPUT.open('xb') as f: f.write(data)
    print(hashlib.sha256(data).hexdigest())

if __name__ == '__main__': main()
