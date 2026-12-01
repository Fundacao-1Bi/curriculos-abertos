"""Combine reviewed PE EI drafts in memory; this is not a receipt producer.

The caller MUST authenticate the complete immutable base and its global item
inventory, all affected relations, source and national context under the QA
executor. Passing sets and lists here is not evidence of their completeness.
No I/O, SQL, publication or acceptance happens in this module.
"""
from __future__ import annotations

import copy
import json
from collections import Counter

from pe_ei_position_update import BASE, BASE_SHA, SOURCE, apply_position_delta, canonical, sha
from pe_ei_receipt_scope import BINDING_SHA, DELTA_SHA, PDF_SHA, bind_drafts

DRAFT_SHA = 'e0c48ea9eb55e8881948e6f9d81ab6c10214c10ee609796c37bc6f6eb5d5d7f9'
SAMPLE_ID = 'ca:pe-curriculo-ei:section:objective-ei02ts02pe'
EXPECTED_KINDS = Counter({'objetivo_aprendizagem': 44, 'campo_experiencia': 12,
                          'grupo_etario': 3, 'organizador_curricular': 1})


def combine_pe_ei(scope, proposal_bytes, binding_bytes, hierarchy_bytes, global_item_ids):
    """Return a draft only; global_item_ids must come from a complete verified scan.

    Existing affected relations and national context remain byte-value identical.
    New PE objectives do not imply new national relations or approved samples.
    """
    if not isinstance(binding_bytes, bytes) or sha(binding_bytes) != BINDING_SHA:
        raise ValueError('untrusted sample binding')
    binding = json.loads(binding_bytes)
    if not isinstance(hierarchy_bytes, bytes) or sha(hierarchy_bytes) != DRAFT_SHA:
        raise ValueError('untrusted hierarchy draft')
    draft = json.loads(hierarchy_bytes)
    if (draft.get('status') != 'draft_not_ingestible' or draft.get('publication') != BASE
            or draft.get('source_id') != SOURCE or draft.get('pins', {}).get('manifest') != BASE_SHA
            or draft.get('pins', {}).get('pdf') != PDF_SHA or draft.get('sample_15th_stratum_item_id') != SAMPLE_ID):
        raise ValueError('hierarchy identity mismatch')
    if not isinstance(scope, dict) or scope.get('base_manifest_sha256') != BASE_SHA:
        raise ValueError('base scope mismatch')
    if not isinstance(global_item_ids, set) or any(not isinstance(x, str) or not x for x in global_item_ids):
        raise ValueError('global identity inventory required')
    base, scoped = scope.get('base_target_items'), scope.get('items')
    if not isinstance(base, list) or len(base) != 187 or not isinstance(scoped, list):
        raise ValueError('target scope incomplete')
    if not isinstance(scope.get('relations'), list) or not isinstance(scope.get('sources'), list):
        raise ValueError('source or relation scope missing')
    if not isinstance(scope.get('context_source_ids'), list) or scope.get('target_source_ids') != [SOURCE]:
        raise ValueError('source scope mismatch')
    source_by_id = {s.get('id'): s for s in scope['sources'] if isinstance(s, dict) and isinstance(s.get('id'), str)}
    if len(source_by_id) != len(scope['sources']):
        raise ValueError('duplicate or invalid sources')
    sources = [s for s in scope['sources'] if isinstance(s, dict) and s.get('id') == SOURCE]
    if len(sources) != 1 or sources[0].get('sha256') != PDF_SHA or sources[0].get('uf') != 'PE':
        raise ValueError('target source mismatch')
    updated = apply_position_delta(base, proposal_bytes, expected_sha256=DELTA_SHA,
                                   base_id=BASE, base_sha256=BASE_SHA)
    target = [i for i in scoped if isinstance(i, dict) and i.get('source_id') == SOURCE]
    if canonical(target) != canonical(updated):
        raise ValueError('position update differs from scoped target')
    base_ids = [i.get('id') for i in scoped if isinstance(i, dict)]
    if len(base_ids) != len(scoped) or len(set(base_ids)) != len(base_ids) or not set(base_ids) <= global_item_ids:
        raise ValueError('scoped identities inconsistent with global inventory')
    context_ids = set(scope['context_source_ids'])
    if (not context_ids or len(context_ids) != len(scope['context_source_ids'])
            or set(source_by_id) != context_ids | {SOURCE}
            or any(source_by_id.get(sid, {}).get('uf') != 'BR' for sid in context_ids)
            or any(i.get('source_id') not in context_ids | {SOURCE}
                   or i.get('uf') != ('PE' if i.get('source_id') == SOURCE else 'BR') for i in scoped)):
        raise ValueError('unexpected scoped source')
    relation_ids = set(); scoped_ids = set(base_ids); target_ids = {i['id'] for i in target}
    for relation in scope['relations']:
        if not isinstance(relation, dict) or not isinstance(relation.get('id'), str) or not relation['id'] or relation['id'] in relation_ids:
            raise ValueError('invalid relation identity')
        relation_ids.add(relation['id'])
        members = relation.get('members')
        if (not isinstance(members, list) or not members
                or any(not isinstance(m, dict) or m.get('item_id') not in scoped_ids for m in members)
                or not any(m.get('item_id') in target_ids for m in members)):
            raise ValueError('invalid relation members')
    drafts14 = bind_drafts(binding, updated, sources[0])
    rows = draft.get('items')
    if not isinstance(rows, list) or len(rows) != 60:
        raise ValueError('hierarchy count mismatch')
    additions = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('postimage'), dict):
            raise ValueError('invalid hierarchy row')
        item = row['postimage']
        if (item.get('id') != row.get('item_id') or item.get('id') in global_item_ids
                or item.get('source_id') != SOURCE or item.get('uf') != 'PE'
                or sha(canonical(item)) != row.get('postimage_sha256')):
            raise ValueError('hierarchy postimage invalid or colliding')
        if row.get('role') != ('missing_objective' if item.get('kind') == 'objetivo_aprendizagem' else 'required_ancestor'):
            raise ValueError('hierarchy role mismatch')
        additions.append(copy.deepcopy(item))
    added = {item['id']: item for item in additions}
    if len(added) != 60 or Counter(i.get('kind') for i in additions) != EXPECTED_KINDS:
        raise ValueError('duplicate or unexpected hierarchy kinds')
    parents = {'objetivo_aprendizagem': 'campo_experiencia', 'campo_experiencia': 'grupo_etario',
               'grupo_etario': 'organizador_curricular'}
    for item in additions:
        kind, parent = item['kind'], item.get('parent_id')
        if kind in parents and (parent not in added or added[parent].get('kind') != parents[kind]):
            raise ValueError('hierarchy parent mismatch')
        if kind == 'organizador_curricular' and parent is not None:
            raise ValueError('organizer must be root')
    sample = added.get(SAMPLE_ID)
    if not sample or sample.get('code') != 'EI02TS02PE' or not isinstance(sample.get('text'), str):
        raise ValueError('fifteenth sample mismatch')
    expected_stratum = ('Traços, sons, cores e formas', 'Crianças bem pequenas (um ano e sete meses a três anos e onze meses)')
    sample_positions = sample.get('positions')
    if (not isinstance(sample_positions, list) or len(sample_positions) != 1 or not isinstance(sample_positions[0], dict)
            or sample_positions[0].get('stage') != 'EI'
            or (sample_positions[0].get('component'), sample_positions[0].get('age_group')) != expected_stratum):
        raise ValueError('fifteenth sample stratum mismatch')
    for other in drafts14:
        if any(isinstance(p, dict) and (p.get('component'), p.get('age_group')) == expected_stratum
               for p in other.get('positions', [])):
            raise ValueError('fifteenth sample stratum already present')
    evidence = sample.get('evidence')
    if not isinstance(evidence, list) or not any(isinstance(e, dict) and e.get('source_id') == SOURCE
            and e.get('page') == 97 and e.get('artifact_sha256') == PDF_SHA for e in evidence):
        raise ValueError('fifteenth sample locator mismatch')
    sample15 = {'item_id': SAMPLE_ID, 'source_id': SOURCE, 'uf': 'PE', 'stage': 'EI',
                'component': 'Traços, sons, cores e formas', 'code': sample['code'], 'page': 97,
                'artifact_sha256': PDF_SHA, 'text_sha256': sha(sample['text'].encode()),
                'positions': copy.deepcopy(sample['positions']), 'evidence': copy.deepcopy(evidence),
                'status': 'draft_unaccepted_requires_documentary_gate'}
    result = copy.deepcopy(scope)
    result['items'] = copy.deepcopy(scoped) + additions
    result['sample_drafts'] = drafts14 + [sample15]
    result['verification_scope'] = 'draft only; no receipt, approved sample, national relations or acceptance'
    return result
