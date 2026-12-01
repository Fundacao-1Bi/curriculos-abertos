"""Strict line-wrap proof for horizontal, non-year curriculum tables.

This verifier is deliberately additive to ``reviewed-line-wrap-spans/1``.
It accepts a new version only when a complete source/scope census is pinned to
the candidate currently being evaluated, the census partitions every current
learning ID in that source scope exactly once, and each row's code/body
evidence is inside the same vector-reconstructed PDF cell. It does not infer a
stage, component, semester, or year from a code.

The component-census pin uses this schema::

    {
      "schema": "curriculos/horizontal-component-census/1",
      "complete": true,
      "candidate": {"publication": ..., "manifest_sha256": ...},
      "source": {"id": ..., "sha256": ...},
      "scope": {"uf": ..., "stage": ..., "component": ...},
      "review": {"actor_id": ..., "actor_type": "human|automated",
                 "independent_of_extraction": true},
      "source_progressive_census_sha256": ...,
      "expected_learning_count": N,
      "component_extents": [{"page_start": ..., "page_end": ...,
        "stage_anchor": {"page": ..., "bbox": [...], "excerpt": ...},
        "component_anchor": {"page": ..., "bbox": [...], "excerpt": ...},
        "end_anchor": {"page": ..., "bbox": [...], "excerpt": ...}}],
      "items": [{"item_id": ..., "item_preimage_sha256": ..., "code": ...,
        "text_sha256": ..., "positions_sha256": ..., "evidence_sha256": ...,
        "page": ..., "table": ..., "row": ..., "cell": ...,
        "cell_locator": "table:T/row:R/cell:C", "cell_bbox": [...],
        "code_bbox": [...], "body_evidence": [{"bbox": [...], "excerpt": ...}],
        "source_body_excerpt": ..., "correction_report": {"path": ..., "sha256": ...}}]
    }

``correction_report`` is required only when a non-sample candidate transcription
does not whitespace-match the PDF body. It pins a
``curriculos/source-image-correction-report/1`` report bound to the base
publication and source. Its matching row contains the exact before text and
hash, current corrected text and hash, item ID/code, physical cell locator,
existing rendered-image path/hash, and a distinct independent reviewer.

The component census is pinned to the immutable pre-delta publication and
manifest already named by the baseline sample sidecar and proposal. It must not
name the evaluated manifest because the census is itself included in that
manifest. The successor is bound by exact full item-object hashes, an exact
current-scope ID partition, and current source/position/evidence hashes. All
sample item positions and source evidence must be byte-for-byte equal in the
baseline sample sidecar and evaluated candidate. The SE skill extractor may
preserve only body evidence and omit a candidate ``code_locator``; in that case
the independently reviewed census code box, vector-cell reconstruction, and
clipped native code token remain mandatory. Any candidate code-locator
evidence that is present must bind exactly. The baseline sidecar must carry the
complete ``positions`` array, not only the selected ``position``.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

from documentary_roles import documentary_role
from typographic_span_proof import verify_typographic_span_package

_SHA = re.compile(r'^[a-f0-9]{64}$')
_LIMIT = 64 * 1024 * 1024
_CELL_LOCATOR = re.compile(r'^table:(\d+)/row:(\d+)/cell:(\d+)$')
_STAGE_LABELS = {
    'EI': 'educação infantil',
    'EF': 'ensino fundamental',
    'EM': 'ensino médio',
}


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf8')


def _digest_object(value) -> str:
    return _digest(_canonical(value))


def _read(root: Path, pin: object, limit: int = _LIMIT) -> bytes:
    if (not isinstance(pin, dict) or set(pin) != {'path', 'sha256'}
            or not isinstance(pin.get('path'), str) or not pin['path']
            or Path(pin['path']).is_absolute() or not isinstance(pin.get('sha256'), str)
            or not _SHA.fullmatch(pin['sha256'])):
        raise ValueError('proof pin invalid')
    path = (root / pin['path']).resolve()
    if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size > limit:
        raise ValueError('proof path invalid')
    raw = path.read_bytes()
    if _digest(raw) != pin['sha256']:
        raise ValueError('proof checksum mismatch')
    return raw


def _scope_key(uf, stage, component):
    norm = lambda value: ' '.join(unicodedata.normalize('NFC', value).split()).casefold()
    return norm(uf), norm(stage), norm(component)


def _eligible_learning(item: dict) -> bool:
    return (documentary_role(item) == 'learning'
            and item.get('publication_status') not in {'rejected', 'withdrawn'}
            and item.get('technical_validation_status') not in {'invalid', 'failed', 'rejected'})


def _box(value):
    if (not isinstance(value, list) or len(value) != 4
            or any(type(v) not in (int, float) for v in value)):
        return None
    x0, y0, x1, y1 = value
    return value if x0 < x1 and y0 < y1 else None


def _contains(outer, inner, tol=0.05):
    return (outer[0] - tol <= inner[0] < inner[2] <= outer[2] + tol
            and outer[1] - tol <= inner[1] < inner[3] <= outer[3] + tol)


def _near_box(left, right, tol=0.75):
    return all(abs(a - b) <= tol for a, b in zip(left, right))


def _vector_cell(page, x, y):
    """Reconstruct the vector cell from strokes or a conservative filled panel."""
    horizontal, vertical = [], []
    filled_rects = []
    page_rect = page.rect
    minimum_width = max(15, page_rect.width * 0.02)
    minimum_height = max(15, page_rect.height * 0.02)
    for drawing in page.get_drawings():
        for op in drawing['items']:
            if op[0] == 're':
                rect = op[1]
                if (drawing.get('fill') is not None and rect.width >= minimum_width
                        and rect.height >= minimum_height
                        and rect.width < page_rect.width * 0.95
                        and rect.height < page_rect.height * 0.95
                        and rect.width * rect.height < page_rect.width * page_rect.height * 0.5):
                    filled_rects.append(rect)
                if rect.height < 2.5 and rect.width > 15:
                    horizontal.append(((rect.y0 + rect.y1) / 2, rect.x0, rect.x1))
                elif rect.width < 2.5 and rect.height > 15:
                    vertical.append(((rect.x0 + rect.x1) / 2, rect.y0, rect.y1))
            elif op[0] == 'l':
                a, b = op[1], op[2]
                if abs(a.y - b.y) < 1 and abs(a.x - b.x) > 15:
                    horizontal.append(((a.y + b.y) / 2, min(a.x, b.x), max(a.x, b.x)))
                elif abs(a.x - b.x) < 1 and abs(a.y - b.y) > 15:
                    vertical.append(((a.x + b.x) / 2, min(a.y, b.y), max(a.y, b.y)))
    above = [hy for hy, x0, x1 in horizontal if hy <= y and x0 - 1.5 <= x <= x1 + 1.5]
    below = [hy for hy, x0, x1 in horizontal if hy > y and x0 - 1.5 <= x <= x1 + 1.5]
    if above and below:
        top, bottom = max(above), min(below)
        xs = {round(vx, 1) for vx, y0, y1 in vertical if min(y1, bottom) - max(y0, top) > 2}
        left = [vx for vx in xs if vx <= x]
        right = [vx for vx in xs if vx > x]
        if left and right:
            return [max(left), top, min(right), bottom]
    # Some curriculum tables use color-filled column panels without row-grid
    # strokes. In that case use only the smallest plausible filled rectangle
    # containing the code center; reject page-sized backgrounds and tiny marks.
    candidates = [rect for rect in filled_rects
                  if rect.x0 <= x <= rect.x1 and rect.y0 <= y <= rect.y1]
    if not candidates:
        return None
    rect = min(candidates, key=lambda candidate: candidate.width * candidate.height)
    return [rect.x0, rect.y0, rect.x1, rect.y1]


def _fold_space(value):
    return ' '.join(unicodedata.normalize('NFKC', value).split()) if isinstance(value, str) else ''


def _without_code(value, code):
    if not isinstance(value, str) or not isinstance(code, str) or not code:
        return None
    result, count = re.subn(r'(?<!\w)\(?'+re.escape(code)+r'\)?(?!\w)', '', value, count=1)
    return result if count == 1 else None


def _compact_code(value):
    return ''.join(char for char in unicodedata.normalize('NFKC', value) if char.isalnum()) if isinstance(value, str) else ''


def _phrase_present(phrase: str, actual: str) -> bool:
    wanted = _fold_space(phrase).casefold()
    observed = _fold_space(actual).casefold()
    if not wanted or not observed:
        return False
    return re.search(r'(?<!\w)' + re.escape(wanted) + r'(?!\w)', observed) is not None


def _item_scope_positions(item, stage, component):
    norm = lambda value: ' '.join(unicodedata.normalize('NFC', value).split()).casefold()
    return [pos for pos in item.get('positions', []) if isinstance(pos, dict)
            and pos.get('stage') == stage
            and (pos.get('component') or pos.get('area')) == component]


def _scope_items(bundle_items, source_id, uf, stage, component):
    wanted = _scope_key(uf, stage, component)
    rows = []
    for item in bundle_items:
        if (not isinstance(item, dict) or item.get('source_id') != source_id or item.get('uf') != uf
                or not _eligible_learning(item)):
            continue
        matched = False
        for pos in item.get('positions', []):
            if not isinstance(pos, dict):
                continue
            pos_stage = pos.get('stage')
            pos_component = pos.get('component') or pos.get('area')
            if (isinstance(pos_stage, str) and isinstance(pos_component, str)
                    and _scope_key(item.get('uf'), pos_stage, pos_component) == wanted):
                matched = True
                break
        if matched:
            rows.append(item)
    return rows


def _verify_source_census(source, stage, component, uf, scope_items, pdf):
    censi = source.get('progressive_census')
    if not isinstance(censi, list):
        return None
    matches = [c for c in censi if isinstance(c, dict)
               and c.get('stage') == stage and c.get('component') == component]
    if len(matches) != 1:
        return None
    census = matches[0]
    if (census.get('artifact_sha256') != source.get('sha256')
            or census.get('independent_of_extraction') is not True
            or not isinstance(census.get('method'), str) or not census['method'].strip()
            or not isinstance(census.get('reviewer'), str) or not census['reviewer'].strip()
            or not isinstance(census.get('units'), list) or not census['units']
            or census.get('deferred_units') not in (None, [])):
        return None
    expected_ids = [item.get('id') for item in scope_items]
    if (any(not isinstance(item_id, str) or not item_id for item_id in expected_ids)
            or len(expected_ids) != len(set(expected_ids))):
        return None
    assigned, labels, strata = [], set(), set()
    for unit in census['units']:
        if not isinstance(unit, dict):
            return None
        label, start, end = unit.get('label'), unit.get('page_start'), unit.get('page_end')
        page, excerpt, stratum = unit.get('evidence_page'), unit.get('excerpt'), unit.get('stratum')
        item_ids, count = unit.get('item_ids'), unit.get('expected_learning_count')
        if (not isinstance(label, str) or not label.strip() or label in labels
                or type(start) is not int or type(end) is not int or start < 1 or end < start
                or type(page) is not int or not start <= page <= end or page > len(pdf)
                or not isinstance(excerpt, str) or not excerpt.strip()
                or not isinstance(stratum, str) or not stratum.strip()
                or type(count) is not int or not isinstance(item_ids, list) or count != len(item_ids)
                or count < 1 or len(item_ids) != len(set(item_ids))
                or any(not isinstance(item_id, str) or not item_id for item_id in item_ids)):
            return None
        labels.add(label)
        strata.add(stratum)
        assigned.extend(item_ids)
        page_text = pdf[page - 1].get_text('text', sort=False)
        normalize = lambda text: re.sub(r'\s*/\s*', '/', ' '.join(text.split())).casefold()
        if normalize(excerpt) not in normalize(page_text):
            return None
    if (len(assigned) != len(set(assigned)) or set(assigned) != set(expected_ids)
            or not strata):
        return None
    for item in scope_items:
        item_id = item.get('id')
        if not any(isinstance(e, dict) and e.get('source_id') == source.get('id')
                   and type(e.get('page')) is int and any(
                       unit.get('page_start') <= e['page'] <= unit.get('page_end')
                       for unit in census['units'] if isinstance(unit, dict)
                       and item_id in unit.get('item_ids', [])) for e in item.get('evidence', [])):
            return None
    return census


def _verify_anchors(pdf, extents, stage, component, page_no):
    if not isinstance(extents, list) or not extents:
        return False
    matched = [extent for extent in extents if isinstance(extent, dict)
               and type(extent.get('page_start')) is int and type(extent.get('page_end')) is int
               and extent['page_start'] <= page_no <= extent['page_end']]
    if len(matched) != 1:
        return False
    extent = matched[0]
    if not isinstance(extent, dict):
        return False
    start, end = extent.get('page_start'), extent.get('page_end')
    if type(start) is not int or type(end) is not int or start < 1 or end < start or end > len(pdf):
        return False
    stage_anchor = extent.get('stage_anchor')
    component_anchor = extent.get('component_anchor')
    end_anchor = extent.get('end_anchor')
    anchors = (stage_anchor, component_anchor, end_anchor)
    if any(not isinstance(anchor, dict) for anchor in anchors):
        return False
    pages = []
    for anchor in anchors:
        page_no, box, excerpt = anchor.get('page'), _box(anchor.get('bbox')), anchor.get('excerpt')
        if (type(page_no) is not int or page_no < 1 or page_no > len(pdf)
                or box is None or not isinstance(excerpt, str) or not excerpt.strip()
                or not pdf[page_no - 1].rect.contains(__import__('pymupdf').Rect(box))):
            return False
        actual = pdf[page_no - 1].get_text('text', clip=__import__('pymupdf').Rect(box), sort=False)
        if _fold_space(actual) != _fold_space(excerpt):
            return False
        pages.append(page_no)
    if not _phrase_present(_STAGE_LABELS.get(stage, ''), stage_anchor['excerpt']):
        return False
    if not _phrase_present(component, component_anchor['excerpt']):
        return False
    if not (pages[0] <= pages[1] <= start <= end < pages[2]):
        return False
    return True


def _verify_row(pdf, row, item, source, stage, component, *, proposal=None):
    if not isinstance(row, dict) or not isinstance(item, dict):
        return False
    item_id = item.get('id')
    if (row.get('item_id') != item_id or row.get('source_id') != source.get('id')
            or row.get('uf') != item.get('uf') or row.get('stage') != stage
            or row.get('component') != component or row.get('code') != item.get('code')
            or not isinstance(item.get('code'), str) or not item['code'].strip()
            or row.get('item_preimage_sha256') != _digest_object(item)
            or row.get('text_sha256') != _digest(item.get('text', '').encode('utf8'))
            or row.get('positions_sha256') != _digest_object(item.get('positions'))
            or row.get('evidence_sha256') != _digest_object(item.get('evidence'))):
        return False
    positions = _item_scope_positions(item, stage, component)
    if len(positions) != 1:
        return False
    pos = positions[0]
    # This new path is exclusively for a broad stage/area declaration. It
    # refuses to make any unstated year, semester, age or period claim.
    if any(pos.get(field) not in (None, [], '') for field in
           ('years', 'year_label', 'period', 'age_group', 'age_label', 'age_min_months', 'age_max_months')):
        return False
    page_no, table_no, row_no, cell_no = (row.get('page'), row.get('table'), row.get('row'), row.get('cell'))
    if (type(page_no) is not int or page_no < 1 or page_no > len(pdf)
            or any(type(value) is not int or value < 0 for value in (table_no, row_no, cell_no))
            or not isinstance(row.get('cell_locator'), str)
            or row['cell_locator'] != f'table:{table_no}/row:{row_no}/cell:{cell_no}'):
        return False
    cell_box, code_box = _box(row.get('cell_bbox')), _box(row.get('code_bbox'))
    body_rows = row.get('body_evidence')
    source_body = row.get('source_body_excerpt')
    if cell_box is None or code_box is None or not isinstance(body_rows, list) or not body_rows:
        return False
    if not isinstance(source_body, str) or not source_body.strip():
        return False
    if not _contains(cell_box, code_box) or not pdf[page_no - 1].rect.contains(__import__('pymupdf').Rect(cell_box)):
        return False
    code_evidence = [e for e in item.get('evidence', []) if isinstance(e, dict)
                     and e.get('evidence_role') == 'code_locator']
    all_source_bodies = [e for e in item.get('evidence', []) if isinstance(e, dict)
                         and e.get('source_id') == source.get('id')
                         and e.get('evidence_role') != 'code_locator']
    if (len(code_evidence) > 1 or (code_evidence and (
                code_evidence[0].get('source_id') != source.get('id')
                or code_evidence[0].get('page') != page_no
                or code_evidence[0].get('excerpt') != item['code']
                or code_evidence[0].get('bbox') != code_box)) or not all_source_bodies
            or any(e.get('page') != page_no or _box(e.get('bbox')) is None for e in all_source_bodies)
            or len(body_rows) != len(all_source_bodies)):
        return False
    mapped = []
    for body in body_rows:
        if not isinstance(body, dict):
            return False
        box, excerpt = _box(body.get('bbox')), body.get('excerpt')
        # Candidate extraction bboxes can include a 1-2 pt antialiasing or
        # glyph-boundary overhang at a filled panel edge. The exact body text
        # is still required to occur in the cell-clipped PDF text below, so
        # this small tolerance only handles bbox rounding at the border.
        if (box is None or not _contains(cell_box, box, tol=2.0) or not isinstance(excerpt, str) or not excerpt.strip()
                or not any(e.get('bbox') == box and e.get('excerpt') == excerpt for e in all_source_bodies)):
            return False
        mapped.append(body)
    if len({tuple(body['bbox']) for body in mapped}) != len(mapped):
        return False
    cell = _vector_cell(pdf[page_no - 1], (code_box[0] + code_box[2]) / 2,
                        (code_box[1] + code_box[3]) / 2)
    if cell is None or not _near_box(cell, cell_box) or not all(
            _contains(cell, body['bbox'], tol=2.0) for body in mapped):
        return False
    import pymupdf
    page = pdf[page_no - 1]
    code_token = _compact_code(item['code'])
    code_matches = [word for word in page.get_text('words', clip=pymupdf.Rect(code_box))
                    if _compact_code(word[4]) == code_token]
    if not code_token or len(code_matches) != 1:
        return False
    cell_text = page.get_text('text', clip=pymupdf.Rect(cell_box), sort=False)
    cell_body = _without_code(cell_text, item['code'])
    if _fold_space(source_body) != _fold_space(cell_body):
        return False
    for body in mapped:
        actual = page.get_text('text', clip=pymupdf.Rect(body['bbox']), sort=False)
        # Evidence boxes can include the code token. Remove exactly one code
        # occurrence, then require the complete source body, not a substring.
        body_text = _without_code(actual, item['code'])
        wanted, observed = _fold_space(source_body), _fold_space(body_text)
        if not wanted or wanted != observed:
            return False
    if proposal is not None:
        before = proposal.get('before_text')
        if (not isinstance(before, str) or _fold_space(before) != _fold_space(source_body)
                or _fold_space(before).casefold() not in _fold_space(cell_text).casefold()):
            return False
    elif _fold_space(item.get('text')) != _fold_space(source_body):
        # A non-sample correction may differ from the PDF's literal body only
        # when it has a separately pinned visual correction report, checked by
        # the caller. Do not let a census row alone assert transcription.
        return 'needs-correction-report'
    return True


def _verify_correction_report(root, pin, row, item, source, candidate, reviewer_ids):
    """Verify a separately reviewed source-image correction for one row."""
    try:
        report = json.loads(_read(root, pin))
        if (not isinstance(report, dict)
                or report.get('schema') != 'curriculos/source-image-correction-report/1'
                or report.get('source') != {'id': source.get('id'), 'sha256': source.get('sha256')}
                or report.get('candidate') != candidate
                or report.get('complete') is not True):
            return False
        review = report.get('review')
        if (not isinstance(review, dict) or review.get('independent_of_extraction') is not True
                or review.get('actor_type') not in ('human', 'automated')
                or not isinstance(review.get('actor_id'), str) or not review['actor_id'].strip()
                or review['actor_id'] in reviewer_ids):
            return False
        records = report.get('items')
        if not isinstance(records, list):
            return False
        matches = [entry for entry in records if isinstance(entry, dict) and entry.get('item_id') == item.get('id')]
        if len(matches) != 1:
            return False
        entry = matches[0]
        before, corrected = entry.get('before_text'), entry.get('corrected_text')
        locator = {'page': row.get('page'), 'table': row.get('table'), 'row': row.get('row'),
                   'cell': row.get('cell'), 'cell_locator': row.get('cell_locator')}
        render = entry.get('render')
        if (entry.get('code') != item.get('code')
                or not isinstance(before, str)
                or entry.get('original_preimage_sha256') != _digest(before.encode('utf8'))
                or corrected != item.get('text')
                or entry.get('corrected_text_sha256') != _digest(item['text'].encode('utf8'))
                or entry.get('physical_locator') != locator
                or not isinstance(render, dict) or set(render) != {'path', 'sha256'}):
            return False
        _read(root, render)
        return True
    except (AttributeError, KeyError, TypeError, ValueError, OSError, RuntimeError,
            json.JSONDecodeError, OverflowError):
        return False


def make_horizontal_typographic_sample_reviewer(root, bundle, candidate_manifest_sha256, inventory):
    """Build an evaluation-local verifier for horizontal table wrap proofs."""
    root = Path(root).resolve()
    if (not isinstance(bundle, dict) or not isinstance(bundle.get('id'), str)
            or not isinstance(bundle.get('items'), list) or not isinstance(candidate_manifest_sha256, str)
            or not _SHA.fullmatch(candidate_manifest_sha256)):
        return lambda _item, _source, _sample: False
    if not isinstance(inventory, list):
        return lambda _item, _source, _sample: False
    inventory_by_id = {row.get('id'): row for row in inventory if isinstance(row, dict)}
    bundle_items = bundle['items']
    bundle_id = bundle['id']
    cache = {}

    def verify(item, source, sample):
        try:
            proof = sample.get('typographic_equivalence')
            if (sample.get('literal_text_in_page') is not False or sample.get('year_stratum') is not None
                    or not isinstance(proof, dict)
                    or proof.get('version') != 'reviewed-horizontal-line-wrap-spans/1'
                    or set(proof) != {'version', 'candidate', 'review', 'sample', 'source_sidecar', 'component_census'}):
                return False
            if (item.get('source_id') != source.get('id') or sample.get('source_id') != source.get('id')
                    or sample.get('artifact_sha256') != source.get('sha256')
                    or not isinstance(source.get('sha256'), str) or not _SHA.fullmatch(source['sha256'])
                    or item.get('uf') != sample.get('uf') or item.get('id') != sample.get('item_id')
                    or item.get('code') != sample.get('code') or sample.get('stage') not in _STAGE_LABELS
                    or not isinstance(sample.get('component'), str) or not sample['component'].strip()
                    or not isinstance(item.get('text'), str)
                    or sample.get('text_sha256') != _digest(item['text'].encode('utf8'))):
                return False
            scope_items = _scope_items(bundle_items, source['id'], item['uf'], sample['stage'], sample['component'])
            matches = [candidate_item for candidate_item in scope_items if candidate_item.get('id') == item.get('id')]
            if len(matches) != 1 or matches[0] != item:
                return False
            key = json.dumps({'proof': proof, 'pdf': {'path': source.get('local_path'),
                                                       'sha256': source.get('sha256')}}, sort_keys=True)
            if key not in cache:
                source_path = source.get('local_path')
                if not isinstance(source_path, str) or not source_path:
                    return False
                pins = {name: proof[name] for name in ('candidate', 'review', 'sample', 'source_sidecar', 'component_census')}
                pins['pdf'] = {'path': source_path, 'sha256': source['sha256']}
                blobs = {name: _read(root, pin) for name, pin in pins.items()}
                checked = verify_typographic_span_package(
                    candidate_bytes=blobs['candidate'], review_bytes=blobs['review'],
                    sample_bytes=blobs['sample'], source_sidecar_bytes=blobs['source_sidecar'],
                    pdf_bytes=blobs['pdf'], expected_hashes={name: pins[name]['sha256']
                        for name in ('candidate', 'review', 'sample', 'source_sidecar', 'pdf')})
                proposal_obj = json.loads(blobs['candidate'])
                prior = json.loads(blobs['sample'])
                sidecar = json.loads(blobs['source_sidecar'])
                census_pin = json.loads(blobs['component_census'])
                if (proposal_obj.get('kind') != 'isolated-proposal-not-integrated'
                        or proposal_obj.get('source_id') != source['id']
                        or proposal_obj.get('source_sha256') != source['sha256']
                        or prior.get('kind') != 'progressive-sample-sidecar-not-publication'
                        or prior.get('source_id') != source['id']
                        or prior.get('artifact_sha256') != source['sha256']
                        or not isinstance(prior.get('publication'), str) or not prior['publication']
                        or not isinstance(prior.get('manifest_sha256'), str)
                        or not _SHA.fullmatch(prior['manifest_sha256'])
                        or proposal_obj.get('base_publication') != prior['publication']
                        or proposal_obj.get('base_manifest_sha256') != prior['manifest_sha256']
                        or prior.get('samples') is None or not isinstance(prior.get('samples'), list)
                        or sidecar.get('artifact_sha256') != source['sha256']):
                    return False
                old_by_id, proposal_by_id = {}, {}
                for row in prior['samples']:
                    if not isinstance(row, dict) or not isinstance(row.get('item_id'), str) or row['item_id'] in old_by_id:
                        return False
                    old_by_id[row['item_id']] = row
                proposals = proposal_obj.get('items')
                if not isinstance(proposals, list):
                    return False
                for row in proposals:
                    if not isinstance(row, dict) or not isinstance(row.get('item_id'), str) or row['item_id'] in proposal_by_id:
                        return False
                    proposal_by_id[row['item_id']] = row
                review_obj = json.loads(blobs['review'])
                if review_obj.get('actor_id') == census_pin.get('review', {}).get('actor_id'):
                    return False
                cache[key] = {'blobs': blobs, 'pins': pins, 'verified': {row['item_id']: row for row in checked['items']},
                              'prior': old_by_id, 'prior_metadata': prior, 'proposals': proposal_by_id, 'census': census_pin,
                              'review': review_obj}
            package = cache[key]
            review_obj = package['review']
            old, proposal = package['prior'].get(item['id']), package['proposals'].get(item['id'])
            verified = package['verified'].get(item['id'])
            if not old or not proposal or not verified:
                return False
            if (old.get('source_id') != source['id'] or old.get('uf') != item['uf']
                    or old.get('stage') != sample['stage'] or old.get('component') != sample['component']
                    or old.get('code') != item['code'] or old.get('page') != sample.get('page')
                    or old.get('artifact_sha256') != source['sha256'] or old.get('year_stratum') is not None
                    or sample.get('year_stratum') is not None or sample.get('position') != old.get('position')
                    or sample.get('evidence') != old.get('evidence')
                    or item.get('evidence') != old.get('evidence')
                    or not isinstance(old.get('positions'), list) or item.get('positions') != old.get('positions')
                    or proposal.get('code') != item.get('code') or proposal.get('source_id') != source['id']
                    or proposal.get('code_change') is not False or proposal.get('position_change') is not False
                    or proposal.get('evidence_change') is not False
                    or proposal.get('before_text_sha256') != old.get('text_sha256')
                    or proposal.get('proposed_text_sha256') != sample.get('text_sha256')
                    or verified.get('proposed_text_sha256') != sample.get('text_sha256')):
                return False
            if (not isinstance(old.get('position'), list) or len(old['position']) != 1
                    or old['position'][0] not in item['positions']):
                return False
            selected = old['position'][0]
            if (selected.get('stage') != sample['stage']
                    or (selected.get('component') or selected.get('area')) != sample['component']
                    or any(selected.get(field) not in (None, [], '') for field in
                           ('years', 'year_label', 'period', 'age_group', 'age_label', 'age_min_months', 'age_max_months'))):
                return False
            census = package['census']
            expected_scope = {'uf': item['uf'], 'stage': sample['stage'], 'component': sample['component']}
            inventory_source = inventory_by_id.get(source['id'])
            if (not isinstance(inventory_source, dict)
                    or inventory_source.get('uf') != item['uf']
                    or inventory_source.get('sha256') != source['sha256']):
                return False
            base_candidate = {'publication': package['prior_metadata']['publication'],
                              'manifest_sha256': package['prior_metadata']['manifest_sha256']}
            if (census.get('schema') != 'curriculos/horizontal-component-census/1'
                    or census.get('complete') is not True
                    or census.get('candidate') != base_candidate
                    or census.get('source') != {'id': source['id'], 'sha256': source['sha256']}
                    or census.get('scope') != expected_scope
                    or census.get('expected_learning_count') != len(scope_items)
                    or census.get('review', {}).get('independent_of_extraction') is not True
                    or census.get('review', {}).get('actor_type') not in ('human', 'automated')
                    or not isinstance(census.get('review', {}).get('actor_id'), str)
                    or not census['review']['actor_id'].strip()
                    or census['review']['actor_id'] in {
                        actor for candidate_item in scope_items
                        for actor in ([candidate_item.get('actor_id')] + [event.get('actor_id') for event in candidate_item.get('review_events', []) if isinstance(event, dict)])
                        if isinstance(actor, str) and actor.strip()
                    }):
                return False
            inventory_censi = inventory_source.get('progressive_census')
            candidate_censi = source.get('progressive_census')
            if not isinstance(inventory_censi, list) or not isinstance(candidate_censi, list):
                return False
            inventory_scope_censi = [entry for entry in inventory_censi if isinstance(entry, dict)
                                     and entry.get('stage') == sample['stage']
                                     and entry.get('component') == sample['component']]
            candidate_scope_censi = [entry for entry in candidate_censi if isinstance(entry, dict)
                                     and entry.get('stage') == sample['stage']
                                     and entry.get('component') == sample['component']]
            if (len(inventory_scope_censi) != 1 or len(candidate_scope_censi) != 1
                    or inventory_scope_censi[0] != candidate_scope_censi[0]):
                return False
            import pymupdf
            with pymupdf.open(stream=package['blobs']['pdf'], filetype='pdf') as source_pdf:
                census_meta = _verify_source_census(inventory_source, sample['stage'], sample['component'],
                                                    item['uf'], scope_items, source_pdf)
            if census_meta is None or census.get('source_progressive_census_sha256') != _digest_object(census_meta):
                return False
            census_rows = census.get('items')
            if not isinstance(census_rows, list) or len(census_rows) != len(scope_items):
                return False
            rows_by_id = {}
            for row in census_rows:
                if not isinstance(row, dict) or not isinstance(row.get('item_id'), str) or row['item_id'] in rows_by_id:
                    return False
                rows_by_id[row['item_id']] = row
            items_by_id = {candidate_item['id']: candidate_item for candidate_item in scope_items}
            if set(rows_by_id) != set(items_by_id):
                return False
            locations = set()
            import pymupdf
            with pymupdf.open(stream=package['blobs']['pdf'], filetype='pdf') as pdf:
                for item_id, item_row in items_by_id.items():
                    row = rows_by_id[item_id]
                    if not _verify_anchors(pdf, census.get('component_extents'), sample['stage'],
                                           sample['component'], row.get('page')):
                        return False
                    text_binding = _verify_row(pdf, row, item_row, source, sample['stage'], sample['component'],
                                               proposal=package['proposals'].get(item_id))
                    if text_binding == 'needs-correction-report':
                        correction_reviewers = {
                            review_obj.get('actor_id'), census.get('review', {}).get('actor_id'),
                            census_meta.get('reviewer'),
                        }
                        correction_reviewers.update(
                            actor for candidate_item in scope_items
                            for actor in ([candidate_item.get('actor_id')] + [
                                event.get('actor_id') for event in candidate_item.get('review_events', [])
                                if isinstance(event, dict)])
                            if isinstance(actor, str) and actor.strip())
                        if not _verify_correction_report(
                                root, row.get('correction_report'), row, item_row, source,
                                base_candidate,
                                {actor for actor in correction_reviewers if isinstance(actor, str) and actor.strip()}):
                            return False
                    elif text_binding is not True:
                        return False
                    locator_key = (row['page'], row['table'], row['row'], row['cell'], row['code'])
                    if locator_key in locations:
                        return False
                    locations.add(locator_key)
                sample_row = rows_by_id.get(item['id'])
                if (sample_row is None or sample_row.get('page') != sample.get('page')
                        or sample_row.get('code') != sample.get('code')):
                    return False
            return True
        except (AttributeError, KeyError, TypeError, ValueError, OSError, RuntimeError,
                json.JSONDecodeError, OverflowError):
            return False

    return verify
