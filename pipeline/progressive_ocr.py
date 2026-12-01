"""Fail-closed provenance and visual geometry checks for derived OCR samples."""
from __future__ import annotations

import collections
import hashlib
import json
import math
from pathlib import Path


def _read_pinned(root, relative, expected, limit=32 * 1024 * 1024):
    if not isinstance(relative, str) or not relative or not isinstance(expected, str):
        raise ValueError('missing path or hash')
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size > limit:
        raise ValueError('invalid proof path')
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError('proof hash mismatch')
    return json.loads(data)


def _box(box):
    if (not isinstance(box, list) or len(box) != 4
            or any(type(n) not in (int, float) or not math.isfinite(n) for n in box)
            or box[0] >= box[2] or box[1] >= box[3]):
        raise ValueError('invalid box')
    return box


def _file_hash(root, path, expected):
    p = (root / path).resolve()
    if not p.is_relative_to(root) or not p.is_file():
        return False
    h = hashlib.sha256()
    with p.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest() == expected


def verify_reviewed_source_ocr(root, source, evidence, *, artifact_path=None, artifact_bytes=None):
    """Verify a page excerpt against a pinned visual OCR transcript and peer review.

    This path is for documentary evidence on scanned sources. It does not infer
    curriculum positions and does not accept raw OCR without a source-bound
    visual transcription, an immutable OCR execution record, and a peer report
    tied to the current source sidecar.
    """
    root = Path(root).resolve()
    try:
        source_id, source_hash = source['id'], source['sha256']
        page = evidence['page']
        source_pdf_valid = (isinstance(artifact_bytes, bytes)
                            and hashlib.sha256(artifact_bytes).hexdigest() == source_hash
                            if artifact_bytes is not None else
                            _file_hash(root, artifact_path if artifact_path is not None else source['local_path'], source_hash))
        if (type(page) is not int or page < 1 or not isinstance(source_hash, str)
                or len(source_hash) != 64 or not source_pdf_valid):
            return False

        review = _read_pinned(root, evidence['source_ocr_review_path'],
                              evidence['source_ocr_review_sha256'])
        if (review.get('method') != 'source_image_visual_reviewed_ocr_transcription_v1'
                or review.get('source_id', source_id) != source_id
                or review.get('artifact_sha256') != source_hash or review.get('page') != page
                or review.get('actor_type') not in ('automated', 'human')
                or not isinstance(review.get('actor_id'), str) or not review['actor_id'].strip()
                or review.get('original_ocr_text_immutable') is not True
                or review.get('original_pdf_render_pixel_identity') is not True
                or not isinstance(review.get('text'), str)
                or not isinstance(evidence.get('excerpt'), str) or not evidence['excerpt'].strip()):
            return False

        normalize = lambda value: ' '.join(value.split())
        if normalize(evidence['excerpt']) not in normalize(review['text']):
            return False

        raw_path, raw_hash = review.get('original_ocr_path'), review.get('original_ocr_sha256')
        raw = _read_pinned(root, raw_path, raw_hash)
        if raw.get('artifact_sha256') != source_hash or raw.get('page') != page:
            return False
        execution = _read_pinned(root, evidence['source_ocr_execution_path'],
                                 evidence['source_ocr_execution_sha256'])
        execution_page = next((entry for entry in execution.get('pages', [])
                               if isinstance(entry, dict) and entry.get('page') == page), None)
        if (execution.get('source_id') != source_id or execution.get('artifact_sha256') != source_hash
                or execution_page is None or execution_page.get('cache_path') != raw_path
                or execution_page.get('cache_sha256') != raw_hash):
            return False

        render_path, render_hash = review.get('source_visual_render'), review.get('source_visual_render_sha256')
        if not _file_hash(root, render_path, render_hash):
            return False
        sidecar_path = source.get('uncoded_items_path')
        if not isinstance(sidecar_path, str) or not sidecar_path:
            return False
        peer = _read_pinned(root, evidence['source_ocr_peer_review_path'],
                            evidence['source_ocr_peer_review_sha256'])
        checks = peer.get('visual_unit_checks')
        if (peer.get('source_id') != source_id or peer.get('source_sha256') != source_hash
                or peer.get('source_hash_matches_original') is not True or peer.get('passed') is not True
                or peer.get('source_or_sidecar_modified') is not False
                or peer.get('sidecar_sha256') is None
                or not _file_hash(root, sidecar_path, peer['sidecar_sha256'])
                or not isinstance(checks, list) or not checks
                or any(entry.get('passed') is not True and
                       entry.get('exact_nonwhitespace_case_punctuation_match') is not True
                       for entry in checks if isinstance(entry, dict))
                or any(not isinstance(entry, dict) for entry in checks)
                or peer.get('output_wording_extras') != [] or peer.get('hierarchy_findings') != []
                or peer.get('private_receipt_leak_findings') != []):
            return False
        page_image = next((entry for entry in peer.get('images', [])
                           if isinstance(entry, dict) and entry.get('page') == page), None)
        return (page_image is not None and page_image.get('visually_read_in_full') is True
                and page_image.get('existing_private_render') == render_path
                and page_image.get('sha256') == render_hash)
    except (KeyError, IndexError, AttributeError, TypeError, ValueError, OSError, RuntimeError):
        return False


def verify_derived_ocr(root, item, source, evidence, *, artifact_path=None, artifact_bytes=None):
    """Validate method, source bytes, OCR token derivation, bbox and peer review.

    Unknown OCR formats are rejected until a verifier is explicitly supported.
    The reviewer attests the cell and canonical spelling; OCR normalization alone
    is never interpreted as proof of exact accents or punctuation.
    """
    root = Path(root).resolve()
    try:
        proof = _read_pinned(root, evidence['ocr_reference_path'], evidence['ocr_reference_sha256'])
        if proof.get('method') != 'derived-ocr-region-word-order-v1':
            return False
        source_hash, page = source['sha256'], evidence['page']
        artifact = artifact_path if artifact_path is not None else source['local_path']
        source_pdf_valid = (isinstance(artifact_bytes, bytes)
                            and hashlib.sha256(artifact_bytes).hexdigest() == source_hash
                            if artifact_bytes is not None else
                            _file_hash(root, artifact_path if artifact_path is not None else source['local_path'], source_hash))
        if (item.get('source_id') != source['id'] or evidence.get('source_id') != source['id']
                or evidence.get('artifact_sha256') != source_hash or proof.get('artifact_sha256') != source_hash
                or type(page) is not int or page < 1 or proof.get('page') != page
                or not source_pdf_valid):
            return False
        raw = _read_pinned(root, proof['source_ocr_path'], proof['source_ocr_sha256'])
        if raw.get('artifact_sha256') != source_hash or raw.get('page') != page:
            return False
        rect, layout, original = _box(raw['layout_rect']), _box(proof['layout_bbox']), _box(proof['original_pdf_bbox'])
        if not (rect[0] <= layout[0] < layout[2] <= rect[2] and rect[1] <= layout[1] < layout[3] <= rect[3]):
            return False
        matrix = raw['layout_to_original']
        if not isinstance(matrix, list) or len(matrix) != 6 or any(type(v) not in (int, float) or not math.isfinite(v) for v in matrix):
            return False
        a, b, c, d, e, f = matrix
        if abs(a*d-b*c) < 1e-9:
            return False
        points = [(a*x+c*y+e, b*x+d*y+f) for x in (layout[0], layout[2]) for y in (layout[1], layout[3])]
        transformed = [min(x for x, _ in points), min(y for _, y in points), max(x for x, _ in points), max(y for _, y in points)]
        if any(abs(x-y) > 1e-5 for x, y in zip(transformed, original)) or evidence.get('bbox') != original:
            return False
        import pymupdf
        pdf_context = (pymupdf.open(stream=artifact_bytes, filetype='pdf')
                       if artifact_bytes is not None else pymupdf.open(root / artifact))
        with pdf_context as pdf:
            if page > len(pdf):
                return False
            actual = pdf[page - 1].rect
            page_rect = [actual.x0, actual.y0, actual.x1, actual.y1]
        recorded_page_rect = _box(raw['page_rect'])
        if any(abs(x-y) > 0.3 for x, y in zip(recorded_page_rect, page_rect)) or not (
                page_rect[0] <= original[0] < original[2] <= page_rect[2]
                and page_rect[1] <= original[1] < original[3] <= page_rect[3]):
            return False
        selected = [(i, w) for i, w in enumerate(raw['layout_words'])
                    if layout[0] <= (w['x0']+w['x1'])/2 < layout[2]
                    and layout[1] <= (w['top']+w['bottom'])/2 < layout[3]]
        grouped = collections.defaultdict(list)
        for i, word in selected:
            grouped[(word['block'], word['paragraph'], word['line'])].append((i, word))
        ordered = []
        for group in sorted(grouped.values(), key=lambda entries: min(w['top'] for _, w in entries)):
            ordered.extend(sorted(group, key=lambda entry: entry[1]['x0']))
        words = [{'text': w['text'].strip('|'), 'raw_text': w['text'], 'raw_word_index': i,
                  'layout_box': [w['x0'], w['top'], w['x1'], w['bottom']]}
                 for i, w in ordered if w['text'].strip('|')]
        excluded = [{'raw_text': w['text'], 'raw_word_index': i, 'reason': 'OCR vertical table border'}
                    for i, w in ordered if not w['text'].strip('|')]
        if not words or proof.get('words') != words or proof.get('excluded_border_words') != excluded:
            return False
        from ingest import normalize
        if normalize(' '.join(w['text'] for w in words)) != normalize(item['text']):
            return False
        review = _read_pinned(root, evidence['geometry_review_path'], evidence['geometry_review_sha256'])
        if (review.get('source_id') != source['id'] or review.get('artifact_sha256') != source_hash
                or review.get('page') != page or review.get('actor_type') not in ('automated', 'human')
                or not review.get('actor_id') or not review.get('method')
                or not _file_hash(root, review['page_render_path'], review['page_render_sha256'])
                or not _file_hash(root, review['candidate_path'], review['candidate_sha256'])
                or not _file_hash(root, review['peer_review_path'], review['peer_review_sha256'])
                or not _file_hash(root, review['derivation_peer_report_path'], review['derivation_peer_report_sha256'])
                or proof.get('peer_review_sha256') != review['peer_review_sha256']):
            return False
        key = item.get('structural_key') or item.get('key')
        candidate = _read_pinned(root, review['candidate_path'], review['candidate_sha256'])
        candidates = [entry for entry in candidate.get('items', []) if entry.get('key') == key]
        if (candidate.get('source_id') != source['id'] or candidate.get('artifact_sha256') != source_hash
                or len(candidates) != 1 or any(candidates[0].get(field) != item.get(field)
                                               for field in ('text', 'code', 'kind', 'positions', 'source_context'))):
            return False
        matches = [entry for entry in review.get('items', []) if entry.get('structural_key') == key]
        if len(matches) != 1:
            return False
        entry = matches[0]
        creator_ids = {event.get('actor_id') for event in item.get('review_events', []) if isinstance(event, dict)}
        creator_ids.update(actor for actor in (item.get('actor_id'), candidates[0].get('actor_id'),
                                              candidate.get('actor_id')) if actor)
        return (review['actor_id'] not in creator_ids and entry.get('bbox_original_pdf') == original
                and entry.get('item_id') == f"ca:{source['id']}:section:{key}"
                and (not item.get('id') or entry['item_id'] == item['id'])
                and entry.get('page') == page and entry.get('coordinate_space') == evidence.get('coordinate_space')
                and entry.get('derived_ocr_sha256') == evidence.get('ocr_reference_sha256')
                and entry.get('text_sha256') == hashlib.sha256(item['text'].encode()).hexdigest()
                and item.get('positions') == [entry.get('position')]
                and entry.get('table_row') == (item.get('source_context') or {}).get('table_row')
                and entry.get('component') == entry.get('position', {}).get('component')
                and entry.get('visual_verdict') == 'cell_text_and_location_match_original_raster'
                and _file_hash(root, entry['cell_render_path'], entry['cell_render_sha256'])
                and evidence.get('excerpt') == item['text'])
    except (KeyError, IndexError, AttributeError, TypeError, ValueError, OSError, RuntimeError, OverflowError):
        return False
