#!/usr/bin/env python3
"""Revalidate transfer of the pinned SP acceptance without changing its meaning.

Read-only, bounded-memory verification. A successful result means the new private
candidate preserves every SP payload, touching relation, scope, historical sample
and SourceWhole binding of the accepted ECA snapshot. Current integral and
progressive approval are deliberately separate facts. Run only after the
integrator admits this I/O operation under storage-policy.md.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_PATH = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
BASE_ID = 'ca-update-eca79f490623fc39addc954989d5e83f'
CHECKER_PATH = 'var/jobs/qa-sp-acceptance-9bfb4a76-46a4-4dac-afb8-678f66cc9b14/ingestion-revalidation/' + BASE_ID + '-current-' + BASE_SHA + '.json'
CHECKER_SHA = 'df6866e707ab4319d52279fb5840e5739231f5fab9315fc8d2982e8ddeb5122a'
OVERLAY_PATH = 'var/jobs/qa-sp-overlay-normalized-20261101t1752z/reconciliation/manifest.json'
OVERLAY_SHA = 'a937d0e13c587bd5fe18edbe1535e2332f2d0c028e69c7f1ec8b39f6bca5827c'
SOURCE_IDS = frozenset(('sp-curriculo-eief-isbn', 'sp-curriculo-em-isbn',
    'sp-educacao-digital-midiatica-2026', 'sp-seduc156-corpo-2026',
    'sp-seduc156-anexos-matrizes-2026'))
# Only documentary status/applicability fields may be refreshed from the current
# inventory. In particular, extraction, source scope, source hash, adapter and
# local_path cannot silently change while carrying the acceptance forward.
APPROVED_SOURCE_FIELDS = frozenset(('applicability_evidence', 'application_period',
    'document_date', 'homologation_date', 'vigency_status', 'status'))


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def sha_file(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def safe_path(value):
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError('Path escapes the project root: ' + str(value))
    return path


def read_pinned(value, sha):
    path = safe_path(value)
    if sha_file(path) != sha:
        raise ValueError('Pinned file hash mismatch: ' + value)
    return json.loads(path.read_bytes())


def manifest(value):
    path = safe_path(value)
    actual = sha_file(path)
    sidecar = path.with_suffix(path.suffix + '.sha256')
    if not sidecar.is_file() or sidecar.read_text().split()[0] != actual:
        raise ValueError('Manifest checksum missing or invalid: ' + value)
    return path, actual, json.loads(path.read_bytes())


def selected_payloads(data, parse_float=None):
    """Hash every compressed/decoded part; retain only SP items and relations."""
    parts = data.get('parts')
    if not isinstance(parts, list) or not parts:
        raise ValueError('Manifest parts missing')
    paths = [part.get('path') for part in parts]
    if len(paths) != len(set(paths)):
        raise ValueError('Duplicate shard path')
    by_kind = collections.defaultdict(list)
    for part in parts:
        if part.get('kind') not in ('items', 'relations'):
            raise ValueError('Unsupported part kind')
        by_kind[part['kind']].append(part)
    selected = {}; touching = {}; counts = collections.Counter()
    all_ids = {'items': set(), 'relations': set()}
    for kind in ('items', 'relations'):
        for part in by_kind[kind]:
            path = safe_path(part['path'])
            if sha_file(path) != part['sha256'] or path.stat().st_size != part['bytes']:
                raise ValueError('Compressed shard mismatch: ' + part['path'])
            decoded = hashlib.sha256(); decoded_bytes = 0; records = 0
            with gzip.open(path, 'rb') as stream:
                for line in stream:
                    decoded.update(line); decoded_bytes += len(line)
                    if not line.strip():
                        raise ValueError('Blank JSONL row: ' + part['path'])
                    row = json.loads(line, parse_float=parse_float) if parse_float is not None else json.loads(line)
                    records += 1
                    row_id = row.get('id')
                    if not isinstance(row_id, str) or not row_id or row_id in all_ids[kind]:
                        raise ValueError('Missing or duplicate global ' + kind + ' ID')
                    all_ids[kind].add(row_id)
                    if kind == 'items':
                        if row.get('uf') == 'SP' or row.get('source_id') in SOURCE_IDS:
                            if row.get('uf') != 'SP' or row.get('source_id') not in SOURCE_IDS:
                                raise ValueError('Unexpected SP source/UF binding')
                            if row.get('id') in selected:
                                raise ValueError('Duplicate SP item ID')
                            selected[row['id']] = row
                    elif any(member.get('item_id') in selected
                             for member in row.get('members', [])):
                        if row.get('id') in touching:
                            raise ValueError('Duplicate relation touching SP')
                        if any(member.get('item_id') not in all_ids['items']
                               for member in row.get('members', [])):
                            raise ValueError('Dangling member in relation touching SP')
                        touching[row['id']] = row
            if (decoded.hexdigest() != part.get('decoded_sha256')
                    or decoded_bytes != part.get('decoded_bytes')
                    or records != part.get('records')):
                raise ValueError('Decoded shard mismatch: ' + part['path'])
            counts[kind] += records
    if counts['items'] != data.get('item_count') or counts['relations'] != data.get('relation_count'):
        raise ValueError('Manifest record totals differ from shards')
    return selected, touching, dict(counts)


def mapping_diff(before, after):
    removed = sorted(set(before) - set(after)); added = sorted(set(after) - set(before))
    changed = sorted(key for key in set(before) & set(after)
                     if canonical(before[key]) != canonical(after[key]))
    return {'passed': not (removed or added or changed),
            'before_count': len(before), 'after_count': len(after),
            'removed': removed, 'added': added, 'changed': changed}


def selected_rows(data, field):
    values = data.get('verification', {}).get('samples', []) if field == 'samples' else data.get(field, [])
    rows = [row for row in values if row.get('uf') == 'SP']
    # Comparing complete rows (including nulls and evidence fields) prevents
    # a hash/text-only comparison from hiding changed positions or review state.
    return collections.Counter(canonical(row).decode('utf-8') for row in rows)


def compare_rows(before, after, field):
    left, right = selected_rows(before, field), selected_rows(after, field)
    return {'passed': left == right, 'before_count': sum(left.values()),
            'after_count': sum(right.values()), 'removed_count': sum((left-right).values()),
            'added_count': sum((right-left).values())}


def verify(candidate_path, as_of, current_reconciliation_root=None):
    sys.path.insert(0, str(ROOT / 'pipeline'))
    import ingest
    import reconciliation
    import release_check

    base = read_pinned(BASE_PATH, BASE_SHA)
    historical = read_pinned(CHECKER_PATH, CHECKER_SHA)
    overlay = read_pinned(OVERLAY_PATH, OVERLAY_SHA)
    path, candidate_sha, candidate = manifest(candidate_path)
    sp_historical = [row for row in historical['coverage'] if row.get('uf') == 'SP']
    scopes = [row for row in historical['scope_readiness'] if row.get('uf') == 'SP']
    history_ok = (base['id'] == BASE_ID and historical.get('publication') == BASE_ID
                  and historical.get('bundle_sha256') == BASE_SHA
                  and historical.get('ufs_ready') == 1 and len(sp_historical) == 1
                  and sp_historical[0].get('ready') is True
                  and sp_historical[0].get('item_count') == 9071
                  and len(scopes) == 23 and all(row.get('ready') is True for row in scopes))
    if not history_ok:
        raise ValueError('Pinned historical 1/27 SP acceptance failed verification')
    if base.get('extraction_revision') != candidate.get('extraction_revision'):
        raise ValueError('Extraction revision changed')
    before, before_relations, before_counts = selected_payloads(base)
    after, after_relations, after_counts = selected_payloads(candidate)
    current = {source['id']: source for source in ingest.load_sources()}
    before_sources = {s['id']: s for s in base['sources'] if s.get('uf') == 'SP'}
    after_sources = {s['id']: s for s in candidate['sources'] if s.get('uf') == 'SP'}
    if set(before_sources) != SOURCE_IDS or set(after_sources) != SOURCE_IDS:
        raise ValueError('Five-source SP partition changed')
    metadata = []; bindings = []; current_diagnostics = []
    receipts = {entry['source_id']: entry for entry in overlay['receipts']}
    for sid in sorted(SOURCE_IDS):
        original, revised, now = before_sources[sid], after_sources[sid], current[sid]
        changes = sorted(key for key in set(original) | set(revised)
                         if canonical(original.get(key)) != canonical(revised.get(key)))
        invalid = [key for key in changes if key not in APPROVED_SOURCE_FIELDS
                   or canonical(revised.get(key)) != canonical(now.get(key))]
        scope_unchanged = reconciliation.source_scope_sha256(original) == reconciliation.source_scope_sha256(revised)
        source_pdf = safe_path(revised['local_path'])
        pdf_ok = sha_file(source_pdf) == original['sha256'] == revised['sha256']
        metadata.append({'source_id': sid, 'passed': not invalid and scope_unchanged and pdf_ok,
                         'changed_fields': changes, 'unapproved_changes': invalid,
                         'scope_unchanged': scope_unchanged, 'original_pdf_hash_verified': pdf_ok,
                         'approved_current_metadata_snapshot': {key: now.get(key) for key in sorted(APPROVED_SOURCE_FIELDS)},
                         'extraction_metadata_preserved': canonical(original.get('extraction')) == canonical(revised.get('extraction'))})
        receipt_ref = receipts[sid]
        receipt_path = str(Path(OVERLAY_PATH).parent / receipt_ref['path'])
        receipt = read_pinned(receipt_path, receipt_ref['sha256'])
        binding = release_check.receipt_item_binding_report(receipt, revised,
                    [row for row in after.values() if row.get('source_id') == sid])
        bindings.append({'source_id': sid, 'receipt_path': receipt_path,
                         'receipt_sha256': receipt_ref['sha256'], **binding})
        diagnostic_receipt = receipt
        diagnostic_path = receipt_path
        if current_reconciliation_root is not None:
            current_root = safe_path(current_reconciliation_root)
            diagnostic_file = current_root / (sid + '.json')
            if not diagnostic_file.is_file() or not diagnostic_file.resolve().is_relative_to(current_root):
                raise ValueError('Current SP receipt absent or escaped current overlay')
            diagnostic_receipt = json.loads(diagnostic_file.read_bytes())
            diagnostic_path = str(diagnostic_file.relative_to(ROOT))
        current_diagnostics.append({'source_id': sid,
            'diagnostic_receipt_origin': 'current_overlay' if current_reconciliation_root is not None else 'historical_overlay',
            'diagnostic_receipt_path': diagnostic_path,
            'diagnostic_receipt_sha256': sha_file(safe_path(diagnostic_path)),
            'historical_overlay_current_runtime_cache_issue': release_check.runtime_cache_issue(now, receipt, candidate['extraction_revision']),
            'runtime_cache_issue': release_check.runtime_cache_issue(now, diagnostic_receipt, candidate['extraction_revision']),
            'current_receipt_item_binding': release_check.receipt_item_binding_report(diagnostic_receipt, revised,
                [row for row in after.values() if row.get('source_id') == sid]),
            'applicability_errors': release_check.applicability_evidence_issues(now, as_of)})
    comparisons = {'items': mapping_diff(before, after),
                   'relations_touching_sp': mapping_diff(before_relations, after_relations),
                   'coverage': compare_rows(base, candidate, 'coverage'),
                   'samples': compare_rows(base, candidate, 'samples')}
    passed = (len(after) == 9071 and all(row['passed'] for row in comparisons.values())
              and all(row['passed'] for row in metadata) and all(row['passed'] for row in bindings))
    return {'schema': 'curriculos/common-base-sp-preservation-v1',
        'generated_at': dt.datetime.now(dt.timezone.utc).isoformat(),
        'candidate': {'path': str(path.relative_to(ROOT)), 'sha256': candidate_sha, 'id': candidate['id']},
        'accepted_baseline': {'id': BASE_ID, 'path': BASE_PATH, 'sha256': BASE_SHA,
            'checker_path': CHECKER_PATH, 'checker_sha256': CHECKER_SHA,
            'overlay_path': OVERLAY_PATH, 'overlay_sha256': OVERLAY_SHA},
        'historical_sp_acceptance_preserved': passed,
        'accepted_ufs_preserved': 1 if passed else 0,
        'acceptance_meaning': 'Historical SP curricular acceptance revalidated by exact content, relation, scope, sample and receipt binding preservation on this candidate; not a new current integral/progressive approval.',
        'sp_item_count': len(after), 'historical_sp_scopes': len(scopes),
        'comparisons': comparisons, 'source_metadata': metadata,
        'receipt_item_bindings': bindings, 'current_diagnostics_as_of': as_of,
        'current_diagnostics': current_diagnostics,
        'current_integral_gate_executed': False, 'current_progressive_gate_executed': False,
        'national_counts_verified': {'baseline': before_counts, 'candidate': after_counts},
        'non_claims': ['No default/latest promotion or database mutation.',
            'Current diagnostics are not a complete integral gate.',
            'SP typography proposals remain outside this unchanged-payload acceptance.',
            'No current applicability, progressive census, journey or pedagogical approval is inherited.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', required=True, help='Private candidate manifest inside the workspace')
    parser.add_argument('--output', required=True, help='New immutable JSON report inside the workspace')
    parser.add_argument('--as-of', default=dt.date.today().isoformat())
    parser.add_argument('--current-reconciliation-root', help='Optional fresh overlay for current diagnostics only; historical acceptance remains bound to its fixed receipts')
    args = parser.parse_args()
    dt.date.fromisoformat(args.as_of)
    output = safe_path(args.output)
    if output.exists():
        parser.error('Output already exists; preserve immutable reports')
    try:
        report = verify(args.candidate, args.as_of, args.current_reconciliation_root)
    except Exception as error:
        report = {'schema': 'curriculos/common-base-sp-preservation-v1',
                  'historical_sp_acceptance_preserved': False,
                  'accepted_ufs_preserved': 0, 'error': type(error).__name__ + ': ' + str(error)}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write('\n')
    print(json.dumps({'output': args.output, 'sha256': sha_file(output),
                      'historical_sp_acceptance_preserved': report['historical_sp_acceptance_preserved'],
                      'accepted_ufs_preserved': report['accepted_ufs_preserved']}))
    return 0 if report['historical_sp_acceptance_preserved'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
