"""Prepare the reviewed DF split in memory; never produce or install a receipt.

The caller must authenticate a complete source scope, global identity inventory,
affected relations, and national context under the QA executor. Supplied lists
and sets do not demonstrate their own completeness or provenance.
"""
from __future__ import annotations

import copy
import hashlib
import json

BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
PDF_SHA = 'c87949b1e196a909301abeab92b816a8f8322675e3c79ea61749a71793ee2e4a'
DRAFT_SHA = '2a02d5807ef8609023b2d6b147b34e9ea55a57bd32a004481fbede16659d3669'
PLAN_SHA = '233dd1c6a1be47f6797a53c36d324e486849cf65c3e8bac3949f238be6254a6c'
BINDING_SHA = '10b2c6b2ebdc01670c308788245290791b7ced360eaf106ca1057ba7a0f88bc9'
SOURCE = 'df-cm-ei-2018'
OLD = 'ca:df-cm-ei-2018:ae98ad1d10b9dd8a5702'
NEW = 'ca:df-cm-ei-2018:b9b533e11dda3abfaafa'


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def _document(raw, digest):
    if not isinstance(raw, bytes) or sha(raw) != digest:
        raise ValueError('untrusted draft or sample plan')
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError('invalid document')
    return value


def _contains(value, target):
    if isinstance(value, dict):
        return any(k == target or _contains(v, target) for k, v in value.items())
    if isinstance(value, list):
        return any(_contains(v, target) for v in value)
    return value == target


def prepare_df_ei_split(scope, draft_bytes, sample_plan_bytes, binding_bytes, global_item_ids):
    """Apply an exact preimage to a complete supplied scope and keep relations.

    The output is *not* a receipt and proposed samples are not approvals.
    A relation mentioning the changed item must be adjudicated explicitly rather
    than silently inheriting a reference to one half of the original text.
    """
    draft = _document(draft_bytes, DRAFT_SHA)
    plan = _document(sample_plan_bytes, PLAN_SHA)
    binding = _document(binding_bytes, BINDING_SHA)
    if (draft.get('kind') != 'source-level-split-draft-not-receipt'
            or plan.get('kind') != 'sample-reanchoring-plan-not-receipt'
            or draft.get('source_id') != SOURCE or plan.get('source_id') != SOURCE
            or draft.get('base_manifest_sha256') != BASE_SHA or plan.get('base_manifest_sha256') != BASE_SHA
            or draft.get('source_pdf_sha256') != PDF_SHA or plan.get('source_pdf_sha256') != PDF_SHA
            or binding.get('manifest_sha256') != BASE_SHA or binding.get('source_sha256') != PDF_SHA
            or binding.get('source_id') != SOURCE
            or plan.get('status') != 'draft_not_accepted'):
        raise ValueError('draft identity mismatch')
    rows = binding.get('samples')
    if (not isinstance(rows, list) or len(rows) != 45
            or any(not isinstance(row, dict) or not isinstance(row.get('item_id'), str) for row in rows)
            or len({row['item_id'] for row in rows}) != 45):
        raise ValueError('historical sample binding mismatch')
    selected = [row for row in rows if row['item_id'] == OLD]
    retained = [row for row in rows if row['item_id'] != OLD]
    if (len(selected) != 1 or selected[0] != plan.get('invalidated_sample')
            or plan.get('retained_other_sample_count') != 44
            or sha(canonical(retained)) != plan.get('retained_other_samples_sha256')):
        raise ValueError('historical sample preservation mismatch')
    if not isinstance(scope, dict) or scope.get('base_manifest_sha256') != BASE_SHA:
        raise ValueError('base scope mismatch')
    if not isinstance(global_item_ids, set) or any(not isinstance(i, str) or not i for i in global_item_ids):
        raise ValueError('global identity inventory required')
    sources, items, relations, active_samples = (scope.get(k) for k in ('sources', 'items', 'relations', 'samples'))
    if not all(isinstance(v, list) for v in (sources, items, relations, active_samples)) or 'verification' in scope:
        raise ValueError('missing scope')
    by_source = {s.get('id'): s for s in sources if isinstance(s, dict) and isinstance(s.get('id'), str)}
    if len(by_source) != len(sources) or by_source.get(SOURCE, {}).get('sha256') != PDF_SHA or by_source[SOURCE].get('uf') != 'DF':
        raise ValueError('source identity mismatch')
    context = scope.get('context_source_ids')
    if (not isinstance(context, list) or not context or len(set(context)) != len(context)
            or set(by_source) != set(context) | {SOURCE}
            or any(by_source.get(i, {}).get('uf') != 'BR' for i in context)
            or scope.get('target_source_ids') != [SOURCE]):
        raise ValueError('source scope mismatch')
    if any(not isinstance(i, dict) or i.get('source_id') not in by_source
           or i.get('uf') != ('DF' if i.get('source_id') == SOURCE else 'BR') for i in items):
        raise ValueError('item scope mismatch')
    ids = [i.get('id') for i in items]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids) or not set(ids) <= global_item_ids:
        raise ValueError('invalid scoped identities')
    item_by_id = {i['id']: i for i in items}
    # The 45 reviewed drafts are a separate selection, not the active samples
    # embedded in the base publication.  The caller supplies the complete
    # target sample list; never replace it with the reviewed-draft binding.
    retained_active, invalidated_active = [], []
    for sample in active_samples:
        if (not isinstance(sample, dict) or sample.get('source_id') != SOURCE
                or not isinstance(sample.get('item_id'), str)
                or sample['item_id'] not in item_by_id
                or item_by_id[sample['item_id']].get('source_id') != SOURCE):
            raise ValueError('active sample outside supplied source scope')
        (invalidated_active if sample['item_id'] == OLD else retained_active).append(copy.deepcopy(sample))
    if NEW in global_item_ids or ids.count(OLD) != 1:
        raise ValueError('split identity collision or missing preimage')
    old = items[ids.index(OLD)]
    post = draft.get('postimages')
    if (draft.get('preimage_id') != OLD or sha(canonical(old)) != draft.get('preimage_sha256')
            or not isinstance(post, list) or len(post) != 2 or [p.get('id') for p in post] != [OLD, NEW]
            or [sha(canonical(p)) for p in post] != draft.get('postimage_sha256')):
        raise ValueError('split preimage or postimages mismatch')
    parent_id = old.get('parent_id')
    parent = next((i for i in items if i.get('id') == parent_id), None)
    def placement(value):
        if not isinstance(value, list) or not value or any(not isinstance(row, dict) for row in value):
            return None
        fields = ('stage', 'age_group', 'area', 'component', 'period', 'year_label', 'years')
        return [tuple(canonical(row.get(field)) for field in fields) for row in value]

    position = placement(old.get('positions'))
    if (not parent or parent.get('source_id') != SOURCE or parent.get('uf') != 'DF'
            or parent.get('kind') != 'grupo_etario'
            or position is None or placement(parent.get('positions')) != position
            or any(p.get('source_id') != SOURCE or p.get('uf') != 'DF'
                   or p.get('parent_id') != parent_id or p.get('positions') != old.get('positions') for p in post)):
        raise ValueError('split hierarchy mismatch')
    relation_ids = set()
    for relation in relations:
        if (not isinstance(relation, dict) or not isinstance(relation.get('id'), str)
                or not relation['id'] or relation['id'] in relation_ids):
            raise ValueError('invalid relation identity')
        relation_ids.add(relation['id'])
        members = relation.get('members')
        if (not isinstance(members, list) or not members
                or any(not isinstance(m, dict) or m.get('item_id') not in item_by_id for m in members)
                or not any(item_by_id[m['item_id']].get('source_id') == SOURCE for m in members)
                or _contains(relation, OLD) or _contains(relation, NEW)):
            raise ValueError('relation requires explicit split adjudication')
    samples = [plan.get('replacement_for_historical_selection'), plan.get('additional_cell_sample')]
    for sample, item in zip(samples, post):
        if (not isinstance(sample, dict) or sample.get('item_id') != item['id']
                or sample.get('source_id') != SOURCE or sample.get('status') != 'draft_pending_successor_and_review'
                or sample.get('text_sha256') != sha(item['text'].encode())
                or sample.get('positions') != item.get('positions')
                or sample.get('evidence') != item.get('evidence', [None])[0]):
            raise ValueError('sample proposal mismatch')
    result = copy.deepcopy(scope)
    index = ids.index(OLD)
    result['items'][index:index + 1] = copy.deepcopy(post)
    result['samples'] = retained_active
    return {'kind': 'df-ei-split-scope-draft-not-receipt', 'scope': result,
            'sample_proposals': copy.deepcopy(samples),
            'invalidated_active_samples': invalidated_active,
            'invalidated_review_draft': copy.deepcopy(plan['invalidated_sample']),
            'retained_review_drafts': copy.deepcopy(retained),
            'retained_review_drafts_sha256': plan['retained_other_samples_sha256'],
            'limitations': ['Supplied inventories, scopes and active samples require external authentication and completeness.',
                            'Retained active samples require revalidation against the successor.',
                            'Sample drafts, editorial decision, relations and successor require further review.']}
