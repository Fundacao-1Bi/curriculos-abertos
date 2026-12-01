"""Conservative MT source-receipt *planning*, without admission or output.

Only an independently admitted QaExecutor worker may use the guarded writer.
This module has no CLI and cannot create a claim, receipt or publication.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator

from mt_ei_authenticated_base import (
    _BASE_PATH, _BASE_SHA, _DELTA_PATH, _DELTA_SHA, _PUBLICATION,
    _MAX_MANIFEST, _read_verified, prepare_pinned_parts,
)
from mt_ei_receipt_parts import SOURCE, EXPECTED_CODES
from receipt_producer_fingerprint import guarded_producer_fingerprint
from receipt_resource_plan import plan_receipt_resources
from receipt_guarded_writer import write_claimed_receipt
from to_ei_receipt_producer import build_metadata

_ROOT = Path(__file__).resolve().parent.parent
_PDF_PATH = 'data/raw/MT/mt-drc-ei-primario-2018.pdf'
_PDF_SHA = '2e09792783f770cb97325ebf3acc92ad672988a168519de9d84bdd5ac20eb30c'
_AGE_DELTA_PATH = 'docs/evidence/source-audit-mt-ei-progressive-20261105/existing-age-delta-draft-v2-20261105.json'
_AGE_DELTA_SHA = '031a5be67889367e6571fc4c0c3d12cbd5258d53adff9986b9cfa809765897e7'
_TEXT_PROOF_SHA = '7a26a1794429d49d55f74c4000acaced67c7b7b34440440a347f83b4a7cfcd90'
_AGE_SHARD_SHA = '2ecaf03f5aeb0c5a0d628f873be7d73bccd82caff0900193312d082c463196c4'
_CODE = ('pipeline/mt_ei_receipt_producer.py', 'pipeline/mt_ei_authenticated_base.py',
         'pipeline/mt_ei_receipt_parts.py', 'pipeline/to_ei_receipt_producer.py',
         'pipeline/to_ei_receipt_scope.py')


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _object_hash(value):
    return _sha(json.dumps(value, ensure_ascii=False, sort_keys=True,
                           separators=(',', ':'), allow_nan=False).encode())


def apply_existing_age_delta(parts, delta, *, schema_sha, validate):
    """Apply only the 87 authenticated position postimages, retaining all else.

    Caller authenticates the complete delta bytes and schema before calling.
    Historic samples are handled by the caller; this does not accept any of
    them or validate the hierarchy and documentary scope.
    """
    if (not isinstance(delta, dict)
        or delta.get('schema') != 'mt-ei-existing-age-delta-draft/1'
        or delta.get('status') != 'draft_not_ingestible'
        or delta.get('base_manifest_sha256') != _BASE_SHA
        or delta.get('pdf_sha256') != _PDF_SHA
        or delta.get('text_proof_sha256') != _TEXT_PROOF_SHA
        or delta.get('shard_sha256') != _AGE_SHARD_SHA
        or delta.get('schema_sha256') != schema_sha):
        raise ValueError('MT age delta binding mismatch')
    changes = delta.get('changes')
    if not isinstance(changes, list) or len(changes) != 87 or any(not isinstance(x, dict) for x in changes):
        raise ValueError('MT age delta count mismatch')
    ids = [x.get('id') for x in changes]
    if any(not isinstance(x, str) or not x for x in ids) or len(set(ids)) != 87:
        raise ValueError('MT age delta identities invalid')
    by_id = {x['id']: x for x in changes}
    items = parts.get('items')
    if not isinstance(items, list) or any(not isinstance(x, dict) for x in items):
        raise ValueError('MT receipt item inventory invalid')
    found = set(); result = []
    for before in items:
        item_id = before.get('id')
        if item_id not in by_id:
            result.append(copy.deepcopy(before)); continue
        if item_id in found:
            raise ValueError('duplicate MT age target')
        found.add(item_id)
        change = by_id[item_id]; after = change.get('after')
        if (not isinstance(after, dict) or before.get('source_id') != SOURCE
            or after.get('source_id') != SOURCE or before.get('uf') != 'MT'
            or after.get('uf') != 'MT' or after.get('id') != item_id
            or _object_hash(before) != change.get('before_sha256')
            or _object_hash(after) != change.get('after_sha256')
            or {k: v for k, v in before.items() if k != 'positions'} !=
               {k: v for k, v in after.items() if k != 'positions'}
            or not isinstance(before.get('positions'), list) or len(before['positions']) != 1
            or not isinstance(after.get('positions'), list) or len(after['positions']) != 1
            or before['positions'][0].get('age_group') is not None
            or after['positions'][0].get('position_origin') != 'explicit_printed_table_header'):
            raise ValueError('MT age target preimage or postimage mismatch')
        validate(after)
        result.append(copy.deepcopy(after))
    if found != set(ids):
        raise ValueError('MT age target missing')
    updated = copy.deepcopy(parts)
    updated['items'] = result
    return updated, found


def normalize_six_age_positions(parts, source_delta, *, validate):
    """Represent printed age headers as searchable group and literal label.

    The six additions must match the authenticated source draft in full. Only
    the age_group and age_label fields are changed; the printed header remains
    in age_label and the existing position evidence is retained unchanged.
    """
    additions = source_delta.get('additions') if isinstance(source_delta, dict) else None
    if not isinstance(additions, list) or len(additions) != 6 or any(not isinstance(x, dict) for x in additions):
        raise ValueError('MT six additions missing')
    by_id = {x.get('id'): x for x in additions}
    if (len(by_id) != 6 or any(not isinstance(x, str) or not x for x in by_id)
        or {x.get('code') for x in additions} != EXPECTED_CODES):
        raise ValueError('MT six addition identity mismatch')
    headers = {
        '02': ('Crianças bem pequenas', 'Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)'),
        '03': ('Crianças pequenas', 'Crianças pequenas (4 anos a 5 anos e 11 meses)'),
    }
    result = []; changes = []; found = set()
    for before in parts['items']:
        item_id = before.get('id')
        if item_id not in by_id:
            result.append(copy.deepcopy(before)); continue
        if item_id in found or before != by_id[item_id] or before.get('source_id') != SOURCE:
            raise ValueError('MT six addition preimage mismatch')
        found.add(item_id)
        positions = before.get('positions')
        if not isinstance(positions, list) or len(positions) != 1 or not isinstance(positions[0], dict):
            raise ValueError('MT six position missing')
        position = positions[0]; code = before['code']; group, label = headers[code[2:4]]
        evidence = position.get('position_evidence')
        if (position.get('age_group') != label or position.get('age_label') is not None
            or position.get('position_origin') != 'explicit_printed_table_header'
            or not isinstance(evidence, dict) or evidence.get('source_id') != SOURCE
            or evidence.get('page') != 43 or evidence.get('excerpt') != label):
            raise ValueError('MT six printed header binding mismatch')
        after = copy.deepcopy(before)
        after['positions'][0]['age_group'] = group
        after['positions'][0]['age_label'] = label
        validate(after)
        changes.append({'item_id':item_id, 'before_sha256':_object_hash(before),
                        'after_sha256':_object_hash(after)})
        result.append(after)
    if found != set(by_id):
        raise ValueError('MT six addition missing')
    updated = copy.deepcopy(parts); updated['items'] = result
    return updated, sorted(changes, key=lambda row: row['item_id'])


def _code_hashes():
    return {name: _sha((_ROOT / name).read_bytes()) for name in _CODE}


_LOADED_CODE_HASHES = _code_hashes()


def build_mt_metadata(manifest, parts, *, created_at, guarded_fingerprint, provenance):
    """Build pending metadata, without claiming any sample approval.

    The common builder's binding validation is exercised using one proposed
    item, then the temporary check is discarded. The compositor is responsible
    for retaining only unchanged historic samples after validating their anchors.
    Inputs to this function must already be independently authenticated.
    """
    sources = [s for s in manifest.get('sources', [])
               if isinstance(s, dict) and (s.get('id') == SOURCE or s.get('uf') == 'BR')]
    target = [s for s in sources if s.get('id') == SOURCE]
    proposed = [x for x in parts.get('items', []) if isinstance(x, dict)
                and x.get('source_id') == SOURCE and x.get('code') == 'EI02TS01']
    if len(target) != 1 or len(proposed) != 1:
        raise ValueError('MT source or reviewed item missing')
    item = proposed[0]
    if not isinstance(item.get('positions'), list) or not item['positions'] or not isinstance(item.get('evidence'), list) or not item['evidence']:
        raise ValueError('MT sample check anchor missing')
    position, evidence = item['positions'][0], item['evidence'][0]
    check = {'item_id': item['id'], 'source_id': SOURCE, 'uf': 'MT',
             'stage': position['stage'], 'component': position.get('component') or position.get('area'),
             'code': item['code'], 'page': evidence['page'], 'artifact_sha256': target[0]['sha256'],
             'text_sha256': _sha(item['text'].encode()), 'positions': copy.deepcopy(item['positions']),
             'evidence': copy.deepcopy(item['evidence']), 'literal_text_in_page': False,
             'position_attestation': {}}
    scoped = {**parts, 'sources': sources, 'base_publication': _PUBLICATION,
              'base_manifest_sha256': _BASE_SHA}
    metadata = build_metadata(manifest, scoped, [check], base_sha=_BASE_SHA, base_path=_BASE_PATH,
                              target_source=SOURCE, created_at=created_at,
                              guarded_fingerprint=guarded_fingerprint, provenance=provenance)
    metadata['verification']['samples'] = []
    metadata['verification']['binding_scope'] = (
        'no new sample accepted; historical base samples require compositor anchor revalidation')
    return metadata


def prepare_reviewed_mt_payload(root, *, created_at):
    """Read pinned inputs and compute a bounded writer plan in memory only."""
    root = Path(root).resolve(strict=True)
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed MT producer code changed')
    manifest = json.loads(_read_verified(root, _BASE_PATH, _BASE_SHA, None, _MAX_MANIFEST))
    _read_verified(root, _PDF_PATH, _PDF_SHA, None, _MAX_MANIFEST)
    source = [s for s in manifest.get('sources', []) if isinstance(s, dict) and s.get('id') == SOURCE]
    if len(source) != 1 or source[0].get('local_path') != _PDF_PATH or source[0].get('sha256') != _PDF_SHA:
        raise ValueError('MT document binding mismatch')
    parts = prepare_pinned_parts(root)
    schema_path, schema_sha = manifest['schema_path'], manifest['schema_sha256']
    schema_bytes = _read_verified(root, schema_path, schema_sha, None, _MAX_MANIFEST)
    if not schema_bytes:
        raise ValueError('empty schema')
    age_bytes = _read_verified(root, _AGE_DELTA_PATH, _AGE_DELTA_SHA, None, _MAX_MANIFEST)
    schema = json.loads(schema_bytes)
    validator = Draft202012Validator({'$ref': '#/$defs/Learning', '$defs': schema['$defs']})
    parts, age_ids = apply_existing_age_delta(parts, json.loads(age_bytes), schema_sha=schema_sha,
                                               validate=validator.validate)
    six_bytes = _read_verified(root, _DELTA_PATH, _DELTA_SHA, None, _MAX_MANIFEST)
    parts, six_age_changes = normalize_six_age_positions(parts, json.loads(six_bytes),
                                                          validate=validator.validate)
    samples = manifest.get('verification', {}).get('samples')
    if not isinstance(samples, list) or any(not isinstance(s, dict) for s in samples):
        raise ValueError('invalid historic sample inventory')
    invalidated = [{'item_id': s['item_id'], 'sample_sha256': _object_hash(s),
                    'status': 'pending_position_revalidation'}
                   for s in samples if s.get('item_id') in age_ids]
    provenance = {'method': 'reviewed-mt-ei-six-cells-and-87-age-positions/1', 'base_manifest_sha256': _BASE_SHA,
                  'source_delta_sha256': _DELTA_SHA, 'producer_code_sha256': copy.deepcopy(_LOADED_CODE_HASHES),
                  'source_pdf_sha256': _PDF_SHA,
                  'existing_age_delta_sha256': _AGE_DELTA_SHA,
                  'six_age_representation_changes': six_age_changes,
                  'invalidated_position_samples': invalidated,
                  'scope': 'source-level draft; hierarchy, documentary gates and successor unverified'}
    metadata = build_mt_metadata(manifest, parts, created_at=created_at,
                                 guarded_fingerprint=guarded_producer_fingerprint(root / schema_path),
                                 provenance=provenance)
    if (_code_hashes() != _LOADED_CODE_HASHES
            or _sha(_read_verified(root, _BASE_PATH, _BASE_SHA, None, _MAX_MANIFEST)) != _BASE_SHA
            or _sha(_read_verified(root, _DELTA_PATH, _DELTA_SHA, None, _MAX_MANIFEST)) != _DELTA_SHA
            or _sha(_read_verified(root, _PDF_PATH, _PDF_SHA, None, _MAX_MANIFEST)) != _PDF_SHA
            or _sha(_read_verified(root, _AGE_DELTA_PATH, _AGE_DELTA_SHA, None, _MAX_MANIFEST)) != _AGE_DELTA_SHA
            or _sha(_read_verified(root, schema_path, schema_sha, None, _MAX_MANIFEST)) != schema_sha):
        raise ValueError('reviewed MT inputs changed during preparation')
    plan = plan_receipt_resources(metadata, parts['items'], parts['relations'])
    if plan['relation_count'] != len(parts['relations']):
        raise ValueError('writer would drop an affected relation')
    return {'metadata': metadata, 'items': parts['items'], 'relations': parts['relations'], 'plan': plan}


def write_reviewed_mt_payload(claim, payload):
    """Write only through an existing admitted claim; never acquires a lease."""
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed MT producer code changed before writing')
    if (not isinstance(payload, dict) or payload.get('plan') != claim.plan
            or payload.get('metadata', {}).get('reviewed_delta_provenance', {}).get('producer_code_sha256') != _LOADED_CODE_HASHES):
        raise ValueError('claim or reviewed MT producer binding mismatch')
    return write_claimed_receipt(claim, payload['metadata'], payload['items'], payload['relations'])
