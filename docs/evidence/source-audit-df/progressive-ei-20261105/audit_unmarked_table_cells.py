#!/usr/bin/env python3
"""Small read-only triage of DF EI table cells; output is diagnostic, not a census."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

import fitz

ROOT = Path(__file__).resolve().parents[4]
PDF = ROOT / 'data/raw/DF/df-cm-ei-2018.pdf'
PIN = 'c87949b1e196a909301abeab92b816a8f8322675e3c79ea61749a71793ee2e4a'
OUTPUT = ROOT / 'docs/evidence/source-audit-df/progressive-ei-20261105/unmarked-table-cells-triage-20261105.json'


def candidates_for_row(columns):
    """Flag an unmarked first line only when both neighboring cells start with markers."""
    marked = [bool(lines and re.match(r'^\s*[•\uf0b7]', lines[0]['text'])) for lines in columns]
    return [i for i, lines in enumerate(columns) if lines and not marked[i] and sum(marked) == 2]


def main():
    digest = hashlib.sha256(PDF.read_bytes()).hexdigest()
    if digest != PIN or OUTPUT.exists():
        raise SystemExit('Input hash mismatch or immutable output already exists')
    spec = importlib.util.spec_from_file_location('df_adapter', ROOT / 'docs/evidence/source-audit-central-south/extract_df_uncoded.py')
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    doc = fitz.open(PDF)
    findings = []
    examined = 0
    for first, last, field in adapter.FIELDS:
        for number in range(first, last + 1):
            page = doc[number - 1]
            if page.rotation:
                page.remove_rotation()
            # Full-width, thin rules define candidate table boundaries. They do
            # not prove logical boundaries; cross-page continuations are possible.
            rules = sorted({round((d['rect'].y0 + d['rect'].y1) / 2, 2)
                            for d in page.get_drawings()
                            if d['rect'].width > 700 and d['rect'].height < 1.5
                            and d['rect'].x0 < 60 and d['rect'].x1 > 795
                            and 90 < d['rect'].y0 < 540})
            cols = [adapter.lines_in(page, [57 + i * 247.4, 90, 57 + (i + 1) * 247.4, 537]) for i in range(3)]
            for top, bottom in zip(rules, rules[1:]):
                if bottom - top < 5:
                    continue
                cells = [[line for line in col if top < (line['bbox'][1] + line['bbox'][3]) / 2 < bottom] for col in cols]
                examined += 1
                for index in candidates_for_row(cells):
                    findings.append({'page': number, 'field': field, 'column': index, 'age_group': adapter.AGES[index],
                                     'top_rule_y': top, 'bottom_rule_y': bottom,
                                     'text': adapter.norm(' '.join(x['text'] for x in cells[index])),
                                     'line_boxes': [x['bbox'] for x in cells[index]],
                                     'other_column_first_lines': [col[0]['text'] if col else None for col in cells],
                                     'status': 'requires_visual_and_editorial_review'})
    output = {'schema': 'df-ei-unmarked-table-cells-triage/1', 'pdf_sha256': digest,
              'method': 'Full-width vector rules and first text line per cell; flag unmarked cell if both other columns start with bullet.',
              'limitations': ['Not an independent census or an automatic split: short rules, missing rules, multiple bullets per cell, continuations and layouts outside the predicate are not detected.',
                              'Each candidate requires visual and documentary adjudication.'],
              'pages': sum(last - first + 1 for first, last, _ in adapter.FIELDS), 'row_intervals_examined': examined,
              'candidates': findings}
    OUTPUT.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'path': str(OUTPUT.relative_to(ROOT)), 'sha256': hashlib.sha256(OUTPUT.read_bytes()).hexdigest(),
                      'count': len(findings), 'pages': output['pages']}))


if __name__ == '__main__':
    main()
