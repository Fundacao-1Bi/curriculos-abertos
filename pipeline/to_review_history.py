"""Apply a verified TO-EI text delta while preserving immutable review history.

This is a pure source-level transform; it creates no receipt or publication.
The caller must independently verify the documentary proof and pin the input
publication and source before calling it. No OCR/review claim is inferred.
"""
from __future__ import annotations

import copy
import datetime
import hashlib
import math
from decimal import Decimal


def _sha(text):
    return hashlib.sha256(text.encode('utf8')).hexdigest()


def _equal(a, b):
    """Match JSONB-like numeric equality without treating booleans as numbers."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if isinstance(a, float) and not math.isfinite(a) or isinstance(b, float) and not math.isfinite(b):
            return False
        return Decimal(str(a)) == Decimal(str(b))
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return set(a) == set(b) and all(_equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b))
    return a == b


def _items(rows, source_id):
    out = {}
    if not isinstance(rows, list):
        raise ValueError('items must be lists')
    for row in rows:
        if not isinstance(row, dict) or row.get('source_id') != source_id or not isinstance(row.get('id'), str) or not row['id'] or row['id'] in out:
            raise ValueError('invalid, foreign or duplicate source item')
        if not isinstance(row.get('review_events'), list) or any(not isinstance(event, dict) for event in row['review_events']):
            raise ValueError('invalid review history')
        out[row['id']] = row
    return out


def _without_at(event):
    return {key: value for key, value in event.items() if key != 'at'}


def preserve_to_review_history(*, base_items, candidate_items, verified_proof, base_publication,
                               base_manifest_sha256, proof_sha256, corrected_at):
    """Return ordered source items retaining base review events and reviewed text.

    ``verified_proof`` must be the direct output of the independently executed
    source proof. A caller must bind its inputs and hash; this function checks
    the proof's IDs and text hashes again, but does not validate the PDF itself.
    Unknown semantic changes, dropped IDs, novel candidate review events and
    reapplication of this event are rejected rather than silently discarded.
    """
    import re
    if (not isinstance(base_publication, str) or not base_publication
            or not all(isinstance(x, str) and re.fullmatch(r'[0-9a-f]{64}', x) for x in (base_manifest_sha256, proof_sha256))):
        raise ValueError('invalid immutable pins')
    try:
        instant = datetime.datetime.fromisoformat(corrected_at.replace('Z', '+00:00'))
        if instant.tzinfo is None:
            raise ValueError('missing timezone')
    except (AttributeError, TypeError, ValueError) as error:
        raise ValueError('invalid correction time') from error
    if (not isinstance(verified_proof, dict) or verified_proof.get('source_id') != 'to-dct-ei'
            or verified_proof.get('publication') != base_publication
            or verified_proof.get('method') != 'reviewed-soft-hyphen-spans/1'):
        raise ValueError('proof does not bind source or base publication')
    proof_items = verified_proof.get('items')
    if not isinstance(proof_items, list):
        raise ValueError('proof items missing')
    approved = {}
    for row in proof_items:
        if not isinstance(row, dict) or not isinstance(row.get('item_id'), str) or row['item_id'] in approved:
            raise ValueError('duplicate or invalid proof item')
        if not all(isinstance(row.get(k), str) and re.fullmatch(r'[0-9a-f]{64}', row[k]) for k in ('before_sha256','proposed_sha256')):
            raise ValueError('proof text hash invalid')
        approved[row['item_id']] = row
    if len(approved) != verified_proof.get('verified_changes') or not approved:
        raise ValueError('proof coverage mismatch')
    base = _items(base_items, 'to-dct-ei'); candidate = _items(candidate_items, 'to-dct-ei')
    if set(base) != set(candidate) or not set(approved) <= set(base):
        raise ValueError('source item identity set changed')
    result = []; changed = 0
    for row in candidate_items:
        key = row['id']; previous = base[key]; proposal = candidate[key]
        before, after = previous.get('text'), proposal.get('text')
        if not isinstance(before, str) or not isinstance(after, str):
            raise ValueError('invalid item text')
        target = approved.get(key)
        if target:
            if (before == after or target.get('code') != previous.get('code')
                    or _sha(before) != target['before_sha256'] or _sha(after) != target['proposed_sha256']):
                raise ValueError('reviewed text or code mismatch')
            changed += 1
        elif before != after:
            raise ValueError('unapproved text change')
        left = {k:v for k,v in previous.items() if k not in ('text','review_events')}
        right = {k:v for k,v in proposal.items() if k not in ('text','review_events')}
        if not _equal(left, right):
            raise ValueError('non-text field changed')
        # A re-extraction may regenerate only timestamps, not a new review.
        old_events = [_without_at(x) for x in previous['review_events']]
        for event in proposal['review_events']:
            if not any(_equal(_without_at(event), old) for old in old_events):
                raise ValueError('candidate has an unreviewed new history event')
        output = copy.deepcopy(previous)
        if target:
            event = {'actor_type':'automated','actor_id':'curriculos-abertos:to-ei-soft-hyphen-review',
                     'method':'reviewed-soft-hyphen-spans/1','at':corrected_at,
                     'result':'canonical_text_corrected_with_original_evidence_preserved',
                     'base_publication':base_publication,'base_manifest_sha256':base_manifest_sha256,
                     'documentary_proof_sha256':proof_sha256,'before_text_sha256':target['before_sha256'],
                     'after_text_sha256':target['proposed_sha256']}
            if any(_equal(e, event) or (e.get('method') == event['method'] and
                       e.get('documentary_proof_sha256') == proof_sha256) for e in previous['review_events']):
                raise ValueError('correction event already present')
            output['text'] = after
            output['review_events'].append(event)
        result.append(output)
    if changed != len(approved):
        raise ValueError('proof coverage incomplete')
    return {'items':result,'changed_items':changed,'preserved_history_items':len(result),
            'added_review_events':changed,'source_id':'to-dct-ei','base_publication':base_publication,
            'base_manifest_sha256':base_manifest_sha256,'proof_sha256':proof_sha256}
