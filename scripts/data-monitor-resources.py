#!/usr/bin/env python3
"""Observe one identified batch or extraction, without loading its corpus."""
import argparse
import datetime
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
PYTHON_NAME = re.compile(r'^(?:python(?:\d+(?:\.\d+)*)?|Python)$')
JOB_ID = re.compile(r'[A-Za-z0-9_-]{1,100}')


def parse_process_table(raw):
    """Parse ps identity without retaining command text in reports."""
    processes = {}
    for line in raw.splitlines():
        fields = line.strip().split(None, 8)
        if len(fields) != 9:
            continue
        try:
            pid, ppid, rss = map(int, fields[:3])
        except ValueError:
            continue
        processes[pid] = {'pid': pid, 'parent_pid': ppid, 'rss_bytes': rss * 1024,
                          'started_at_ps': ' '.join(fields[3:8]), '_command': fields[8]}
    return processes


def read_process_table():
    return parse_process_table(subprocess.check_output(
        ['ps', '-axo', 'pid=,ppid=,rss=,lstart=,command='], text=True))


def executable_name(pid):
    try:
        return Path(subprocess.check_output(['ps', '-p', str(pid), '-o', 'comm='],
                                            text=True, stderr=subprocess.DEVNULL, timeout=3).strip()).name
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        return ''


def process_cwd(pid):
    try:
        result = subprocess.check_output(['lsof', '-a', '-p', str(pid), '-d', 'cwd', '-Fn'],
                                         text=True, stderr=subprocess.DEVNULL, timeout=3)
        values = [line[1:] for line in result.splitlines() if line.startswith('n')]
        return Path(values[0]) if len(values) == 1 else None
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        return None


def command_target(command, job_id):
    """Accept only a Python script invocation with one exact job-id argument.

    The executable is verified independently via ps comm; shell commands and
    python -c/-m are not script invocations even when their text mentions one.
    """
    try:
        argv = shlex.split(command)
    except ValueError:
        return None
    if len(argv) < 3 or not PYTHON_NAME.fullmatch(Path(argv[0]).name):
        return None
    i = 1
    while i < len(argv) and argv[i] in ('-u', '-B', '-E', '-s', '-S', '-I'):
        i += 1
    if i >= len(argv):
        return None
    script = Path(argv[i])
    if script.parent.name != 'pipeline' or script.name not in ('batch.py', 'ingest.py'):
        return None
    args = argv[i + 1:]
    if script.name == 'ingest.py':
        if not args or args[0] != 'extract':
            return None
        args = args[1:]
    matches = []
    for pos, value in enumerate(args):
        if value == '--job-id':
            matches.append(args[pos + 1] if pos + 1 < len(args) else None)
        elif value.startswith('--job-id='):
            matches.append(value[len('--job-id='):])
    if matches != [job_id]:
        return None
    return script


def matching_roots(processes, job_id, root=ROOT, executable=executable_name, cwd=process_cwd):
    roots = []
    for pid, process in processes.items():
        script = command_target(process['_command'], job_id)
        if script is None:
            continue
        name = executable(pid)
        if not name:
            raise RuntimeError('Unable to verify candidate process executable')
        if not PYTHON_NAME.fullmatch(name):
            continue
        base = cwd(pid) if not script.is_absolute() else None
        if not script.is_absolute() and base is None:
            raise RuntimeError('Unable to verify candidate process working directory')
        try:
            target = (script if script.is_absolute() else base / script).resolve(strict=True)
            if not target.is_relative_to(root.resolve()):
                continue
            if not target.is_file():
                raise RuntimeError('Candidate script is not a regular file')
        except (OSError, RuntimeError) as exc:
            raise RuntimeError('Unable to verify candidate script path') from exc
        roots.append(pid)
    return roots


def descendants(processes, roots):
    selected = set(roots)
    while selected:
        expanded = selected | {pid for pid, process in processes.items()
                               if process['parent_pid'] in selected}
        if expanded == selected:
            break
        selected = expanded
    return selected


def identity(process):
    return (process['pid'], process['parent_pid'], process['started_at_ps'])


def public_process(process):
    return {key: process[key] for key in ('pid', 'parent_pid', 'rss_bytes', 'started_at_ps')}


def suspend_verified(initial, fresh, root_pid, *, self_pid=None, send=os.kill):
    """Suspend only an unchanged, still-descendant tree; never the monitor itself.

    Rechecks a fresh ps snapshot immediately before sending signals. The start
    time from ps has one-second precision, so an extremely fast PID reuse remains
    a platform limitation and is recorded in the pause report.
    """
    self_pid = os.getpid() if self_pid is None else self_pid
    old_ids, new_ids = descendants(initial, [root_pid]), descendants(fresh, [root_pid])
    if (root_pid not in initial or root_pid not in fresh or self_pid in new_ids
            or old_ids != new_ids or any(identity(initial[pid]) != identity(fresh[pid]) for pid in old_ids)):
        raise RuntimeError('Process tree changed or contains the monitor; no signals sent')
    stopped = []
    # Freeze the identified parent first to prevent it from spawning new workers.
    for pid in [root_pid] + sorted(new_ids - {root_pid}):
        try:
            send(pid, signal.SIGSTOP)
            stopped.append(public_process(fresh[pid]))
        except ProcessLookupError:
            return stopped, 'Identified process disappeared before suspension; tree containment is incomplete'
        except OSError as exc:
            return stopped, f'{type(exc).__name__}: unable to suspend identified tree'
    return stopped, None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--job-id', required=True)
    parser.add_argument('--interval', type=int, default=10)
    parser.add_argument('--minimum-free-gib', type=float, default=5)
    args = parser.parse_args()
    if not JOB_ID.fullmatch(args.job_id):
        raise ValueError('Invalid job identity')
    if not math.isfinite(args.minimum_free_gib) or args.minimum_free_gib < 0:
        raise ValueError('Invalid disk threshold')
    interval = max(5, args.interval)
    output = ROOT / 'var/jobs' / f'{args.job_id}-resources.json'
    samples = output.with_suffix('.jsonl')
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    peak = count = 0
    min_free = None
    root_identity = None
    tracked_starts = {}
    while True:
        try:
            processes = read_process_table()
            roots = matching_roots(processes, args.job_id)
            if len(roots) > 1:
                raise RuntimeError('Multiple matching jobs; refusing to select or suspend')
            if root_identity is None and roots:
                root_identity = identity(processes[roots[0]])
            if roots and root_identity != identity(processes[roots[0]]):
                raise RuntimeError('A different process now claims this job ID')
        except (OSError, subprocess.SubprocessError, RuntimeError) as error:
            # An observation error is not evidence that the monitored job ended.
            failed = {'job_id': args.job_id, 'started_at': started,
                      'updated_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                      'samples': count, 'status': 'observation_error',
                      'error_type': type(error).__name__, 'signals_sent': False,
                      'minimum_observed_disk_free_bytes': min_free}
            temp = output.with_suffix('.json.tmp')
            temp.write_text(json.dumps(failed, sort_keys=True, indent=2) + '\n')
            temp.replace(output)
            print('Resource monitor could not verify process identity; observation stopped.', file=sys.stderr)
            return 2
        selected = descendants(processes, roots) if roots else set()
        observed = [public_process(processes[pid]) for pid in sorted(selected)]
        detached = [public_process(processes[pid]) for pid, start in tracked_starts.items()
                    if pid not in selected and pid in processes and processes[pid]['started_at_ps'] == start]
        for process in observed:
            tracked_starts[process['pid']] = process['started_at_ps']
        disk = shutil.disk_usage(ROOT)
        total = sum(p['rss_bytes'] for p in observed)
        peak = max(peak, total)
        min_free = disk.free if min_free is None else min(min_free, disk.free)
        count += 1
        checkpoint = ROOT / 'var/jobs' / f'{args.job_id}.json'
        job = json.loads(checkpoint.read_text()) if checkpoint.exists() else {}
        sample = {'method_version': 'batch-descendant-rss-v3', 'at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  'processes': observed, 'observed_batch_rss_bytes': total, 'disk_free_bytes': disk.free,
                  'load_average': list(os.getloadavg()), 'job_state': job.get('state'),
                  'sources_completed': len(job.get('results', [])), 'sources_expected': job.get('sources_expected')}
        with samples.open('a') as stream:
            stream.write(json.dumps(sample, sort_keys=True) + '\n')
        summary = {'job_id': args.job_id, 'started_at': started, 'updated_at': sample['at'], 'samples': count,
                   'sample_interval_seconds': interval, 'observed_peak_aggregate_rss_bytes': peak,
                   'minimum_observed_disk_free_bytes': min_free, 'latest': sample,
                   'method': 'Exact Python script/job tokens, workspace-resolved script and ps start identity; aggregate RSS is sampled, not kernel high-water RSS.'}
        temp = output.with_suffix('.json.tmp')
        temp.write_text(json.dumps(summary, sort_keys=True, indent=2) + '\n')
        temp.replace(output)
        if detached:
            # A previously observed process may be reparented even while its
            # root is still alive. It is no longer safe to signal that PID as
            # a current descendant; require an explicit operational review.
            summary['status'] = 'observed_processes_still_alive' if not observed else 'observed_processes_outside_tree'
            summary['surviving_processes'] = detached
            temp.write_text(json.dumps(summary, sort_keys=True, indent=2) + '\n')
            temp.replace(output)
            print('Observed job processes left the verified tree; do not assume completion.', file=sys.stderr)
            return 2
        if not observed:
            # Process disappearance is not proof of the job's exit status.
            summary['status'] = 'tree_no_longer_observed' if root_identity is not None else 'target_not_observed'
            temp.write_text(json.dumps(summary, sort_keys=True, indent=2) + '\n')
            temp.replace(output)
            return 0 if root_identity is not None else 2
        if disk.free < args.minimum_free_gib * 1024**3:
            try:
                stopped, error = suspend_verified(processes, read_process_table(), roots[0])
            except RuntimeError as exc:
                stopped, error = [], str(exc)
            pause = {'job_id': args.job_id, 'at': sample['at'], 'reason': 'Disk guard reached reserved pre-consolidation margin',
                     'minimum_free_gib': args.minimum_free_gib, 'observed_free_bytes': disk.free,
                     'suspended_pids': [p['pid'] for p in stopped], 'suspended_processes': stopped,
                     'suspension_error': error, 'signal': 'SIGSTOP', 'job_checkpoint': str(checkpoint.relative_to(ROOT)),
                     'sources_completed': sample['sources_completed'],
                     'identity_limit': 'ps lstart has one-second precision; verify identity again before SIGCONT.',
                     'quiescence_verified': False,
                     'containment_limit': 'A descendant may spawn between snapshots and SIGSTOP; signal delivery does not prove a quiescent tree. Independently inspect all processes before resuming.',
                     'resume': 'Verify free space, start identity and unchanged inputs; SIGCONT only still-matching suspended PIDs. No data deleted.'}
            (ROOT / 'var/jobs' / f'{args.job_id}-resource-pause.json').write_text(json.dumps(pause, sort_keys=True, indent=2) + '\n')
            print(json.dumps(pause), flush=True)
            return 75
        time.sleep(interval)


if __name__ == '__main__':
    raise SystemExit(main())
