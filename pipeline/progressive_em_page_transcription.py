"""Detached opt-in page transcription proofs for progressive-em.

The detached sidecar avoids a candidate-manifest hash cycle. The page proof
records explicit decisions for visible line-end hyphens. It does not alter
the literal matcher, legacy profiles, or historical attestations. Actor IDs
are bound declarations; this module does not authenticate civil/platform ID.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import struct
from datetime import date
from pathlib import Path

from distribution import canonical

SET_SCHEMA = 'curriculos/progressive-em-page-transcription-set/1'
TRANSCRIPTION_SCHEMA = 'curriculos/progressive-em-page-transcription-text/1'
REVIEW_SCHEMA = 'curriculos/progressive-em-page-transcription-review/1'
RENDER_SCHEMA = 'curriculos/progressive-em-page-render/1'
SAMPLE_IDS = frozenset({
    'ca:se-curriculo-em:c9cf66c547b143e73881',
    'ca:se-curriculo-em:fba0d313453bd1af5f13',
    'ca:se-curriculo-em:9cd2b21f5146a17872fe',
    'ca:se-curriculo-em:720ccfac5f05ac0612b0',
    'ca:se-curriculo-em:0f56ca960e3c69b8d1c9',
    'ca:se-curriculo-em:9d10c2748b56a2bb1481',
})
_SHA = re.compile(r'^[0-9a-f]{64}$')
_WRAP = re.compile(r'(?<=[^\W\d_])[-\u2010\u2011](?:\r?\n)[ \t]*(?=[^\W\d_])', re.UNICODE)
_MAX_PROOF_BYTES = 2 * 1024 * 1024
_MAX_IMAGE_BYTES = 32 * 1024 * 1024
_MAX_IMAGE_PIXELS = 24_000_000
_REVIEW_ROUTE_ADMISSION = None  # No independently verifiable SE assignment source is currently admitted.


def _sha(value):
    return isinstance(value, str) and _SHA.fullmatch(value) is not None


def _read_bytes(root, pin, *, limit):
    if not isinstance(pin, dict) or set(pin) != {'path', 'sha256'}:
        raise ValueError('page transcription pin malformed')
    rel, digest = pin['path'], pin['sha256']
    if (not isinstance(rel, str) or not rel or Path(rel).is_absolute() or not _sha(digest)
            or any(part in ('', '.', '..') for part in rel.replace('\\', '/').split('/'))):
        raise ValueError('page transcription path/hash malformed')
    root = Path(root).resolve(strict=True)
    path = root / rel
    if not path.resolve(strict=True).is_relative_to(root):
        raise ValueError('page transcription path escapes repository')
    before = path.lstat()
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode) or before.st_size > limit:
        raise ValueError('page transcription input is not a bounded regular file')
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    try:
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino) or not stat.S_ISREG(opened.st_mode):
            raise ValueError('page transcription input changed while opening')
        chunks, total = [], 0
        while True:
            part = os.read(fd, min(1024 * 1024, limit + 1 - total))
            if not part:
                break
            total += len(part)
            if total > limit:
                raise ValueError('page transcription input exceeds bound')
            chunks.append(part)
        raw = b''.join(chunks)
    finally:
        os.close(fd)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('page transcription input hash mismatch')
    return raw


def _read_json(root, pin, *, limit=_MAX_PROOF_BYTES):
    try:
        return json.loads(_read_bytes(root, pin, limit=limit))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError('page transcription JSON invalid') from exc


def _fold_whitespace(value):
    return ' '.join(value.split())


def _apply_explicit_wraps(source_text, decisions):
    if not isinstance(source_text, str) or not source_text.strip() or not isinstance(decisions, list):
        return None
    matches = list(_WRAP.finditer(source_text))
    if len(matches) != len(decisions):
        return None
    edits = []
    for match, decision in zip(matches, decisions):
        if (not isinstance(decision, dict)
                or set(decision) != {'start', 'end', 'source', 'decision', 'replacement'}
                or type(decision.get('start')) is not int or type(decision.get('end')) is not int
                or decision['start'] != match.start() or decision['end'] != match.end()
                or decision['source'] != match.group(0)):
            return None
        left, right = source_text[match.start() - 1], source_text[match.end()]
        if decision['decision'] == 'line_break_hyphen':
            expected = left + right
        elif decision['decision'] == 'lexical_hyphen':
            expected = left + match.group(0)[0] + ' ' + right
        else:
            return None
        if decision['replacement'] != expected:
            return None
        edits.append((match.start() - 1, match.end() + 1, expected))
    out = source_text
    for start, end, replacement in reversed(edits):
        out = out[:start] + replacement + out[end:]
    return _fold_whitespace(out)


def _page_render_matches(page, image_raw, receipt, *, candidate, source, workcopy_sha256, page_number):
    """Decode PNG and compare its pixels to a fresh render of the verified page."""
    try:
        if not isinstance(image_raw, bytes) or not image_raw.startswith(b'\x89PNG\r\n\x1a\n') or len(image_raw) < 24:
            return False
        width, height = struct.unpack('>II', image_raw[16:24])
        if width < 1 or height < 1 or width > 6000 or height > 6000 or width * height > _MAX_IMAGE_PIXELS:
            return False
        import pymupdf
        rendered = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csRGB,
                                   alpha=False, annots=False)
        decoded = pymupdf.Pixmap(image_raw)
        if (decoded.width != rendered.width or decoded.height != rendered.height
                or decoded.n != 3 or decoded.alpha or decoded.samples != rendered.samples):
            return False
        image_sha = hashlib.sha256(image_raw).hexdigest()
        pixel_sha = hashlib.sha256(rendered.samples).hexdigest()
        return (isinstance(receipt, dict)
                and set(receipt) == {'schema', 'candidate', 'source_id', 'source_pdf_sha256',
                                     'workcopy_proof_sha256', 'page', 'image_sha256', 'pixel_sha256',
                                     'width', 'height', 'matrix', 'colorspace', 'alpha', 'annots',
                                     'pymupdf_version', 'render_method'}
                and receipt.get('schema') == RENDER_SCHEMA
                and receipt.get('candidate') == candidate
                and receipt.get('source_id') == source.get('id')
                and receipt.get('source_pdf_sha256') == source.get('sha256')
                and receipt.get('workcopy_proof_sha256') == workcopy_sha256
                and receipt.get('page') == page_number and receipt.get('image_sha256') == image_sha
                and receipt.get('pixel_sha256') == pixel_sha
                and receipt.get('width') == rendered.width and receipt.get('height') == rendered.height
                and receipt.get('matrix') == [2, 2] and receipt.get('colorspace') == 'rgb'
                and receipt.get('alpha') is False and receipt.get('annots') is False
                and receipt.get('pymupdf_version') == getattr(pymupdf, 'VersionBind', None)
                and receipt.get('render_method') == 'pymupdf-page-render/1')
    except Exception:
        return False


def _declared_authors(item, sample):
    return {value for value in (item.get('actor_id'), sample.get('actor_id'))
            if isinstance(value, str) and value.strip()}


def make_page_transcription_reviewer(root, *, manifest_path, manifest_sha256, publication,
                                     proof_path, proof_sha256, bundle, workcopy_registry):
    """Load detached proofs and return the current-sample verifier.

    No proof reference is added to the candidate manifest. Callers must
    explicitly provide both sidecar path and hash, and only progressive-em
    wires this reviewer into sample evaluation.
    """
    root = Path(root).resolve()
    if (not _sha(manifest_sha256) or not _sha(proof_sha256) or not isinstance(manifest_path, str)
            or not isinstance(proof_path, str) or workcopy_registry is None):
        return lambda *_: False
    try:
        sidecar = _read_json(root, {'path': proof_path, 'sha256': proof_sha256})
        if (not isinstance(sidecar, dict) or set(sidecar) != {'schema', 'candidate', 'rows'}
                or sidecar.get('schema') != SET_SCHEMA
                or sidecar.get('candidate') != {'manifest_path': manifest_path,
                                                 'manifest_sha256': manifest_sha256,
                                                 'publication': publication}
                or not isinstance(sidecar.get('rows'), list) or not sidecar['rows']):
            return lambda *_: False
        rows = {}
        for row in sidecar['rows']:
            required = {'item_id', 'sample_sha256', 'item_sha256', 'source_id', 'source_pdf_sha256',
                        'code', 'page', 'workcopy_proof', 'page_image', 'render_receipt',
                        'transcription', 'review'}
            if (not isinstance(row, dict) or set(row) != required
                    or row.get('item_id') not in SAMPLE_IDS or row['item_id'] in rows
                    or not _sha(row.get('sample_sha256')) or not _sha(row.get('item_sha256'))
                    or not _sha(row.get('source_pdf_sha256')) or type(row.get('page')) is not int
                    or row['page'] < 1):
                return lambda *_: False
            rows[row['item_id']] = row
        samples = bundle.get('verification', {}).get('samples', [])
        items = bundle.get('items', [])
        sources = bundle.get('sources', [])
        if not all(isinstance(values, list) for values in (samples, items, sources)):
            return lambda *_: False
        item_map = {row.get('id'): row for row in items if isinstance(row, dict)}
        source_map = {row.get('id'): row for row in sources if isinstance(row, dict)}
        for item_id, row in rows.items():
            sample_matches = [s for s in samples if isinstance(s, dict) and s.get('item_id') == item_id]
            item, source = item_map.get(item_id), source_map.get(row.get('source_id'))
            if (len(sample_matches) != 1 or item is None or source is None
                    or hashlib.sha256(canonical(sample_matches[0])).hexdigest() != row['sample_sha256']
                    or hashlib.sha256(canonical(item)).hexdigest() != row['item_sha256']
                    or item.get('source_id') != row.get('source_id')
                    or item.get('code') != row.get('code')
                    or sample_matches[0].get('page') != row.get('page')
                    or sample_matches[0].get('code') != row.get('code')
                    or sample_matches[0].get('literal_text_in_page') is not False
                    or source.get('sha256') != row.get('source_pdf_sha256')):
                return lambda *_: False
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return lambda *_: False

    def verify(item, source, sample):
        try:
            row = rows.get(item.get('id'))
            if (row is None or sample.get('literal_text_in_page') is not False
                    or hashlib.sha256(canonical(sample)).hexdigest() != row['sample_sha256']
                    or hashlib.sha256(canonical(item)).hexdigest() != row['item_sha256']
                    or item.get('source_id') != source.get('id') or source.get('id') != row.get('source_id')
                    or source.get('uf') != 'SE' or item.get('uf') != 'SE'
                    or 'EM' not in source.get('stages', []) or sample.get('stage') != 'EM'
                    or sample.get('uf') != 'SE' or sample.get('source_id') != source.get('id')
                    or sample.get('code') != row.get('code') or item.get('code') != row.get('code')
                    or sample.get('page') != row.get('page')
                    or source.get('sha256') != row.get('source_pdf_sha256')
                    or hashlib.sha256(item.get('text', '').encode('utf8')).hexdigest() != sample.get('text_sha256')):
                return False
            if not any(isinstance(e, dict) and e.get('source_id') == source.get('id')
                       and e.get('page') == row['page'] and e.get('evidence_role') != 'code_locator'
                       and isinstance(e.get('excerpt'), str) and e['excerpt'].strip()
                       for e in item.get('evidence', [])):
                return False
            workcopy_ref = workcopy_registry.proof_ref_for(source['id'])
            if row.get('workcopy_proof') != workcopy_ref:
                return False
            verified = workcopy_registry.workcopy_for(source)
            wp = verified.proof
            if (wp.get('manifest', {}).get('path') != manifest_path
                    or wp.get('manifest', {}).get('sha256') != manifest_sha256
                    or wp.get('source', {}).get('id') != source.get('id')
                    or wp.get('source', {}).get('sha256') != source.get('sha256')
                    or hashlib.sha256(verified.data).hexdigest() != source.get('sha256')
                    or row['page'] > len(verified.document)):
                return False
            page_text = verified.document[row['page'] - 1].get_text('text', sort=False)
            code = re.escape(row['code'])
            if not re.search(r'(?<![\w-])' + code + r'(?![\w-])', page_text):
                return False

            image_raw = _read_bytes(root, row['page_image'], limit=_MAX_IMAGE_BYTES)
            image_sha = hashlib.sha256(image_raw).hexdigest()
            receipt = _read_json(root, row['render_receipt'])
            if not _page_render_matches(verified.document[row['page'] - 1], image_raw, receipt,
                    candidate={'manifest_path': manifest_path, 'manifest_sha256': manifest_sha256,
                               'publication': publication}, source=source,
                    workcopy_sha256=workcopy_ref['sha256'], page_number=row['page']):
                return False

            transcription = _read_json(root, row['transcription'])
            if (not isinstance(transcription, dict)
                    or set(transcription) != {'schema', 'candidate', 'source_id', 'source_pdf_sha256',
                                              'item_id', 'item_sha256', 'code', 'page', 'image_sha256',
                                              'source_text', 'wrap_decisions', 'transcriber_actor_id', 'method'}
                    or transcription.get('schema') != TRANSCRIPTION_SCHEMA
                    or transcription.get('candidate') != receipt['candidate']
                    or transcription.get('source_id') != source.get('id')
                    or transcription.get('source_pdf_sha256') != source.get('sha256')
                    or transcription.get('item_id') != item.get('id')
                    or transcription.get('item_sha256') != row.get('item_sha256')
                    or transcription.get('code') != row.get('code') or transcription.get('page') != row.get('page')
                    or transcription.get('image_sha256') != image_sha
                    or transcription.get('method') != 'manual-visual-transcription/1'):
                return False
            transcriber = transcription.get('transcriber_actor_id')
            authors = {v for v in (item.get('actor_id'), sample.get('actor_id'))
                       if isinstance(v, str) and v.strip()}
            if not isinstance(transcriber, str) or not transcriber.strip() or transcriber in authors:
                return False
            if not any(isinstance(e, dict) and e.get('source_id') == source.get('id')
                       and e.get('page') == row['page'] and e.get('evidence_role') != 'code_locator'
                       and isinstance(e.get('excerpt'), str)
                       and _fold_whitespace(e['excerpt']) == _fold_whitespace(transcription.get('source_text', ''))
                       for e in item.get('evidence', [])):
                return False
            transformed = _apply_explicit_wraps(transcription.get('source_text'),
                                                transcription.get('wrap_decisions'))
            if transformed != _fold_whitespace(item.get('text', '')):
                return False

            review = _read_json(root, row['review'])
            if (not isinstance(review, dict)
                    or set(review) != {'schema', 'candidate', 'source_id', 'source_pdf_sha256',
                                       'item_id', 'item_sha256', 'code', 'page', 'image_sha256',
                                       'transcription_sha256', 'transcriber_actor_id', 'reviewer_actor_id',
                                       'observed_code', 'observed_source_text_sha256', 'occurrence_decision',
                                       'reviewed_at', 'verdict', 'independent'}
                    or review.get('schema') != REVIEW_SCHEMA
                    or review.get('candidate') != receipt['candidate']
                    or review.get('source_id') != source.get('id')
                    or review.get('source_pdf_sha256') != source.get('sha256')
                    or review.get('item_id') != item.get('id') or review.get('item_sha256') != row.get('item_sha256')
                    or review.get('code') != row.get('code') or review.get('page') != row.get('page')
                    or review.get('image_sha256') != image_sha
                    or review.get('transcription_sha256') != row['transcription']['sha256']
                    or review.get('transcriber_actor_id') != transcriber
                    or review.get('observed_code') != row.get('code')
                    or review.get('observed_source_text_sha256') != hashlib.sha256(
                        transcription['source_text'].encode('utf8')).hexdigest()
                    or review.get('occurrence_decision') != 'same_page_occurrence'
                    or not isinstance(review.get('reviewer_actor_id'), str)
                    or not review['reviewer_actor_id'].strip() or review['reviewer_actor_id'] == transcriber
                    or review['reviewer_actor_id'] in authors
                    or not _valid_date(review.get('reviewed_at'))
                    or review.get('verdict') != 'accepted' or review.get('independent') is not True):
                return False
            summary = {'item_id': item['id'], 'source_id': source['id'],
                       'sample_sha256': row['sample_sha256'], 'item_sha256': row['item_sha256'],
                       'source_pdf_sha256': row['source_pdf_sha256'], 'code': row['code'], 'page': row['page'],
                       'workcopy_proof': row['workcopy_proof'], 'page_image': row['page_image'],
                       'render_receipt': row['render_receipt'], 'transcription': row['transcription'],
                       'review': row['review'], 'transcriber_actor_id': transcriber,
                       'reviewer_actor_id': review['reviewer_actor_id'],
                       'status': ('assignment_scope_pending' if _REVIEW_ROUTE_ADMISSION is None else 'validated')}
            validated_summaries[item['id']] = summary
            # Activity metadata alone cannot prove the original assignment
            # scope. Keep the route closed until an admitted producer can
            # supply a replayable assignment item for this exact item/page.
            if _REVIEW_ROUTE_ADMISSION is None:
                return False
            return True
        except Exception:
            return False

    validated_summaries = {}

    def summary_for(item, source, sample):
        return dict(validated_summaries.get(item.get('id'), {}))

    def proof_set_report():
        report_rows = []
        for item_id, row in sorted(rows.items()):
            out = {'item_id': item_id, 'source_id': row['source_id'],
                   'sample_sha256': row['sample_sha256'], 'item_sha256': row['item_sha256'],
                   'source_pdf_sha256': row['source_pdf_sha256'], 'code': row['code'], 'page': row['page'],
                   'workcopy_proof': row['workcopy_proof'], 'page_image': row['page_image'],
                   'render_receipt': row['render_receipt'], 'transcription': row['transcription'],
                   'review': row['review'], 'status': 'not_evaluated'}
            try:
                transcription = _read_json(root, row['transcription'])
                review = _read_json(root, row['review'])
                out['declared_actor_ids'] = {
                    'transcriber': transcription.get('transcriber_actor_id') if isinstance(transcription, dict) else None,
                    'reviewer': review.get('reviewer_actor_id') if isinstance(review, dict) else None}
            except Exception:
                out['declared_actor_ids'] = {'transcriber': None, 'reviewer': None}
            if item_id in validated_summaries:
                out = dict(validated_summaries[item_id])
            report_rows.append(out)
        return {'schema': SET_SCHEMA, 'path': proof_path, 'sha256': proof_sha256,
                'candidate': {'manifest_path': manifest_path, 'manifest_sha256': manifest_sha256,
                              'publication': publication},
                'status': ('blocked_no_assignment_scope_source' if _REVIEW_ROUTE_ADMISSION is None
                           else 'evaluated'),
                'reviewer_route_admitted': _REVIEW_ROUTE_ADMISSION is not None,
                'blocker': ('No replayable reviewer assignment-scope producer is admitted'
                            if _REVIEW_ROUTE_ADMISSION is None else None),
                'rows': report_rows}

    verify.summary_for = summary_for
    verify.proof_set_report = proof_set_report
    return verify


def _valid_date(value):
    if not isinstance(value, str) or not re.fullmatch(r'20\d\d-\d\d-\d\d', value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False
