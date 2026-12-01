"""Apply the independently reviewed RR EI age-label delta to a pinned base.

A pure source-level transform, not a receipt or database update. The caller must
read the complete source from verified immutable shards and preserve all other
sources and relations in the eventual successor.
"""
from __future__ import annotations
import copy
import hashlib
import json

BASE = 'ca-update-eca79f490623fc39addc954989d5e83f'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
SOURCE = 'rr-dcr-ei-ef'
PDF_SHA = 'e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112'
DELTA_SHA = 'db948879a309cf6af280b57801f4f9ffc9e9be738247b3957a49f5c1bc232fc0'
OLD = 'Crianç as bem pequen as (1 ano e 7 meses a 3 anos e 11 meses)'
NEW = 'Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)'


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def _hash(value):
    return hashlib.sha256(value).hexdigest()


def _transform(items, delta, expected_count):
    if (not isinstance(items, list) or len(items) != expected_count or
        (delta.get('kind'), delta.get('base_publication'), delta.get('base_manifest_sha256'),
         delta.get('source_id'), delta.get('source_artifact_sha256'),
         delta.get('old_age_label'), delta.get('new_age_label'), delta.get('changed_records'),
         delta.get('objective_count')) !=
        ('verified_source_delta_not_receipt', BASE, BASE_SHA, SOURCE, PDF_SHA, OLD, NEW, 32, 8)):
        raise ValueError('source or delta identity mismatch')
    originals = {}
    for item in items:
        if not isinstance(item, dict) or item.get('source_id') != SOURCE or not isinstance(item.get('id'), str) or item['id'] in originals:
            raise ValueError('duplicate, invalid or foreign source item')
        originals[item['id']] = item
    changes = delta.get('changes')
    if not isinstance(changes, list) or len(changes) != 32:
        raise ValueError('delta cardinality mismatch')
    replacements = {}
    for entry in changes:
        if not isinstance(entry, dict): raise ValueError('invalid change')
        ident = entry.get('item_id'); before = entry.get('before'); after = entry.get('after')
        if not isinstance(ident, str) or ident in replacements or ident not in originals or not isinstance(before, dict) or not isinstance(after, dict):
            raise ValueError('change identity mismatch')
        if (before.get('id') != ident or after.get('id') != ident or before.get('kind') != entry.get('kind') or
            _hash(_canonical(before)) != entry.get('before_sha256') or _hash(_canonical(after)) != entry.get('after_sha256') or
            _canonical(originals[ident]) != _canonical(before)):
            raise ValueError('preimage, postimage or identity mismatch')
        old_positions = before.get('positions'); new_positions = after.get('positions')
        if (not isinstance(old_positions, list) or len(old_positions) != 1 or not isinstance(new_positions, list) or len(new_positions) != 1 or
            old_positions[0].get('age_label') != OLD or new_positions[0].get('age_label') != NEW):
            raise ValueError('unexpected position')
        old_events = before.get('review_events'); new_events = after.get('review_events')
        if not isinstance(old_events, list) or not isinstance(new_events, list) or len(new_events) != len(old_events) + 1 or _canonical(new_events[:-1]) != _canonical(old_events):
            raise ValueError('review history mismatch')
        event = new_events[-1]
        if not isinstance(event, dict) or any(event.get(k) != v for k, v in {
            'actor_type':'automated', 'actor_id':'codex:rr-ei-age-label-20261105',
            'method':'primary_pdf_bbox_native_text_and_visual_line_wrap_review',
            'result':'age_label_line_wrap_spacing_corrected', 'evidence_source_sha256':PDF_SHA}.items()):
            raise ValueError('review event mismatch')
        left, right = copy.deepcopy(before), copy.deepcopy(after)
        left['positions'][0].pop('age_label'); right['positions'][0].pop('age_label')
        left.pop('review_events'); right.pop('review_events')
        if _canonical(left) != _canonical(right): raise ValueError('unapproved change')
        replacements[ident] = after
    if sum(originals[ident].get('kind') == 'objetivo_aprendizagem' for ident in replacements) != 8:
        raise ValueError('objective cardinality mismatch')
    for item in items:
        has_old = any(isinstance(p, dict) and p.get('age_label') == OLD for p in item.get('positions', []))
        if has_old != (item['id'] in replacements): raise ValueError('unaccounted old age label')
    return [copy.deepcopy(replacements.get(item['id'], item)) for item in items]


def apply_source(items, manifest_bytes, delta_bytes):
    """Validate exact reviewed bytes and apply to all 2,434 source records.

    Manifest and delta pins bind this transform to the reviewed ECA identity;
    callers must still verify actual shard bytes, source completeness, relations,
    and preservation outside the target before producing a successor.
    """
    if _hash(manifest_bytes) != BASE_SHA or _hash(delta_bytes) != DELTA_SHA:
        raise ValueError('manifest or delta bytes not pinned')
    manifest = json.loads(manifest_bytes); delta = json.loads(delta_bytes)
    if manifest.get('id') != BASE: raise ValueError('manifest publication mismatch')
    return _transform(items, delta, 2434)
