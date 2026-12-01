#!/usr/bin/env python3
"""Correct the first-anchor-only ancestor review; never mutate the draft."""
import hashlib
import json
import re
import sys
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
PDF = ROOT / 'data/raw/PE/pe-curriculo-ei.pdf'
DRAFT = HERE / 'missing-hierarchy-delta-draft-v2-20261105.json'
PREVIOUS = HERE / 'ancestor-anchor-review-20261105.json'
OUT = HERE / 'ancestor-anchor-correction-20261105.json'
PINS = {
    PDF: 'a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3',
    DRAFT: 'e0c48ea9eb55e8881948e6f9d81ab6c10214c10ee609796c37bc6f6eb5d5d7f9',
    PREVIOUS: '9938c709c6aa19017ee3334edd107968f99341ef050d0385a2c818f34fc855f8',
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def norm(text):
    return re.sub(r'\s+', ' ', text).strip()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def build():
    raw = {path: path.read_bytes() for path in PINS}
    for path, pin in PINS.items():
        require(sha(raw[path]) == pin, f'pin mismatch {path}')
    draft = json.loads(raw[DRAFT])
    previous = json.loads(raw[PREVIOUS])
    doc = fitz.open(stream=raw[PDF], filetype='pdf')
    rows = []
    for entry in draft['items']:
        if entry['role'] != 'required_ancestor':
            continue
        item = entry['postimage']
        canonical = json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
        require(sha(canonical) == entry['postimage_sha256'], 'postimage hash mismatch')
        require(item['evidence'], 'missing evidence')
        pages = []
        for evidence in item['evidence']:
            require(evidence['source_id'] == 'pe-curriculo-ei' and evidence['artifact_sha256'] == PINS[PDF], 'source mismatch')
            page = evidence['page']
            require(isinstance(page, int) and 1 <= page <= len(doc), 'invalid page')
            excerpt = norm(evidence['excerpt'])
            require(excerpt and excerpt in norm(doc[page - 1].get_textbox(fitz.Rect(evidence['bbox']))), 'excerpt does not match clip')
            pages.append(page)
        if item['kind'] == 'organizador_curricular':
            require(pages == [83, 84], 'organizer anchors are not the expected two pages')
            p83 = norm(doc[82].get_text())
            p83 = p83[p83.index('2.12 ORGANIZADOR CURRICULAR DA EDUCAÇÃO INFANTIL'):]
            p84 = norm(doc[83].get_text())
            require(p84.startswith('PÁGINA 82 '), 'unexpected page header')
            p84 = p84[len('PÁGINA 82 '):]
            require(norm(item['text']) == p83 + ' ' + p84, 'organizer text mismatch')
        else:
            require(norm(item['text']) in norm(doc[pages[0] - 1].get_textbox(fitz.Rect(item['evidence'][0]['bbox']))), 'ancestor text mismatch')
        rows.append({'item_id': item['id'], 'kind': item['kind'], 'evidence_pages': pages,
                     'postimage_sha256': entry['postimage_sha256'], 'result': 'existing_evidence_matches_pdf'})
    require(len(rows) == 16 and len({row['item_id'] for row in rows}) == 16, 'unexpected ancestor count')
    old = [row for row in previous['rows'] if row['item_id'] == 'ca:pe-curriculo-ei:section:organizer']
    require(len(old) == 1 and old[0]['result'] == 'two_page_text_match_existing_anchor_incomplete', 'unexpected previous finding')
    for path, pin in PINS.items():
        require(sha(path.read_bytes()) == pin, f'pin changed during review {path}')
    return {
        'version': 'pe-ei-ancestor-anchors-correction-v1',
        'pins': {str(path.relative_to(ROOT)): pin for path, pin in PINS.items()},
        'script_sha256': sha(Path(__file__).read_bytes()),
        'correction': 'The previous review inspected only evidence[0]. The unchanged organizer already has evidence on both physical pages 83 and 84. Its prior conclusion that an anchor was missing is incorrect; no additional anchor is needed.',
        'method': 'Verify all existing evidence excerpts against their PDF clips and compare the organizer canonical text with native text on pages 83 and 84, excluding the printed page label. Verify each ancestor postimage hash.',
        'rows': rows,
        'limitations': ['Native glyph and whitespace-normalized comparison is not an independent visual census or full source authentication.', 'This correction neither changes the draft nor validates integrated hierarchy, relations, applicability, ingestion, samples, receipt or publication.'],
    }


data = (json.dumps(build(), ensure_ascii=False, indent=2) + '\n').encode()
if '--verify' in sys.argv:
    require(OUT.read_bytes() == data, 'report mismatch')
else:
    with OUT.open('xb') as file:
        file.write(data)
print(sha(data))
