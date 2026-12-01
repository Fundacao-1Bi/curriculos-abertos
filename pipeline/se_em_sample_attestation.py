"""Narrow, source-level attestation route for the pinned SE EM candidate.

This route deliberately keeps attestation records outside publication samples.
It is exact-versioned and fail-closed: the ordinary sample and census checks
remain authoritative, and this module only supplies the independent position
and visual-transcription decisions they require.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from distribution import canonical

MANIFEST_SHA256 = '9b59ceb5a26733cd1dadaed8cfc874ea49a873a5e3d3f4120aee96773825dc5f'
SOURCE_ID = 'se-curriculo-em'
SOURCE_PDF_SHA256 = '91fb4796d01e14370b67d0ca11b7069438a4127ff9c13c068ed2a6f65c3cb69b'
SELECTOR_REPORT_SHA256 = '179a600a231095f283f9663a98c34c22f1e05f4291f019bd8ddb35106d8448d9'
SELECTOR_REPORT_PATH = 'var/jobs/em-national-20261116-r1/reviews/se-current-selector-replay-ca-b955-luna-v1.json'
VISUAL_CENSUS_PATH = 'var/jobs/em-national-20261116-r1/reviews/se-lgg-source-census-p22-89-luna-v1.json'
VISUAL_CENSUS_SHA256 = '760605377d57c5a7eed07e3ec06a4eaa2e35d57b6b0ba113bcf862aa15a41592'
OLD_LP_CENSUS_PATH = 'var/jobs/em-national-20261116-r1/reviews/se-source-census-lgg-lp-mat-luna.json'
OLD_LP_CENSUS_SHA256 = '6cd78111ab31419741dca2b1a1a928f91be89f1c1ecac78af758c1803576dee6'
LP40_RECONCILIATION_PATH = 'var/jobs/em-national-20261116-r1/reviews/se-lp40-p79-transcription-review-luna-v1.json'
LP40_RECONCILIATION_SHA256 = '54bf915ebe625111e15e32f8d28076df904b8cb2a675739d041568c5a4a7abdd'
OLD_P79_BODY_SHA256 = 'ac3bb41c2dffe41ff855ece8c97af35635d95b150aa1fb9eefc17304933a3ec7'
OLD_P79_BODY_SHA256 = 'ac3bb41c2dffe41ff855ece8c97af35635d95b150aa1fb9eefc17304933a3ec7'
ATTESTATION_PATH = 'var/jobs/em-national-20261116-r1/reviews/se-source-sample-attestations-ca-b955-v1.json'
# Populated only after an independently admitted source-level package exists.
# Until then, no mutable path can become the gate's trust root by self-hashing.
ATTESTATION_SHA256 = None
# Trusted reviewer identities must be supplied by an independently controlled
# identity registry. Empty is intentionally fail-closed in this checkpoint.
TRUSTED_REVIEWER_IDS = frozenset()
SELECTOR_IDS = frozenset({
    'ca:se-curriculo-em:9787add80a5c34dd54b8',
    'ca:se-curriculo-em:f7f333468ae82121d379',
    'ca:se-curriculo-em:fb889f620cdc676b8832',
    'ca:se-curriculo-em:2bcf5ccdca6991349727',
    'ca:se-curriculo-em:b392367483e55961f3c1',
    'ca:se-curriculo-em:9cd2b21f5146a17872fe',
    'ca:se-curriculo-em:c9cf66c547b143e73881',
    'ca:se-curriculo-em:fba0d313453bd1af5f13',
    'ca:se-curriculo-em:0f56ca960e3c69b8d1c9',
    'ca:se-curriculo-em:720ccfac5f05ac0612b0',
    'ca:se-curriculo-em:9d10c2748b56a2bb1481',
    'ca:se-curriculo-em:1eefd586eb8d75375d6e',
    'ca:se-curriculo-em:e65279ec9b8a6cf2a5ce',
    'ca:se-curriculo-em:efa928380b0e83eb0bf3',
    'ca:se-curriculo-em:1019a74b6d5984ab7d4b',
    'ca:se-curriculo-em:70c5ce87ac231f318d8c',
})
TRANSCRIPTION_IDS = frozenset({
    'ca:se-curriculo-em:9cd2b21f5146a17872fe',
    'ca:se-curriculo-em:0f56ca960e3c69b8d1c9',
    'ca:se-curriculo-em:9d10c2748b56a2bb1481',
})
MANUAL_REPLAY_IDS = frozenset({
    'ca:se-curriculo-em:9787add80a5c34dd54b8',
    'ca:se-curriculo-em:fb889f620cdc676b8832',
    'ca:se-curriculo-em:2bcf5ccdca6991349727',
    'ca:se-curriculo-em:b392367483e55961f3c1',
})
SUPPLEMENTAL_MANUAL_ID = 'ca:se-curriculo-em:5c64923232521ef105d0'
_SHA = re.compile(r'^[0-9a-f]{64}$')


def _sha(value):
    return isinstance(value, str) and _SHA.fullmatch(value) is not None


def _canonical_sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _read_pinned(root, pin):
    if not isinstance(pin, dict) or set(pin) != {'path', 'sha256'}:
        return None
    path, digest = pin.get('path'), pin.get('sha256')
    if (not isinstance(path, str) or not path or Path(path).is_absolute() or not _sha(digest)):
        return None
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        return None
    data = resolved.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        return None
    try:
        return json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def _current_census(source, stage, component, item):
    censuses = source.get('progressive_census')
    matches = [c for c in censuses if isinstance(c, dict)
               and c.get('stage') == stage and c.get('component') == component] if isinstance(censuses, list) else []
    if len(matches) == 1:
        census = matches[0]
        units = [u for u in census.get('units', []) if isinstance(u, dict)
                 and isinstance(u.get('item_ids'), list) and item.get('id') in u['item_ids']]
        if len(units) == 1:
            return census, units[0]
    return None, None


def _visual_occurrence(root, item, sample, record, resolved_component):
    pin = record.get('visual_census')
    report = _read_pinned(root, pin)
    if (not report or pin.get('path') != VISUAL_CENSUS_PATH
            or pin.get('sha256') != VISUAL_CENSUS_SHA256
            or report.get('schema') != 'curriculos/em-source-first-visual-census/1'
            or report.get('status') != 'detached_read_only_evidence_no_acceptance'
            or report.get('scope', {}).get('uf') != 'SE'
            or report.get('scope', {}).get('stage') != 'EM'
            or report.get('scope', {}).get('area') != resolved_component
            or report.get('input_hashes', {}).get('source_pdf', {}).get('sha256') != SOURCE_PDF_SHA256
            or report.get('input_hashes', {}).get('candidate_manifest', {}).get('sha256') != MANIFEST_SHA256):
        return None
    rows = [row for row in report.get('occurrences', []) if isinstance(row, dict)
            and row.get('source', {}).get('source_slice_record_id') == item.get('id')
            and row.get('source', {}).get('physical_pdf_page') == sample.get('page')
            and row.get('source', {}).get('normalized_code_for_matching') == item.get('code')
            and row.get('current_candidate', {}).get('item_id') == item.get('id')]
    if len(rows) != 1:
        return None
    occurrence = rows[0]
    if (occurrence.get('current_candidate', {}).get('candidate_object_sha256') != _canonical_sha(item)
            or occurrence.get('current_candidate', {}).get('text_sha256') != hashlib.sha256(item.get('text', '').encode()).hexdigest()
            or not occurrence.get('source', {}).get('table_row_cell_locator')):
        return None
    return occurrence


def _sample_scope_matches(item, source, sample):
    if (source.get('id') != SOURCE_ID or source.get('sha256') != SOURCE_PDF_SHA256
            or sample.get('source_id') != SOURCE_ID or sample.get('artifact_sha256') != SOURCE_PDF_SHA256
            or sample.get('uf') != 'SE' or sample.get('stage') != 'EM'
            or sample.get('item_id') != item.get('id') or sample.get('code') != item.get('code')
            or sample.get('component') is None or type(sample.get('page')) is not int
            or not any(isinstance(p, dict) and p.get('stage') == 'EM'
                       and (p.get('component') or p.get('area')) == sample.get('component')
                       for p in item.get('positions', []))):
        return False
    return any(isinstance(e, dict) and e.get('source_id') == SOURCE_ID
               and e.get('page') == sample.get('page') for e in item.get('evidence', []))


def _validate_selector(root, record, sample):
    item_id = sample.get('item_id')
    pin = record.get('selector_replay')
    replay = _read_pinned(root, pin)
    if (not replay or pin.get('path') != SELECTOR_REPORT_PATH
            or pin.get('sha256') != SELECTOR_REPORT_SHA256
            or replay.get('schema') != 'se-current-selector-replay-ca-b955-luna-v1'
            or replay.get('candidate', {}).get('manifest_sha256') != MANIFEST_SHA256
            or replay.get('candidate', {}).get('source_id') != SOURCE_ID
            or replay.get('candidate', {}).get('source_sha256') != SOURCE_PDF_SHA256
            or replay.get('input_universe', {}).get('basis') != 'all current candidate manifest item shards, same complete-universe unit as historic selector'
            or replay.get('input_universe', {}).get('decoded_records') != replay.get('input_universe', {}).get('candidate_item_count')
            or replay.get('input_universe', {}).get('candidate_item_count') != 211363):
        return False
    selected = replay.get('output', {}).get('selected_items')
    if not isinstance(selected, list):
        return False
    ids = [x.get('item_id') for x in selected if isinstance(x, dict)]
    if len(ids) != replay.get('output', {}).get('selected_count') or len(ids) != len(set(ids)):
        return False
    matches = [row for row in selected if row.get('item_id') == item_id]
    if len(matches) != 1 or item_id not in SELECTOR_IDS:
        return False
    row = matches[0]
    return (row.get('code') == sample.get('code')
            and row.get('page') == sample.get('page')
            and row.get('stage') == sample.get('stage')
            and row.get('component') == sample.get('component'))


def _author_identities(item=None, sample=None):
    authors = set()
    for value in ((sample or {}).get('actor_id'), (item or {}).get('actor_id'),
                  (item or {}).get('author_id'), (item or {}).get('created_by'),
                  (item or {}).get('created_by_id')):
        if isinstance(value, str) and value.strip():
            authors.add(value.strip())
    return authors


def _valid_review(root, pin, subject_hash, reviewer_id, authors, verdict='accepted'):
    review = _read_pinned(root, pin)
    if (not review or not isinstance(reviewer_id, str) or not reviewer_id.strip()
            or reviewer_id not in TRUSTED_REVIEWER_IDS or reviewer_id in authors):
        return False
    return (review.get('reviewer_id') == reviewer_id
            and isinstance(review.get('reviewed_at'), str)
            and re.fullmatch(r'20\d\d-\d\d-\d\d', review['reviewed_at']) is not None
            and review.get('verdict') == verdict
            and review.get('subject_sha256') == subject_hash)


def _visual_subject_sha(record):
    fields = ('item_id', 'version', 'sample_sha256', 'item_sha256', 'text_sha256',
              'positions_sha256', 'evidence_sha256', 'method', 'actor_type', 'actor_id',
              'literal_text_in_page', 'page', 'census_sha256', 'unit_sha256',
              'selection_disposition', 'selector_replay', 'manual_selection_rationale',
              'visual_census', 'visual_reviewer_id')
    claim = {key: record[key] for key in fields if key in record}
    return _canonical_sha({'claim': claim, 'visual_review': record.get('visual_review')})


def _valid_page_image_and_receipt(root, visual, page, code, component):
    image_pin = visual.get('page_image')
    if not isinstance(image_pin, dict) or set(image_pin) != {'path', 'sha256'}:
        return False
    path, digest = image_pin.get('path'), image_pin.get('sha256')
    if not isinstance(path, str) or Path(path).is_absolute() or not _sha(digest):
        return False
    image_path = (root / path).resolve()
    if not image_path.is_relative_to(root) or not image_path.is_file():
        return False
    if hashlib.sha256(image_path.read_bytes()).hexdigest() != digest:
        return False
    receipt = _read_pinned(root, visual.get('render_receipt'))
    return bool(receipt and receipt.get('manifest_sha256') == MANIFEST_SHA256
                and receipt.get('source_pdf_sha256') == SOURCE_PDF_SHA256
                and receipt.get('page') == page and receipt.get('image_sha256') == digest
                and receipt.get('code') == code and receipt.get('component') == component)


def make_se_em_sample_reviewers(root, manifest_sha256, scoped_alias_reviewer=None):
    """Return source-level position and visual-transcription proof validators."""
    root = Path(root).resolve()
    if manifest_sha256 != MANIFEST_SHA256:
        return (lambda *_: False), (lambda *_: False), (lambda *_: False)
    path = root / ATTESTATION_PATH
    data = None
    if path.is_file():
        raw = path.read_bytes()
        actual_sha256 = hashlib.sha256(raw).hexdigest()
        if not _sha(ATTESTATION_SHA256) or actual_sha256 != ATTESTATION_SHA256:
            return (lambda *_: False), (lambda *_: False), (lambda *_: False)
        try:
            data = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            data = None
    if (not isinstance(data, dict) or data.get('schema') != 'curriculos/se-em-source-sample-attestations/1'
            or data.get('candidate', {}).get('manifest_sha256') != MANIFEST_SHA256
            or data.get('candidate', {}).get('source_id') != SOURCE_ID
            or data.get('candidate', {}).get('source_pdf_sha256') != SOURCE_PDF_SHA256
            or data.get('kind') != 'source_level_attestation_records_not_publication_samples'):
        return (lambda *_: False), (lambda *_: False), (lambda *_: False)

    records = data.get('records')
    by_id = {}
    if not isinstance(records, list):
        return (lambda *_: False), (lambda *_: False), (lambda *_: False)
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get('item_id'), str) or record['item_id'] in by_id:
            return (lambda *_: False), (lambda *_: False), (lambda *_: False)
        by_id[record['item_id']] = record

    def resolved_census_scope(item, source, sample):
        stage, component = sample.get('stage'), sample.get('component')
        if scoped_alias_reviewer is not None:
            resolved = scoped_alias_reviewer(item, source)
            if (isinstance(resolved, (tuple, list)) and len(resolved) == 2
                    and resolved[0] == stage and isinstance(resolved[1], str)
                    and resolved[1].strip()):
                return resolved[0], resolved[1]
        return stage, component

    def common(item, source, sample, record):
        if (not _sample_scope_matches(item, source, sample)
                or record.get('sample_sha256') != _canonical_sha(sample)
                or record.get('item_sha256') != _canonical_sha(item)
                or record.get('text_sha256') != hashlib.sha256(item.get('text', '').encode('utf-8')).hexdigest()
                or record.get('positions_sha256') != _canonical_sha(item.get('positions'))
                or record.get('evidence_sha256') != _canonical_sha(item.get('evidence'))
                or record.get('method') != sample.get('method')
                or record.get('actor_type') != sample.get('actor_type')
                or record.get('actor_id') != sample.get('actor_id')
                or record.get('literal_text_in_page') is not sample.get('literal_text_in_page')
                or record.get('page') != sample.get('page')):
            return False
        census_scope = resolved_census_scope(item, source, sample)
        census, unit = _current_census(source, census_scope[0], census_scope[1], item)
        return bool(census and unit
                    and record.get('census_sha256') == _canonical_sha(census)
                    and record.get('unit_sha256') == _canonical_sha(unit)
                    and unit.get('expected_learning_count') == len(unit.get('item_ids', []))
                    and len(unit.get('item_ids', [])) == len(set(unit.get('item_ids', [])))
                    and type(unit.get('page_start')) is int and type(unit.get('page_end')) is int
                    and unit['page_start'] <= sample['page'] <= unit['page_end'])

    def position(item, source, sample):
        record = by_id.get(item.get('id'))
        if not isinstance(record, dict) or record.get('version') != 'source-census-position-visual/1':
            return False
        if not common(item, source, sample, record):
            return False
        disposition = record.get('selection_disposition')
        if disposition == 'selected_current_replay':
            if (item['id'] not in MANUAL_REPLAY_IDS | TRANSCRIPTION_IDS
                    or not _validate_selector(root, record, sample)):
                return False
        elif disposition == 'supplemental_manual_not_for_stratum_coverage':
            if item['id'] != SUPPLEMENTAL_MANUAL_ID or record.get('manual_selection_rationale') is not None:
                return False
        else:
            return False
        visual = record.get('visual_review')
        subject = record.get('visual_subject_sha256')
        return (_sha(subject) and subject == _visual_subject_sha(record) and isinstance(visual, dict)
                and _valid_review(root, record.get('visual_review_pin'), subject,
                                  record.get('visual_reviewer_id'), _author_identities(item, sample))
                and visual.get('manifest_sha256') == MANIFEST_SHA256
                and visual.get('source_pdf_sha256') == SOURCE_PDF_SHA256
                and visual.get('page') == sample['page']
                and visual.get('code') == sample.get('code')
                and visual.get('component') == sample.get('component')
                and isinstance(visual.get('locator'), dict)
                and isinstance(visual['locator'].get('region'), str)
                and visual['locator'].get('page_image_sha256') == visual.get('page_image', {}).get('sha256')
                and _valid_page_image_and_receipt(root, visual, sample['page'], sample.get('code'),
                                                  sample.get('component')))

    def selected_for_coverage(item, source, sample):
        record = by_id.get(item.get('id'))
        return bool(isinstance(record, dict) and record.get('selection_disposition') == 'selected_current_replay'
                    and position(item, source, sample))

    def transcription(item, source, sample):
        record = by_id.get(item.get('id'))
        if (item.get('id') not in TRANSCRIPTION_IDS or sample.get('literal_text_in_page') is not False
                or sample.get('text_sha256') != hashlib.sha256(item.get('text', '').encode('utf-8')).hexdigest()
                or not isinstance(record, dict) or record.get('transcription', {}).get('version') != 'source-visual-transcription/1'
                or not common(item, source, sample, record)):
            return False
        proof = record['transcription']
        census_scope = resolved_census_scope(item, source, sample)
        occurrence = _visual_occurrence(root, item, sample, record, census_scope[1])
        proposal = _read_pinned(root, proof.get('proposal'))
        proposal_review_pin = proof.get('independent_item_review', {}).get('pin')
        proposal_review = _read_pinned(root, proposal_review_pin)
        if (proof.get('text_sha256') != sample.get('text_sha256')
                or proof.get('item_sha256') != _canonical_sha(item)
                or proof.get('evidence_sha256') != _canonical_sha(item.get('evidence'))
                or not occurrence or proof.get('visual_occurrence_sha256') != _canonical_sha(occurrence)
                or proof.get('proposal_sha256') != proof.get('proposal', {}).get('sha256')
                or not proposal or proposal.get('candidate_manifest_sha256') != MANIFEST_SHA256
                or proposal.get('source_pdf_sha256') != SOURCE_PDF_SHA256
                or proof.get('proposal_item_sha256') != _canonical_sha(item)
                or proof.get('independent_item_review', {}).get('postimage_item_sha256') != _canonical_sha(item)
                or not _valid_review(root, proposal_review_pin, proof.get('proposal_sha256'),
                                     proof.get('independent_item_review', {}).get('reviewer_id'),
                                     _author_identities(item, sample))
                or proposal_review is None
                or proposal_review.get('item_id') != item.get('id')
                or proposal_review.get('postimage_item_sha256') != _canonical_sha(item)
                or proposal_review.get('proposal_sha256') != proof.get('proposal_sha256')):
            return False
        if item.get('id') == 'ca:se-curriculo-em:0f56ca960e3c69b8d1c9':
            reconciliation = proof.get('superseded_census_transcription')
            old_pin = reconciliation.get('old_report') if isinstance(reconciliation, dict) else None
            visual_pin = reconciliation.get('visual_review') if isinstance(reconciliation, dict) else None
            old_report = _read_pinned(root, old_pin)
            visual_review = _read_pinned(root, visual_pin)
            old_rows = ([row for row in old_report.get('occurrences', []) if isinstance(row, dict)
                         and row.get('occurrence_key') == '79|EM13LP40|table:0/row:0/cell:1']
                        if old_report else [])
            old_body_sha = (old_rows[0].get('source', {}).get('body_sha256_utf8')
                            if len(old_rows) == 1 else None)
            visual_current_sha = (occurrence.get('current_candidate', {}).get('text_sha256')
                                  if occurrence else None)
            if (not isinstance(reconciliation, dict)
                    or old_pin != {'path': OLD_LP_CENSUS_PATH, 'sha256': OLD_LP_CENSUS_SHA256}
                    or visual_pin != {'path': LP40_RECONCILIATION_PATH, 'sha256': LP40_RECONCILIATION_SHA256}
                    or not visual_review
                    or visual_review.get('schema') != 'curriculos/se-lp40-p79-transcription-review/1'
                    or visual_review.get('candidate', {}).get('manifest_sha256') != MANIFEST_SHA256
                    or visual_review.get('scope', {}).get('item_id') != item.get('id')
                    or visual_review.get('scope', {}).get('physical_page') != sample.get('page')
                    or visual_review.get('scope', {}).get('code') != item.get('code')
                    or visual_review.get('decision', {}).get('printed_punctuation_status') != 'resolved_by_existing_independent_visual_evidence'
                    or visual_review.get('decision', {}).get('current_body_equality', {}).get('sha256_utf8') != visual_current_sha
                    or reconciliation.get('reconciliation_review_sha256') != LP40_RECONCILIATION_SHA256
                    or not old_report or old_report.get('schema') != 'curriculos/se-source-census-lgg-lp-mat-luna/1'
                    or old_report.get('scope', {}).get('source_id') != SOURCE_ID
                    or old_report.get('scope', {}).get('source_pdf_sha256') != SOURCE_PDF_SHA256
                    or len(old_rows) != 1 or old_body_sha != OLD_P79_BODY_SHA256
                    or reconciliation.get('old_report_sha256') != OLD_LP_CENSUS_SHA256
                    or reconciliation.get('visual_report_sha256') != LP40_RECONCILIATION_SHA256
                    or reconciliation.get('status') != 'superseded_by_current_visual_occurrence'
                    or reconciliation.get('superseded_old_text_sha256') != old_body_sha
                    or reconciliation.get('current_visual_text_sha256') != visual_current_sha
                    or visual_current_sha != sample.get('text_sha256')):
                return False
        return True

    return position, transcription, selected_for_coverage

