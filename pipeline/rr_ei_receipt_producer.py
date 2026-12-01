"""Prepare the reviewed RR age-label delta for a future guarded receipt.

Preparation requires a separately admitted resource lease; it does not write,
compose, or establish documentary acceptance or preservation in a successor.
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
from rr_ei_age_delta_apply import BASE, BASE_SHA, SOURCE, PDF_SHA, DELTA_SHA, apply_source
from to_ei_receipt_producer import build_metadata

_ROOT = Path(__file__).resolve().parent.parent
_BASE_PATH = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
_PDF_PATH = 'data/raw/RR/rr-dcr-ei-ef.pdf'
_DELTA_PATH = 'docs/evidence/source-audit-rr/progressive-20261105/rr-ei-age-label-source-delta-20261105.json'
_CODE = ('pipeline/rr_ei_receipt_producer.py', 'pipeline/rr_ei_age_delta_apply.py',
         'pipeline/mt_ei_authenticated_base.py', 'pipeline/mt_ei_receipt_parts.py',
         'pipeline/to_ei_receipt_producer.py', 'pipeline/to_ei_receipt_scope.py',
         'pipeline/to_ei_delta_apply.py', 'pipeline/ingest.py', 'pipeline/runtime.py')


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _code_hashes():
    return {path: _sha((_ROOT / path).read_bytes()) for path in _CODE}


_LOADED_CODE_HASHES = _code_hashes()


def _temporary_anchor(scoped):
    """Check an item binding only; it must never be emitted as an approved sample."""
    sources = [s for s in scoped['sources'] if s.get('id') == SOURCE]
    if len(sources) != 1:
        raise ValueError('RR source missing or duplicate')
    for item in scoped['items']:
        if item.get('source_id') != SOURCE:
            continue
        for position in item.get('positions', []):
            for evidence in item.get('evidence', []):
                if (position.get('stage') and (position.get('component') or position.get('area'))
                        and evidence.get('source_id') == SOURCE and type(evidence.get('page')) is int
                        and isinstance(item.get('text'), str) and 'code' in item):
                    return {'item_id': item['id'], 'source_id': SOURCE, 'uf': 'RR',
                            'stage': position['stage'], 'component': position.get('component') or position.get('area'),
                            'code': item['code'], 'page': evidence['page'], 'artifact_sha256': sources[0]['sha256'],
                            'text_sha256': _sha(item['text'].encode()), 'positions': copy.deepcopy(item['positions']),
                            'evidence': copy.deepcopy(item['evidence']), 'literal_text_in_page': False,
                            'position_attestation': {}}
    raise ValueError('RR temporary anchor missing')


def build_rr_metadata(manifest, scoped, *, created_at, guarded_fingerprint, provenance):
    """Bind a temporary anchor while leaving all sample claims unapproved."""
    metadata = build_metadata(manifest, scoped, [_temporary_anchor(scoped)], base_sha=BASE_SHA,
                              base_path=_BASE_PATH, target_source=SOURCE, created_at=created_at,
                              guarded_fingerprint=guarded_fingerprint, provenance=provenance)
    metadata['verification']['samples'] = []
    metadata['verification']['binding_scope'] = 'no sample approved; base samples require compositor anchor revalidation'
    return metadata


def prepare_reviewed_rr_payload(root, *, created_at):
    """Authenticate fixed inputs and produce an in-memory plan; never write."""
    root = Path(root).resolve(strict=True)
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed RR producer code changed')
    pins = [(_BASE_PATH, BASE_SHA), (_PDF_PATH, PDF_SHA), (_DELTA_PATH, DELTA_SHA)]
    raw = [_read_verified(root, path, digest, None, _MAX_MANIFEST) for path, digest in pins]
    manifest = json.loads(raw[0])
    sources = [s for s in manifest.get('sources', []) if s.get('id') == SOURCE]
    if (len(sources) != 1 or sources[0].get('uf') != 'RR' or sources[0].get('local_path') != _PDF_PATH
            or sources[0].get('sha256') != PDF_SHA):
        raise ValueError('RR document binding mismatch')
    base = collect_verified_base(root, _BASE_PATH, BASE_SHA, BASE, target_source=SOURCE, target_uf='RR')
    local = apply_source(base['local'], raw[0], raw[2])
    selected = {SOURCE, *base['national_sources']}
    scoped = {'base_publication': BASE, 'base_manifest_sha256': BASE_SHA, 'target_source_ids': [SOURCE],
              'context_source_ids': base['national_sources'],
              'sources': [s for s in manifest['sources'] if s['id'] in selected],
              'items': base['national'] + local, 'relations': base['relations']}
    verification = manifest.get('verification')
    samples = verification.get('samples') if isinstance(verification, dict) else None
    if not isinstance(samples, list) or any(not isinstance(sample, dict) for sample in samples):
        raise ValueError('base sample inventory missing')
    schema_path, schema_sha = manifest['schema_path'], manifest['schema_sha256']
    if not _read_verified(root, schema_path, schema_sha, None, _MAX_MANIFEST):
        raise ValueError('empty schema')
    provenance = {'method': 'reviewed-rr-ei-age-label-delta/1', 'base_manifest_sha256': BASE_SHA,
                  'delta_sha256': DELTA_SHA, 'source_pdf_sha256': PDF_SHA,
                  'producer_code_sha256': copy.deepcopy(_LOADED_CODE_HASHES),
                  'base_target_sample_count_pending_revalidation': sum(s.get('source_id') == SOURCE for s in samples),
                  'scope': 'source-level draft; samples, documentary gates and successor remain unverified'}
    metadata = build_rr_metadata(manifest, scoped, created_at=created_at,
                                 guarded_fingerprint=guarded_producer_fingerprint(root / schema_path), provenance=provenance)
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed RR producer code changed during preparation')
    for path, digest in [*pins, (schema_path, schema_sha)]:
        _read_verified(root, path, digest, None, _MAX_MANIFEST)
    plan = plan_receipt_resources(metadata, scoped['items'], scoped['relations'])
    if plan['relation_count'] != len(scoped['relations']):
        raise ValueError('writer would drop an affected relation')
    return {'metadata': metadata, 'items': scoped['items'], 'relations': scoped['relations'], 'plan': plan}


def write_reviewed_rr_payload(claim, payload):
    if (_code_hashes() != _LOADED_CODE_HASHES or not isinstance(payload, dict)
            or payload.get('plan') != claim.plan
            or payload.get('metadata', {}).get('reviewed_delta_provenance', {}).get('producer_code_sha256') != _LOADED_CODE_HASHES):
        raise ValueError('claim or reviewed RR producer binding mismatch')
    return write_claimed_receipt(claim, payload['metadata'], payload['items'], payload['relations'])
