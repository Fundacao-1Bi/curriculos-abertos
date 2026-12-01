"""Identify the interpreter used by the admitted TO receipt worker.

The distribution digest covers installed METADATA and RECORD manifests, not
every installed package byte or code executed by site initialization.
"""
from __future__ import annotations
import hashlib
import importlib.metadata
import json
import platform
import sys
import sysconfig
from pathlib import Path


def _sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def capture(parent):
    parent = Path(parent).resolve(strict=True)
    venv = parent / 'var/venv-pipeline'
    if venv.resolve(strict=True) != venv:
        raise ValueError('Python workspace venv path is not canonical')
    if Path(sys.prefix).resolve(strict=True) != venv:
        raise ValueError('Python interpreter is not the registered workspace venv')
    expected = venv / 'bin/python'
    if Path(sys.executable).absolute() != expected or not expected.is_file():
        raise ValueError('Python executable differs from workspace venv')
    cfg = venv / 'pyvenv.cfg'
    if cfg.resolve(strict=True) != cfg or not cfg.is_file():
        raise ValueError('Python venv configuration is unsafe')
    pure = Path(sysconfig.get_path('purelib')).resolve(strict=True)
    plat = Path(sysconfig.get_path('platlib')).resolve(strict=True)
    if not pure.is_relative_to(venv) or not plat.is_relative_to(venv):
        raise ValueError('Python package directories are outside the workspace venv')
    packages = []
    for dist in importlib.metadata.distributions(path=sorted({str(pure), str(plat)})):
        metadata, record = dist.read_text('METADATA'), dist.read_text('RECORD')
        if metadata is None or record is None:
            raise ValueError('Installed distribution has no METADATA or RECORD')
        packages.append({'name':dist.metadata['Name'], 'version':dist.version,
                         'metadata_sha256':hashlib.sha256(metadata.encode()).hexdigest(),
                         'record_sha256':hashlib.sha256(record.encode()).hexdigest()})
    if not packages or any(not row['name'] or not row['version'] for row in packages):
        raise ValueError('Python distribution inventory is incomplete')
    encoded = json.dumps(sorted(packages, key=lambda row:(row['name'], row['version'], row['metadata_sha256'])),
                         sort_keys=True, separators=(',', ':')).encode()
    executable = expected.resolve(strict=True)
    return {'python':platform.python_version(), 'implementation':platform.python_implementation(),
            'venv':str(venv), 'purelib':str(pure), 'platlib':str(plat),
            'executable':str(executable), 'executable_sha256':_sha(executable),
            'pyvenv_cfg_sha256':_sha(cfg), 'distribution_count':len(packages),
            'distribution_manifests_sha256':hashlib.sha256(encoded).hexdigest()}


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Expected workspace root')
    print(json.dumps(capture(sys.argv[1]), sort_keys=True, ensure_ascii=False, separators=(',', ':')))
