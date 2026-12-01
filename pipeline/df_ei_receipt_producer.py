"""Prepare the reviewed DF EI split receipt in memory; no standalone admission.

The caller must authenticate its lease, inputs and mounts and supply a matching
ReceiptClaim. Documentary approval, isolation and successor preservation are
not established here. Imports precede fingerprinting.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from df_ei_split_scope import BASE_SHA, PDF_SHA, DRAFT_SHA, PLAN_SHA, BINDING_SHA, SOURCE, OLD, prepare_df_ei_split
from mt_ei_authenticated_base import _MAX_MANIFEST, _read_verified, collect_verified_base
from receipt_guarded_writer import write_claimed_receipt
from receipt_producer_fingerprint import guarded_producer_fingerprint
from receipt_resource_plan import plan_receipt_resources
from to_ei_receipt_producer import build_metadata

_ROOT = Path(__file__).resolve().parent.parent
_PUBLICATION = 'ca-update-eca79f490623fc39addc954989d5e83f'
_BASE = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
_PDF = 'data/raw/DF/df-cm-ei-2018.pdf'
_EVIDENCE = 'docs/evidence/source-audit-df/progressive-ei-20261105/'
_PINS = {'base': (_BASE, BASE_SHA), 'pdf': (_PDF, PDF_SHA),
         'draft': (_EVIDENCE + 'page100-split-delta-draft-v2-20261105.json', DRAFT_SHA),
         'plan': (_EVIDENCE + 'page100-sample-reanchoring-plan-20261105.json', PLAN_SHA),
         'binding': (_EVIDENCE + 'sample-binding.json', BINDING_SHA)}
_CODE = ('pipeline/df_ei_receipt_producer.py', 'pipeline/df_ei_split_scope.py',
         'pipeline/mt_ei_authenticated_base.py', 'pipeline/mt_ei_receipt_parts.py',
         'pipeline/to_ei_receipt_producer.py', 'pipeline/to_ei_receipt_scope.py',
         'pipeline/to_ei_delta_apply.py', 'pipeline/ingest.py', 'pipeline/runtime.py')

def _sha(value):
    return hashlib.sha256(value).hexdigest()

def _code_hashes():
    return {name: _sha((_ROOT / name).read_bytes()) for name in _CODE}

_LOADED_CODE_HASHES = _code_hashes()

def build_df_metadata(manifest, scoped, *, created_at, guarded_fingerprint, provenance):
    """Use a temporary bound anchor; emit no approved sample claims."""
    sources = [s for s in scoped.get('sources', []) if isinstance(s, dict) and s.get('id') == SOURCE]
    items = [i for i in scoped.get('items', []) if isinstance(i, dict) and i.get('id') == OLD and i.get('source_id') == SOURCE]
    if len(sources) != 1 or len(items) != 1:
        raise ValueError('DF source or reviewed item missing')
    item = items[0]
    if not isinstance(item.get('positions'), list) or not item['positions'] or not isinstance(item.get('evidence'), list) or not item['evidence']:
        raise ValueError('DF sample check anchor missing')
    position, evidence = item['positions'][0], item['evidence'][0]
    check = {'item_id': item['id'], 'source_id': SOURCE, 'uf': 'DF',
             'stage': position['stage'], 'component': position.get('component') or position.get('area'),
             'code': item['code'], 'page': evidence['page'], 'artifact_sha256': sources[0]['sha256'],
             'text_sha256': _sha(item['text'].encode()), 'positions': copy.deepcopy(item['positions']),
             'evidence': copy.deepcopy(item['evidence']), 'literal_text_in_page': False, 'position_attestation': {}}
    metadata = build_metadata(manifest, {**scoped, 'base_publication': _PUBLICATION}, [check],
        base_sha=BASE_SHA, base_path=_BASE, target_source=SOURCE, created_at=created_at,
        guarded_fingerprint=guarded_fingerprint, provenance=provenance)
    metadata['verification']['samples'] = []
    metadata['verification']['binding_scope'] = 'no sample approved; base samples require compositor anchor revalidation'
    return metadata

def prepare_reviewed_df_payload(root, *, created_at):
    """Authenticate fixed inputs and prepare a bounded plan; never write."""
    root = Path(root).resolve(strict=True)
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed DF producer code changed')
    raw = {key: _read_verified(root, path, digest, None, _MAX_MANIFEST) for key, (path, digest) in _PINS.items()}
    manifest = json.loads(raw['base'])
    source = [s for s in manifest.get('sources', []) if isinstance(s, dict) and s.get('id') == SOURCE]
    if (len(source) != 1 or source[0].get('uf') != 'DF' or source[0].get('local_path') != _PDF
            or source[0].get('sha256') != PDF_SHA):
        raise ValueError('DF document binding mismatch')
    base = collect_verified_base(root, _BASE, BASE_SHA, _PUBLICATION, target_source=SOURCE, target_uf='DF')
    verification = manifest.get('verification')
    samples = verification.get('samples') if isinstance(verification, dict) else None
    if not isinstance(samples, list) or any(not isinstance(s, dict) for s in samples):
        raise ValueError('base sample inventory missing')
    selected_sources = {SOURCE, *base['national_sources']}
    scope = {'base_manifest_sha256': BASE_SHA, 'target_source_ids': [SOURCE],
             'context_source_ids': base['national_sources'],
             'sources': [s for s in manifest['sources'] if s['id'] in selected_sources],
             'items': base['national'] + base['local'], 'relations': base['relations'],
             'samples': [s for s in samples if s.get('source_id') == SOURCE]}
    reviewed = prepare_df_ei_split(scope, raw['draft'], raw['plan'], raw['binding'], base['all_item_ids'])
    result = reviewed['scope']
    schema_path, schema_sha = manifest['schema_path'], manifest['schema_sha256']
    if not _read_verified(root, schema_path, schema_sha, None, _MAX_MANIFEST):
        raise ValueError('empty schema')
    provenance = {'method': 'reviewed-df-ei-split-draft/1', 'base_manifest_sha256': BASE_SHA,
                  'draft_sha256': DRAFT_SHA, 'sample_plan_sha256': PLAN_SHA, 'binding_sha256': BINDING_SHA,
                  'source_pdf_sha256': PDF_SHA, 'producer_code_sha256': copy.deepcopy(_LOADED_CODE_HASHES),
                  'invalidated_active_sample_ids': [s['item_id'] for s in reviewed['invalidated_active_samples']],
                  'retained_active_sample_count_pending_revalidation': len(result['samples']),
                  'scope': 'source-level draft; editorial decision, documentary gates and successor remain unverified'}
    metadata = build_df_metadata(manifest, result, created_at=created_at,
        guarded_fingerprint=guarded_producer_fingerprint(root / schema_path), provenance=provenance)
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed DF producer code changed during preparation')
    for path, digest in [*_PINS.values(), (schema_path, schema_sha)]:
        _read_verified(root, path, digest, None, _MAX_MANIFEST)
    plan = plan_receipt_resources(metadata, result['items'], result['relations'])
    if plan['relation_count'] != len(result['relations']):
        raise ValueError('writer would drop an affected relation')
    return {'metadata': metadata, 'items': result['items'], 'relations': result['relations'], 'plan': plan}

def write_reviewed_df_payload(claim, payload):
    if (_code_hashes() != _LOADED_CODE_HASHES or not isinstance(payload, dict)
            or payload.get('plan') != claim.plan
            or payload.get('metadata', {}).get('reviewed_delta_provenance', {}).get('producer_code_sha256') != _LOADED_CODE_HASHES):
        raise ValueError('claim or reviewed DF producer binding mismatch')
    return write_claimed_receipt(claim, payload['metadata'], payload['items'], payload['relations'])
