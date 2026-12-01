#!/usr/bin/env python3
"""Independent native-PDF marker count, diagnostic only; never writes a bundle."""
import hashlib
import json
from collections import Counter
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[4]
PDF = ROOT / 'data/raw/DF/df-cm-ei-2018.pdf'
BINDING = ROOT / 'docs/evidence/source-audit-df/progressive-ei-20261105/column-binding.json'
OUTPUT = ROOT / 'docs/evidence/source-audit-df/progressive-ei-20261105/independent-marker-count-20261105.json'
PDF_SHA = 'c87949b1e196a909301abeab92b816a8f8322675e3c79ea61749a71793ee2e4a'
BINDING_SHA = '1e8c5cdade35695ad3b8e6d2a2088275896885698be19e980bc7ef4952a5df9f'
PAGES = [*range(67, 70), *range(72, 78), *range(81, 88), *range(90, 96), *range(98, 103)]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    pdf, binding = PDF.read_bytes(), BINDING.read_bytes()
    if sha(pdf) != PDF_SHA or sha(binding) != BINDING_SHA or OUTPUT.exists():
        raise SystemExit('Input mismatch or immutable output already exists')
    bound = json.loads(binding)
    rows = {(r['page'], r['column']): r for r in bound['rows']}
    if len(rows) != len(PAGES) * 3:
        raise SystemExit('Unexpected binding cardinality')
    counts = Counter()
    document = fitz.open(stream=pdf, filetype='pdf')
    for number in PAGES:
        page = document[number - 1]
        if page.rotation:
            page.remove_rotation()
        for word in page.get_text('words'):
            x0, y0, x1, y1, text = word[:5]
            if text.startswith(('•', '\uf0b7')) and 57 <= x0 < 799.2 and 90 <= y0 < 537:
                column = min(2, int((x0 - 57) // 247.4))
                counts[(number, column)] += 1
    comparisons = []
    for page in PAGES:
        for col in range(3):
            row = rows[(page, col)]
            comparisons.append({'page': page, 'column': col, 'pdf_marker_count': counts[(page, col)],
                                'bound_item_count': len(row['item_ids']), 'historical_marker_count': row['marker_count']})
    differences = [r for r in comparisons if len({r['pdf_marker_count'], r['bound_item_count'], r['historical_marker_count']}) != 1]
    unequal_pages = [p for p in PAGES if len({counts[(p, c)] for c in range(3)}) != 1]
    report = {'schema': 'df-ei-independent-native-marker-count/1', 'pdf_sha256': PDF_SHA,
              'binding_sha256': BINDING_SHA, 'method': 'Count native word tokens beginning with a bullet in each fixed page and age column; compare with a pinned previous binding. No adapter import.',
              'pages': len(PAGES), 'columns': len(comparisons), 'pdf_marker_total': sum(counts.values()),
              'comparisons': comparisons, 'count_differences': differences, 'pages_with_unequal_column_marker_counts': unequal_pages,
              'limitations': ['A bullet count is not a census of learning units: an unmarked table cell is not counted.',
                              'Same count does not establish item-to-marker identity, complete text, independent section inventory, applicability or pedagogical approval.',
                              'Native PDF parsing and fixed page/column boundaries remain common dependencies with the earlier audit.']}
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'sha256': sha(OUTPUT.read_bytes()), 'markers': report['pdf_marker_total'],
                      'differences': len(differences), 'unequal_pages': unequal_pages}))


if __name__ == '__main__':
    main()
