"""Prepare RO EI reviewed source changes in memory; this is not a receipt.

The caller must authenticate and prove complete source/context items, relations,
and global IDs under the QA executor. Lists and sets passed here do not prove
their own completeness. This module never reads files or writes artifacts.
"""
from __future__ import annotations
import copy
import hashlib
import json

from ingest import make_item, normalize
from ro_ei_ordered_delta import MOVES, ADAPTER_CANON, BASE, canonical

SOURCE = 'ro-rcro-ei'
PDF_SHA = 'ab2d01a92bf251cd0f6177013a840543eb3ca837ede374f74b2c2d2f0abd355d'
RESULT_SHA = 'fb6279607de66a15701804b0a988ea67ccd57a729dd23aec327bddabd13676df'
NEW_KEY = 'manual-p65-ei02o07-3'
NEW = f'ca:{SOURCE}:section:{NEW_KEY}'
FOOTER = 'code-p74-17-1'
HEADING = 'campo-eo-idade-03'
MOVED = tuple(key for key, _, _ in MOVES[:-1])


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _contains(value, target):
    if isinstance(value, dict):
        return any(k == target or _contains(v, target) for k, v in value.items())
    if isinstance(value, list):
        return any(_contains(v, target) for v in value)
    return value == target


def prepare_ro_ei(scope, before, after, ordered_proposal_bytes, global_item_ids):
    """Apply only the source-order, heading, footer and new-item proposal.

    All complete inputs and the reviewed adapter result must be authenticated by
    the caller. The returned scope is a draft, without approval or publication.
    """
    if not isinstance(ordered_proposal_bytes, bytes) or _sha(ordered_proposal_bytes) != RESULT_SHA:
        raise ValueError('ordered proposal pin mismatch')
    proposal = json.loads(ordered_proposal_bytes)
    if canonical(before) != ADAPTER_CANON or canonical(after) != proposal.get('result_adapter_canonical_sha256'):
        raise ValueError('adapter identity mismatch')
    if (not isinstance(scope, dict) or scope.get('base_manifest_sha256') != BASE
            or set(scope) != {'base_manifest_sha256', 'target_source_ids', 'context_source_ids',
                              'sources', 'items', 'relations', 'samples'}):
        raise ValueError('base scope mismatch')
    sources, items, relations, samples = (scope.get(k) for k in ('sources', 'items', 'relations', 'samples'))
    if not all(isinstance(v, list) for v in (sources, items, relations, samples)) or 'verification' in scope:
        raise ValueError('scope lists required')
    bysource = {s.get('id'): s for s in sources if isinstance(s, dict) and isinstance(s.get('id'), str)}
    context = scope.get('context_source_ids')
    if (len(bysource) != len(sources) or bysource.get(SOURCE, {}).get('uf') != 'RO'
            or bysource[SOURCE].get('sha256') != PDF_SHA or scope.get('target_source_ids') != [SOURCE]
            or not isinstance(context, list) or not context or len(set(context)) != len(context)
            or set(bysource) != set(context) | {SOURCE} or any(bysource.get(s, {}).get('uf') != 'BR' for s in context)):
        raise ValueError('source scope mismatch')
    if (not isinstance(global_item_ids, set) or any(not isinstance(i, str) or not i for i in global_item_ids)
            or any(not isinstance(i, dict) or i.get('source_id') not in bysource
                   or i.get('uf') != ('RO' if i.get('source_id') == SOURCE else 'BR') for i in items)):
        raise ValueError('item scope mismatch')
    ids = [i.get('id') for i in items]
    if any(not isinstance(i, str) or not i for i in ids) or len(ids) != len(set(ids)) or not set(ids) <= global_item_ids or NEW in global_item_ids:
        raise ValueError('item identity inventory mismatch')
    old = {x.get('key'): x for x in before.get('items', [])}
    new = {x.get('key'): x for x in after.get('items', [])}
    if (len(old) != len(before['items']) or len(new) != len(after['items']) or len(old) != 773
            or set(new) != set(old) | {NEW_KEY}):
        raise ValueError('adapter item inventory mismatch')
    rows = {i['id']: i for i in items}
    ro_ids = {i['id'] for i in items if i['source_id'] == SOURCE}
    if ro_ids != {f'ca:{SOURCE}:section:{key}' for key in old}:
        raise ValueError('source item scope incomplete')
    for key, original in old.items():
        row = rows[f'ca:{SOURCE}:section:{key}']
        ev = copy.deepcopy(original['evidence'])
        ev[0]['locator'] = original['locator']
        parent = f'ca:{SOURCE}:section:{original["parent_key"]}' if original.get('parent_key') else None
        if (any(row.get(k) != original.get(k) for k in ('text', 'code', 'kind', 'positions', 'source_order'))
                or row.get('evidence') != ev or row.get('parent_id') != parent
                or row.get('normalized_text') != normalize(row['text'])):
            raise ValueError('source preimage mismatch: ' + key)
    changed_keys = set(MOVED) | {FOOTER, HEADING}
    for key in old:
        if key not in changed_keys and old[key] != new[key]:
            raise ValueError('unexpected adapter change')
    # Changed text has unknown relation semantics: do not silently carry a
    # relation that may refer to the contaminated text or truncated heading.
    relation_ids = set()
    for rel in relations:
        if not isinstance(rel, dict) or not isinstance(rel.get('id'), str) or rel['id'] in relation_ids:
            raise ValueError('invalid relation identity')
        relation_ids.add(rel['id'])
        members = rel.get('members')
        if (not isinstance(members, list) or not members or any(not isinstance(m, dict) or m.get('item_id') not in rows for m in members)
                or not any(rows[m['item_id']]['source_id'] == SOURCE for m in members)
                or any(_contains(rel, f'ca:{SOURCE}:section:{key}') for key in (FOOTER, HEADING))
                or _contains(rel, NEW)):
            raise ValueError('relation requires explicit review')
    changed_ids = {f'ca:{SOURCE}:section:{key}' for key in changed_keys}
    retained_samples, invalidated_samples = [], []
    for sample in samples:
        if (not isinstance(sample, dict) or not isinstance(sample.get('item_id'), str)
                or sample['item_id'] not in rows or sample.get('source_id') != rows[sample['item_id']]['source_id']):
            raise ValueError('sample scope mismatch')
        (invalidated_samples if sample['item_id'] in changed_ids else retained_samples).append(copy.deepcopy(sample))
    result = copy.deepcopy(scope)
    result['samples'] = retained_samples
    byid = {i['id']: i for i in result['items']}
    for key in changed_keys:
        row = byid[f'ca:{SOURCE}:section:{key}']
        update = new[key]
        if key in MOVED:
            expected = copy.deepcopy(old[key]); expected['source_order'] = update['source_order']
            if expected != update: raise ValueError('unexpected moved item change')
            row['source_order'] = update['source_order']
        else:
            row['text'] = update['text']
            row['normalized_text'] = normalize(update['text'])
            row['evidence'] = copy.deepcopy(update['evidence'])
            row['evidence'][0]['locator'] = update['locator']
        row.setdefault('review_events', []).append({'actor_type': 'automated', 'actor_id': 'codex:ro-ei-ordered-draft',
            'method': 'reviewed-p65-order-p74-footer-proposal', 'at': None, 'result': 'draft_pending_successor_review'})
    record = new[NEW_KEY]
    parent_id = f'ca:{SOURCE}:section:{record["parent_key"]}'
    parent = byid.get(parent_id)
    if (not parent or parent.get('kind') != 'grupo_etario' or parent.get('source_id') != SOURCE
            or parent.get('positions') != record['positions']):
        raise ValueError('new item parent mismatch')
    item = make_item(bysource[SOURCE], record['code'], record['text'], record['page'],
                     'document-specific-uncoded-adapter', record['locator'], quality='literal_text_and_explicit_context_checked')
    item.update({'id': NEW, 'kind': record['kind'], 'positions': copy.deepcopy(record['positions']),
                 'document_specific_adapter': True, 'structural_key': NEW_KEY, 'parent_id': parent_id,
                 'source_order': record['source_order'], 'source_context': copy.deepcopy(record['source_context']),
                 'evidence': copy.deepcopy(record['evidence']), 'technical_validation_status': record['technical_validation_status'],
                 'publication_status': 'source_attributed', 'code_search_form': ''.join(record['code'].split()),
                 'review_events': [{'actor_type': 'automated', 'actor_id': record['actor_id'],
                    'method': record['extraction_method'], 'at': None, 'result': 'draft_pending_successor_review'}]})
    item['evidence'][0]['locator'] = record['locator']
    item.pop('position_unknown_reason', None)
    result['items'].append(item)
    return {'kind': 'ro-ei-ordered-scope-draft-not-receipt', 'scope': result,
            'changed_item_ids': sorted(changed_ids | {NEW}), 'invalidated_samples': invalidated_samples,
            'limitations': ['Supplied scope, global IDs and adapter review require external authentication and completeness.',
                            'Samples of changed items are invalidated; retained anchors require independent revalidation.',
                            'Samples, hierarchy, relations, schema and successor remain unapproved.']}
