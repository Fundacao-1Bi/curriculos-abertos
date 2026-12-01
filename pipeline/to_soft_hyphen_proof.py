"""Verify a reviewed TO-EI soft-hyphen delta without changing the corpus.

The caller must pin every input through a separate trusted manifest/receipt. A
pass establishes exact source-bound transformations and independent agent
attestations; it does not install records or prove source or UF acceptance.
"""
from __future__ import annotations

import hashlib
import json
import re


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _unique(rows, key):
    result = {}
    for row in rows:
        name = key(row)
        if not isinstance(name, str) or not name or name in result:
            raise ValueError('missing or duplicate identity')
        result[name] = row
    return result


def _source_clips(pdf_bytes, queries):
    """Read original, source-pinned PDF cells; never infer lexical meaning."""
    import pymupdf
    clips = {}
    with pymupdf.open(stream=pdf_bytes, filetype='pdf') as pdf:
        for key, page_number, bbox, sort in queries:
            if type(page_number) is not int or not 1 <= page_number <= len(pdf):
                raise ValueError('invalid physical page')
            if not isinstance(bbox, list) or len(bbox) != 4:
                raise ValueError('missing cell bounds')
            rect = pymupdf.Rect(bbox)
            if rect.is_empty or not pdf[page_number - 1].rect.contains(rect):
                raise ValueError('cell bounds outside PDF page')
            clips[key] = pdf[page_number - 1].get_text('text', clip=rect, sort=sort)
    return clips


def verify_to_soft_hyphen_package(*, candidate_bytes, binding_bytes, receipt_bytes,
                                  denominator_bytes, source_sidecar_bytes, review_a_bytes,
                                  review_b_bytes, pdf_bytes, expected_hashes):
    """Check all source objectives and reviewed soft-hyphen boundaries.

    Hashes must be supplied externally. Every candidate must match ECA binding,
    the 93-code independent census, exact original cell and two distinct
    agent/human review attestations. Only U+00AD followed by a physical newline
    is removed; ordinary hyphens on either side remain intact.
    """
    blobs = {'candidate': candidate_bytes, 'binding': binding_bytes,
             'receipt': receipt_bytes, 'denominator': denominator_bytes,
             'source_sidecar': source_sidecar_bytes, 'review_a': review_a_bytes,
             'review_b': review_b_bytes, 'pdf': pdf_bytes}
    if not isinstance(expected_hashes, dict) or set(expected_hashes) != set(blobs):
        raise ValueError('explicit hash for every input required')
    for key, value in blobs.items():
        if (not isinstance(value, bytes) or not isinstance(expected_hashes[key], str)
                or not re.fullmatch(r'[0-9a-f]{64}', expected_hashes[key])
                or _sha(value) != expected_hashes[key]):
            raise ValueError('input checksum mismatch: ' + key)
    candidate, binding, receipt, denominator, sidecar, review_a, review_b = (
        json.loads(blobs[key]) for key in ('candidate', 'binding', 'receipt',
                    'denominator', 'source_sidecar', 'review_a', 'review_b'))
    source = candidate.get('source_id')
    if source != 'to-dct-ei' or candidate.get('status') != 'candidate_not_installed_all_boundaries_pending_lexical_review':
        raise ValueError('unrecognized proposal')
    if (candidate.get('artifact_sha256') != expected_hashes['pdf']
            or candidate.get('binding_sha256') != expected_hashes['binding']
            or candidate.get('receipt_sha256') != expected_hashes['receipt']
            or candidate.get('independent_denominator_sha256') != expected_hashes['denominator']
            or candidate.get('adapter_sha256') != expected_hashes['source_sidecar']
            or candidate.get('publication') != binding.get('publication')
            or candidate.get('manifest_sha256') != binding.get('pins', {}).get('manifest')
            or receipt.get('artifact_sha256') != expected_hashes['pdf']
            or denominator.get('artifact_sha256') != expected_hashes['pdf']
            or sidecar.get('artifact_sha256') != expected_hashes['pdf']
            or receipt.get('source_id') != source or sidecar.get('source_id') != source):
        raise ValueError('artifact binding mismatch')
    if (binding.get('source_id') != source or binding.get('receipt_missing_ids') != []
            or binding.get('receipt_extra_ids') != [] or binding.get('receipt_text_mismatches') != []):
        raise ValueError('ECA source binding incomplete')
    fields = binding.get('fields')
    if not isinstance(fields, list):
        raise ValueError('scope inventory missing')
    source_items = _unique([item for field in fields for item in field['items']], lambda row: row.get('id'))
    field_of = {item['id']: field['field'] for field in fields for item in field['items']}
    raw = _unique(sidecar.get('items', []), lambda row: row.get('key'))
    receipt_checks = _unique([item for part in receipt.get('parts', []) for item in part.get('item_checks', [])],
                             lambda row: row.get('item_id'))
    expected_codes = denominator.get('coded_objectives_by_field')
    cells = _unique([cell for cell in denominator.get('learning_cells', [])
                     if cell.get('role') == 'objective' and isinstance(cell.get('text'), str) and cell['text'].strip()],
                    lambda row: row.get('code_context'))
    if (not isinstance(expected_codes, dict) or denominator.get('expected', {}).get('coded_objectives_unique') != len(source_items)
            or len(source_items) != len(cells) or candidate.get('source_objectives') != len(source_items)):
        raise ValueError('independent objective denominator mismatch')
    expected_code_field = {}
    for field, codes in expected_codes.items():
        for code in codes:
            if code in expected_code_field:
                raise ValueError('duplicate source objective code')
            expected_code_field[code] = field
    actual_codes = [item.get('code') for item in source_items.values()]
    if (len(expected_code_field) != len(source_items) or set(expected_code_field) != set(cells)
            or len(set(actual_codes)) != len(actual_codes) or set(actual_codes) != set(expected_code_field)):
        raise ValueError('independent code census mismatch')
    proposals = _unique(candidate.get('entries', []), lambda row: row.get('item_id'))
    expected_changed = set()
    pattern = re.compile(r'\u00ad[\t ]*\r?\n[\t ]*')
    queries = []
    for item_id, item in source_items.items():
        if ':section:' not in item_id:
            raise ValueError('invalid objective id')
        original = raw.get(item_id.split(':section:', 1)[1]); code = item.get('code'); field = field_of[item_id]
        if not original or code not in cells or expected_code_field[code] != field:
            raise ValueError('source objective absent')
        before = original.get('text'); ev = item.get('evidence')
        if (not isinstance(before, str) or _sha(before.encode()) != item.get('text_sha256')
                or receipt_checks.get(item_id, {}).get('text_sha256') != item.get('text_sha256')
                or original.get('source_id') != source or original.get('code') != code
                or original.get('kind') != 'objetivo_aprendizagem'
                or not isinstance(ev, list) or len(ev) != 1 or ev[0].get('source_id') != source
                or not isinstance(item.get('positions'), list) or len(item['positions']) != 1
                or item['positions'][0].get('component') != field or item['positions'][0].get('stage') != 'EI'
                or cells[code].get('field') != field or cells[code].get('age_label') != item['positions'][0].get('age_label')
                or cells[code].get('page') != ev[0].get('page')):
            raise ValueError('objective source, position or receipt mismatch')
        if pattern.search(before):
            expected_changed.add(item_id)
        if before.count('\u00ad') != len(list(pattern.finditer(before))):
            raise ValueError('unhandled soft hyphen')
        queries.append((item_id, ev[0]['page'], ev[0]['bbox'], False))
        queries.append((item_id + '#sorted', ev[0]['page'], ev[0]['bbox'], True))
    if set(proposals) != expected_changed or candidate.get('changed_item_count') != len(expected_changed):
        raise ValueError('delta omits or adds an objective')
    clips = _source_clips(pdf_bytes, queries)
    for item_id, item in source_items.items():
        before = raw[item_id.split(':section:', 1)[1]]['text']
        if ' '.join(before.split()) not in ' '.join(clips[item_id].split()):
            raise ValueError('primary PDF cell differs')
    peers = [review_a, review_b]
    if (any(peer.get('result') != 'pass_with_limits' or peer.get('actor_type') not in ('automated', 'human')
            or not peer.get('actor_id') or peer.get('candidate_sha256') != expected_hashes['candidate']
            or peer.get('source_sha256') != expected_hashes['pdf'] for peer in peers)
            or review_a['actor_id'] == review_b['actor_id'] or review_b.get('unresolved') != []):
        raise ValueError('independent reviews missing')
    reviews = {}
    for index, peer in enumerate(peers):
        for entry in peer.get('items', []):
            key = entry.get('item_id')
            if key in reviews:
                raise ValueError('duplicate reviewed item')
            reviews[key] = (index, entry)
    if set(reviews) != set(proposals):
        raise ValueError('review coverage mismatch')
    results = []; boundary_total = 0
    for item_id, proposal in proposals.items():
        item = source_items[item_id]; original = raw[item_id.split(':section:', 1)[1]]; before = original['text']; field = field_of[item_id]
        peer_index, review = reviews[item_id]
        if any(proposal.get(k) != v for k, v in {
            'code': item['code'], 'field': field, 'page': item['evidence'][0]['page'],
            'age_label': item['positions'][0]['age_label'], 'before_text': before,
            'before_sha256': _sha(before.encode()), 'literal_evidence': item['evidence'],
            'positions': item['positions'], 'independent_cell_id': cells[item['code']]['cell_id'],
            'independent_cell_bbox': cells[item['code']]['bbox']}.items()):
            raise ValueError('proposal differs from source item')
        if any(review.get(k) != proposal.get(k) for k in ('code', 'field', 'page', 'before_sha256', 'proposed_sha256')):
            raise ValueError('review identity differs from proposal')
        if peer_index == 0:
            if review.get('source_bbox') != item['evidence'][0]['bbox'] or review.get('clip_sha256') != _sha(clips[item_id].encode()):
                raise ValueError('review source bounds or clip differ')
        elif review.get('pdf_cell_text_sha256') != _sha(clips[item_id + '#sorted'].encode()):
            raise ValueError('review source clip differs')
        changes = proposal.get('boundaries'); decisions = review.get('decisions')
        matches = list(pattern.finditer(before))
        if not isinstance(changes, list) or not isinstance(decisions, list) or len(changes) != len(matches) or len(decisions) != len(matches):
            raise ValueError('boundary count mismatch')
        chunks = []; previous = 0
        for change, decision, match in zip(changes, decisions, matches):
            left_match = re.search(r'[^\s]{1,50}$', before[:match.start()]); right_match = re.match(r'[^\s]{1,50}', before[match.end():])
            left = left_match.group() if left_match else ''; right = right_match.group() if right_match else ''
            if (not left or not right or change.get('start') != match.start() or change.get('end') != match.end()
                    or change.get('original') != match.group() or change.get('preceding_token') != left
                    or change.get('following_token') != right or change.get('proposed_replacement') != ''
                    or change.get('review_status') != 'pending_independent_lexical_review'):
                raise ValueError('unapproved boundary change')
            if peer_index == 0:
                accepted = (decision.get('start') == match.start() and decision.get('end') == match.end()
                    and decision.get('preceding_token') == left and decision.get('following_token') == right
                    and decision.get('decision') == 'remove_only_soft_hyphen_and_newline' and decision.get('result') == left + right)
            else:
                accepted = (decision.get('start') == match.start() and decision.get('left') == left
                    and decision.get('right') == right and decision.get('joined') == left + right
                    and decision.get('decision') == 'remove_soft_hyphen_and_linebreak'
                    and decision.get('lexical_hyphen_preserved') == (right.startswith('-') or '-' in left or '-' in right))
            if not accepted:
                raise ValueError('lexical review missing or differs')
            chunks.append(before[previous:match.start()]);previous = match.end();boundary_total += 1
        chunks.append(before[previous:]);after = ''.join(chunks)
        if proposal.get('proposed_text') != after or proposal.get('proposed_sha256') != _sha(after.encode()):
            raise ValueError('unlisted text change')
        results.append({'item_id': item_id, 'code': item['code'], 'before_sha256': _sha(before.encode()),
                        'proposed_sha256': _sha(after.encode()), 'verified_spans': len(matches)})
    if (candidate.get('proposed_boundary_count') != boundary_total or candidate.get('unmatched_soft_hyphen_item_ids') != []
            or candidate.get('changed_item_count') != len(results)):
        raise ValueError('proposal counts mismatch')
    return {'method': 'reviewed-soft-hyphen-spans/1', 'source_id': source,
            'publication': binding['publication'], 'verified_objectives': len(source_items),
            'verified_changes': len(results), 'verified_spans': boundary_total, 'items': results,
            'limitations': ['This checks only a source-level text delta; no data was installed or published.',
                            'Reviewer decisions are attributed to their recorded actors; agent review is not human review.',
                            'Context, relations, samples and source or national readiness require separate validation.']}
