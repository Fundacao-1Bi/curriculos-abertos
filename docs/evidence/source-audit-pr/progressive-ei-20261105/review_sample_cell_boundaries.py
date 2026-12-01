#!/usr/bin/env python3
"""Independent, bounded native-word review of selected PR EI objective cells."""
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[4]
PDF = ROOT / 'data/raw/PR/pr-referencial-eief-2025.pdf'
DRAFT = Path(__file__).with_name('binding-v2.json')
OUT = Path(__file__).with_name('sample-cell-boundary-review-20261105.json')
PDF_SHA = 'ce72aefb003c006d41e0912bc0744eaf2fb6dfca941d6de716293b593a495f46'
DRAFT_SHA = '82214c00d26f116315dbcf3210ea41e3d60999639027c2c574d71208a1fcc3dc'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def normalize(value):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', value).replace('\u00ad', '')).strip()


def review_cell(page, sample):
    ev = sample['evidence']
    if len(ev) != 1 or ev[0]['page'] != sample['page'] or ev[0]['source_id'] != sample['source_id']:
        raise ValueError('inconsistent evidence')
    box = fitz.Rect(ev[0]['bbox'])
    if box.is_empty or not page.rect.contains(box):
        raise ValueError('invalid bbox')
    words = page.get_text('words')
    bullets = sorted((w for w in words if w[4] == '●' and abs(w[0] - box.x0) < 1), key=lambda w: w[1])
    starts = [w for w in bullets if box.y0 - 3 <= w[1] <= box.y0 + 4]
    if len(starts) != 1:
        raise ValueError('ambiguous starting bullet')
    start = starts[0]
    rules = [d['rect'] for d in page.get_drawings()
             if d['rect'].width > 300 and d['rect'].height < 3
             and d['rect'].x0 <= box.x0 and d['rect'].x1 >= box.x1 and d['rect'].y0 > box.y0 + 2]
    following = [(w[1] - 2, 'next_bullet') for w in bullets if w[1] > start[1] + 2]
    following += [(r.y0, 'horizontal_rule') for r in rules]
    if not following:
        raise ValueError('no following boundary')
    end, boundary = min(following)
    # The source's objective column uses a fixed x origin and page-specific table edge.
    # Refuse samples where a right table rule cannot be identified rather than using page width.
    column_rules = [r for r in rules if r.x0 <= box.x0 and r.x1 >= box.x1]
    right_edges = {round(r.x1, 1) for r in column_rules}
    if len(right_edges) != 1:
        raise ValueError('ambiguous objective column right edge')
    right = next(iter(right_edges)) + 0.1
    cell = sorted((w for w in words if box.x0 - 1 <= w[0] <= right and w[4] != '●'
                   and start[1] - 3 <= w[1] < end), key=lambda w: (round(w[1], 1), w[0]))
    actual = normalize(' '.join(w[4] for w in cell))
    expected = normalize(ev[0]['excerpt'])
    if actual != expected:
        raise ValueError('objective differs from bounded native words: ' + sample['item_id'])
    return {'item_id': sample['item_id'], 'page': sample['page'], 'bbox': list(box),
            'start_bullet_y': start[1], 'end_y': end, 'end_kind': boundary,
            'word_count': len(cell), 'normalized_text_sha256': hashlib.sha256(actual.encode()).hexdigest(),
            'matches_complete_bounded_native_word_sequence': True}


def run():
    if sha(PDF) != PDF_SHA or sha(DRAFT) != DRAFT_SHA:
        raise ValueError('input hash mismatch')
    draft = json.loads(DRAFT.read_bytes())
    if draft['base_manifest_sha256'] != BASE_SHA or draft['source_id'] != 'pr-referencial-eief-2025':
        raise ValueError('draft binding mismatch')
    samples = draft['drafts']
    if len(samples) != 30 or len({s['item_id'] for s in samples}) != 30:
        raise ValueError('unexpected sample set')
    with fitz.open(PDF) as doc:
        rows = [review_cell(doc[s['page'] - 1], s) for s in samples]
    return {'schema': 'pr-ei-sample-cell-boundary-review-v1', 'pdf_sha256': PDF_SHA,
            'draft_sha256': DRAFT_SHA, 'base_manifest_sha256': BASE_SHA,
            'method': 'native word sequence between selected bullet and next bullet or horizontal rule in the same objective column; NFKC, whitespace and soft-hyphen normalization',
            'count': len(rows), 'rows': rows,
            'limitations': ['Automated native-text review, not an independent human visual or pedagogical assessment.',
                            'Does not establish full census, code correctness, source currency, uniqueness outside examined drafts, or preservation in a successor.',
                            'Text matching is normalized, not byte-literal; source selection and binding come from the pinned draft.',
                            'An objective continuing beyond the PDF cell boundary is not proven by this test.',
                            'Not a sample acceptance, receipt, or progressive release approval.']}


if __name__ == '__main__':
    result = run()
    encoded = (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode()
    if sys.argv[1:] == ['--verify']:
        if OUT.read_bytes() != encoded:
            raise ValueError('stored report differs')
    elif not sys.argv[1:]:
        with OUT.open('xb') as target:
            target.write(encoded)
    else:
        raise SystemExit('usage: review_sample_cell_boundaries.py [--verify]')
    print(OUT, sha(OUT))
