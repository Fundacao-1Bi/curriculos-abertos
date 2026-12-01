"""Prepare a conservative reviewed MS-EI source-update payload.

Preparation is read-only and requires an authenticated complete ECA scope. It
is not an executor, a receipt, or a documentary approval. Existing samples are
carried forward only when their complete item and anchors are unchanged; samples
of changed items and new drafts still need documentary review. The caller must
acquire a lease, pin inputs and budget, and use the guarded writer.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from ms_ei_receipt_scope import (
    BASE_PATH, BASE, BASE_SHA, SOURCE, DELTA_PATH, DELTA_SHA,
    BINDING_PATH, BINDING_SHA, PDF_SHA, prepare_reviewed_ms,
)
from to_ei_receipt_producer import build_metadata
from receipt_producer_fingerprint import guarded_producer_fingerprint
from receipt_resource_plan import plan_receipt_resources
from receipt_guarded_writer import write_claimed_receipt

_CODE_PATHS = ('pipeline/ms_ei_receipt_producer.py', 'pipeline/ms_ei_receipt_scope.py',
               'pipeline/ms_ei_position_update.py', 'pipeline/to_ei_receipt_scope.py',
               'pipeline/to_ei_receipt_producer.py')
_MODULE_ROOT = Path(__file__).resolve().parent.parent


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode()


def preserve_unchanged_samples(manifest, scoped, target_source):
    """Carry forward only samples of byte-equivalent parsed source items.

    The base item preimages must come from the authenticated base shards, not
    from reversing the delta. An unchanged sample is preserved as historical
    evidence; this routine does not certify its documentary or visual review.
    """
    verification = manifest.get('verification')
    samples = verification.get('samples') if isinstance(verification, dict) else None
    base_items = scoped.get('base_target_items')
    if not isinstance(samples, list) or not isinstance(base_items, list):
        raise ValueError('base samples or authenticated preimages missing')
    source_rows = [s for s in scoped.get('sources', []) if s.get('id') == target_source]
    if len(source_rows) != 1:
        raise ValueError('target source missing or ambiguous')
    source = source_rows[0]
    def index(rows):
        result = {}
        for item in rows:
            if not isinstance(item, dict) or item.get('source_id') != target_source:
                continue
            item_id = item.get('id')
            if not isinstance(item_id, str) or not item_id or item_id in result:
                raise ValueError('duplicate or invalid target item')
            result[item_id] = item
        return result
    old = index(base_items)
    new = index(scoped.get('items', []))
    if not old or set(old) != set(new):
        raise ValueError('base and candidate target sets differ')
    kept, dropped, keys = [], [], set()
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError('invalid base sample')
        if sample.get('source_id') != target_source:
            continue
        item_id = sample.get('item_id')
        key = (sample.get('uf'), sample.get('stage'), sample.get('component'), item_id)
        if not all(isinstance(v, str) and v for v in key) or key in keys:
            raise ValueError('invalid or duplicate target sample')
        keys.add(key)
        before, after = old.get(item_id), new.get(item_id)
        if before is None or after is None:
            raise ValueError('base sample item missing')
        if _canonical(before) != _canonical(after):
            dropped.append({'item_id': item_id, 'reason': 'item_changed_requires_revalidation'})
            continue
        page = sample.get('page')
        if (sample.get('uf') != source.get('uf') or before.get('uf') != sample.get('uf')
                or sample.get('artifact_sha256') != source.get('sha256')
                or 'code' not in sample or 'code' not in before
                or (sample['code'] is not None and not isinstance(sample['code'], str))
                or sample.get('code') != before.get('code')
                or type(page) is not int or page < 1
                or type(sample.get('literal_text_in_page')) is not bool
                or not isinstance(before.get('positions'), list)
                or not any(isinstance(p, dict) and p.get('stage') == sample['stage']
                           and (p.get('component') or p.get('area')) == sample['component']
                           for p in before['positions'])
                or not isinstance(before.get('evidence'), list)
                or not any(isinstance(e, dict) and e.get('source_id') == target_source
                           and type(e.get('page')) is int and e['page'] == page
                           and isinstance(e.get('excerpt'), str) and e['excerpt'].strip()
                           for e in before['evidence'])):
            raise ValueError('unchanged sample anchor mismatch')
        text = before.get('text')
        if not isinstance(text, str) or not text:
            raise ValueError('unchanged sample text missing')
        if 'text_sha256' in sample and sample['text_sha256'] != _sha(text.encode()):
            raise ValueError('unchanged sample text hash mismatch')
        if ('positions' in sample and _canonical(sample['positions']) != _canonical(before['positions'])
                or 'evidence' in sample and _canonical(sample['evidence']) != _canonical(before['evidence'])):
            raise ValueError('unchanged sample embedded anchor mismatch')
        if 'year_stratum' in sample:
            year = sample['year_stratum']
            if (type(year) is not int or year < 1 or year > 12
                    or not any(isinstance(p, dict) and p.get('stage') == sample['stage']
                               and (p.get('component') or p.get('area')) == sample['component']
                               and isinstance(p.get('years'), list)
                               and any(type(y) is int and y == year for y in p['years'])
                               for p in before['positions'])):
                raise ValueError('unchanged sample year mismatch')
        kept.append(copy.deepcopy(sample))
    return kept, dropped


def _code_hashes():
    return {name: _sha((_MODULE_ROOT / name).read_bytes()) for name in _CODE_PATHS}


_LOADED_CODE_HASHES = _code_hashes()


def build_ms_metadata(manifest, scoped, *, base_sha, base_path, target_source,
                      created_at, guarded_fingerprint, provenance):
    """Build metadata with changed-source coverage conservatively pending.

    The shared builder verifies each draft against the source-level records and
    carries its conservative cross-source dependency checks. Placeholder proof
    fields exist only during this in-memory validation and are discarded before
    returning: they never attest that a sample was reviewed. Unapproved drafts
    are recorded separately and do not populate the active sample collection.
    """
    drafts = scoped.get('sample_drafts')
    if not isinstance(drafts, list) or not drafts:
        raise ValueError('sample drafts missing')
    check_samples = []
    for draft in drafts:
        if not isinstance(draft, dict) or draft.get('status') != 'draft_unaccepted_requires_documentary_gate':
            raise ValueError('draft must remain unaccepted')
        sample = {key: copy.deepcopy(draft[key]) for key in (
            'item_id', 'source_id', 'uf', 'stage', 'component', 'code', 'page',
            'artifact_sha256', 'text_sha256', 'positions', 'evidence')}
        sample.update(literal_text_in_page=False, position_attestation={})
        check_samples.append(sample)
    metadata = build_metadata(manifest, scoped, check_samples, base_sha=base_sha,
        base_path=base_path, target_source=target_source, created_at=created_at,
        guarded_fingerprint=guarded_fingerprint, provenance=provenance)
    preserved, dropped = preserve_unchanged_samples(manifest, scoped, target_source)
    metadata['verification']['samples'] = preserved
    metadata['verification']['pending_sample_drafts'] = copy.deepcopy(drafts)
    metadata['verification']['sample_preservation'] = {
        'method': 'unchanged-complete-base-item-and-anchor-v1',
        'base_manifest_sha256': base_sha,
        'preserved_count': len(preserved),
        'changed_item_samples': dropped,
        'scope': 'historical samples preserved, not newly reviewed; changed items require revalidation',
    }
    metadata['verification']['binding_scope'] = (
        'unchanged historical samples retained; new drafts unaccepted; documentary gates and successor remain unverified')
    return metadata


def prepare_reviewed_ms_payload(root, *, created_at):
    """Prepare complete source/context and relations with fixed reviewed inputs."""
    root = Path(root).resolve(strict=True)
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed producer code changed')
    manifest_bytes = (root / BASE_PATH).read_bytes()
    delta_bytes = (root / DELTA_PATH).read_bytes()
    binding_bytes = (root / BINDING_PATH).read_bytes()
    if (_sha(manifest_bytes) != BASE_SHA or _sha(delta_bytes) != DELTA_SHA
            or _sha(binding_bytes) != BINDING_SHA):
        raise ValueError('reviewed input hash mismatch')
    manifest = json.loads(manifest_bytes)
    if manifest.get('id') != BASE:
        raise ValueError('base identity mismatch')
    scoped = prepare_reviewed_ms(root)
    schema = root / manifest['schema_path']
    if not schema.is_file() or _sha(schema.read_bytes()) != manifest['schema_sha256']:
        raise ValueError('base schema changed')
    provenance = {'method': 'reviewed-ms-ei-position-delta/1',
                  'base_manifest_sha256': BASE_SHA, 'source_delta_sha256': DELTA_SHA,
                  'sample_drafts_binding_sha256': BINDING_SHA, 'source_pdf_sha256': PDF_SHA,
                  'relation_method': 'exact-base-relations',
                  'position_postprocess': 'preserve-printed-age-header-as-label-and-normalize-group-v1',
                  'producer_code_sha256': copy.deepcopy(_LOADED_CODE_HASHES),
                  'scope': 'automated source-level preparation; no sample, whole-source or national acceptance'}
    metadata = build_ms_metadata(manifest, scoped, base_sha=BASE_SHA, base_path=BASE_PATH,
        target_source=SOURCE, created_at=created_at,
        guarded_fingerprint=guarded_producer_fingerprint(schema), provenance=provenance)
    if (_code_hashes() != _LOADED_CODE_HASHES or _sha((root / BASE_PATH).read_bytes()) != BASE_SHA
            or _sha((root / DELTA_PATH).read_bytes()) != DELTA_SHA
            or _sha((root / BINDING_PATH).read_bytes()) != BINDING_SHA):
        raise ValueError('reviewed producer or inputs changed during preparation')
    plan = plan_receipt_resources(metadata, scoped['items'], scoped['relations'])
    if plan['relation_count'] != len(scoped['relations']):
        raise ValueError('writer would drop an affected relation')
    return {'metadata': metadata, 'items': scoped['items'], 'relations': scoped['relations'],
            'plan': plan, 'preservation': scoped['preservation']}


def write_reviewed_ms_payload(claim, payload):
    """Write only to an already admitted guarded claim; no lease is acquired."""
    if _code_hashes() != _LOADED_CODE_HASHES:
        raise ValueError('reviewed producer code changed before writing')
    if (not isinstance(payload, dict) or payload.get('plan') != claim.plan
            or payload.get('metadata', {}).get('reviewed_delta_provenance', {}).get('producer_code_sha256') != _LOADED_CODE_HASHES):
        raise ValueError('claim or reviewed producer binding mismatch')
    return write_claimed_receipt(claim, payload['metadata'], payload['items'], payload['relations'])
