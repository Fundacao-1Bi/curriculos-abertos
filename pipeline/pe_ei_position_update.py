"""Apply the reviewed PE EI position delta in memory, never write a receipt.

The caller must authenticate the base, the proposal hash and the complete input
collection. Unmatched objectives, relations and all unrelated fields are retained.
"""
from __future__ import annotations
import copy
import hashlib
import json

SOURCE = 'pe-curriculo-ei'
BASE = 'ca-update-eca79f490623fc39addc954989d5e83f'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()

def sha(value):
    return hashlib.sha256(value).hexdigest()

def apply_position_delta(items, proposal_bytes, *, expected_sha256, base_id, base_sha256):
    if not isinstance(proposal_bytes, bytes) or sha(proposal_bytes) != expected_sha256:
        raise ValueError('untrusted position proposal')
    proposal = json.loads(proposal_bytes)
    if (base_id != BASE or base_sha256 != BASE_SHA or proposal.get('publication') != BASE
        or proposal.get('pins', {}).get('manifest') != BASE_SHA or proposal.get('source_id') != SOURCE
        or proposal.get('kind') != 'source-level-position-delta-not-receipt'):
        raise ValueError('position proposal base or source mismatch')
    rows = proposal.get('patch')
    if not isinstance(rows, list) or type(proposal.get('count')) is not int or proposal['count'] != 71 or len(rows) != 71:
        raise ValueError('position proposal count mismatch')
    patches = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('item_id'), str) or not row['item_id'] or row['item_id'] in patches:
            raise ValueError('invalid or duplicate target')
        patches[row['item_id']] = row
    seen = set(); result = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get('id'), str) or item['id'] in seen:
            raise ValueError('invalid or duplicate item')
        seen.add(item['id']); row = patches.get(item['id']); new = copy.deepcopy(item)
        if row:
            if (item.get('source_id') != SOURCE or sha(canonical(item)) != row.get('preimage_sha256')
                or item.get('positions') != row.get('before_positions') or item.get('code') != row.get('code')
                or not isinstance(item.get('review_events'), list) or not isinstance(row.get('review_event'), dict)
                or not isinstance(row.get('after_positions'), list)):
                raise ValueError('position preimage mismatch')
            new['positions'] = copy.deepcopy(row['after_positions'])
            new['review_events'].append(copy.deepcopy(row['review_event']))
            if sha(canonical(new)) != row.get('postimage_sha256'):
                raise ValueError('position postimage mismatch')
        result.append(new)
    if not set(patches).issubset(seen):
        raise ValueError('missing target')
    return result
