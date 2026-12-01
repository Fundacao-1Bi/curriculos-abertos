#!/usr/bin/env python3
"""Supervise this one read-only PB portability process and its disk reserve."""
import datetime
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[4]
JOB = ROOT / 'var/jobs/pb-biology-eca-portability-v2-20261105'
RETENTION = JOB / 'retention.json'
SCRIPT = ROOT / 'docs/evidence/source-audit-pb-pcem/progressive-biologia-20261105/check_eca_delta_portability_v2.py'
report = JOB / 'report.json'
record = json.loads(RETENTION.read_text())
def save_record(value):
    temporary = RETENTION.with_suffix('.json.tmp')
    with temporary.open('w') as f:
        json.dump(value, f, indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
    temporary.replace(RETENTION)
if record.get('state') != 'planned' or report.exists():
    raise RuntimeError('Run is not in an empty planned state')
if shutil.disk_usage(ROOT).free < record['reserve_disk_bytes'] + record['peak_budget_bytes']:
    raise RuntimeError('Insufficient reserve before process start')
for name, expected in record['code_sha256'].items():
    if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
        raise RuntimeError('Code changed before start: ' + name)
begin = time.monotonic(); minimum = None; peak = 0; stop_reason = None
with (JOB / 'stdout.log').open('x') as out, (JOB / 'stderr.log').open('x') as err, (JOB / 'monitor.jsonl').open('x') as monitor:
    child = subprocess.Popen([str(ROOT / 'var/venv-pipeline/bin/python'), str(SCRIPT)],
                             cwd=ROOT, stdout=out, stderr=err,
                             env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
    record.update(state='running', pid=child.pid, started_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
    save_record(record)
    print('pid', child.pid, flush=True)
    while child.poll() is None:
        free = shutil.disk_usage(ROOT).free
        minimum = free if minimum is None else min(minimum, free)
        try:
            rss = int(subprocess.check_output(['ps', '-p', str(child.pid), '-o', 'rss='], text=True).strip()) * 1024
        except (OSError, ValueError, subprocess.CalledProcessError):
            rss = None
        if rss is not None: peak = max(peak, rss)
        monitor.write(json.dumps({'at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                                  'pid': child.pid, 'rss_bytes': rss, 'free_bytes': free}) + '\n')
        monitor.flush()
        if free < record['reserve_disk_bytes'] or time.monotonic() - begin > record['expected_max_seconds']:
            stop_reason = 'disk_reserve' if free < record['reserve_disk_bytes'] else 'timeout'
            child.terminate()
            try: child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill(); child.wait()
            break
        time.sleep(1)
    exit_code = child.wait()
record.update(state='passed' if exit_code == 0 and stop_reason is None else 'failed',
              exit_code=exit_code, completed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
              elapsed_seconds=round(time.monotonic()-begin, 3), min_sampled_free_bytes=minimum,
              peak_sampled_rss_bytes=peak, stop_reason=stop_reason,
              observation_limit='Sampled values are not kernel peak; this supervises only the owned read-only process.')
if report.exists():
    data = report.read_bytes()
    record.update(result_sha256=hashlib.sha256(data).hexdigest(), result_bytes=len(data))
save_record(record)
raise SystemExit(exit_code if exit_code else (1 if stop_reason else 0))
