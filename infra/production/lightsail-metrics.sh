#!/usr/bin/env bash
set -euo pipefail
exec python3 - <<'PY'
import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone


NAMESPACE = 'CurriculosAbertos/Production'
INSTANCE = os.environ['INSTANCE_NAME']
if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', INSTANCE):
    raise ValueError('Nome inválido da instância Lightsail')


def aws(*arguments):
    result = subprocess.run(
        [
            'aws', '--no-cli-pager', '--output', 'json',
            '--cli-connect-timeout', '5', '--cli-read-timeout', '12', *arguments,
        ],
        check=True, capture_output=True, text=True, timeout=25,
    )
    return json.loads(result.stdout) if result.stdout.strip() else None


def metric(name, unit, value, timestamp=None):
    result = {
        'MetricName': name,
        'Dimensions': [{'Name': 'InstanceName', 'Value': INSTANCE}],
        'Unit': unit,
        'Value': round(value, 3),
    }
    if timestamp:
        result['Timestamp'] = timestamp
    return result


def memory_usage():
    values = {}
    with open('/proc/meminfo') as info:
        for line in info:
            name, _, data = line.partition(':')
            if name in ('MemTotal', 'MemAvailable'):
                values[name] = int(data.split()[0])
    return 100 * (1 - values['MemAvailable'] / values['MemTotal'])


def disk_usage():
    disk = os.statvfs('/')
    used = disk.f_blocks - disk.f_bfree
    return 100 * used / (used + disk.f_bavail)


def lightsail_metric(name, now):
    response = aws(
        'lightsail', 'get-instance-metric-data', '--instance-name', INSTANCE,
        '--metric-name', name, '--period', '300', '--statistics', 'Average',
        '--unit', 'Percent', '--start-time', (now - timedelta(minutes=20)).isoformat(),
        '--end-time', now.isoformat(),
    )
    collected = {
        datetime.fromisoformat(point['timestamp'].replace('Z', '+00:00')): point['average']
        for point in response['metricData'] if point.get('average') is not None
    }
    newest = max(collected, default=None)
    if newest is None or newest < now - timedelta(minutes=15):
        raise ValueError(f'Métrica Lightsail desatualizada: {name}')
    return metric(name, 'Percent', collected[newest], newest.isoformat())


def app_ready():
    try:
        with urllib.request.urlopen('http://127.0.0.1:3000/api/ready', timeout=5) as response:
            data = json.load(response)
        return (
            isinstance(data, dict)
            and data.get('status') == 'ready'
            and data.get('database') == 'ok'
            and data.get('worker') == 'ok'
            and bool(data.get('publication'))
        )
    except (OSError, ValueError):
        return False


def main():
    now = datetime.now(timezone.utc)
    metrics = [
        metric('MemoryUsedPercent', 'Percent', memory_usage()),
        metric('RootDiskUsedPercent', 'Percent', disk_usage()),
    ]
    complete = True
    for name in ('CPUUtilization', 'BurstCapacityPercentage'):
        try:
            metrics.append(lightsail_metric(name, now))
        except (subprocess.SubprocessError, ValueError, KeyError) as error:
            complete = False
            message = getattr(error, 'stderr', None) or str(error)
            print(f'{name}: {message[:300]}', file=sys.stderr)
    metrics.append(metric('AppReady', 'Count', int(complete and app_ready())))
    try:
        aws('cloudwatch', 'put-metric-data', '--namespace', NAMESPACE, '--metric-data', json.dumps(metrics))
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr[:600]) from None
    print(f'{len(metrics)} métricas publicadas em {NAMESPACE} para {INSTANCE}')


if __name__ == '__main__':
    main()
PY
