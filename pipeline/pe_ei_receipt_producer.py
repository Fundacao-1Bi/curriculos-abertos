"""Prepare the reviewed PE EI update in memory for a future admitted claim.

This module has no CLI and does not acquire an executor lease or create a
receipt. The caller must authenticate its claim, isolate inputs and account for
peak memory. The fifteen source samples remain drafts; historic samples must be
revalidated by the compositor against the resulting candidate. Code hashes are
checked after module imports and are not protection against malicious imports.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from mt_ei_authenticated_base import _MAX_MANIFEST, _read_verified
from pe_ei_authenticated_base import DRAFT_PATH, prepare_pinned_pe_parts
from pe_ei_combined_scope import DRAFT_SHA
from pe_ei_position_update import BASE, BASE_SHA, SOURCE
from pe_ei_receipt_scope import BASE_PATH, BINDING_PATH, BINDING_SHA, DELTA_PATH, DELTA_SHA, PDF_SHA
from receipt_guarded_writer import write_claimed_receipt
from receipt_producer_fingerprint import guarded_producer_fingerprint
from receipt_resource_plan import plan_receipt_resources
from to_ei_receipt_producer import build_metadata

_ROOT = Path(__file__).resolve().parent.parent
_PDF_PATH = 'data/raw/PE/pe-curriculo-ei.pdf'
_CODE = ('pipeline/pe_ei_receipt_producer.py', 'pipeline/pe_ei_authenticated_base.py',
         'pipeline/pe_ei_combined_scope.py', 'pipeline/pe_ei_position_update.py',
         'pipeline/pe_ei_receipt_scope.py', 'pipeline/mt_ei_authenticated_base.py',
         'pipeline/mt_ei_receipt_parts.py', 'pipeline/to_ei_receipt_producer.py',
         'pipeline/to_ei_receipt_scope.py', 'pipeline/to_ei_delta_apply.py')


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _code_hashes():
    return {name: _sha((_ROOT / name).read_bytes()) for name in _CODE}


_LOADED_CODE_HASHES = _code_hashes()


def historic_sample_impact(manifest, scope):
    """Describe expected v7 invalidations without approving retained samples.

    This uses a complete scope supplied by the authenticated collector. The
    compositor remains authoritative for the actual anchor checks and result.
    """
    verification = manifest.get('verification')
    samples = verification.get('samples') if isinstance(verification, dict) else None
    if not isinstance(samples, list) or any(not isinstance(s, dict) for s in samples):
        raise ValueError('base verification samples invalid')
    samples = [s for s in samples if s.get('source_id') == SOURCE]
    if len(samples) != 24 or len({s.get('item_id') for s in samples}) != 24:
        raise ValueError('unexpected PE historical sample inventory')
    base_items = scope.get('base_target_items')
    items = scope.get('items')
    if not isinstance(base_items, list) or not isinstance(items, list):
        raise ValueError('PE sample comparison scope missing')
    before = {i['id']: i for i in base_items if isinstance(i, dict) and isinstance(i.get('id'), str)}
    after = {i['id']: i for i in items if isinstance(i, dict) and i.get('source_id') == SOURCE
             and isinstance(i.get('id'), str)}
    if len(before) != len(base_items) or len(after) != sum(isinstance(i, dict) and i.get('source_id') == SOURCE for i in items):
        raise ValueError('PE sample comparison has duplicate identities')
    before_sources = [s for s in manifest.get('sources', []) if isinstance(s, dict) and s.get('id') == SOURCE]
    after_sources = [s for s in scope.get('sources', []) if isinstance(s, dict) and s.get('id') == SOURCE]
    if len(before_sources) != 1 or len(after_sources) != 1:
        raise ValueError('PE source comparison unavailable')
    changed = []
    for sample in samples:
        ident = sample.get('item_id')
        if not isinstance(ident, str) or ident not in before:
            raise ValueError('historical PE sample lacks base item')
        if before_sources[0] != after_sources[0] or ident not in after or before[ident] != after[ident]:
            changed.append(ident)
    if len(changed) != 23:
        raise ValueError('unexpected PE historical sample impact')
    return {'base_sample_count': len(samples), 'expected_invalidated_count': len(changed),
            'expected_invalidated_item_ids': sorted(changed),
            'unchanged_item_count_pending_anchor_revalidation': len(samples) - len(changed),
            'scope': 'prediction only; compositor must revalidate all samples and report actual result'}


def build_pe_metadata(manifest, scope, *, created_at, guarded_fingerprint, provenance):
    """Build pending metadata after scope authentication; do not accept drafts."""
    if not isinstance(scope, dict) or scope.get('base_manifest_sha256') != BASE_SHA:
        raise ValueError('PE base binding mismatch')
    drafts = scope.get('sample_drafts')
    if not isinstance(drafts, list) or len(drafts) != 15:
        raise ValueError('fifteen PE sample drafts required')
    # Check all draft bindings as well as coverage/reconciliation dependencies.
    # These temporary checks are never emitted as accepted evidence.
    checks = []
    for draft in drafts:
        if not isinstance(draft, dict) or draft.get('status') != 'draft_unaccepted_requires_documentary_gate':
            raise ValueError('invalid PE draft status')
        check = copy.deepcopy(draft)
        check.update(literal_text_in_page=False, position_attestation={})
        checks.append(check)
    scoped = {**scope, 'base_publication': BASE, 'base_manifest_sha256': BASE_SHA}
    metadata = build_metadata(manifest, scoped, checks, base_sha=BASE_SHA,
                              base_path=BASE_PATH, target_source=SOURCE,
                              created_at=created_at, guarded_fingerprint=guarded_fingerprint,
                              provenance=provenance)
    metadata['verification']['samples'] = []
    metadata['verification']['binding_scope'] = (
        'fifteen proposed samples remain unaccepted; historic samples require compositor anchor revalidation')
    return metadata


def prepare_reviewed_pe_payload(root, *, created_at):
    """Read pinned PE inputs and compute a bounded prospective plan in memory."""
    root = Path(root).resolve(strict=True)
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed PE producer code changed')
    manifest = json.loads(_read_verified(root, BASE_PATH, BASE_SHA, None, _MAX_MANIFEST))
    _read_verified(root, _PDF_PATH, PDF_SHA, None, _MAX_MANIFEST)
    sources = [s for s in manifest.get('sources', []) if isinstance(s, dict) and s.get('id') == SOURCE]
    if (len(sources) != 1 or sources[0].get('uf') != 'PE'
            or sources[0].get('local_path') != _PDF_PATH or sources[0].get('sha256') != PDF_SHA):
        raise ValueError('PE document binding mismatch')
    scope = prepare_pinned_pe_parts(root)
    schema_path, schema_sha = manifest['schema_path'], manifest['schema_sha256']
    if not _read_verified(root, schema_path, schema_sha, None, _MAX_MANIFEST):
        raise ValueError('empty schema')
    provenance = {'method': 'reviewed-pe-ei-combined-draft/1', 'base_manifest_sha256': BASE_SHA,
                  'source_delta_sha256': DELTA_SHA, 'hierarchy_draft_sha256': DRAFT_SHA,
                  'sample_binding_sha256': BINDING_SHA, 'source_pdf_sha256': PDF_SHA,
                  'producer_code_sha256': copy.deepcopy(_LOADED_CODE_HASHES),
                  'sample_drafts_sha256': _sha(json.dumps(scope['sample_drafts'], sort_keys=True,
                                                           ensure_ascii=False, separators=(',', ':')).encode()),
                  'historic_sample_impact': historic_sample_impact(manifest, scope),
                  'scope': 'source-level draft; samples, documentary gates and successor unverified'}
    metadata = build_pe_metadata(manifest, scope, created_at=created_at,
                                 guarded_fingerprint=guarded_producer_fingerprint(root / schema_path),
                                 provenance=provenance)
    pins = ((BASE_PATH, BASE_SHA), (DELTA_PATH, DELTA_SHA), (BINDING_PATH, BINDING_SHA),
            (DRAFT_PATH, DRAFT_SHA), (_PDF_PATH, PDF_SHA), (schema_path, schema_sha))
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed PE producer code changed during preparation')
    for path, digest in pins:
        _read_verified(root, path, digest, None, _MAX_MANIFEST)
    plan = plan_receipt_resources(metadata, scope['items'], scope['relations'])
    if plan['relation_count'] != len(scope['relations']):
        raise ValueError('writer would drop an affected relation')
    return {'metadata': metadata, 'items': scope['items'], 'relations': scope['relations'], 'plan': plan}


def write_reviewed_pe_payload(claim, payload):
    """Write only with an already admitted claim; never obtain one here."""
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed PE producer code changed before writing')
    if (not isinstance(payload, dict) or payload.get('plan') != claim.plan
            or payload.get('metadata', {}).get('reviewed_delta_provenance', {}).get('producer_code_sha256') != _LOADED_CODE_HASHES):
        raise ValueError('claim or reviewed PE producer binding mismatch')
    return write_claimed_receipt(claim, payload['metadata'], payload['items'], payload['relations'])
