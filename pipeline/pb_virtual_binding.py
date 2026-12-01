"""Pure local validation for the pending PB source delta, not a receipt."""
from __future__ import annotations
import hashlib
from json_exact_values import json_values_equal


def virtual_target(items, changes, new_id):
    if not isinstance(items, list) or not isinstance(changes, list):
        raise ValueError('Expected item and change lists')
    by_id = {}
    for item in items:
        ident = item.get('id') if isinstance(item, dict) else None
        if not isinstance(ident, str) or not ident or ident in by_id:
            raise ValueError('Missing or duplicate item ID')
        by_id[ident] = item
    patch = {}
    for item in changes:
        ident = item.get('id') if isinstance(item, dict) else None
        if not isinstance(ident, str) or not ident or ident in patch:
            raise ValueError('Missing or duplicate patch ID')
        if item.get('source_id') != 'pb-pcem':
            raise ValueError('Foreign source in patch')
        patch[ident] = item
    if new_id in by_id or new_id not in patch:
        raise ValueError('Added ID already exists or is absent')
    if any(ident not in by_id or by_id[ident].get('source_id') != 'pb-pcem'
           for ident in patch if ident != new_id):
        raise ValueError('Missing or foreign preimage')
    return {**by_id, **patch}


def inspect_hierarchy(items):
    """Detect local cycles and list unresolved external parent edges.

    Acyclicity is conditional on unresolved edges remaining external. Do not
    turn this result into proof about a later composed artifact.
    """
    missing = set()
    for ident, item in items.items():
        parent = item.get('parent_id')
        if parent is not None and (not isinstance(parent, str) or not parent):
            raise ValueError('Invalid parent')
        if parent and parent not in items:
            missing.add((ident, parent))
    done = set()
    for ident in items:
        current = ident
        seen = set()
        while current in items and current not in done:
            if current in seen:
                raise ValueError('Parent cycle')
            seen.add(current)
            current = items[current].get('parent_id')
        done.update(seen)
    return sorted(missing)


def bind_drafts(items, samples, expected_source_sha):
    """Bind drafts to virtual items while explicitly retaining draft status."""
    if not isinstance(samples, list):
        raise ValueError('Expected samples')
    ids, strata, result = set(), set(), []
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError('Malformed sample')
        ident = sample.get('item_id'); item = items.get(ident)
        stratum = sample.get('stratum')
        if not isinstance(stratum, dict):
            raise ValueError('Missing sample stratum')
        key = (stratum.get('year'), stratum.get('risk'))
        if type(key[0]) is not int or not isinstance(key[1], str):
            raise ValueError('Invalid sample stratum')
        if (not isinstance(ident, str) or ident in ids or key in strata
                or item is None or item.get('source_id') != 'pb-pcem'
                or sample.get('source_id') != 'pb-pcem'
                or item.get('uf') != 'PB' or sample.get('uf') != 'PB'
                or sample.get('stage') != 'EM' or sample.get('component') != 'Biologia'
                or sample.get('artifact_sha256') != expected_source_sha
                or sample.get('requires_successor_binding') is not True
                or sample.get('literal_text_in_page') is not False):
            raise ValueError('Sample identity or draft status mismatch')
        text = item.get('text')
        if not isinstance(text, str):
            raise ValueError('Sample text missing')
        digest = hashlib.sha256(text.encode()).hexdigest()
        if ('code' not in sample or 'code' not in item
                or type(sample.get('page')) is not int or sample['page'] < 1
                or not item.get('evidence') or not isinstance(item['evidence'][0], dict)
                or type(item['evidence'][0].get('page')) is not int or item['evidence'][0]['page'] < 1
                or sample.get('text') != text or sample.get('text_sha256') != digest
                or sample.get('code') != item.get('code')
                or not json_values_equal(sample.get('position'), item.get('positions'))
                or not json_values_equal(sample.get('evidence'), item.get('evidence'))
                or not item.get('evidence') or sample.get('page') != item['evidence'][0].get('page')):
            raise ValueError('Sample payload mismatch')
        positions = item.get('positions')
        if (not isinstance(positions, list) or len(positions) != 1
                or positions[0].get('stage') != 'EM' or positions[0].get('component') != 'Biologia'
                or not isinstance(positions[0].get('years'), list)
                or len(positions[0]['years']) != 1 or type(positions[0]['years'][0]) is not int
                or positions[0]['years'] != [key[0]]):
            raise ValueError('Sample stratum differs from position')
        ids.add(ident); strata.add(key)
        result.append({'item_id': ident, 'text_sha256': digest, 'page': sample['page'],
                       'year': key[0], 'risk': key[1], 'binding': 'virtual_only'})
    if strata != {(year, risk) for year in (1, 2, 3) for risk in ('first', 'last', 'cross_page')}:
        raise ValueError('Incomplete sample strata')
    return result
