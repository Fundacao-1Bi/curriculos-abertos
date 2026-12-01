"""Verify a pinned independent visual review of a single-page literal sample.

The reviewer, not the raster hash, makes the lexical and position judgment.
This module only binds that judgment to current item/source bytes and a crop
reproduced from the pinned PDF. It never changes published data.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import math
import re
import unicodedata
from pathlib import Path


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf8')


def _safe_file(root, path):
    if not isinstance(path, str) or not path or Path(path).is_absolute():
        raise ValueError('invalid path')
    target = (root / path).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise ValueError('invalid path')
    return target


def _normalized(value):
    return ' '.join(''.join(ch for ch in unicodedata.normalize('NFKD', value).casefold()
                            if not unicodedata.combining(ch)).split())


def _phrase_in(value, excerpt):
    return bool(value) and re.search(r'(?<!\w)' + re.escape(_normalized(value)) + r'(?!\w)',
                                     _normalized(excerpt)) is not None


def _years(excerpt):
    text = _normalized(excerpt)
    # NFKD maps ordinal indicators to o/a. A simple, explicit interval is
    # supported; mixed or implicit periods must use another proof method.
    interval = re.search(r'(?<!\d)(\d{1,2})\s*[oa]\s+(?:ao|a|ate)\s+(\d{1,2})\s*[oa](?!\w)', text)
    if interval:
        first, last = map(int, interval.groups())
        return list(range(first, last + 1)) if 1 <= first <= last <= 12 else None
    values = [int(v) for v in re.findall(r'(?<!\d)(\d{1,2})\s*[oa](?!\w)', text)]
    return values if values and len(values) == len(set(values)) and all(1 <= v <= 12 for v in values) else None


def _render_matches(pdf, page, box, render):
    import pymupdf
    if (type(page) is not int or not 1 <= page <= len(pdf) or not isinstance(box, list) or len(box) != 4
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in box)
            or not (box[0] < box[2] and box[1] < box[3]) or not pdf[page - 1].rect.contains(pymupdf.Rect(box))
            or (box[2] - box[0]) * (box[3] - box[1]) * 4 > 16_000_000):
        return False
    pix = pdf[page - 1].get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=pymupdf.Rect(box),
                                    colorspace=pymupdf.csRGB, alpha=False, annots=False)
    return (isinstance(render, dict) and render.get('method') == 'pymupdf-rgb-144dpi-v1'
            and render.get('width') == pix.width and render.get('height') == pix.height
            and render.get('samples_sha256') == _digest(pix.samples))


def _anchor_visual_review(root, anchor, review, source, creators):
    pin = anchor.get('visual_review')
    if not isinstance(pin, dict) or set(pin) != {'path', 'sha256'} or not _sha(pin['sha256']):
        return False
    path = _safe_file(root, pin['path'])
    if path.stat().st_size > 1024 * 1024:
        return False
    data = path.read_bytes()
    if _digest(data) != pin['sha256']:
        return False
    peer = json.loads(data)
    if (not isinstance(peer, dict) or peer.get('schema') != 'curriculos/literal-anchor-review-v1'
            or peer.get('method') != 'independent-primary-anchor-visual-v1'
            or peer.get('actor_type') not in ('automated', 'human')
            or not isinstance(peer.get('actor_id'), str) or not peer['actor_id'].strip()
            or peer['actor_id'] in creators or peer['actor_id'] == review['actor_id']
            or peer.get('verdict') != 'anchor_excerpt_visible_in_original_pdf'):
        return False
    datetime.date.fromisoformat(peer['reviewed_on'])
    return all(peer.get(k) == v for k, v in {
        'source_id': source['id'], 'artifact_sha256': source['sha256'],
        'role': anchor['role'], 'value': anchor['value'], 'page': anchor['page'],
        'bbox': anchor['bbox'], 'excerpt': anchor['excerpt'],
        'render_samples_sha256': anchor['render']['samples_sha256'],
    }.items())


def _scope_review(root, pdf, review, source, item, sample, position, anchors, body, creators):
    """Require an independent, crop-specific judgment of documentary reach.

    v1 permits same-page links only. A raster showing an existing heading or
    code does not by itself show that it applies to this item.
    """
    pin = review.get('scope_review')
    if not isinstance(pin, dict) or set(pin) != {'path', 'sha256'} or not _sha(pin['sha256']):
        return False
    path = _safe_file(root, pin['path'])
    if path.stat().st_size > 1024 * 1024:
        return False
    data = path.read_bytes()
    if _digest(data) != pin['sha256']:
        return False
    scope = json.loads(data)
    if (not isinstance(scope, dict) or (scope.get('schema'), scope.get('method')) not in (
            ('curriculos/position-scope-review-v1', 'independent-primary-structure-scope-v1'),
            ('curriculos/position-scope-review-v2', 'independent-multipage-structure-scope-v1'))
            or scope.get('actor_type') not in ('automated', 'human')
            or not isinstance(scope.get('actor_id'), str) or not scope['actor_id'].strip()
            or scope['actor_id'] in creators or scope['actor_id'] == review['actor_id']
            or scope.get('source_id') != source['id'] or scope.get('artifact_sha256') != source['sha256']
            or scope.get('item_id') != item['id'] or scope.get('text_sha256') != sample['text_sha256']
            or scope.get('positions_sha256') != _digest(_canonical(item['positions']))
            or scope.get('stage') != sample['stage'] or scope.get('component') != sample.get('component')):
        return False
    datetime.date.fromisoformat(scope['reviewed_on'])
    entries = scope.get('entries')
    if not isinstance(entries, list) or any(not isinstance(e, dict) for e in entries):
        return False
    by_role = {e.get('role'): e for e in entries}
    if len(by_role) != len(entries) or set(by_role) != set(anchors):
        return False
    # At least one exact body box must be bound. Same-page limitation avoids
    # silently inferring headings across page or section boundaries.
    if not body:
        return False
    multipage = scope['schema'] == 'curriculos/position-scope-review-v2'
    body_pages = sorted({fragment['page'] for fragment in body})
    multi_body = len(body_pages) > 1
    if multi_body and (not multipage or body[0]['page'] != body_pages[0] or body_pages != list(range(body_pages[0], body_pages[-1] + 1))):
        return False
    for role, anchor in anchors.items():
        entry = by_role[role]
        target_page = body_pages[-1]
        body_box = body[0]['bbox']
        if (type(anchor['page']) is not int or anchor['page'] > target_page
                or (multi_body and anchor['page'] > body_pages[0])
                or (not multipage and anchor['page'] != target_page) or entry.get('page') != target_page
                or entry.get('value') != anchor['value'] or entry.get('anchor_bbox') != anchor['bbox']
                or entry.get('item_bbox') != body_box or not isinstance(entry.get('rationale'), str)
                or not entry['rationale'].strip()
                or entry.get('verdict') != 'anchor_applies_to_item_without_intervening_boundary'):
            return False
        if multi_body and entry.get('item_fragments_sha256') != _digest(_canonical(body)):
            return False
        # v1 accepts headings/labels on the same or a preceding line. A later
        # heading or code is not associated by a mere co-occurrence on a page.
        if anchor['page'] == body_pages[0] and anchor['bbox'][1] > body_box[3]:
            return False
        if multipage and (anchor['page'] < target_page or multi_body):
            # A prior heading is insufficient: an independent reviewer must
            # inspect each entire intervening page and document continuity.
            pages = entry.get('pages')
            expected = list(range(anchor['page'], target_page + 1))
            if len(expected) > 40 or not isinstance(pages, list) or len(pages) != len(expected):
                return False
            for n, page_review in zip(expected, pages):
                if (not isinstance(page_review, dict) or page_review.get('page') != n
                        or page_review.get('verdict') != 'reviewed_for_scope_continuity'
                        or not isinstance(page_review.get('rationale'), str)
                        or not page_review['rationale'].strip()
                        or not isinstance(page_review.get('headings'), list)
                        or not isinstance(page_review.get('column_rationale'), str)
                        or not page_review['column_rationale'].strip()
                        or page_review.get('native_text_sha256') != _digest(pdf[n - 1].get_text().encode('utf8'))):
                    return False
                for heading in page_review['headings']:
                    if (not isinstance(heading, dict) or not isinstance(heading.get('excerpt'), str)
                            or not heading['excerpt'].strip()
                            or heading.get('assessment') not in ('same_scope', 'other_scope_outside_item', 'structural_non_scope')
                            or not isinstance(heading.get('rationale'), str) or not heading['rationale'].strip()
                            or not isinstance(heading.get('bbox'), list) or len(heading['bbox']) != 4
                            or any(type(v) not in (int, float) or not math.isfinite(v) for v in heading['bbox'])):
                        return False
                    import pymupdf
                    rect = pymupdf.Rect(heading['bbox'])
                    if not pdf[n - 1].rect.contains(rect) or rect.is_empty or not _phrase_in(heading['excerpt'], pdf[n - 1].get_text('text', clip=rect)):
                        return False
                rect = pdf[n - 1].rect
                full_page = [rect.x0, rect.y0, rect.x1, rect.y1]
                if not _render_matches(pdf, n, full_page, page_review.get('render')):
                    return False
            continue
        crop = entry.get('scope_bbox')
        if (not isinstance(crop, list) or len(crop) != 4
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in crop)):
            return False
        for box in [anchor['bbox'], *(fragment['bbox'] for fragment in body)]:
            if not (crop[0] <= box[0] < box[2] <= crop[2] and crop[1] <= box[1] < box[3] <= crop[3]):
                return False
        if not _render_matches(pdf, target_page, crop, entry.get('scope_render')):
            return False
    return True


def verify_literal_attestation(root, item, source, sample, *, position_only=False):
    """Fail closed unless an independently reviewed PDF region is bound exactly.

    v1 covers a single PDF page; multi-page items can use literal PDF fallback.
    The raw RGB pixel hash is deliberately independent of PNG encoders.
    """
    root = Path(root).resolve()
    try:
        pin = sample['position_attestation' if position_only else 'literal_attestation']
        if not isinstance(pin, dict) or set(pin) != {'path', 'sha256'} or not _sha(pin['sha256']):
            return False
        path = _safe_file(root, pin['path'])
        if path.stat().st_size > 1024 * 1024:
            return False
        raw = path.read_bytes()
        if _digest(raw) != pin['sha256']:
            return False
        review = json.loads(raw)
        if (not isinstance(review, dict) or review.get('schema') != 'curriculos/literal-visual-attestation-v1'
                or review.get('method') != 'independent-primary-region-visual-v1'
                or review.get('verdict') != ('position_scope_match' if position_only else 'literal_text_code_and_position_match')
                or review.get('actor_type') not in ('automated', 'human')
                or not isinstance(review.get('actor_id'), str) or not review['actor_id'].strip()):
            return False
        datetime.date.fromisoformat(review['reviewed_on'])
        creators = {event.get('actor_id') for event in item.get('review_events', []) if isinstance(event, dict)}
        if item.get('actor_id'):
            creators.add(item['actor_id'])
        creators.discard(None)
        if not creators or review['actor_id'] in creators:
            return False
        if ((not position_only and sample.get('literal_text_in_page') is not True) or not _sha(sample.get('text_sha256'))
                or not isinstance(item.get('text'), str)
                or _digest(item['text'].encode('utf8')) != sample['text_sha256']
                or item.get('source_id') != source.get('id') or sample.get('source_id') != source.get('id')
                or sample.get('item_id') != item.get('id') or sample.get('uf') != item.get('uf')
                or source.get('uf') != item.get('uf') or sample.get('code') != item.get('code')
                or not _sha(source.get('sha256')) or sample.get('artifact_sha256') != source['sha256']):
            return False
        binding = {'source_id': source['id'], 'artifact_sha256': source['sha256'],
                   'item_id': item['id'], 'uf': item['uf'], 'code': item.get('code'),
                   'text_sha256': sample['text_sha256'], 'page': sample.get('page'),
                   'stage': sample.get('stage'), 'component': sample.get('component'),
                   'positions_sha256': _digest(_canonical(item.get('positions'))),
                   'evidence_sha256': _digest(_canonical(item.get('evidence')))}
        if any(review.get(k) != v for k, v in binding.items()):
            return False
        positions = item.get('positions')
        if not isinstance(positions, list):
            return False
        matching_positions = [pos for pos in positions if
                isinstance(pos, dict) and pos.get('stage') == sample.get('stage')
                and (pos.get('component') or pos.get('area')) == sample.get('component')]
        # Different positions in the same scope require an unambiguous binding.
        if len(matching_positions) != 1:
            return False
        position = matching_positions[0]
        year = sample.get('year_stratum')
        if year is not None and (type(year) is not int or not isinstance(position.get('years'), list)
                                 or year not in position['years']):
            return False
        required = {'stage': sample.get('stage')}
        if sample.get('component') is not None:
            required['component'] = sample['component']
        if position.get('area') and position['area'] != sample.get('component'):
            required['area'] = position['area']
        for field in ('age_group', 'age_label', 'period'):
            if position.get(field):
                required[field] = position[field]
        if position.get('years'):
            if (not isinstance(position['years'], list) or any(type(y) is not int for y in position['years'])
                    or len(set(position['years'])) != len(position['years'])):
                return False
            required['years'] = position['years']
        if position.get('year_label'):
            required['year_label'] = position['year_label']
        # Numeric bounds must not be inferred from a label by this v1 reviewer.
        if any(position.get(k) is not None for k in ('age_min_months', 'age_max_months')):
            return False
        if item.get('code'):
            required['code'] = item['code']
        anchors = review.get('anchors')
        if not isinstance(anchors, list) or len(anchors) != len(required):
            return False
        if any(not isinstance(a, dict) for a in anchors):
            return False
        by_role = {a.get('role'): a for a in anchors}
        if len(by_role) != len(anchors) or set(by_role) != set(required):
            return False
        page, box = sample.get('page'), review.get('bbox')
        if (type(page) is not int or page < 1 or not isinstance(box, list) or len(box) != 4
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in box)
                or not (box[0] < box[2] and box[1] < box[3])):
            return False
        evidence = item.get('evidence')
        if not isinstance(evidence, list) or not evidence:
            return False
        body = [e for e in evidence if isinstance(e, dict) and e.get('evidence_role') != 'code_locator']
        if not body or not all(isinstance(e.get('excerpt'), str) and e['excerpt'].strip() for e in body):
            return False
        # Every cited fragment must be on the reviewed page and geometrically
        # inside the crop. This prevents a crop of another cell from certifying
        # an item and leaves multi-page material to the PDF fallback.
        evidence_pages = {e.get('page') for e in evidence if isinstance(e, dict)}
        multiple_pages = len(evidence_pages) > 1
        crops = {page: {'bbox': box, 'render': review.get('render')}}
        if multiple_pages:
            page_crops = review.get('body_page_crops')
            if not position_only or not isinstance(page_crops, list) or any(not isinstance(c, dict) for c in page_crops):
                return False
            crops = {c.get('page'): c for c in page_crops}
            if len(crops) != len(page_crops) or set(crops) != evidence_pages or page not in crops or crops[page].get('bbox') != box:
                return False
        for e in evidence:
            if not isinstance(e, dict) or e.get('source_id') != source['id'] or e.get('page') not in crops:
                return False
            b = e.get('bbox')
            crop_box = crops[e['page']].get('bbox')
            if not isinstance(crop_box, list) or len(crop_box) != 4 or any(type(v) not in (int, float) or not math.isfinite(v) for v in crop_box):
                return False
            if (not isinstance(b, list) or len(b) != 4
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in b)
                    or not (crop_box[0] <= b[0] < b[2] <= crop_box[2] and crop_box[1] <= b[1] < b[3] <= crop_box[3])):
                return False
        artifact = _safe_file(root, source['local_path'])
        hasher = hashlib.sha256()
        with artifact.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                hasher.update(chunk)
        if hasher.hexdigest() != source['sha256']:
            return False
        import pymupdf
        with pymupdf.open(artifact) as pdf:
            if any(not _render_matches(pdf, n, c['bbox'], c.get('render')) for n, c in crops.items()):
                return False
            position_evidence = position.get('position_evidence') or []
            if not isinstance(position_evidence, list):
                return False
            for role, value in required.items():
                anchor = by_role[role]
                if (anchor.get('value') != value or anchor.get('source_id') != source['id']
                        or not isinstance(anchor.get('excerpt'), str) or not anchor['excerpt'].strip()
                        or not _render_matches(pdf, anchor.get('page'), anchor.get('bbox'), anchor.get('render'))):
                    return False
                candidates = (evidence if role == 'code' else position_evidence)
                if not any(isinstance(e, dict) and e.get('source_id') == source['id']
                           and e.get('page') == anchor['page'] and e.get('bbox') == anchor['bbox']
                           and e.get('excerpt') == anchor['excerpt']
                           and (role != 'code' or e.get('evidence_role') == 'code_locator') for e in candidates):
                    return False
                excerpt = anchor['excerpt']
                if role == 'stage':
                    names = {'EI': 'educação infantil', 'EF': 'ensino fundamental', 'EM': 'ensino médio'}
                    if value not in names or not _phrase_in(names[value], excerpt):
                        return False
                elif role == 'code':
                    if re.sub(r'\s+', '', excerpt) != re.sub(r'\s+', '', value):
                        return False
                elif role == 'years':
                    if sorted(_years(excerpt) or []) != sorted(value):
                        return False
                elif not isinstance(value, str) or not _phrase_in(value, excerpt):
                    return False
                # Native text is checked directly. For raster headings, require
                # a second independent, pinned, crop-specific visual review.
                native = pdf[anchor['page'] - 1].get_text('text', clip=pymupdf.Rect(anchor['bbox']))
                if not _phrase_in(excerpt, native):
                    if not _anchor_visual_review(root, anchor, review, source, creators):
                        return False
            return _scope_review(root, pdf, review, source, item, sample, position, by_role, body, creators)
    except (KeyError, TypeError, ValueError, OSError, OverflowError, RuntimeError, json.JSONDecodeError):
        return False
