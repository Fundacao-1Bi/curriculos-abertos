#!/usr/bin/env python3
"""Bind parallel receipt advances to unchanged sources in the common candidate.

This small external report never changes a bundle, cache, receipt or readiness.
Run serially under the integration owner's resource admission.
"""
import argparse
from collections import defaultdict
import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ('ro-itinerarios-2026', 'es-resolucao-cee-es-no-5-190-2018-ei-e-ef',
           'es-resolucao-cee-es-no-5-777-2020-ensino-medio', 'rr-integral-38-2025',
           'df-competencias-digitais-vol2', 'df-competencias-digitais-vol3', 'sc-lingua-inglesa-ai')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''): h.update(chunk)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser(); p.add_argument('--candidate', required=True); p.add_argument('--output', required=True)
    a = p.parse_args(); path = (ROOT / a.candidate).resolve(); out = (ROOT / a.output).resolve()
    assert path.is_relative_to(ROOT) and out.is_relative_to(ROOT) and not out.exists()
    manifest = json.loads(path.read_bytes()); digest = sha(path)
    assert path.with_suffix('.json.sha256').read_text().split()[0] == digest
    sources = {s['id']: s for s in manifest['sources']}; items = defaultdict(list)
    for part in manifest['parts']:
        if part['kind'] != 'items': continue
        physical = (ROOT / part['path']).resolve()
        assert physical.is_relative_to(ROOT / 'data/bundles') and sha(physical) == part['sha256']
        decoded = hashlib.sha256(); size = count = 0
        with gzip.open(physical, 'rb') as stream:
            for line in stream:
                decoded.update(line); size += len(line); count += 1
                row = json.loads(line)
                if row['source_id'] in TARGETS: items[row['source_id']].append(row)
        assert (decoded.hexdigest(), size, count) == (part['decoded_sha256'], part['decoded_bytes'], part['records'])
    sys.path.insert(0, str(ROOT / 'pipeline'))
    import ingest
    import release_check
    current = {s['id']: s for s in ingest.load_sources()}
    reports = []
    for sid in TARGETS:
        receipt_path = ROOT / 'data/manifests/reconciliation' / (sid + '.json')
        receipt = json.loads(receipt_path.read_bytes())
        reports.append({'source_id': sid, 'items_in_common_candidate': len(items[sid]),
                        'receipt_path': str(receipt_path.relative_to(ROOT)), 'receipt_sha256': sha(receipt_path),
                        'binding': release_check.receipt_item_binding_report(receipt, sources[sid], items[sid]),
                        'current_runtime_cache_issue': release_check.runtime_cache_issue(current[sid], receipt, manifest['extraction_revision']),
                        'current_uf_approval_claimed': False})
    report = {'version': 'common-base-unchanged-receipt-bindings/1', 'generated_at': dt.datetime.now(dt.timezone.utc).isoformat(),
              'candidate': {'path': a.candidate, 'id': manifest['id'], 'sha256': digest}, 'sources': reports,
              'scope': 'Existing documentary receipt fields bound to this candidate; runtime freshness, parent hierarchy and UF readiness remain separate.',
              'all_documentary_bindings_passed': all(r['binding']['passed'] for r in reports)}
    with out.open('x') as stream: json.dump(report, stream, ensure_ascii=False, indent=2); stream.write('\n')
    print(json.dumps({'output': a.output, 'bound_sources': sum(r['binding']['passed'] for r in reports), 'total_sources': len(reports)}))
    # Diagnostic failures are preserved, not converted into unsupported passes.
    return 0 if report['all_documentary_bindings_passed'] else 1


if __name__ == '__main__': raise SystemExit(main())
