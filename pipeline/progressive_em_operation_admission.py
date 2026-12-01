"""Fail-closed execution fence for the scoped SE CN metadata-only composer run.

The entry is an operator-supplied scope record, not an acceptance receipt or a
cryptographic identity claim. The caller must explicitly opt in by pinning it
on the Composer CLI. Its contents are checked against current pinned files and
the Composer's newly recomputed preflight before the first output is written.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import re
import datetime as dt
import sys


SCHEMA = 'curriculos/progressive-em-private-operation-entry/1'
OPERATION = 'private_se_cn_canonical_sample_metadata_composition'
VALIDATOR_PATH = 'pipeline/progressive_em_operation_admission.py'
ENTRY_PATH = 'var/jobs/em-reconcile-20261117-r1/reconciled-entry-v3.json'
ENTRY_SHA256 = '1c3377435920370cf532b2652896ea4e75425560df9607d9465df021d5924795'
TARGETS = {
    'ca:se-curriculo-em:2bcf5ccdca6991349727': {
        'code': 'EM13CNT206', 'page': 118,
        'review_path': 'var/jobs/em-national-20261117-r2/se-cn-canonical-package-v1/em13cnt206-reviewed-national-occurrence-v1.json',
        'review_sha256': 'ccc68557a6c29fdf75b394b3169e9ba971313746a8825bc8ffd33bfb8bf8772b',
        'national_item_id': 'ca:br-bncc-2018:EM13CNT206',
        'national_item_sha256': '6af5ed4e48bc364b19081984bc01ec6992592d8ea2b3c257643c769501578eb8',
        'national_text_sha256': '463f6589d4f6c63766e2c71a26a350ebe05474dc2502eaac5375a9c1d3019f37',
    },
    'ca:se-curriculo-em:b392367483e55961f3c1': {
        'code': 'EM13CNT302', 'page': 121,
        'review_path': 'var/jobs/em-national-20261117-r2/se-cn-canonical-package-v1/em13cnt302-reviewed-national-occurrence-v1.json',
        'review_sha256': '19f234eab0c98dced63c977970abef81a75db674ded016366940bb8407fdb7b5',
        'national_item_id': 'ca:br-bncc-2018:EM13CNT302',
        'national_item_sha256': '35490e720a0f56827fce88aa898b704bd7f06f9157ccb11f3a270239776911dd',
        'national_text_sha256': '7f0a87576d69d4524bbacb7cb57b98e76cfafa0855b99e6be51e8cb9d63fef05',
    },
}
BASE_MANIFEST_PATH = 'data/bundles/em-long-run-se-successor-20261116-r2/snapshot.manifest.json'
BASE_MANIFEST_SHA256 = '9b59ceb5a26733cd1dadaed8cfc874ea49a873a5e3d3f4120aee96773825dc5f'
SOURCE_PATH = 'data/raw/SE/se-curriculo-em.pdf'
SOURCE_SHA256 = '91fb4796d01e14370b67d0ca11b7069438a4127ff9c13c068ed2a6f65c3cb69b'
OUTPUT_DIRECTORY = 'data/bundles/ca-b955-se-cn-sample-only-proposed-v4'
HISTORICAL_ENTRY_PATH = 'docs/evidence/em-delivery-20261116/long-run-entry.json'
HISTORICAL_ENTRY_SHA256 = '66be7d80412af4258d66609ac9964523b269163272b5fe532904fa0382a78877'
EXPECTED_AM_SHA256 = '46dd801703b5bca3a849df1c8b16fef800f4d07538bf177797cb1ee1f3640313'
AM_ACTUAL_PATH = 'data/raw/AM/am-rca-em.pdf'
AM_PRESERVED_PATH = 'data/raw/AM/am-native-em.pdf'
AM_ACTUAL_SHA256 = '5e3fbf40f0c1213b6ede5ba8a0e07ed1177c17986f4ef90bd0f6a21884be358a'


def _hash(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _sha(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _file(root: Path, ref: dict, label: str, canonical):
    if not isinstance(ref, dict) or set(ref) != {'path', 'sha256'} or not _sha(ref.get('sha256')):
        raise ValueError('Malformed operation-entry pin: ' + label)
    rel = ref['path']
    if not isinstance(rel, str) or not rel or Path(rel).is_absolute():
        raise ValueError('Invalid operation-entry path: ' + label)
    path = (root / rel).resolve(strict=True)
    if not path.is_relative_to(root) or path == root or not path.is_file():
        raise ValueError('Operation-entry path escapes workspace or is not a file: ' + label)
    raw = path.read_bytes()
    if _hash(raw) != ref['sha256']:
        raise ValueError('Operation-entry SHA mismatch: ' + label)
    return path, raw


def _json(root: Path, ref: dict, label: str, canonical):
    path, raw = _file(root, ref, label, canonical)
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as error:
        raise ValueError('Invalid pinned JSON evidence: ' + label) from error
    if not isinstance(value, (dict, list)):
        raise ValueError('Pinned JSON evidence must be object/array: ' + label)
    return path, value


def _check_ref(ref, path, sha256, label):
    if ref != {'path': path, 'sha256': sha256}:
        raise ValueError('Operation entry does not pin exact ' + label)


def _find_check(gate, check_id):
    return next((x for x in gate.get('checks', []) if isinstance(x, dict) and x.get('id') == check_id), None)


def _verify_gate(root, entry, base, canonical):
    gate_ref = entry.get('current_code_gate')
    path, gate = _json(root, gate_ref, 'current progressive-em gate', canonical)
    if not str(path.relative_to(root)).startswith('var/jobs/em-national-20261117-r3/'):
        raise ValueError('Gate report must belong to the current r3 run')
    if (gate.get('profile') != 'progressive-em' or gate.get('passed') is not False
            or gate.get('publication') != base.get('id')
            or gate.get('bundle_sha256') != BASE_MANIFEST_SHA256):
        raise ValueError('Current gate pin does not describe the failed progressive-em base')
    data_check = _find_check(gate, 'DAT-01/DAT-02/DAT-05')
    if not data_check or data_check.get('status') != 'failed':
        raise ValueError('AM mismatch must remain a failed data check')
    am_error = any(isinstance(error, dict) and error.get('source_id') == 'am-rca-em'
                   and error.get('issue') == 'primary_artifact_hash_mismatch'
                   for error in data_check.get('details', {}).get('errors', []))
    if not am_error:
        raise ValueError('Current gate no longer surfaces the AM primary-artifact mismatch')
    scope_check = _find_check(gate, 'EM-SCOPE/ESC-02')
    if not scope_check or scope_check.get('status') != 'failed':
        raise ValueError('National FGB scope failure must remain visible')
    retention_path, retention = _json(root, entry.get('parent_retention'), 'parent retention ledger', canonical)
    if not str(retention_path.relative_to(root)).startswith('var/jobs/em-national-20261117-r3/'):
        raise ValueError('Gate retention must belong to the current r3 run')
    gate_records = [x for x in retention.get('resources', {}).get('heavy_resources', [])
                    if x.get('id', '').startswith('current-code-') and x.get('state', '').startswith('completed_retained_gate')]
    matching_output = any(o.get('path') == str(path.relative_to(root))
                          and o.get('sha256') == gate_ref['sha256']
                          for x in gate_records for o in x.get('observed_outputs', []))
    if not matching_output:
        raise ValueError('Pinned failed gate is not registered as an observed output in its pinned retention')
    gate_inputs = {i.get('path'): i.get('sha256') for x in gate_records
                   if any(o.get('path') == str(path.relative_to(root)) for o in x.get('observed_outputs', []))
                   for i in x.get('inputs', [])}
    if not gate_inputs:
        raise ValueError('Pinned gate retention lacks its exact code/input pins')
    for relative, expected in gate_inputs.items():
        _, _ = _file(root, {'path': relative, 'sha256': expected}, 'gate input ' + relative, canonical)
    return path, gate, retention


def _verify_registered_operation(entry, ledger, plan, plan_sha, canonical):
    ret_ref = entry.get('operation_retention')
    inventory_ref = entry.get('resource_inventory')
    preflight_ref = entry.get('preflight')
    plan_ref = entry.get('plan')
    gate_ref = entry.get('current_code_gate')
    refs = [ret_ref, inventory_ref, preflight_ref, plan_ref, entry.get('base_manifest'),
            entry.get('source_pdf'), gate_ref, entry.get('validator')]
    required = {(ref.get('path'), ref.get('sha256')) for ref in refs if isinstance(ref, dict)}
    operations = [x for x in ledger.get('resources', {}).get('heavy_resources', [])
                  if x.get('id') == OPERATION]
    if len(operations) != 1:
        raise ValueError('Parent retention ledger must contain exactly one registered CN operation')
    row = operations[0]
    if row.get('state') != 'registered' or not row.get('owner') or not row.get('purpose'):
        raise ValueError('CN operation ledger row is not registered with an owner and purpose')
    row_inputs = {(x.get('path'), x.get('sha256')) for x in row.get('inputs', []) if isinstance(x, dict)}
    if not required <= row_inputs:
        raise ValueError('Parent retention row does not pin all exact CN operation inputs')
    if entry.get('output_directory') != OUTPUT_DIRECTORY or OUTPUT_DIRECTORY not in row.get('outputs', []):
        raise ValueError('Parent retention row does not declare the exact private output directory')
    budget = row.get('budget', {})
    if (budget.get('workers') != 1 or budget.get('minimum_free_gib') != 20
            or budget.get('max_disk_bytes') != 268435456
            or budget.get('max_output_bytes') != plan.get('execution', {}).get('max_output_bytes')
            or budget.get('estimated_peak_memory_bytes') != 6442450944):
        raise ValueError('Parent retention operation budget differs from the execution plan')


def validate_operation_entry_header(root, plan_path, plan, plan_sha, operation_entry_ref, canonical):
    """Reject an unpinned or unregistered entry before Composer reads shards."""
    root = Path(root).resolve(strict=True)
    entry_path, raw = _file(root, operation_entry_ref, 'external operation entry', canonical)
    try:
        entry = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as error:
        raise ValueError('Invalid operation entry JSON') from error
    if not isinstance(entry, dict) or entry.get('schema') != SCHEMA or entry.get('operation') != OPERATION:
        raise ValueError('Unsupported operation entry schema or operation')
    required_fields = {'schema', 'operation', 'validator', 'reconciled_entry', 'current_code_gate',
                       'parent_retention', 'base_manifest', 'source_pdf', 'am_actual', 'am_preserved',
                       'plan', 'operation_retention', 'preflight', 'resource_inventory', 'runtime',
                       'target_samples', 'scope', 'output_directory'}
    if set(entry) != required_fields or any(k in entry for k in ('permission', 'approved', 'ready', 'acceptance', 'national_acceptance')):
        raise ValueError('Operation entry has missing/unknown fields or asserts permission/readiness')
    if entry.get('runtime') != {'implementation': 'cpython', 'version': '3.11.15'}:
        raise ValueError('CN operation entry requires its pinned CPython 3.11.15 runtime')
    if sys.implementation.name != 'cpython' or sys.version.split()[0] != '3.11.15':
        raise ValueError('CN operation entry requires CPython 3.11.15')
    _check_ref(entry.get('plan'), str(plan_path.relative_to(root)), plan_sha, 'final plan')
    _check_ref(entry.get('base_manifest'), BASE_MANIFEST_PATH, BASE_MANIFEST_SHA256, 'base manifest')
    if (plan.get('base') != entry['base_manifest'] or plan.get('output_directory') != OUTPUT_DIRECTORY
            or plan.get('provenance', {}).get('profile') != 'progressive-em'
            or plan.get('provenance', {}).get('predecessor') != 'ca-b9550082c1d748039110'
            or plan.get('provenance', {}).get('source_id') != 'se-curriculo-em'
            or set(plan.get('provenance', {}).get('targets', [])) != {x['code'] for x in TARGETS.values()}
            or entry.get('output_directory') != OUTPUT_DIRECTORY):
        raise ValueError('Plan or entry is outside the exact progressive-em SE CN operation scope')
    if any(plan.get(k) for k in ('source_replacements', 'relation_replacements', 'source_metadata',
                                  'coverage_replacements', 'reconciliation_replacements')):
        raise ValueError('CN operation permits sample metadata only')
    sample_entries = plan.get('sample_replacements', [])
    if not isinstance(sample_entries, list) or len(sample_entries) != 1 or sample_entries[0].get('source_id') != 'se-curriculo-em':
        raise ValueError('Exactly one SE sample replacement is required')
    _check_ref(entry.get('source_pdf'), SOURCE_PATH, SOURCE_SHA256, 'SE primary PDF')
    _file(root, entry['source_pdf'], 'SE primary PDF', canonical)
    validator_ref = entry.get('validator')
    if not isinstance(validator_ref, dict) or validator_ref.get('path') != VALIDATOR_PATH or not _sha(validator_ref.get('sha256')):
        raise ValueError('Operation entry must pin this exact admission validator')
    _file(root, validator_ref, 'operation admission validator', canonical)
    if validator_ref not in plan.get('ancillary_inputs', []):
        raise ValueError('Final plan does not pin the operation admission validator code')
    execution = plan.get('execution')
    ret_ref = entry.get('operation_retention')
    if (not isinstance(execution, dict) or set(execution) != {'retention_path', 'retention_sha256', 'minimum_free_gib', 'max_output_bytes'}
            or execution.get('retention_path') != ret_ref.get('path')
            or execution.get('retention_sha256') != ret_ref.get('sha256')
            or execution.get('minimum_free_gib') != 20
            or type(execution.get('max_output_bytes')) is not int
            or execution['max_output_bytes'] < 22453805):
        raise ValueError('Final plan lacks the exact registered execution envelope')
    _, base = _json(root, entry['base_manifest'], 'base manifest', canonical)
    source = next((x for x in base.get('sources', []) if x.get('id') == 'se-curriculo-em'), None)
    if base.get('id') != 'ca-b9550082c1d748039110' or not source or source.get('sha256') != SOURCE_SHA256 or source.get('uf') != 'SE':
        raise ValueError('Pinned base/source identity differs from the operation scope')
    _verify_parent_entry(root, entry, entry['base_manifest'], base, canonical)
    _, _, ledger = _verify_gate(root, entry, base, canonical)
    _verify_registered_operation(entry, ledger, plan, plan_sha, canonical)
    _, retention = _json(root, ret_ref, 'operation retention', canonical)
    if (retention.get('schema') != 'curriculos/progressive-em-private-operation-retention/1'
            or retention.get('operation') != OPERATION or retention.get('state') != 'registered'
            or retention.get('base_manifest_sha256') != BASE_MANIFEST_SHA256
            or retention.get('source_pdf_sha256') != SOURCE_SHA256
            or retention.get('output_directory') != OUTPUT_DIRECTORY
            or retention.get('workers') != 1 or retention.get('minimum_free_gib') != 20
            or retention.get('max_output_bytes') != execution['max_output_bytes']
            or retention.get('estimated_peak_memory_bytes') != 6442450944):
        raise ValueError('Operation retention does not match the registered resource envelope')
    normalized = copy.deepcopy(plan)
    normalized['execution']['retention_sha256'] = '0' * 64
    if retention.get('plan_core_sha256') != _hash(canonical(normalized)):
        raise ValueError('Retention does not pin the normalized final plan core')
    _, inventory = _json(root, entry['resource_inventory'], 'operation resource inventory', canonical)
    try:
        inventory_at = dt.datetime.fromisoformat(inventory['at'].replace('Z', '+00:00'))
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError('Resource inventory timestamp is malformed') from error
    now = dt.datetime.now(dt.timezone.utc)
    if inventory_at.tzinfo is None or inventory_at > now or (now - inventory_at).total_seconds() > 1800:
        raise ValueError('Resource inventory is not current and timezone-aware')
    reserve = 20 * 1024 ** 3 + execution['max_output_bytes']
    if (inventory.get('disk', {}).get('passed') is not True
            or inventory.get('disk', {}).get('available_bytes', 0) < reserve
            or inventory.get('processes', {}).get('ok') is not True
            or inventory.get('mounts', {}).get('ok') is not True
            or inventory.get('docker_inventory', {}).get('ok') is not True):
        raise ValueError('Resource inventory does not meet exact operation reserve/inspection requirements')
    process_output = inventory.get('processes', {}).get('output', '').lower()
    if 'compose-common-base.py' in process_output or OPERATION in process_output:
        raise ValueError('Concurrent Composer operation appears in the registered inventory')
    _, preflight = _json(root, entry.get('preflight'), 'exact preflight', canonical)
    if (not isinstance(preflight, dict) or preflight.get('status') != 'preflight_only'
            or preflight.get('plan_sha256') != plan_sha
            or preflight.get('base_manifest_sha256') != BASE_MANIFEST_SHA256):
        raise ValueError('Pinned preflight does not bind the final plan and base')
    expected_targets = [
        {'item_id': sid, 'code': target['code'], 'page': target['page'],
         'review': {'path': target['review_path'], 'sha256': target['review_sha256']}}
        for sid, target in sorted(TARGETS.items())
    ]
    if entry.get('target_samples') != expected_targets or entry.get('scope') != {
            'profile': 'progressive-em', 'source_id': 'se-curriculo-em',
            'delta': 'canonical_bncc_reuse only', 'target_sample_ids': sorted(TARGETS),
            'outside_target_items_relations_sources_and_samples': 'byte/semantic exact preservation'}:
        raise ValueError('Operation entry target/scope set is not exact')
    return {'entry_path': str(entry_path.relative_to(root)), 'entry_sha256': operation_entry_ref['sha256']}


def _verify_parent_entry(root, entry, base_manifest_ref, base, canonical):
    ref = entry.get('reconciled_entry')
    _check_ref(ref, ENTRY_PATH, ENTRY_SHA256,
               'reconciled entry path')
    _, cp = _json(root, ref, 'reconciled entry', canonical)
    candidate_ref = cp.get('inputs', {}).get('candidate', {})
    if (cp.get('schema') != 'curriculos/em-long-run-entry/2'
            or cp.get('role') != 'reconciled_private_operational_entry_metadata_only'
            or cp.get('profile') != 'progressive-em'
            or cp.get('national_acceptance') is not False
            or cp.get('default_promoted') is not False
            or candidate_ref != base_manifest_ref
            or set(cp.get('required_ufs', [])) != {
                'AC','AL','AM','AP','BA','CE','DF','ES','GO','MA','MG','MS','MT','PA','PB','PE','PI','PR','RJ','RN','RO','RR','RS','SC','SE','SP','TO'}):
        raise ValueError('Reconciled entry differs from the immutable progressive-em base scope')
    hist_ref = cp.get('historical_entry')
    _check_ref(hist_ref, HISTORICAL_ENTRY_PATH, HISTORICAL_ENTRY_SHA256, 'historical /1 entry')
    _, historical = _json(root, hist_ref, 'historical /1 entry', canonical)
    if (historical.get('schema') != 'curriculos/em-long-run-entry/1'
            or historical.get('national_acceptance') is not False
            or historical.get('default_promoted') is not False):
        raise ValueError('Immutable historical entry must remain strict and non-accepting')
    divergences = cp.get('known_divergences', [])
    if not any(x.get('path') == AM_ACTUAL_PATH and x.get('expected_sha256') == EXPECTED_AM_SHA256
               and x.get('observed_sha256') == AM_ACTUAL_SHA256
               and x.get('preserved_expected_copy') == AM_PRESERVED_PATH
               for x in divergences if isinstance(x, dict)):
        raise ValueError('Reconciled entry must preserve the exact AM divergence')
    _check_ref(entry.get('am_actual'), AM_ACTUAL_PATH, AM_ACTUAL_SHA256, 'observed AM artifact')
    _check_ref(entry.get('am_preserved'), AM_PRESERVED_PATH, EXPECTED_AM_SHA256, 'preserved AM artifact')
    _file(root, entry['am_actual'], 'observed AM artifact', canonical)
    _file(root, entry['am_preserved'], 'preserved AM artifact', canonical)
    return cp


def _target_samples(samples):
    if not isinstance(samples, list):
        raise ValueError('Base/proposed samples must be arrays')
    by_id = {}
    for sample in samples:
        if not isinstance(sample, dict) or not isinstance(sample.get('item_id'), str) or sample['item_id'] in by_id:
            raise ValueError('Missing or duplicate sample item id')
        by_id[sample['item_id']] = sample
    return by_id


def verify_sample_delta(before, after, target_ids, allowed_field='canonical_bncc_reuse'):
    """Prove membership/order and that only one metadata key changed per target."""
    if not isinstance(before, list) or not isinstance(after, list) or len(before) != len(after):
        raise ValueError('Sample membership changed')
    before_map = _target_samples(before)
    after_map = _target_samples(after)
    if before_map.keys() != after_map.keys() or not set(target_ids) <= before_map.keys():
        raise ValueError('Sample membership changed or a target is missing')
    for sample_id, old in before_map.items():
        new = after_map[sample_id]
        if sample_id not in target_ids:
            if old != new:
                raise ValueError('Non-target sample changed')
            continue
        old_other = {k: v for k, v in old.items() if k != allowed_field}
        new_other = {k: v for k, v in new.items() if k != allowed_field}
        if old_other != new_other or old.get(allowed_field) == new.get(allowed_field):
            raise ValueError('Target sample changed outside its one allowed metadata field')
    return before_map, after_map


def _verify_plan_and_samples(root, entry, plan_path, plan, plan_sha, preflight_result,
                             base, old_sample_items, canonical):
    _check_ref(entry.get('plan'), str(plan_path.relative_to(root)), plan_sha, 'final plan')
    _check_ref(entry.get('base_manifest'), BASE_MANIFEST_PATH, BASE_MANIFEST_SHA256, 'base manifest')
    if (plan.get('base') != entry['base_manifest'] or plan.get('output_directory') != OUTPUT_DIRECTORY
            or plan.get('provenance', {}).get('profile') != 'progressive-em'
            or plan.get('provenance', {}).get('predecessor') != base.get('id')
            or plan.get('provenance', {}).get('source_id') != 'se-curriculo-em'
            or set(plan.get('provenance', {}).get('targets', [])) != {v['code'] for v in TARGETS.values()}):
        raise ValueError('Plan is outside the exact progressive-em SE CN sample scope')
    validator_ref = entry.get('validator')
    if not isinstance(validator_ref, dict) or validator_ref.get('path') != VALIDATOR_PATH or not _sha(validator_ref.get('sha256')):
        raise ValueError('Operation entry must pin this exact admission validator')
    _file(root, validator_ref, 'operation admission validator', canonical)
    if validator_ref not in plan.get('ancillary_inputs', []):
        raise ValueError('Final plan does not pin the operation admission validator code')
    forbidden = ('source_replacements', 'relation_replacements', 'source_metadata',
                 'coverage_replacements', 'reconciliation_replacements')
    if any(plan.get(key) for key in forbidden):
        raise ValueError('CN operation permits sample metadata only; other plan deltas are forbidden')
    sample_entries = plan.get('sample_replacements', [])
    if (not isinstance(sample_entries, list) or len(sample_entries) != 1
            or sample_entries[0].get('source_id') != 'se-curriculo-em'):
        raise ValueError('Exactly one SE sample replacement is required')
    source_ref = entry.get('source_pdf')
    _check_ref(source_ref, SOURCE_PATH, SOURCE_SHA256, 'SE primary PDF')
    _file(root, source_ref, 'SE primary PDF', canonical)
    if len(base.get('verification', {}).get('samples', [])) != 16:
        raise ValueError('The exact sixteen-sample predecessor payload is required')
    before = _target_samples(base.get('verification', {}).get('samples'))
    after = _target_samples(preflight_result.get('manifest', {}).get('verification', {}).get('samples'))
    if before.keys() != after.keys() or len(after) != 16:
        raise ValueError('Sample membership/order set changed outside the approved metadata edit')
    if set(TARGETS) - before.keys() or set(TARGETS) - after.keys():
        raise ValueError('Required target samples are missing')
    verify_sample_delta(base['verification']['samples'],
                       preflight_result['manifest']['verification']['samples'], set(TARGETS))
    for sample_id, target in TARGETS.items():
        old, new = before[sample_id], after[sample_id]
        if (old.get('source_id') != 'se-curriculo-em' or new.get('source_id') != 'se-curriculo-em'
                or old.get('code') != target['code'] or new.get('code') != target['code']
                or old.get('page') != target['page'] or new.get('page') != target['page']
                or old.get('artifact_sha256') != SOURCE_SHA256 or new.get('artifact_sha256') != SOURCE_SHA256):
            raise ValueError('Target source/code/page identity differs from the pinned occurrence')
        old_without = {k: v for k, v in old.items() if k != 'canonical_bncc_reuse'}
        new_without = {k: v for k, v in new.items() if k != 'canonical_bncc_reuse'}
        if old_without != new_without:
            raise ValueError('Target sample change exceeds canonical_bncc_reuse metadata')
        declaration = new.get('canonical_bncc_reuse')
        expected_review = {'path': target['review_path'], 'sha256': target['review_sha256']}
        if (not isinstance(declaration, dict)
                or declaration.get('version') != 'national-bncc-reference/1'
                or declaration.get('method') != 'reviewed-national-occurrence-metadata-successor/1'
                or declaration.get('national_item_id') != target['national_item_id']
                or declaration.get('national_item_sha256') != target['national_item_sha256']
                or declaration.get('national_text_sha256') != target['national_text_sha256']
                or declaration.get('review') != expected_review):
            raise ValueError('Target canonical declaration differs from the pinned occurrence proof')
        _, review = _json(root, expected_review, 'national occurrence review', canonical)
        if (review.get('schema') != 'curriculos/canonical-bncc-occurrence-review/1'
                or review.get('publication') != base.get('id') or review.get('item_id') != sample_id
                or review.get('source_id') != 'se-curriculo-em' or review.get('artifact_sha256') != SOURCE_SHA256
                or review.get('code') != target['code'] or review.get('page') != target['page']
                or review.get('national_item_id') != target['national_item_id']
                or review.get('national_item_sha256') != target['national_item_sha256']
                or review.get('national_text_sha256') != target['national_text_sha256']
                or review.get('occurrence_kind') != 'national_learning_body'
                or review.get('verdict') != 'national_learning_occurrence_confirmed'):
            raise ValueError('Pinned national occurrence review does not prove the exact code/page/body tuple')
        author, peer = review.get('author', {}), review.get('independent_review', {})
        if (not author.get('actor_id') or not peer.get('actor_id') or author.get('actor_id') == peer.get('actor_id')
                or peer.get('independent_of_extraction') is not True
                or peer.get('verdict') != 'national_learning_occurrence_confirmed'):
            raise ValueError('Occurrence declaration lacks two distinct author/independent peer identities')
        item = old_sample_items.get(sample_id)
        if not isinstance(item, dict) or item.get('source_id') != 'se-curriculo-em' or item.get('code') != target['code']:
            raise ValueError('Pinned target item preimage is unavailable or mismatched')
        # progressive_em_canonical.digest_object hashes sorted canonical JSON.
        item_digest = hashlib.sha256(json.dumps(item, ensure_ascii=False, sort_keys=True,
                                               separators=(',', ':')).encode('utf8')).hexdigest()
        if review.get('item_sha256') != item_digest:
            raise ValueError('Occurrence review item hash differs from the actual base item preimage')
    # Reconcile the prepared plan payload to the exact postimage that Composer will write.
    payload_ref = {'path': sample_entries[0].get('path'), 'sha256': sample_entries[0].get('sha256')}
    payload_path, payload_raw = _file(root, payload_ref, 'sample payload', canonical)
    payload = json.loads(payload_raw)
    if not isinstance(payload, list) or payload != preflight_result['manifest']['verification']['samples']:
        raise ValueError('Plan payload does not equal the actual Composer sample postimage')
    retention_ref = plan.get('execution', {})
    if (not isinstance(retention_ref, dict)
            or retention_ref.get('retention_path') != entry.get('operation_retention', {}).get('path')
            or retention_ref.get('retention_sha256') != entry.get('operation_retention', {}).get('sha256')):
        raise ValueError('Final plan execution pin does not match operation retention')
    ret_ref = entry['operation_retention']
    _, retention = _json(root, ret_ref, 'operation retention', canonical)
    if (retention.get('schema') != 'curriculos/progressive-em-private-operation-retention/1'
            or retention.get('operation') != OPERATION
            or retention.get('state') != 'registered'
            or retention.get('base_manifest_sha256') != BASE_MANIFEST_SHA256
            or retention.get('source_pdf_sha256') != SOURCE_SHA256
            or retention.get('output_directory') != OUTPUT_DIRECTORY
            or retention.get('workers') != 1
            or retention.get('minimum_free_gib') != 20
            or retention.get('max_output_bytes') != plan['execution'].get('max_output_bytes')
            or retention.get('estimated_peak_memory_bytes') != 6442450944):
        raise ValueError('Operation retention does not match exact registered resource envelope')
    normalized = copy.deepcopy(plan)
    normalized['execution']['retention_sha256'] = '0' * 64
    if retention.get('plan_core_sha256') != _hash(canonical(normalized)):
        raise ValueError('Retention does not pin the normalized final plan core')
    if (type(plan['execution'].get('minimum_free_gib')) is not int or plan['execution']['minimum_free_gib'] != 20
            or type(plan['execution'].get('max_output_bytes')) is not int
            or plan['execution']['max_output_bytes'] < preflight_result['expected_output_bytes']):
        raise ValueError('Execution budget/reserve does not meet the registered operation envelope')
    projection = preflight_result['report']
    if (projection.get('shared_shards') != 87 or projection.get('new_shards') != 0
            or projection.get('source_replacements') != [] or projection.get('metadata_changes') != []
            or projection.get('reconciliation_replacement_sources') != []
            or projection.get('coverage_replacement_scopes') != []
            or projection.get('sample_replacement_sources') != ['se-curriculo-em']
            or projection.get('outside_target_bytes_equal') is not True):
        raise ValueError('Recomputed Composer preflight is not the scoped metadata-only projection')
    preflight_ref = entry.get('preflight')
    _, recorded = _json(root, preflight_ref, 'exact preflight', canonical)
    # The stored CLI report contains these two wrapper fields; compare its complete
    # remaining projection with Composer's freshly recomputed report.
    if not isinstance(recorded, dict) or recorded.get('status') != 'preflight_only':
        raise ValueError('Pinned preflight is not an explicit read-only Composer preflight')
    recorded_core = {k: v for k, v in recorded.items() if k not in ('status', 'expected_output_bytes')}
    if recorded_core != preflight_result['report'] or recorded.get('expected_output_bytes') != preflight_result['expected_output_bytes']:
        raise ValueError("Pinned preflight differs from Composer's recomputed projection")
    expected_targets = [
        {'item_id': sample_id, 'code': target['code'], 'page': target['page'],
         'review': {'path': target['review_path'], 'sha256': target['review_sha256']}}
        for sample_id, target in sorted(TARGETS.items())
    ]
    if entry.get('target_samples') != expected_targets:
        raise ValueError('Operation entry target list differs from the two exact reviewed samples')
    if entry.get('scope') != {
            'profile': 'progressive-em', 'source_id': 'se-curriculo-em',
            'delta': 'canonical_bncc_reuse only', 'target_sample_ids': sorted(TARGETS),
            'outside_target_items_relations_sources_and_samples': 'byte/semantic exact preservation'}:
        raise ValueError('Operation entry scope is not the exact private progressive-em CN metadata delta')
    return {'operation': OPERATION, 'operation_entry_sha256': operation_entry_ref['sha256'],
            'plan_sha256': plan_sha,
            'candidate_manifest_sha256': preflight_result['manifest_sha256'],
            'sample_preimage_sha256': hashlib.sha256(canonical(base['verification']['samples'])).hexdigest(),
            'target_sample_ids': sorted(TARGETS), 'retention_sha256': ret_ref['sha256']}


def validate_operation_entry(root, plan_path, plan, plan_sha, preflight_result,
                             old_sample_items, operation_entry_ref, canonical):
    """Validate a caller-pinned, exact CN-only operation scope before any write."""
    root = Path(root).resolve(strict=True)
    entry_path, raw = _file(root, operation_entry_ref, 'external operation entry', canonical)
    try:
        entry = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as error:
        raise ValueError('Invalid operation entry JSON') from error
    if not isinstance(entry, dict) or entry.get('schema') != SCHEMA or entry.get('operation') != OPERATION:
        raise ValueError('Unsupported operation entry schema or operation')
    required_fields = {'schema', 'operation', 'validator', 'reconciled_entry', 'current_code_gate', 'parent_retention',
                       'base_manifest', 'source_pdf', 'am_actual', 'am_preserved', 'plan',
                       'operation_retention', 'preflight', 'resource_inventory', 'runtime',
                       'target_samples', 'scope', 'output_directory'}
    if set(entry) != required_fields:
        raise ValueError('Operation entry has missing or unrecognized fields')
    if any(key in entry for key in ('permission', 'approved', 'national_acceptance', 'ready', 'acceptance')):
        raise ValueError('Operation entry cannot assert permission or acceptance booleans')
    runtime = entry.get('runtime')
    if (runtime != {'implementation': 'cpython', 'version': '3.11.15'}
            or sys.implementation.name != 'cpython' or sys.version.split()[0] != '3.11.15'):
        raise ValueError('CN operation entry requires its pinned CPython 3.11.15 runtime')
    base_ref = plan.get('base')
    _check_ref(base_ref, BASE_MANIFEST_PATH, BASE_MANIFEST_SHA256, 'base manifest')
    _, base = _json(root, base_ref, 'base manifest', canonical)
    if base.get('id') != 'ca-b9550082c1d748039110' or base.get('format') != 'curriculos-abertos/sharded-v1':
        raise ValueError('Unexpected immutable base publication')
    source = next((x for x in base.get('sources', []) if x.get('id') == 'se-curriculo-em'), None)
    if not source or source.get('sha256') != SOURCE_SHA256 or source.get('uf') != 'SE':
        raise ValueError('The pinned SE source identity differs from the operation scope')
    _check_ref(entry.get('base_manifest'), BASE_MANIFEST_PATH, BASE_MANIFEST_SHA256, 'base manifest')
    _verify_parent_entry(root, entry, base_ref, base, canonical)
    _, _, ledger = _verify_gate(root, entry, base, canonical)
    _verify_registered_operation(entry, ledger, plan, plan_sha, canonical)
    inventory_ref = entry.get('resource_inventory')
    _, inventory = _json(root, inventory_ref, 'operation resource inventory', canonical)
    try:
        inventory_at = dt.datetime.fromisoformat(inventory['at'].replace('Z', '+00:00'))
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError('Resource inventory timestamp is malformed') from error
    now = dt.datetime.now(dt.timezone.utc)
    if inventory_at.tzinfo is None or inventory_at > now or (now - inventory_at).total_seconds() > 1800:
        raise ValueError('Resource inventory is not current and timezone-aware')
    reserve = 20 * 1024 ** 3 + preflight_result['expected_output_bytes']
    if (inventory.get('disk', {}).get('passed') is not True
            or inventory.get('disk', {}).get('available_bytes', 0) < reserve
            or inventory.get('processes', {}).get('ok') is not True
            or inventory.get('mounts', {}).get('ok') is not True
            or inventory.get('docker_inventory', {}).get('ok') is not True):
        raise ValueError('Resource inventory does not meet the operation reserve/inspection requirements')
    process_output = inventory['processes'].get('output', '').lower()
    if 'compose-common-base.py' in process_output or 'private_se_cn_canonical_sample_metadata_composition' in process_output:
        raise ValueError('Concurrent Composer operation detected in the admitted process snapshot')
    result = _verify_plan_and_samples(root, entry, plan_path, plan, plan_sha,
                                      preflight_result, base, old_sample_items, canonical)
    # The entry is deliberately an external explicit CLI input. Its digest is
    # not embedded in the plan or its samples, so it cannot recreate a cycle.
    if entry_path == plan_path:
        raise ValueError('Operation entry and plan must be separate files')
    return result


GO_COMBINED_SCHEMA = 'curriculos/progressive-em-private-operation-entry/2'
GO_COMBINED_OPERATION = 'private_go_combined_rs_census_canonical_metadata_composition_v3'
GO_COMBINED_TARGET = 'ca:go-dcgoem-portal-atual:06c4e5c15498253e4d6d'
GO_COMBINED_SOURCE = 'go-dcgoem-portal-atual'
GO_COMBINED_RS_SOURCE = 'rs-rcg-em'
GO_COMBINED_CANONICAL_PATH = 'pipeline/progressive_em_canonical.py'
GO_COMBINED_WORKCOPY_PATH = 'pipeline/progressive_em_workcopy.py'


def _ensure_pipeline_import_path(root):
    pipeline_path = str((Path(root) / 'pipeline').resolve(strict=True))
    if pipeline_path not in sys.path:
        sys.path.insert(0, pipeline_path)


def _strict_pairs(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('Duplicate JSON object key: ' + key)
        value[key] = item
    return value


def _strict_entry_json(raw, label):
    try:
        return json.loads(raw, object_pairs_hook=_strict_pairs)
    except (ValueError, UnicodeDecodeError) as error:
        raise ValueError('Invalid strict JSON: ' + label + ': ' + str(error)) from error


def _go_entry_refs(root, entry, label):
    refs = {}
    for name, path in (('validator', VALIDATOR_PATH), ('canonical_validator', GO_COMBINED_CANONICAL_PATH),
                       ('workcopy_validator', GO_COMBINED_WORKCOPY_PATH)):
        ref = entry.get(name)
        if not isinstance(ref, dict) or set(ref) != {'path', 'sha256'} or ref.get('path') != path:
            raise ValueError('GO operation entry must pin exact ' + name)
        target, raw = _file(root, ref, name, lambda value: value)
        refs[name] = {'path': str(target.relative_to(root)), 'sha256': _hash(raw)}
    return refs


def _validate_go_entry_shape(root, plan_path, plan, plan_sha, operation_entry_ref,
                             composer_sha=None):
    entry_path, raw = _file(root, operation_entry_ref, 'GO combined operation entry', lambda value: value)
    entry = _strict_entry_json(raw, 'GO combined operation entry')
    if not isinstance(entry, dict) or entry.get('schema') != GO_COMBINED_SCHEMA \
            or entry.get('operation') != GO_COMBINED_OPERATION:
        raise ValueError('Unsupported GO combined operation-entry schema/operation')
    fields = {'schema', 'operation', 'plan', 'receipt', 'validator', 'canonical_validator',
              'workcopy_validator', 'source_workcopy',
              'source_workcopy_runtime', 'operation_owner_uid', 'owner_actor_id',
              'parent_manifest', 'operation_retention', 'resource_inventory', 'runtime',
              'output_directory', 'projected_manifest_sha256',
              'projected_preservation_report_sha256', 'scope'}
    if set(entry) != fields or any(key in entry for key in (
            'permission', 'approved', 'ready', 'acceptance', 'national_acceptance')):
        raise ValueError('GO combined operation entry has unknown fields or readiness claims')
    if entry_path == plan_path:
        raise ValueError('GO operation entry and plan must be separate files')
    _check_ref(entry['plan'], str(plan_path.relative_to(root)), plan_sha, 'final GO combined plan')
    if entry['output_directory'] != plan.get('output_directory'):
        raise ValueError('GO operation entry output directory differs from exact plan')
    if entry['runtime'] != {'implementation': sys.implementation.name, 'version': sys.version.split()[0]}:
        raise ValueError('GO operation entry runtime does not match current interpreter')
    for key in ('projected_manifest_sha256', 'projected_preservation_report_sha256'):
        if not _sha(entry[key]):
            raise ValueError('GO operation entry projection pin is malformed: ' + key)
    if entry['scope'] != {'profile': 'progressive-em', 'source_metadata_source_ids': [GO_COMBINED_RS_SOURCE],
                          'sample_replacement_source_ids': [GO_COMBINED_SOURCE],
                          'canonical_target_item_ids': [GO_COMBINED_TARGET],
                          'delta': 'RS progressive_census initialization plus exact GO p464 canonical reuse'}:
        raise ValueError('GO operation entry scope differs from the exact combined /3 operation')
    if ([row.get('source_id') for row in plan.get('source_metadata', []) if isinstance(row, dict)] != [GO_COMBINED_RS_SOURCE]
            or [row.get('source_id') for row in plan.get('sample_replacements', []) if isinstance(row, dict)] != [GO_COMBINED_SOURCE]
            or any(plan.get(key, []) for key in ('source_replacements', 'relation_replacements',
                                                 'coverage_replacements', 'reconciliation_replacements'))):
        raise ValueError('GO operation entry plan is outside exact combined /3 delta classes')
    _check_ref(entry['parent_manifest'], plan.get('base', {}).get('path'),
               plan.get('base', {}).get('sha256'), 'exact parent manifest')
    retention = plan.get('execution', {})
    if (entry['operation_retention'] != {'path': retention.get('retention_path'),
                                         'sha256': retention.get('retention_sha256')}
            or type(retention.get('minimum_free_gib')) is not int or retention['minimum_free_gib'] < 20
            or type(retention.get('max_output_bytes')) is not int):
        raise ValueError('GO plan execution envelope does not match pinned retention')
    refs = _go_entry_refs(root, entry, 'GO operation entry')
    workcopy_ref = plan.get('provenance', {}).get('evidence_pins', {}).get('rs_source_workcopy')
    if (not isinstance(workcopy_ref, dict) or set(workcopy_ref) != {'path', 'sha256'}
            or not _sha(workcopy_ref.get('sha256')) or entry.get('source_workcopy') != workcopy_ref):
        raise ValueError('GO operation entry workcopy proof must equal the exact plan pin')
    if (type(entry.get('operation_owner_uid')) is not int
            or entry['operation_owner_uid'] != os.getuid()
            or not isinstance(entry.get('owner_actor_id'), str) or not entry['owner_actor_id'].strip()):
        raise ValueError('GO operation entry owner UID/actor pin is invalid')
    _ensure_pipeline_import_path(root)
    from progressive_em_workcopy import read_workcopy_proof_header
    proof = read_workcopy_proof_header(root, workcopy_ref)
    if (proof.get('owner') != {'owner_actor_id': entry['owner_actor_id'],
                               'owner_uid': entry['operation_owner_uid']}
            or proof.get('runtime') != entry.get('source_workcopy_runtime')):
        raise ValueError('GO workcopy proof owner/runtime differs from operation entry')
    for name in ('validator', 'canonical_validator', 'workcopy_validator'):
        if refs[name] not in plan.get('ancillary_inputs', []):
            raise ValueError('Plan does not pin current ' + name + ' implementation')
    receipt_path, receipt_raw = _file(root, entry['receipt'], 'combined /3 receipt', lambda value: value)
    receipt = _strict_entry_json(receipt_raw, 'combined /3 receipt')
    if receipt.get('schema') != 'curriculos/progressive-em-canonical-combined-census-successor/3':
        raise ValueError('GO operation entry must pin a combined canonical receipt /3; /2 is historical-only')
    if receipt.get('composition_plan') != entry['plan']:
        raise ValueError('Combined receipt does not pin the exact final plan')
    if receipt.get('source_pdf_workcopy') != entry['source_workcopy']:
        raise ValueError('Combined receipt workcopy proof differs from GO operation entry')
    if receipt.get('parent', {}).get('path') != entry['parent_manifest']['path'] \
            or receipt.get('parent', {}).get('sha256') != entry['parent_manifest']['sha256']:
        raise ValueError('Combined receipt parent pin differs from GO operation entry')
    if composer_sha is not None and not _sha(composer_sha):
        raise ValueError('Composer implementation digest is malformed')
    return entry, receipt_path


def validate_go_combined_operation_entry_header(root, plan_path, plan, plan_sha,
                                                operation_entry_ref, canonical,
                                                composer_sha):
    """Validate closed GO /3 entry shape before preflight or any output work."""
    root = Path(root).resolve(strict=True)
    plan_path = Path(plan_path).resolve(strict=True)
    _validate_go_entry_shape(root, plan_path, plan, plan_sha, operation_entry_ref, composer_sha)


def validate_go_combined_operation_entry(root, composer, preflight_result,
                                         operation_entry_ref):
    """Validate pins, resources and complete receipt projection before mkdir."""
    root = Path(root).resolve(strict=True)
    entry, receipt_path = _validate_go_entry_shape(root, composer.plan_path,
        composer.plan, composer.plan_sha, operation_entry_ref, composer.composer_sha)
    _, retention_raw = _file(root, entry['operation_retention'], 'GO operation retention', lambda value: value)
    retention = _strict_entry_json(retention_raw, 'GO operation retention')
    if (retention.get('schema') != 'curriculos/progressive-em-private-operation-retention/2'
            or retention.get('operation') != GO_COMBINED_OPERATION
            or retention.get('state') != 'registered' or not retention.get('owner')
            or not retention.get('purpose')
            or retention.get('output_directory') != composer.plan['output_directory']
            or retention.get('workers') != 1
            or retention.get('owner_uid') != entry['operation_owner_uid']
            or retention.get('owner_actor_id') != entry['owner_actor_id']
            or retention.get('minimum_free_gib') != composer.plan['execution']['minimum_free_gib']
            or retention.get('max_output_bytes') != composer.plan['execution']['max_output_bytes']):
        raise ValueError('GO operation retention is not registered for exact plan/output/budget')
    _, inventory_raw = _file(root, entry['resource_inventory'], 'GO resource inventory', lambda value: value)
    inventory = _strict_entry_json(inventory_raw, 'GO resource inventory')
    try:
        inventory_at = dt.datetime.fromisoformat(inventory['at'].replace('Z', '+00:00'))
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError('GO resource inventory timestamp is malformed') from error
    now = dt.datetime.now(dt.timezone.utc)
    reserve = composer.plan['execution']['minimum_free_gib'] * 1024 ** 3 + preflight_result['expected_output_bytes']
    if (inventory_at.tzinfo is None or inventory_at > now or (now - inventory_at).total_seconds() > 1800
            or inventory.get('disk', {}).get('passed') is not True
            or inventory.get('disk', {}).get('available_bytes', 0) < reserve
            or inventory.get('processes', {}).get('ok') is not True
            or inventory.get('mounts', {}).get('ok') is not True
            or inventory.get('docker_inventory', {}).get('ok') is not True):
        raise ValueError('GO resource inventory is stale or below registered reserve/inspection requirements')
    process_output = inventory.get('processes', {}).get('output', '').lower()
    if 'compose-common-base.py' in process_output or GO_COMBINED_OPERATION in process_output:
        raise ValueError('GO resource inventory shows a concurrent Composer operation')
    _ensure_pipeline_import_path(root)
    from progressive_em_canonical import validate_combined_metadata_preflight
    result = validate_combined_metadata_preflight(root, composer, preflight_result,
                                                   str(receipt_path.relative_to(root)),
                                                   entry['receipt']['sha256'])
    projection = result['projection']
    if (projection['manifest_sha256'] != entry['projected_manifest_sha256']
            or projection['preservation_report_sha256'] != entry['projected_preservation_report_sha256']):
        raise ValueError('GO entry projection hashes differ from Composer in-memory preflight')
    return {'operation': GO_COMBINED_OPERATION, 'plan_sha256': composer.plan_sha,
            'receipt_sha256': entry['receipt']['sha256'],
            'projected_manifest_sha256': projection['manifest_sha256'],
            'projected_preservation_report_sha256': projection['preservation_report_sha256'],
            'retention_sha256': entry['operation_retention']['sha256']}


def validate_go_combined_readback(root, composer, preflight_result, report,
                                  operation_entry_ref):
    """Re-read the written successor and receipt and compare with the approved projection."""
    root = Path(root).resolve(strict=True)
    entry, receipt_path = _validate_go_entry_shape(root, composer.plan_path,
        composer.plan, composer.plan_sha, operation_entry_ref, composer.composer_sha)
    _ensure_pipeline_import_path(root)
    from distribution import read_publication
    from progressive_em_canonical import (combined_metadata_preflight_projection,
        validate_combined_metadata_successor_receipt)
    manifest_path = root / composer.plan['output_directory'] / 'snapshot.manifest.json'
    report_path = manifest_path.parent / 'preservation-report.json'
    if not manifest_path.is_file() or not report_path.is_file():
        raise ValueError('GO /3 readback is missing manifest or preservation report')
    manifest_raw, report_raw = manifest_path.read_bytes(), report_path.read_bytes()
    if (_hash(manifest_raw) != entry['projected_manifest_sha256']
            or _hash(report_raw) != entry['projected_preservation_report_sha256']):
        raise ValueError('GO /3 readback differs from preflight projection pins')
    projection = combined_metadata_preflight_projection(root, composer, preflight_result)
    if (manifest_raw != projection['manifest_bytes']
            or report_raw != projection['preservation_report_bytes']
            or _strict_entry_json(report_raw, 'materialized preservation report') != report):
        raise ValueError('GO /3 materialized bytes differ from the in-memory projection')
    child = read_publication(root, manifest_path)
    validation = validate_combined_metadata_successor_receipt(
        root, child, manifest_path, str(receipt_path.relative_to(root)), entry['receipt']['sha256'])
    if not validation['valid']:
        raise ValueError('GO /3 materialized readback failed: ' + '; '.join(validation['issues']))
    return validation
