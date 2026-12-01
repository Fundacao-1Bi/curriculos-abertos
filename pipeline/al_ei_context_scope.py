"""Prepare AL p.83 context blocks without retiring or publishing any record.

The caller must authenticate completeness of the source scope, samples and
global ID inventory under QaExecutor. This module does not read files, emit a
receipt, prove a documentary decision, or make the proposed links navigable.
"""
from __future__ import annotations

import copy
import hashlib
import json

BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
DRAFT_SHA = '033257afe4a54bd6eed580e1580695e08fa344214fbcb5f364909630fe5bf9ee'
PDF_SHA = '2725a4d1ec2f423bbc8770d41316dee27047bd61797324fc881e1025cbd2ec11'
SOURCE = 'al-recal-ei-2019'
AGGREGATE = 'ca:al-recal-ei-2019:4481ec5f003837ed8418'
SECTION = 'ca:al-recal-ei-2019:dfef8467ce1aff8b7523'
AGGREGATE_SHA = '4167879432d2de243b94f3fb972442fbaffe1fdc9dc3526f3de81cbc54e7bfa5'
SECTION_SHA = '233b610b69e8e15b264675f692e54f020028ba55e71ad54b1a16da42ae4a89ae'
OBJECTIVES = ('ca:al-recal-ei-2019:e72574c3b61bf7bdd410',
              'ca:al-recal-ei-2019:083500426c83d1b3a734',
              'ca:al-recal-ei-2019:383fbe0bc45361281258')


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def prepare_al_ei_context(scope, draft_bytes, global_item_ids):
    """Append three pinned contexts; preserve all supplied records and samples.

    Source scope and IDs are *claims by the caller*, not an authentication
    mechanism. Context links remain documentary proposals, not hierarchy.
    """
    if not isinstance(draft_bytes, bytes) or _sha(draft_bytes) != DRAFT_SHA:
        raise ValueError('untrusted context draft')
    draft = json.loads(draft_bytes)
    if (not isinstance(draft, dict) or draft.get('schema') != 'al-ei-p83-schema-context-delta-v1'
            or draft.get('status') != 'draft_not_ingestible' or draft.get('base_manifest_sha256') != BASE_SHA
            or draft.get('preserve_ids') != [SECTION, AGGREGATE, *OBJECTIVES]):
        raise ValueError('invalid context draft identity')
    if not isinstance(scope, dict) or scope.get('base_manifest_sha256') != BASE_SHA or scope.get('target_source_ids') != [SOURCE]:
        raise ValueError('base or target scope mismatch')
    if not isinstance(global_item_ids, set) or any(not isinstance(i, str) or not i for i in global_item_ids):
        raise ValueError('global identity inventory required')
    sources, items, relations, samples = (scope.get(key) for key in ('sources', 'items', 'relations', 'samples'))
    if not all(isinstance(value, list) for value in (sources, items, relations, samples)) or 'verification' in scope:
        raise ValueError('explicit source scope and samples required')
    source_map = {s['id']: s for s in sources if isinstance(s, dict) and isinstance(s.get('id'), str)}
    context = scope.get('context_source_ids')
    if (len(source_map) != len(sources) or not isinstance(context, list) or not context
            or any(not isinstance(c, str) or not c for c in context) or len(set(context)) != len(context)
            or set(source_map) != set(context) | {SOURCE}
            or source_map.get(SOURCE, {}).get('sha256') != PDF_SHA or source_map[SOURCE].get('uf') != 'AL'
            or any(source_map.get(c, {}).get('uf') != 'BR' for c in context)):
        raise ValueError('source identity or context mismatch')
    if any(not isinstance(row, dict) or row.get('source_id') not in source_map
           or row.get('uf') != ('AL' if row.get('source_id') == SOURCE else 'BR') for row in items):
        raise ValueError('item source scope mismatch')
    ids = [row.get('id') for row in items]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids) or not set(ids) <= global_item_ids:
        raise ValueError('invalid scoped identities')
    by_id = {row['id']: row for row in items}
    if any(i not in by_id or by_id[i].get('source_id') != SOURCE for i in [SECTION, AGGREGATE, *OBJECTIVES]):
        raise ValueError('preserved record missing')
    if (_sha(_canonical(by_id[SECTION])) != SECTION_SHA
            or _sha(_canonical(by_id[AGGREGATE])) != AGGREGATE_SHA):
        raise ValueError('preserved record preimage mismatch')
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError('invalid sample')
        item = by_id.get(sample.get('item_id'))
        source = source_map.get(sample.get('source_id'))
        positions = item.get('positions') if isinstance(item, dict) else None
        evidence = item.get('evidence') if isinstance(item, dict) else None
        if (not item or not source or item.get('source_id') != sample.get('source_id')
                or item.get('uf') != sample.get('uf') or item.get('code') != sample.get('code')
                or source.get('sha256') != sample.get('artifact_sha256')
                or not isinstance(sample.get('page'), int) or isinstance(sample.get('page'), bool) or sample['page'] < 1
                or not isinstance(evidence, list) or not any(isinstance(e, dict)
                    and e.get('source_id') == sample['source_id'] and e.get('page') == sample['page'] for e in evidence)
                or not isinstance(positions, list) or not any(isinstance(p, dict)
                    and p.get('stage') == sample.get('stage')
                    and (p.get('component') or p.get('area') or None) == sample.get('component') for p in positions)):
            raise ValueError('sample binding mismatch')
        if sample.get('text_sha256') is not None and (not isinstance(item.get('text'), str)
                or sample['text_sha256'] != _sha(item['text'].encode())):
            raise ValueError('sample text hash mismatch')
    changes = draft.get('new_context_items')
    if not isinstance(changes, list) or len(changes) != 3:
        raise ValueError('expected three context blocks')
    new_items = []
    for expected, change in zip(OBJECTIVES, changes):
        if not isinstance(change, dict) or not isinstance(change.get('postimage'), dict):
            raise ValueError('invalid context postimage')
        item, target = change['postimage'], by_id[expected]
        if (target.get('id') != expected or target.get('kind') != 'objetivo_aprendizagem'
                or _sha(_canonical(target)) != change.get('objective_sha256')
                or item.get('id') != change.get('id') or _sha(_canonical(item)) != change.get('postimage_sha256')
                or item.get('context_for_item_id') != expected or item.get('context_for_code') != target.get('code')
                or item.get('source_id') != SOURCE or item.get('uf') != 'AL'
                or item.get('curriculum_id') != target.get('curriculum_id') or item.get('kind') != 'secao_normativa'
                or item.get('parent_id') is not None or item.get('positions') != target.get('positions')
                or item.get('preserved_section_id') != SECTION or item.get('aggregate_preimage_id') != AGGREGATE
                or not isinstance(item.get('text'), str) or not item['text'].strip()
                or not isinstance(item.get('evidence'), list) or len(item['evidence']) != 1
                or item['evidence'][0].get('source_id') != SOURCE or item['evidence'][0].get('page') != 83
                or item['evidence'][0].get('excerpt') != item['text']):
            raise ValueError('context binding or postimage mismatch')
        if not isinstance(item['id'], str) or not item['id'] or item['id'] in global_item_ids:
            raise ValueError('new context identity collision')
        new_items.append(item)
    if len({row['id'] for row in new_items}) != 3:
        raise ValueError('duplicate context identity')
    relation_ids = set()
    for relation in relations:
        if not isinstance(relation, dict) or not isinstance(relation.get('id'), str) or not relation['id'] or relation['id'] in relation_ids:
            raise ValueError('invalid relation identity')
        relation_ids.add(relation['id'])
        members = relation.get('members')
        if (not isinstance(members, list) or not members
                or any(not isinstance(m, dict) or m.get('item_id') not in by_id for m in members)):
            raise ValueError('relation member outside supplied scope')
    result = copy.deepcopy(scope)
    result['items'].extend(copy.deepcopy(new_items))
    return {'kind': 'al-ei-context-scope-draft-not-receipt', 'scope': result,
            'limitations': ['Supplied scopes, samples and inventory require authentication and completeness.',
                            'No retirement, sample approval, hierarchy or reader behavior is established.',
                            'Schema, documentary review, integration and successor remain pending.']}
