"""Pure, fail-closed preparation of SP position-evidence proposals.

This module neither reviews documentary truth nor writes a candidate. A caller
must authenticate the base and the proposal bytes, independently review the
proposed evidence, and coordinate any subsequent materialization.
"""
import copy
import hashlib
import json
from decimal import Decimal


def _canonical(value):
    # Match the composer and preserve decimal values when the caller parses
    # source JSON with parse_float=Decimal; never coerce booleans to numbers.
    if value is None: return b'null'
    if type(value) is bool: return b'true' if value else b'false'
    if type(value) is int: return str(value).encode()
    if isinstance(value, Decimal):
        if not value.is_finite() or abs(value.as_tuple().exponent) > 10000 or (value and abs(value.adjusted()) > 10000):
            raise ValueError('Invalid decimal')
        return format(value, 'f').encode()
    if isinstance(value, str): return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()
    if isinstance(value, list): return b'[' + b','.join(_canonical(v) for v in value) + b']'
    if isinstance(value, dict) and all(isinstance(k, str) for k in value):
        return b'{' + b','.join(_canonical(k) + b':' + _canonical(value[k]) for k in sorted(value)) + b'}'
    raise ValueError('Input must be exact JSON parsed with Decimal')


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare_ei_position_patches(delta, source_items, *, manifest_sha256, source_sha256):
    if (not isinstance(delta, dict) or delta.get('manifest_sha256') != manifest_sha256
            or delta.get('source_sha256') != source_sha256 or not isinstance(delta.get('items'), list)
            or not delta['items']):
        raise ValueError('Position proposal base or source mismatch')
    by_id = {}
    for item in source_items:
        ident = item.get('id')
        if not ident or ident in by_id:
            raise ValueError('Duplicate or invalid source item')
        by_id[ident] = item
    patches, seen = [], set()
    for row in delta['items']:
        ident = row.get('item_id')
        item = by_id.get(ident)
        pin = row.get('preimage')
        if not ident or ident in seen or not item or not isinstance(pin, dict):
            raise ValueError('Missing or duplicate proposal item')
        seen.add(ident)
        if (item.get('source_id') != 'sp-curriculo-eief-isbn' or item.get('code') != row.get('code')
                or _canonical(item) != _canonical(pin.get('item'))
                or _sha(_canonical(item)) != pin.get('canonical_item_sha256')
                or _canonical(item.get('positions')) != _canonical(row.get('current_positions'))
                or _sha(_canonical(item.get('positions'))) != row.get('positions_preimage_sha256')):
            raise ValueError('Position proposal preimage mismatch')
        before, after = item['positions'], row.get('proposed_positions')
        if not isinstance(after, list) or len(before) != len(after):
            raise ValueError('Position proposal changes position count')
        for old, new in zip(before, after):
            if not isinstance(old, dict) or not isinstance(new, dict):
                raise ValueError('Invalid position')
            without_evidence = lambda x: {k: v for k, v in x.items() if k != 'position_evidence'}
            old_evidence, new_evidence = old.get('position_evidence', []), new.get('position_evidence', [])
            if (_canonical(without_evidence(old)) != _canonical(without_evidence(new))
                    or not isinstance(old_evidence, list) or not isinstance(new_evidence, list)
                    or _canonical(new_evidence[:len(old_evidence)]) != _canonical(old_evidence)
                    or len(new_evidence) <= len(old_evidence)):
                raise ValueError('Position proposal must only append evidence')
            seen_evidence = {_canonical(evidence) for evidence in old_evidence}
            for evidence in new_evidence[len(old_evidence):]:
                if (not isinstance(evidence, dict) or evidence.get('source_id') != item['source_id']
                        or type(evidence.get('page')) is not int or evidence['page'] < 1
                        or not isinstance(evidence.get('excerpt'), str) or not evidence['excerpt'].strip()):
                    raise ValueError('Appended position evidence is not source/page anchored')
                encoded = _canonical(evidence)
                if encoded in seen_evidence:
                    raise ValueError('Appended position evidence is duplicated')
                seen_evidence.add(encoded)
        proposed = copy.deepcopy(item)
        proposed['positions'] = copy.deepcopy(after)
        patches.append({'item_id': ident, 'preimage_sha256': pin['canonical_item_sha256'],
                        'postimage_sha256': _sha(_canonical(proposed)), 'item': proposed})
    return patches
