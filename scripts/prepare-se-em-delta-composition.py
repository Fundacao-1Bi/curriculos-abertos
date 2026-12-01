#!/usr/bin/env python3
"""Prepare a composition plan from one completed, authenticated SE receipt.

No candidate, receipt, source acceptance, DB or publication is created here.
The caller must register this bounded preparation under storage-policy first.
The existing composer remains responsible for its complete global preflight.
"""
from __future__ import annotations
import argparse
import copy
import datetime as dt
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
import se_em_delta_receipt_producer as producer
from distribution import canonical


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pin(root, relative, expected=None):
    if not isinstance(relative, str) or Path(relative).is_absolute():
        raise ValueError('Input must be workspace-relative')
    path = root / relative
    if not path.is_relative_to(root) or path.is_symlink() or path.resolve(strict=True) != path or not path.is_file():
        raise ValueError('Input must be a canonical workspace file: ' + relative)
    if path.stat().st_size > 128 * 1024**2:
        raise ValueError('Input exceeds preparation size bound')
    raw = path.read_bytes()
    if expected is not None and digest(raw) != expected:
        raise ValueError('Pinned input changed: ' + relative)
    return raw


def read_parts(root, manifest):
    for part in manifest['parts']:
        raw = pin(root, part['path'], part['sha256'])
        if len(raw) != part['bytes']:
            raise ValueError('Compressed receipt length changed')
        if not 0 < part.get('decoded_bytes', 0) <= 20 * 1024**2:
            raise ValueError('Receipt decoded part exceeds bound')
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            data = stream.read(20 * 1024**2 + 1)
        lines = data.splitlines(keepends=True)
        if (len(data) != part['decoded_bytes'] or digest(data) != part['decoded_sha256']
                or len(lines) != part['records'] or any(not line.endswith(b'\n') for line in lines)):
            raise ValueError('Decoded receipt part differs from descriptor')
        yield part['kind'], lines


def sample_delta(samples, changed_ids):
    """No semantic/position sample is silently rebound to the new postimage."""
    retained, invalidated, decisions = [], [], []
    for sample in samples:
        if sample.get('item_id') in changed_ids:
            invalidated.append(copy.deepcopy(sample))
            decisions.append({'preimage_sha256': digest(canonical(sample)),
                              'reason': 'Item text/evidence/position payload changed in reviewed SE delta. Historical observation is archived; successor sample requires a fresh deterministic selection and source binding.'})
        else:
            retained.append(copy.deepcopy(sample))
    return retained, invalidated, decisions


def prepare(root, receipt_path, receipt_sha256, qa_run, work, output_directory,
            retention_path, retention_sha256):
    base_bytes = pin(root, producer.BASE_PATH, producer.BASE_SHA)
    base = json.loads(base_bytes)
    historical = json.loads(pin(root, producer.HISTORICAL_BASE_PATH, producer.HISTORICAL_BASE_SHA))
    package = json.loads(pin(root, producer.PACKAGE_PATH, producer.PACKAGE_SHA))
    review = json.loads(pin(root, producer.REVIEW_PATH, producer.REVIEW_SHA))
    portability = producer.verify_portability(historical, base, package)
    receipt_bytes = pin(root, receipt_path, receipt_sha256)
    receipt = json.loads(receipt_bytes)
    ledger_path = f'var/jobs/{qa_run}/retention.json'
    ledger = json.loads(pin(root, ledger_path))
    if (ledger.get('id') != qa_run or ledger.get('root') != str(root)
            or ledger.get('kind') != 'se-source-receipt' or ledger.get('status') != 'passed'):
        raise ValueError('A completed SE executor run is required')
    matches = [row for row in ledger.get('resources', []) if row.get('kind') == 'receipt-intent-output'
               and row.get('path') == str(root / receipt_path) and row.get('disposition') == 'retain'
               and row.get('status') == 'retained'
               and row.get('metadata', {}).get('observed_sha256') == receipt_sha256
               and row.get('metadata', {}).get('observed_exists') is True
               and row.get('metadata', {}).get('observed_type') == 'file']
    if len(matches) != 1:
        raise ValueError('Receipt is not bound to its completed QA run')
    if (receipt.get('publication_kind') != 'source_update_receipt'
            or receipt.get('base_publication') != producer.BASE_ID
            or receipt.get('base_publication_sha256') != producer.BASE_SHA
            or receipt.get('base_artifact_sha256') != producer.BASE_SHA
            or receipt.get('target_source_ids') != [producer.TARGET]
            or receipt.get('national_release_ready') is not False
            or receipt.get('reviewed_delta_provenance', {}).get('portability') != portability):
        raise ValueError('Receipt scope or portability binding mismatch')
    # Original target census is bound to a single historical shard. The final
    # composer independently scans all shards, rejecting any missed occurrence.
    source_pin = package['base']['source_item_shard']
    descriptor = [part for part in base['parts'] if part['path'] == source_pin['path']]
    if len(descriptor) != 1 or descriptor[0]['sha256'] != source_pin['sha256']:
        raise ValueError('Original source shard is not shared by current base')
    with gzip.GzipFile(fileobj=io.BytesIO(pin(root, source_pin['path'], source_pin['sha256']))) as stream:
        decoded = stream.read(20 * 1024**2 + 1)
    if digest(decoded) != descriptor[0]['decoded_sha256']:
        raise ValueError('Original source shard decoded identity mismatch')
    before_lines = [line for line in decoded.splitlines(keepends=True)
                    if json.loads(line).get('source_id') == producer.TARGET]
    before = [json.loads(line) for line in before_lines]
    if len(before) != 1355:
        raise ValueError('Exact original target census changed')
    expected = copy.deepcopy(before)
    changed = producer._apply_patches(root, expected, package, review)
    after = []
    for kind, lines in read_parts(root, receipt):
        if kind == 'items':
            after.extend(record for line in lines if (record := json.loads(line)).get('source_id') == producer.TARGET)
    if after != expected or len(after) != 1355:
        raise ValueError('Receipt payload differs from exact reviewed postimages or retained source items')
    declared = receipt.get('reviewed_delta_provenance', {}).get('changed_item_ids')
    if declared != sorted(changed):
        raise ValueError('Receipt changed-ID census mismatch')
    samples = [row for row in base.get('verification', {}).get('samples', [])
               if row.get('source_id') == producer.TARGET]
    retained, invalidated, decisions = sample_delta(samples, changed)
    if len(samples) != 16 or len(invalidated) != 3:
        raise ValueError('Historical sample census changed; review invalidation scope')
    pin(root, retention_path, retention_sha256)
    if work.exists() or work.is_symlink() or not work.parent.is_dir():
        raise ValueError('Preparation workspace must be a new child directory')
    if not work.is_relative_to(root / 'var/jobs'):
        raise ValueError('Preparation workspace must remain under var/jobs')
    if (root / output_directory).exists() or not (root / output_directory).resolve().is_relative_to(root / 'data/bundles'):
        raise ValueError('Candidate output must be a new private bundle directory')
    required = 20 * 1024**3 + 64 * 1024**2
    if shutil.disk_usage(root).free < required:
        raise ValueError('Preparation requires 20 GiB reserve plus 64 MiB budget')
    payloads = {
        'source-items.jsonl': b''.join(canonical(item) + b'\n' for item in after),
        'retained-source-samples.json': canonical(retained) + b'\n',
        'invalidated-historical-samples.json': canonical(invalidated) + b'\n',
    }
    def relative(name): return str((work / name).relative_to(root))
    def payload_pin(name): return {'path': relative(name), 'sha256': digest(payloads[name])}
    plan = {'version': 1, 'actor_id': 'curriculos-abertos:reviewed-se-em-integrator',
            'created_at': dt.datetime.now(dt.timezone.utc).isoformat(),
            'base': {'path': producer.BASE_PATH, 'sha256': producer.BASE_SHA, 'id': producer.BASE_ID},
            'output_directory': output_directory,
            'ancestors': [{'path': producer.HISTORICAL_BASE_PATH, 'sha256': producer.HISTORICAL_BASE_SHA}],
            'ancillary_inputs': [{'path': receipt_path, 'sha256': receipt_sha256},
                {'path': producer.PACKAGE_PATH, 'sha256': producer.PACKAGE_SHA},
                {'path': producer.REVIEW_PATH, 'sha256': producer.REVIEW_SHA},
                payload_pin('invalidated-historical-samples.json')],
            'source_replacements': [{'source_id': producer.TARGET,
                **payload_pin('source-items.jsonl'), 'expected_before_count': len(before),
                'expected_before_jsonl_sha256': digest(b''.join(before_lines))}],
            'sample_replacements': [{'source_id': producer.TARGET,
                **payload_pin('retained-source-samples.json'),
                'preimage_sha256': digest(canonical(samples)), 'invalidations': decisions}],
            'source_metadata': [], 'coverage_replacements': [], 'reconciliation_replacements': [],
            'relation_replacements': [],
            'execution': {'retention_path': retention_path, 'retention_sha256': retention_sha256,
                          'minimum_free_gib': 20, 'max_output_bytes': 128 * 1024**2},
            'provenance': {'receipt': {'path': receipt_path, 'sha256': receipt_sha256, 'qa_run': qa_run},
                'portability': portability, 'changed_item_ids': sorted(changed),
                'unchanged_target_item_count': len(after) - len(changed),
                'new_samples_or_acceptance': False, 'invalidated_sample_count': len(invalidated),
                'historical_observations': payload_pin('invalidated-historical-samples.json'),
                'limitations': package.get('limits', []),
                'sample_policy': 'Changed samples archived and invalidated explicitly. Fresh successor-bound census and deterministic samples remain pending.'}}
    payloads['composition-plan.json'] = canonical(plan) + b'\n'
    report = {'schema': 'curriculos/se-em-offline-composition-plan/1',
              'receipt': {'path': receipt_path, 'sha256': receipt_sha256}, 'qa_run': qa_run,
              'portability': portability, 'target_item_count': len(after), 'changed_item_count': len(changed),
              'retained_source_items': len(after) - len(changed), 'historical_samples': len(samples),
              'retained_samples': len(retained), 'invalidated_samples': len(invalidated),
              'plan': {'path': relative('composition-plan.json'), 'sha256': digest(payloads['composition-plan.json'])},
              'new_acceptance': False, 'candidate_created': False}
    payloads['preparation-report.json'] = canonical(report) + b'\n'
    if sum(map(len, payloads.values())) > 64 * 1024**2:
        raise ValueError('Preparation output exceeds registered 64 MiB budget')
    work.mkdir(mode=0o700)
    for name, data in payloads.items():
        with (work / name).open('xb') as stream:
            stream.write(data)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('receipt','receipt-sha256','qa-run','work-directory','output-directory',
                 'retention','retention-sha256'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    work = root / args.work_directory
    if work.resolve() != work:
        raise ValueError('Canonical preparation workspace required')
    print(json.dumps(prepare(root, args.receipt, args.receipt_sha256, args.qa_run, work,
                            args.output_directory, args.retention, args.retention_sha256),
                     ensure_ascii=False, separators=(',', ':')))


if __name__ == '__main__':
    main()
