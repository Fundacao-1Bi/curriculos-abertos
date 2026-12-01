"""Strict, bounded verification of vertical year labels in curriculum tables.

The caller must first verify the PDF identity. This helper does not infer a year
from a skill code: it accepts only a printed, same-row vertical year cell.
"""
from __future__ import annotations

import math
import re
import unicodedata


def _clean(value):
    return ' '.join(unicodedata.normalize('NFKC', value).upper().split())


def _years(label):
    """Recognize explicit ordinal lists or ranges; reject all other text."""
    value = _clean(label)
    pattern = r'([1-9])O'
    match = re.fullmatch(pattern + r'\s+AO\s+' + pattern, value)
    if match:
        first, last = map(int, match.groups())
        return list(range(first, last + 1)) if first <= last else None
    if not re.fullmatch(pattern + r'(?:\s*(?:,|E)\s*' + pattern + r')*', value):
        return None
    found = [int(x) for x in re.findall(pattern, value)]
    return found if len(found) == len(set(found)) else None


def _box(value):
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    if not all(type(n) in (int, float) and math.isfinite(n) for n in value):
        return None
    x0, y0, x1, y1 = value
    return value if x0 < x1 and y0 < y1 else None


def verify_vertical_year_position(item, position, source_id, document):
    """Check explicit year-cell text, direction and overlap with the item row.

    Returns False if the source, coordinates, direction, year set or row binding
    cannot be proven. This only handles the narrowly documented vertical-table
    case; callers should use another verifier for other position conventions.
    """
    if item.get('source_id') != source_id or position.get('position_origin') != 'explicit_original_same_row_year_cell':
        return False
    declared = position.get('years')
    if not isinstance(declared, list) or not declared or any(type(y) is not int for y in declared):
        return False
    import pymupdf
    for ev in position.get('position_evidence') or []:
        if not isinstance(ev, dict) or ev.get('source_id') != source_id:
            continue
        page, box, label = ev.get('page'), _box(ev.get('bbox')), ev.get('excerpt')
        if type(page) is not int or not 1 <= page <= len(document) or box is None or not isinstance(label, str):
            continue
        years = _years(label)
        if years is None or years != declared:
            continue
        x0, y0, x1, y1 = box
        same_row = False
        for body in item.get('evidence') or []:
            if not isinstance(body, dict) or body.get('source_id') != source_id or body.get('page') != page or body.get('evidence_role') == 'code_locator':
                continue
            candidate = _box(body.get('bbox'))
            if candidate is None:
                continue
            bx0, by0, bx1, by1 = candidate
            overlap = max(0, min(y1, by1) - max(y0, by0))
            if x1 <= bx0 and overlap >= 0.5 * min(y1-y0, by1-by0):
                same_row = True
                break
        if not same_row:
            continue
        page_obj = document[page-1]
        lines = [line for block in page_obj.get_text('dict', clip=pymupdf.Rect(box)).get('blocks', [])
                 for line in block.get('lines', [])]
        if not lines:
            continue
        if any(not isinstance(line.get('dir'), (list, tuple)) or len(line['dir']) != 2
               or abs(line['dir'][0]) > 0.1 or abs(abs(line['dir'][1])-1) > 0.1 for line in lines):
            continue
        text = ' '.join(span.get('text', '') for line in lines for span in line.get('spans', []))
        if _clean(text) == _clean(label):
            return True
    return False
