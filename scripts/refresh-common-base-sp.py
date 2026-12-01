#!/usr/bin/env python3
"""Re-execute five SP sources privately and revalidate SourceWhole receipts.

The canonical caches, receipts, bundles and defaults are never overwritten.
Requires explicit serial admission by the integration owner. All outputs remain
in a pre-registered run directory. No corpus/database/export is created.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
from decimal import Decimal, InvalidOperation
import hashlib
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIB = 1024**3
RESERVE = 20 * GIB
PEAK = 2 * GIB
SOURCE_IDS = ('sp-curriculo-eief-isbn', 'sp-curriculo-em-isbn',
              'sp-educacao-digital-midiatica-2026', 'sp-seduc156-corpo-2026',
              'sp-seduc156-anexos-matrizes-2026')
RECONCILERS = ('docs/evidence/source-audit-sp-whole/sp-eief/reconcile_sp_eief.py',
    'docs/evidence/source-audit-sp-whole/sp-em/reconcile_sp_em.py',
    'docs/evidence/source-audit-sp-whole/reconcile_sp_edm.py',
    'docs/evidence/source-audit-sp-whole/reconcile_seduc156.py')


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def write_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write('\n')


def relative(path):
    return str(path.resolve().relative_to(ROOT))


def check_space():
    free = shutil.disk_usage(ROOT).free
    if free < RESERVE + PEAK:
        raise RuntimeError('SP refresh requires 20 GiB reserve plus 2 GiB peak allowance')
    return free


def copy_inputs(work, sources):
    """Copy, never hardlink, code/censuses that may create sibling outputs."""
    files = set((ROOT / 'pipeline').glob('*.py'))
    for path in (ROOT / 'docs/evidence/source-audit-sp-whole').rglob('*'):
        if path.is_file() and path.suffix in ('.py', '.json') and '__pycache__' not in path.parts:
            files.add(path)
    files.update((ROOT / 'docs/evidence/source-audit-southeast-completeness').glob('sp-seduc156*.json'))
    files.add(ROOT / 'data/schema/1.1.0.json')
    for source in sources:
        for field in ('local_path', 'uncoded_items_path', 'position_review_path'):
            if source.get(field):
                files.add(ROOT / source[field])
        # Preserve provenance inputs referenced by SP metadata; these are read
        # only and are not used to certify present-day applicability here.
        ref = source.get('applicability_evidence')
        if isinstance(ref, dict) and ref.get('path'):
            files.add(ROOT / ref['path'])
    for path in (ROOT / 'var/tessdata').glob('*.traineddata'):
        files.add(path)
    copied = []
    for source in sorted(files):
        original = source.resolve()
        if not original.is_relative_to(ROOT) or not original.is_file():
            raise ValueError('Unsafe or absent SP input: ' + str(source))
        target = work / original.relative_to(ROOT)
        if target.exists():
            raise ValueError('Duplicate copied input destination')
        target.parent.mkdir(parents=True, exist_ok=True)
        before = sha(original)
        shutil.copyfile(original, target)
        if sha(target) != before or sha(original) != before:
            raise ValueError('Input changed during private materialization: ' + str(source))
        copied.append({'path': str(original.relative_to(ROOT)), 'sha256': before,
                       'bytes': target.stat().st_size})
    # Original manifest_path is diagnostic only; load_sources sets the private
    # path, and extraction identity excludes this packaging detail.
    write_new(work / 'data/manifests/sp-refresh-sources.json', sources)
    (work / 'var/jobs').mkdir(parents=True)
    (work / 'data/extracted').mkdir(parents=True)
    return copied


def supervise(command, *, cwd, log_path, minimum_free, monitor=None):
    """Own-process supervision; a disk-paused batch is left for explicit review."""
    started = time.monotonic(); child = None
    with log_path.open('x', encoding='utf-8') as log:
        child = subprocess.Popen(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT,
                                 start_new_session=True)
        observer = None
        if monitor is not None:
            observer = subprocess.Popen(monitor, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                        start_new_session=True)
        while child.poll() is None:
            free = shutil.disk_usage(ROOT).free
            minimum_free[0] = min(minimum_free[0], free)
            observed_status = observer.poll() if observer is not None else None
            if observed_status == 75:
                raise RuntimeError('Monitor suspended the owned SP batch; explicit PID review/resumption required; PID=' + str(child.pid))
            if observed_status not in (None, 0):
                os.killpg(child.pid, signal.SIGTERM)
                child.wait(timeout=30)
                raise RuntimeError('SP extraction monitor failed; owned child termination requested; PID=' + str(child.pid))
            if free < RESERVE or time.monotonic() - started > 90 * 60:
                os.killpg(child.pid, signal.SIGTERM)
                child.wait(timeout=30)
                raise RuntimeError('Own SP child terminated at disk/deadline guard; PID=' + str(child.pid))
            time.sleep(1)
        if observer is not None:
            try:
                observer_status = observer.wait(timeout=30)
            except subprocess.TimeoutExpired:
                observer.terminate()
                raise RuntimeError('Resource monitor did not finish after owned batch exit')
            if observer_status != 0:
                raise RuntimeError('Resource monitor did not verify the owned extraction tree')
        if child.returncode != 0:
            raise RuntimeError('SP child failed; see ' + relative(log_path))
    return {'exit_code': child.returncode, 'seconds': time.monotonic() - started}


def cache_reuse_candidates(sid, digest, revision):
    name = digest + '-' + revision + '.json'
    yield ROOT / 'data/extracted' / name
    # Bounded known stage layouts, avoiding traversal through national bundles,
    # restored backups and arbitrary legacy trees.
    for job in sorted((ROOT / 'var/jobs').iterdir()):
        if not job.is_dir():
            continue
        for child in ('workspace', 'work', 'receipt-workspace', 'source-stage'):
            yield job / child / 'data/extracted' / name


def document_equivalence(before, after):
    """Only fresh timestamps of the named extractor event are non-deterministic.

    All text, codes, hierarchy, positions, evidence, kinds and every other event
    field remain exact. The candidate keeps its original event timestamps.
    """
    def without_extractor_timestamps(item):
        item = copy.deepcopy(item)
        for event in item.get('review_events', []):
            if (event.get('actor_type') == 'automated'
                    and event.get('actor_id') == 'curriculos-abertos:page-cell-extractor'
                    and event.get('method') == 'page-cell-v1.5.0'):
                event.pop('at', None)
        return item
    left = {row['id']: row for row in before}; right = {row['id']: row for row in after}
    if len(left) != len(before) or len(right) != len(after):
        raise ValueError('Duplicate source items in equivalence comparison')
    def equal(a, b, *, numeric_value):
        if isinstance(a, bool) or isinstance(b, bool):
            return type(a) is type(b) and a == b
        numbers = (int, float, Decimal)
        if isinstance(a, numbers) or isinstance(b, numbers):
            if not isinstance(a, numbers) or not isinstance(b, numbers):
                return False
            try:
                left, right = Decimal(str(a)), Decimal(str(b))
                if not left.is_finite() or not right.is_finite():
                    return False
                return left == right if numeric_value else str(a) == str(b)
            except InvalidOperation:
                return False
        if type(a) is not type(b):
            return False
        if isinstance(a, dict):
            return set(a) == set(b) and all(equal(a[key], b[key], numeric_value=numeric_value) for key in a)
        if isinstance(a, list):
            return len(a) == len(b) and all(equal(x, y, numeric_value=numeric_value) for x, y in zip(a, b))
        return a == b
    changed = []; timestamps_only = []; numeric_transport = []
    for key in sorted(set(left) & set(right)):
        if equal(left[key], right[key], numeric_value=False):
            continue
        a, b = without_extractor_timestamps(left[key]), without_extractor_timestamps(right[key])
        if not equal(a, b, numeric_value=True):
            changed.append({'item_id': key, 'fields': sorted(field for field in set(a) | set(b)
                if (field in a) != (field in b) or not equal(a.get(field), b.get(field), numeric_value=True))})
        elif not equal(a, b, numeric_value=False):
            numeric_transport.append(key)
        else:
            timestamps_only.append(key)
    removed = sorted(set(left) - set(right)); added = sorted(set(right) - set(left))
    return {'passed': not (removed or added or changed), 'baseline_count': len(before),
            'current_count': len(after), 'removed': removed, 'added': added,
            'changed': changed, 'fresh_extractor_timestamp_only': timestamps_only,
            'exact_decimal_equivalent_numeric_transport': numeric_transport,
            'numeric_policy': 'Original JSON floats parsed as Decimal; exact Decimal(str(value)) equality, no epsilon or rounding, bool distinct from numbers.',
            'baseline_payloads_kept_in_candidate': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--parent-retention', required=True)
    parser.add_argument('--execute', action='store_true', help='Integration owner admits this one serial heavy operation')
    args = parser.parse_args()
    import re
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', args.run_id):
        parser.error('Invalid run ID')
    if not args.execute:
        parser.error('Execution requires explicit serial integration admission with --execute')
    parent_path = (ROOT / args.parent_retention).resolve()
    if not parent_path.is_relative_to(ROOT / 'var/jobs') or not parent_path.is_file():
        parser.error('Existing parent retention required inside var/jobs')
    parent_record = json.loads(parent_path.read_bytes())
    if parent_record.get('state') not in ('running', 'admitting') and parent_record.get('status') not in ('running', 'admitting'):
        parser.error('Parent retention must be admitting/running')
    run = ROOT / 'var/jobs' / args.run_id
    run.mkdir(exist_ok=False)
    work = run / 'workspace'
    record = {'id': args.run_id, 'owner': 'agent:root/sp_acceptance',
        'purpose': 'Current-code five-source SP private cache execution and SourceWhole revalidation',
        'state': 'admitting', 'started_at': now(), 'parent_retention': args.parent_retention,
        'resources': [{'path': relative(run), 'owned': True, 'disposition': 'retain'},
            {'path': relative(work), 'owned': True, 'disposition': 'retain'},
            {'path': 'var/jobs/' + args.run_id + '-resources.json', 'owned': True, 'disposition': 'retain'},
            {'path': 'var/jobs/' + args.run_id + '-resources.jsonl', 'owned': True, 'disposition': 'retain'},
            {'path': 'var/jobs/' + args.run_id + '-resource-pause.json', 'owned': True, 'disposition': 'retain'}],
        'budget': {'peak_growth_bytes': PEAK, 'reserve_bytes': RESERVE, 'workers': 1},
        'code_sha256': sha(Path(__file__)), 'original_data_mutation_authorized': False}
    retention = run / 'retention.json'; write_new(retention, record)
    outcome = {'run_id': args.run_id, 'passed': False, 'started_at': now(), 'sources': []}
    minimum_free = [shutil.disk_usage(ROOT).free]
    try:
        check_space()
        work.mkdir()
        inventory = run / 'inventory-before.json'
        subprocess.run([sys.executable, str(ROOT / 'scripts/ops-resource-inventory.py'),
                        '--details', '--minimum-free-gib', '20', '--output', str(inventory)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        sys.path.insert(0, str(ROOT / 'pipeline'))
        import ingest
        sources = [source for source in ingest.load_sources() if source['id'] in SOURCE_IDS]
        if len(sources) != 5:
            raise ValueError('Exactly five SP sources required')
        record['base'] = {'id': 'ca-update-eca79f490623fc39addc954989d5e83f',
                          'sha256': 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'}
        record['source_inputs'] = [{'source_id': s['id'], 'artifact_sha256': s['sha256'],
                                   'local_path': s['local_path']} for s in sources]
        retention.write_text(json.dumps(record, indent=2) + '\n')
        copied = copy_inputs(work, sources)
        write_new(run / 'copied-inputs.json', {'files': copied})
        record['input_index_sha256'] = sha(run / 'copied-inputs.json')
        record['state'] = 'running'; retention.write_text(json.dumps(record, indent=2) + '\n')
        reused = []
        for source in sources:
            for path in cache_reuse_candidates(source['id'], source['sha256'], ingest.EXTRACTION_REVISION):
                if not path.is_file():
                    continue
                ex = ingest.read_extraction_cache(path)
                if (ex and ex.get('source_id') == source['id'] and ex.get('sha256') == source['sha256']
                        and ex.get('extraction_revision') == ingest.EXTRACTION_REVISION
                        and ex.get('extraction_config_sha256') == ingest.extraction_config_hash(source)
                        and ex.get('parser_fingerprint') == ingest.parser_fingerprint(source)
                        and ex.get('runtime') == ingest.runtime_identity() and not ex.get('ocr_pending')):
                    target = work / 'data/extracted' / path.name
                    shutil.copyfile(path, target); shutil.copyfile(Path(str(path) + '.sha256'), Path(str(target) + '.sha256'))
                    reused.append({'source_id': source['id'], 'path': relative(path), 'sha256': sha(path)})
                    break
        outcome['reused_current_caches'] = reused
        env = dict(os.environ)
        env['TESSDATA_PREFIX'] = str(work / 'var/tessdata')
        # subprocess children inherit this dedicated environment without
        # persisting any of its secret-bearing values in reports.
        previous_tess = os.environ.get('TESSDATA_PREFIX')
        os.environ['TESSDATA_PREFIX'] = env['TESSDATA_PREFIX']
        try:
            batch = [sys.executable, '-u', str(work / 'pipeline/batch.py'), '--workers', '1', '--job-id', args.run_id]
            for sid in SOURCE_IDS:
                batch += ['--source', sid]
            monitor = [sys.executable, str(ROOT / 'scripts/data-monitor-resources.py'),
                       '--job-id', args.run_id, '--minimum-free-gib', '20', '--interval', '5']
            outcome['extraction'] = supervise(batch, cwd=work, log_path=run / 'extraction.log',
                                                minimum_free=minimum_free, monitor=monitor)
            for index, command in enumerate(RECONCILERS):
                out = work / 'var/jobs' / ('reconcile-' + str(index))
                outcome.setdefault('reconciliation_commands', []).append(supervise(
                    [sys.executable, str(work / command), '--no-install', '--output-dir', str(out)],
                    cwd=work, log_path=run / ('reconcile-' + str(index) + '.log'), minimum_free=minimum_free))
        finally:
            if previous_tess is None:
                os.environ.pop('TESSDATA_PREFIX', None)
            else:
                os.environ['TESSDATA_PREFIX'] = previous_tess
        # Final evaluation runs in a fresh interpreter, importing only the
        # private copied pipeline; original modules have already been imported.
        verifier = work / 'verify_final_sp.py'
        verifier.write_text(FINAL_VERIFIER)
        outcome['final_verifier'] = supervise([sys.executable, str(verifier), str(run)],
            cwd=work, log_path=run / 'final-verification.log', minimum_free=minimum_free)
        outcome['sources'] = json.loads((run / 'current-source-equivalence.json').read_bytes())['sources']
        for item in copied:
            if item['path'].startswith('pipeline/') and sha(ROOT / item['path']) != item['sha256']:
                raise ValueError('Canonical pipeline drifted; private receipts remain diagnostic and cannot be admitted as current')
        outcome['passed'] = all(row['equivalence']['passed'] and row['receipt_binding']['passed']
                                and row['whole_source_passed'] for row in outcome['sources'])
        if not outcome['passed']:
            raise ValueError('SP current re-execution differed or source reconciliation failed')
    except Exception as error:
        outcome['error'] = type(error).__name__ + ': ' + str(error)
    finally:
        outcome['completed_at'] = now(); outcome['minimum_observed_free_bytes'] = minimum_free[0]
        write_new(run / 'result.json', outcome)
        record.update(state='retained', result='passed' if outcome['passed'] else 'failed', completed_at=now(),
            result_sha256=sha(run / 'result.json'), retention_reason='Current caches, receipts, inputs and failures preserved for common-base integration and audit',
            review_event='After common-base verification; no automatic cleanup')
        retention.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps({'run_id': args.run_id, 'passed': outcome['passed'],
                          'result': relative(run / 'result.json'), 'error': outcome.get('error')}))
    return 0 if outcome['passed'] else 1


FINAL_VERIFIER = r'''
import importlib.util,json,sys,hashlib
from decimal import Decimal
from pathlib import Path
work=Path(__file__).resolve().parent;run=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(work/'pipeline'))
import whole_source_receipt as wsr
import release_check
root=work.parents[3]
spec=importlib.util.spec_from_file_location('sp_preserve',root/'scripts/verify-common-base-sp.py')
preserve=importlib.util.module_from_spec(spec);spec.loader.exec_module(preserve)
spec2=importlib.util.spec_from_file_location('sp_refresh',root/'scripts/refresh-common-base-sp.py')
refresh=importlib.util.module_from_spec(spec2);spec2.loader.exec_module(refresh)
baseline=preserve.read_pinned(preserve.BASE_PATH,preserve.BASE_SHA)
items,_,_=preserve.selected_payloads(baseline,parse_float=Decimal)
sources=[];overlay=run/'reconciliation';overlay.mkdir()
for sid in refresh.SOURCE_IDS:
 ctx=wsr.Context(sid)
 before=[row for row in items.values() if row['source_id']==sid]
 equivalent=refresh.document_equivalence(before,ctx.items)
 matches=list((work/'var/jobs').glob('reconcile-*/'+sid+'-whole-source-receipt.json'))
 if len(matches)!=1:raise ValueError('Missing/ambiguous fresh receipt '+sid)
 receipt=json.loads(matches[0].read_bytes())
 report=json.loads(matches[0].with_name(sid+'-whole-source-verification.json').read_bytes())
 binding=release_check.receipt_item_binding_report(receipt,ctx.source,before)
 result=receipt.get('v2_gate_result',{})
 # Relocate physical proof paths from private-root relative to canonical-root
 # relative paths. Rehash every relocated artifact; parser/config/runtime and
 # all source documentary checks remain those independently produced above.
 cache=receipt['v2_current_runtime_verification']['cache_path']
 relocations=[]
 def relocate(node,pointer=''):
  if isinstance(node,dict):
   for key,value in list(node.items()):
    where=pointer+'/'+key
    if (key.endswith('_path') or key=='path') and isinstance(value,str) and not Path(value).is_absolute() and (work/value).is_file():
     resolved=(work/value).resolve()
     if not resolved.is_relative_to(work):raise ValueError('Relocation escapes private workspace')
     revised=str(resolved.relative_to(root));node[key]=revised
     relocations.append({'field':where,'before':value,'after':revised,'sha256':refresh.sha(resolved)})
    else:relocate(value,where)
  elif isinstance(node,list):
   for i,value in enumerate(node):relocate(value,pointer+'/'+str(i))
 relocate(receipt)
 target=overlay/(sid+'.json')
 refresh.write_new(target,receipt)
 sources.append({'source_id':sid,'equivalence':equivalent,'receipt_binding':binding,
  'whole_source_passed':result.get('own_source_reconciled') is True and result.get('whole_source_reconciled') is True and result.get('issues')==[] and report.get('literal_failures')==[] and bool(report.get('negative_probes')) and all(x.get('rejected') is True for x in report['negative_probes']),
  'source_items':len(ctx.items),'cache_path':receipt['v2_current_runtime_verification']['cache_path'],
  'cache_sha256':receipt['v2_current_runtime_verification']['cache_sha256'],
  'receipt_path':str(target.relative_to(root)),'receipt_sha256':refresh.sha(target),
  'private_receipt_path':str(matches[0].relative_to(root)),
  'private_receipt_sha256':refresh.sha(matches[0]),
  'relocations':relocations})
refresh.write_new(run/'current-source-equivalence.json',{'sources':sources,'baseline':{'id':preserve.BASE_ID,'sha256':preserve.BASE_SHA}})
'''


if __name__ == '__main__':
    raise SystemExit(main())
