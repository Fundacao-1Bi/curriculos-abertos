"""Prepare a pinned RO EI source receipt in memory; never admits or writes QA.

The future caller must authenticate the executor lease, inputs and mounts and
must provide an independently admitted claim before using the guarded writer.
This module does not establish input isolation, source completeness or release
acceptance. Imports occur before fingerprinting and are not a security boundary.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from mt_ei_authenticated_base import _MAX_MANIFEST, _read_verified, collect_verified_base
from receipt_guarded_writer import write_claimed_receipt
from receipt_producer_fingerprint import guarded_producer_fingerprint
from receipt_resource_plan import plan_receipt_resources
from ro_ei_ordered_delta import PINS, apply_reviewed
from ro_ei_ordered_scope import BASE, PDF_SHA, RESULT_SHA, SOURCE, prepare_ro_ei
from to_ei_receipt_producer import build_metadata

_ROOT = Path(__file__).resolve().parent.parent
_PUBLICATION = 'ca-update-eca79f490623fc39addc954989d5e83f'
_PDF_PATH = 'data/raw/RO/ro-rcro-ei.pdf'
_PROPOSAL_PATH = 'docs/evidence/ro-ei-p74-p97-correction-20261105/ordered-source-proposal-v2.json'
_CODE = ('pipeline/ro_ei_receipt_producer.py', 'pipeline/ro_ei_ordered_scope.py',
         'pipeline/ro_ei_ordered_delta.py', 'pipeline/ro_ei_source_delta.py',
         'pipeline/mt_ei_authenticated_base.py', 'pipeline/mt_ei_receipt_parts.py',
         'pipeline/to_ei_receipt_producer.py', 'pipeline/to_ei_receipt_scope.py',
         'pipeline/to_ei_delta_apply.py', 'pipeline/ingest.py', 'pipeline/runtime.py')


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _code_hashes():
    return {name: _sha((_ROOT / name).read_bytes()) for name in _CODE}


_LOADED_CODE_HASHES = _code_hashes()


def build_ro_metadata(manifest, scoped, *, created_at, guarded_fingerprint, provenance):
    """Validate a temporary anchor, then emit no accepted sample claims."""
    sources = [s for s in scoped.get('sources', []) if isinstance(s, dict) and s.get('id') == SOURCE]
    items = [i for i in scoped.get('items', []) if isinstance(i, dict)
             and i.get('source_id') == SOURCE and i.get('id') == f'ca:{SOURCE}:section:manual-p65-ei02o07-3']
    if len(sources) != 1 or len(items) != 1:
        raise ValueError('RO source or reviewed item missing')
    item = items[0]
    if not isinstance(item.get('positions'), list) or not item['positions'] or not isinstance(item.get('evidence'), list) or not item['evidence']:
        raise ValueError('RO sample check anchor missing')
    position, evidence = item['positions'][0], item['evidence'][0]
    check = {'item_id': item['id'], 'source_id': SOURCE, 'uf': 'RO',
             'stage': position['stage'], 'component': position.get('component') or position.get('area'),
             'code': item['code'], 'page': evidence['page'], 'artifact_sha256': sources[0]['sha256'],
             'text_sha256': _sha(item['text'].encode()), 'positions': copy.deepcopy(item['positions']),
             'evidence': copy.deepcopy(item['evidence']), 'literal_text_in_page': False,
             'position_attestation': {}}
    metadata = build_metadata(manifest, {**scoped, 'base_publication': _PUBLICATION}, [check],
        base_sha=BASE, base_path=PINS['base'][0], target_source=SOURCE, created_at=created_at,
        guarded_fingerprint=guarded_fingerprint, provenance=provenance)
    metadata['verification']['samples'] = []
    metadata['verification']['binding_scope'] = (
        'no sample approved; base samples require compositor anchor revalidation')
    return metadata


def prepare_reviewed_ro_payload(root, *, created_at):
    """Authenticate pinned inputs and plan only; never write a receipt."""
    root = Path(root).resolve(strict=True)
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed RO producer code changed')
    base_path, base_sha = PINS['base']
    manifest = json.loads(_read_verified(root, base_path, base_sha, None, _MAX_MANIFEST))
    source = [s for s in manifest.get('sources', []) if isinstance(s, dict) and s.get('id') == SOURCE]
    if len(source) != 1 or source[0].get('uf') != 'RO' or source[0].get('local_path') != _PDF_PATH or source[0].get('sha256') != PDF_SHA:
        raise ValueError('RO document binding mismatch')
    pins = [*PINS.values(), (_PDF_PATH, PDF_SHA), (_PROPOSAL_PATH, RESULT_SHA)]
    for path, digest in pins:
        _read_verified(root, path, digest, None, _MAX_MANIFEST)
    proposal = _read_verified(root, _PROPOSAL_PATH, RESULT_SHA, None, _MAX_MANIFEST)
    adapter = json.loads(_read_verified(root, *PINS['adapter'], None, _MAX_MANIFEST))
    base = collect_verified_base(root, base_path, base_sha, _PUBLICATION, target_source=SOURCE, target_uf='RO')
    verification = manifest.get('verification')
    samples = verification.get('samples') if isinstance(verification, dict) else None
    if not isinstance(samples, list) or any(not isinstance(s, dict) for s in samples):
        raise ValueError('base sample inventory missing')
    samples = [s for s in samples if s.get('source_id') == SOURCE]
    selected_sources = {SOURCE, *base['national_sources']}
    scope = {'base_manifest_sha256': BASE, 'target_source_ids': [SOURCE],
             'context_source_ids': base['national_sources'],
             'sources': [s for s in manifest['sources'] if s['id'] in selected_sources],
             'items': base['national'] + base['local'], 'relations': base['relations'], 'samples': samples}
    reviewed = prepare_ro_ei(scope, adapter, apply_reviewed(root), proposal, base['all_item_ids'])
    result = reviewed['scope']
    schema_path, schema_sha = manifest['schema_path'], manifest['schema_sha256']
    if not _read_verified(root, schema_path, schema_sha, None, _MAX_MANIFEST):
        raise ValueError('empty schema')
    provenance = {'method': 'reviewed-ro-ei-ordered-draft/1', 'base_manifest_sha256': BASE,
                  'proposal_sha256': RESULT_SHA, 'source_pdf_sha256': PDF_SHA,
                  'producer_code_sha256': copy.deepcopy(_LOADED_CODE_HASHES),
                  'invalidated_sample_ids': [s['item_id'] for s in reviewed['invalidated_samples']],
                  'retained_sample_count_pending_revalidation': len(result['samples']),
                  'scope': 'source-level draft; documentary gates and successor remain unverified'}
    metadata = build_ro_metadata(manifest, result, created_at=created_at,
        guarded_fingerprint=guarded_producer_fingerprint(root / schema_path), provenance=provenance)
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed RO producer code changed during preparation')
    for path, digest in [*pins, (schema_path, schema_sha)]:
        _read_verified(root, path, digest, None, _MAX_MANIFEST)
    plan = plan_receipt_resources(metadata, result['items'], result['relations'])
    if plan['relation_count'] != len(result['relations']):
        raise ValueError('writer would drop an affected relation')
    return {'metadata': metadata, 'items': result['items'], 'relations': result['relations'], 'plan': plan}


def write_reviewed_ro_payload(claim, payload):
    """Write only with a previously admitted, matching claim."""
    if (_code_hashes() != _LOADED_CODE_HASHES or not isinstance(payload, dict)
            or payload.get('plan') != claim.plan
            or payload.get('metadata', {}).get('reviewed_delta_provenance', {}).get('producer_code_sha256') != _LOADED_CODE_HASHES):
        raise ValueError('claim or reviewed RO producer binding mismatch')
    return write_claimed_receipt(claim, payload['metadata'], payload['items'], payload['relations'])
