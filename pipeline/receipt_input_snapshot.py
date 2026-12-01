"""Capture and verify the additional inputs read by cached source ingestion.

This snapshot is a pre-admission building block, not authorization to run the
experimental source-receipt bridge. It does not account for external processes
that change a file and restore its original contents between checks.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _safe(root: Path, name: str, *, allow_missing: bool = False) -> Path:
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ValueError('input path must be workspace relative')
    path = root / name
    if '..' in Path(name).parts or path.resolve() != path or not path.is_relative_to(root):
        raise ValueError('unsafe input path')
    if not path.is_file() and not (allow_missing and not path.exists()):
        raise ValueError('input is not a regular file')
    return path


def capture(root: Path, source_id: str, base_artifact: str, schema_path: str,
            runtime: dict, cache_path: str | None = None) -> dict:
    """Pin manifests, reconciliation records, adapters, evidence and base parts.

    Source PDF and extraction cache are separately bound by the bridge. When a
    cache is provided its OCR references are also included. The base part list
    and digests are recorded from bytes, not trusted from metadata.
    """
    root = Path(root).resolve(strict=True)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,239}', source_id):
        raise ValueError('invalid source id')
    manifest_dir = root / 'data/manifests'
    if manifest_dir.resolve() != manifest_dir or not manifest_dir.is_dir():
        raise ValueError('unsafe manifest directory')
    source_manifests = sorted(manifest_dir.glob('*.json'))
    if not source_manifests:
        raise ValueError('source manifests missing')
    files = {}
    def add(name, missing=False):
        path = _safe(root, name, allow_missing=missing)
        files[name] = _digest(path) if path.exists() else None
    sources = []
    for path in source_manifests:
        name = path.relative_to(root).as_posix()
        add(name)
        value = json.loads(path.read_text())
        entries = value if isinstance(value, list) else value.get('sources', [])
        if isinstance(entries, list):
            sources.extend(s for s in entries if isinstance(s, dict))
    target = [s for s in sources if s.get('id') == source_id]
    if len(target) != 1:
        raise ValueError('source missing or duplicated')
    add(base_artifact)
    add(base_artifact + '.sha256')
    manifest = json.loads((root / base_artifact).read_text())
    version = manifest['schema_version']
    if not isinstance(version, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,239}', version):
        raise ValueError('invalid base schema version')
    add(f'data/schema/{version}.json')
    ids = {source_id} | {s['id'] for s in manifest['sources'] if s.get('uf') == 'BR'}
    for source in ids:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,239}', source):
            raise ValueError('invalid context source id')
        add(f'data/manifests/reconciliation/{source}.json', missing=True)
    if target[0].get('position_review_path'):
        add(target[0]['position_review_path'])
    inventory_evidence = target[0].get('stage_component_inventory_evidence', [])
    if not isinstance(inventory_evidence, list):
        raise ValueError('invalid stage component inventory evidence')
    for entry in inventory_evidence:
        if not isinstance(entry, dict):
            raise ValueError('invalid stage component evidence entry')
        if entry.get('evidence_source'):
            add(entry['evidence_source'])
    # Evidence checking can read OCR sidecars named inside cached or adapter
    # records. Pin the sidecars too: hashing the referencing JSON alone does
    # not prevent a sidecar from changing between receipt checks.
    def evidence_sidecars(value):
        if isinstance(value, dict):
            path = value.get('ocr_reference_path')
            if path is not None:
                add(path, missing=True)
            for child in value.values():
                evidence_sidecars(child)
        elif isinstance(value, list):
            for child in value:
                evidence_sidecars(child)
    if target[0].get('uncoded_items_path'):
        adapter = target[0]['uncoded_items_path']
        add(adapter)
        evidence_sidecars(json.loads((root / adapter).read_text()))
    if cache_path is not None:
        add(cache_path)
        evidence_sidecars(json.loads((root / cache_path).read_text()))
    add(schema_path)
    for part in manifest['parts']:
        add(part['path'])
    return {'version': 1, 'source': source_id, 'base_artifact': base_artifact,
            'schema_path': schema_path, 'cache_path': cache_path, 'runtime': runtime, 'files': files}


def verify(root: Path, snapshot: dict, runtime: dict) -> None:
    current = capture(root, snapshot['source'], snapshot['base_artifact'],
                      snapshot['schema_path'], runtime, snapshot.get('cache_path'))
    if current != snapshot:
        raise ValueError('receipt input snapshot changed')
