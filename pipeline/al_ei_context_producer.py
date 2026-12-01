"""Prepare a pinned AL EI context receipt payload; never admit or write QA.

The caller must authenticate the executor lease, all inputs, mounts and budget.
This preparation does not establish exclusive input access, documentary approval,
or release readiness. Imports happen before fingerprint checks.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from al_ei_context_scope import BASE_SHA, DRAFT_SHA, PDF_SHA, SOURCE, OBJECTIVES, prepare_al_ei_context
from mt_ei_authenticated_base import _MAX_MANIFEST, _read_verified, collect_verified_base
from receipt_guarded_writer import write_claimed_receipt
from receipt_producer_fingerprint import guarded_producer_fingerprint
from receipt_resource_plan import plan_receipt_resources
from to_ei_receipt_producer import build_metadata

PUBLICATION = 'ca-update-eca79f490623fc39addc954989d5e83f'
BASE_PATH = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PDF_PATH = 'data/raw/AL/al-recal-ei-2019.pdf'
DRAFT_PATH = 'docs/evidence/source-audit-al-ei-progressive-20261105/p83-schema-context-delta-draft-v2-20261105.json'
_ROOT = Path(__file__).resolve().parent.parent
_CODE = ('pipeline/al_ei_context_producer.py', 'pipeline/al_ei_context_scope.py',
         'pipeline/mt_ei_authenticated_base.py', 'pipeline/mt_ei_receipt_parts.py',
         'pipeline/to_ei_receipt_producer.py', 'pipeline/to_ei_receipt_scope.py',
         'pipeline/to_ei_delta_apply.py', 'pipeline/ingest.py', 'pipeline/runtime.py')


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _code_hashes():
    return {name: _sha((_ROOT / name).read_bytes()) for name in _CODE}


_LOADED_CODE_HASHES = _code_hashes()


def build_al_metadata(manifest, scoped, *, created_at, guarded_fingerprint, provenance):
    """Validate a temporary anchor; emit no newly approved samples."""
    sources = [s for s in scoped.get('sources', []) if isinstance(s, dict) and s.get('id') == SOURCE]
    items = [i for i in scoped.get('items', []) if isinstance(i, dict) and i.get('id') == OBJECTIVES[0]
             and i.get('source_id') == SOURCE]
    if len(sources) != 1 or len(items) != 1:
        raise ValueError('AL source or anchor missing')
    item = items[0]
    if not isinstance(item.get('positions'), list) or not item['positions'] or not isinstance(item.get('evidence'), list) or not item['evidence']:
        raise ValueError('AL sample check anchor missing')
    position, evidence = item['positions'][0], item['evidence'][0]
    check = {'item_id': item['id'], 'source_id': SOURCE, 'uf': 'AL', 'stage': position['stage'],
             'component': position.get('component') or position.get('area'), 'code': item['code'],
             'page': evidence['page'], 'artifact_sha256': sources[0]['sha256'],
             'text_sha256': _sha(item['text'].encode()), 'positions': copy.deepcopy(item['positions']),
             'evidence': copy.deepcopy(item['evidence']), 'literal_text_in_page': False,
             'position_attestation': {}}
    metadata = build_metadata(manifest, {**scoped, 'base_publication': PUBLICATION}, [check],
        base_sha=BASE_SHA, base_path=BASE_PATH, target_source=SOURCE, created_at=created_at,
        guarded_fingerprint=guarded_fingerprint, provenance=provenance)
    metadata['verification']['samples'] = []
    metadata['verification']['binding_scope'] = 'no sample approved; base samples require compositor anchor revalidation'
    return metadata


def prepare_reviewed_al_payload(root, *, created_at):
    """Authenticate fixed inputs and plan only; no receipt is written."""
    root = Path(root).resolve(strict=True)
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed AL producer code changed')
    manifest = json.loads(_read_verified(root, BASE_PATH, BASE_SHA, None, _MAX_MANIFEST))
    source = [s for s in manifest.get('sources', []) if isinstance(s, dict) and s.get('id') == SOURCE]
    if (len(source) != 1 or source[0].get('uf') != 'AL' or source[0].get('local_path') != PDF_PATH
            or source[0].get('sha256') != PDF_SHA):
        raise ValueError('AL document binding mismatch')
    pdf = _read_verified(root, PDF_PATH, PDF_SHA, None, _MAX_MANIFEST)
    if not pdf:
        raise ValueError('empty AL document')
    draft = _read_verified(root, DRAFT_PATH, DRAFT_SHA, None, _MAX_MANIFEST)
    base = collect_verified_base(root, BASE_PATH, BASE_SHA, PUBLICATION, target_source=SOURCE, target_uf='AL')
    verification = manifest.get('verification')
    samples = verification.get('samples') if isinstance(verification, dict) else None
    if not isinstance(samples, list) or any(not isinstance(s, dict) for s in samples):
        raise ValueError('base sample inventory missing')
    selected = {SOURCE, *base['national_sources']}
    scope = {'base_manifest_sha256': BASE_SHA, 'target_source_ids': [SOURCE],
             'context_source_ids': base['national_sources'],
             'sources': [s for s in manifest['sources'] if s['id'] in selected],
             'items': base['national'] + base['local'], 'relations': base['relations'],
             'samples': [s for s in samples if s.get('source_id') == SOURCE]}
    reviewed = prepare_al_ei_context(scope, draft, base['all_item_ids'])
    result = reviewed['scope']
    schema_path, schema_sha = manifest['schema_path'], manifest['schema_sha256']
    if not _read_verified(root, schema_path, schema_sha, None, _MAX_MANIFEST):
        raise ValueError('empty schema')
    provenance = {'method': 'reviewed-al-ei-context-draft/1', 'base_manifest_sha256': BASE_SHA,
                  'draft_sha256': DRAFT_SHA, 'source_pdf_sha256': PDF_SHA,
                  'producer_code_sha256': copy.deepcopy(_LOADED_CODE_HASHES),
                  'retained_sample_count_pending_revalidation': len(result['samples']),
                  'scope': 'source-level draft; documentary gates and successor remain unverified'}
    metadata = build_al_metadata(manifest, result, created_at=created_at,
        guarded_fingerprint=guarded_producer_fingerprint(root / schema_path), provenance=provenance)
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed AL producer code changed during preparation')
    for path, digest in ((BASE_PATH, BASE_SHA), (PDF_PATH, PDF_SHA), (DRAFT_PATH, DRAFT_SHA), (schema_path, schema_sha)):
        _read_verified(root, path, digest, None, _MAX_MANIFEST)
    plan = plan_receipt_resources(metadata, result['items'], result['relations'])
    if plan['relation_count'] != len(result['relations']):
        raise ValueError('writer would drop an affected relation')
    return {'metadata': metadata, 'items': result['items'], 'relations': result['relations'], 'plan': plan}


def write_reviewed_al_payload(claim, payload):
    """Write only with an already admitted claim matching this exact plan."""
    if (_code_hashes() != _LOADED_CODE_HASHES or not isinstance(payload, dict)
            or payload.get('plan') != claim.plan
            or payload.get('metadata', {}).get('reviewed_delta_provenance', {}).get('producer_code_sha256') != _LOADED_CODE_HASHES):
        raise ValueError('claim or reviewed AL producer binding mismatch')
    return write_claimed_receipt(claim, payload['metadata'], payload['items'], payload['relations'])
