"""Exact, source-scoped RR EI documentary label interpretations.

The progressive gate invokes this only after binding records to the pinned base
and applies the returned scope to item, sample and census checks without
rewriting the source label. The output is a contextual interpretation, not a
literal alias or certification of a UF.
"""
from __future__ import annotations
import hashlib
import json

BASE = 'ca-update-eca79f490623fc39addc954989d5e83f'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
SOURCE = 'rr-dcr-ei-ef'
PDF_SHA = 'e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112'
REVIEW_SHA = '47a9c301448be5e77bd4899d940f5004ca058dcaa76ef7d76585172cf5b1dc53'
DRAFT_SHA = 'd0638a3f34a9ebe451853ed7102fa92f9eafe1bf89c1c06898e5fc82aef88885'


def compile_alias_reviewer(manifest_bytes, review_bytes, draft_bytes):
    """Return the reviewed component or None for anything outside the proof.

    Manifest, review and source identity are fail-closed; only the exact 34 IDs,
    labels and physical heading pages are eligible. Original fields stay intact.
    """
    digest = lambda data: hashlib.sha256(data).hexdigest()
    if digest(manifest_bytes) != BASE_SHA or digest(review_bytes) != REVIEW_SHA or digest(draft_bytes) != DRAFT_SHA:
        raise ValueError('unreviewed base or alias proof')
    manifest, review, draft = json.loads(manifest_bytes), json.loads(review_bytes), json.loads(draft_bytes)
    if (manifest.get('id') != BASE or review.get('base_manifest_sha256') != BASE_SHA or
        review.get('inputs_sha256', {}).get('pdf') != PDF_SHA): raise ValueError('proof identity mismatch')
    rows = review.get('mappings')
    if not isinstance(rows, list) or len(rows) != 4: raise ValueError('invalid reviewed mappings')
    lookup = {}
    for row in rows:
        ids, pages = row.get('item_ids'), row.get('header_pages')
        if (not isinstance(ids,list) or len(ids) != row.get('count') or not isinstance(pages,list) or
            not pages or any(type(p) is not int or p < 1 for p in pages) or
            not isinstance(row.get('source_label'),str) or not isinstance(row.get('proposed_component'),str)):
            raise ValueError('invalid reviewed mapping')
        for ident in ids:
            if not isinstance(ident,str) or ident in lookup: raise ValueError('duplicate reviewed item')
            lookup[ident] = row
    if len(lookup) != 34: raise ValueError('reviewed count mismatch')
    units = draft.get('units')
    if (draft.get('base_manifest_sha256') != BASE_SHA or draft.get('source_id') != SOURCE or
        not isinstance(units,list) or len(units) != 15): raise ValueError('census identity mismatch')
    heading_by_id = {}
    for unit in units:
        ids, page = unit.get('item_ids'), unit.get('field_header_page')
        if not isinstance(ids,list) or type(page) is not int or page < 1: raise ValueError('invalid census scope')
        for ident in ids:
            if ident in heading_by_id: raise ValueError('duplicate census item')
            heading_by_id[ident] = page
    if len(heading_by_id) != 90 or not set(lookup).issubset(heading_by_id): raise ValueError('census IDs mismatch')
    if any(heading_by_id[ident] not in row['header_pages'] for ident,row in lookup.items()): raise ValueError('review heading mismatch')
    def reviewed_component(item, source):
        if not isinstance(source,dict) or source.get('id') != SOURCE or source.get('sha256') != PDF_SHA:
            return None
        if not isinstance(item,dict) or item.get('source_id') != SOURCE or item.get('uf') != 'RR': return None
        row = lookup.get(item.get('id'))
        if row is None: return None
        positions = item.get('positions')
        if not isinstance(positions,list) or len(positions) != 1 or not isinstance(positions[0],dict): return None
        pos = positions[0]; evidence = pos.get('position_evidence')
        if not isinstance(evidence,dict): return None
        field = evidence.get('field')
        if (pos.get('stage') != 'EI' or pos.get('component') != row['source_label'] or
            pos.get('field') != row['source_label'] or not isinstance(field,dict) or
            field.get('source_id') != SOURCE or type(field.get('page')) is not int or field['page'] != heading_by_id[item['id']]):
            return None
        return row['proposed_component']

    return reviewed_component
