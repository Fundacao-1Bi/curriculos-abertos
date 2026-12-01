#!/usr/bin/env python3
"""Guarded five-page RS MAT review renderer; synthetic self-check only by default.

The real render path is intentionally opt-in and is not run while the /3
contract and this runner are under independent review.  It reads only the
existing, pinned writable workcopy through an already verified file descriptor;
the protected source PDF is never opened.
"""
from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import mmap
import math
import os
from pathlib import Path
import socket
import stat
import struct
import subprocess
import sys
import zlib


ROOT = Path(__file__).resolve().parents[1]
RUN_ID = 'em-rs-mat-render-20261119-r1'
RUN_DIR = ROOT / 'var/jobs' / RUN_ID
LOCK = ROOT / 'var/jobs/.rs-source-replacement.workspace.lock'
MANIFEST = 'data/bundles/em-go-p494-position-ca-a0ac-20261118-r5/snapshot.manifest.json'
MANIFEST_SHA256 = '9b03d19977f17d51cfa1961e71d85ba463c681f87a60ef8ed3fdc27b2f9769da'
WORKCOPY_JOB_ID = 'em-rs-mat-callback-workcopy-runtime-20261119-r1'
WORKCOPY_PROOF = f'var/jobs/{WORKCOPY_JOB_ID}/source-workcopy-proof.json'
WORK_LEDGER = f'var/jobs/{WORKCOPY_JOB_ID}/retention.json'
WORKCOPY = f'var/jobs/{WORKCOPY_JOB_ID}/source-work.pdf'
INITIAL_RETENTION_PATH = f'var/jobs/{RUN_ID}.retention-initial.json'
PREFLIGHT_FAILURE_PATH = f'var/jobs/{RUN_ID}.retention-failure.json'
SOURCE_SHA256 = '01478f372c7d4d77002c68877f1b6018535218d419b1efd5583cb739825daaf7'
CANONICAL = 'pipeline/progressive_em_canonical.py'
WORKSPACE = 'pipeline/source_pdf_workspace.py'
WORKSPACE_SHA256_OBSERVED = '37d4d570fb0e260ada8f155fde4cc521c0540555976d646d65437d4bf8eb2115'
INVENTORY = 'scripts/ops-resource-inventory.py'
INVENTORY_SHA256_OBSERVED = '978b57627c42e6b1bce9d46136229ace0d50e3469f697582be3649f1c52214eb'
ADMISSION_PROFILE = 'pipeline/rs_mat_page_render_admission.json'
PAGES = (191, 192, 193, 194, 195)
DPI = 180
MATRIX_SCALE = DPI / 72
MATRIX = [MATRIX_SCALE, 0, 0, MATRIX_SCALE, 0, 0]
MAX_OUTPUT_BYTES = 8 * 1024 * 1024
MIN_FREE_GIB = 20
ESTIMATED_PEAK_ADDITIONAL_BYTES = 1610612736
PROOF_SCHEMA = 'curriculos/rs-mat-page-render-batch/3'
RETENTION_SCHEMA = 'curriculos/rs-mat-render-retention/3'
REGISTRATION_SCHEMA = 'curriculos/rs-mat-render-registration/3'
OPERATION_ENTRY_SCHEMA = 'curriculos/rs-mat-render-operation-entry/2'
ADMISSION_SCHEMA = 'curriculos/rs-mat-render-admission/2'
PROFILE_ID = 'rs-mat-180dpi-v2'


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_path(path: Path) -> str:
    absolute = path if path.is_absolute() else ROOT / path
    relative = absolute.absolute().relative_to(ROOT)
    raw, _ = read_project_file(str(relative))
    return sha256_bytes(raw)


def strict_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON object key: {key}')
        result[key] = value
    return result


def strict_json_bytes(raw: bytes, label: str):
    return json.loads(raw, object_pairs_hook=strict_json_object,
                      parse_constant=lambda value: (_ for _ in ()).throw(
                          ValueError(f'{label} contains invalid JSON number {value}')))


def _utc_timestamp(value: str, label: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f'{label} timestamp is missing')
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as error:
        raise ValueError(f'{label} timestamp is invalid') from error
    if parsed.tzinfo is None:
        raise ValueError(f'{label} timestamp must include a timezone')
    return parsed


def _workcopy_runtime_pin() -> dict:
    import pymupdf
    modules = ('pipeline/source_pdf_workspace.py', 'pipeline/progressive_em_workcopy.py',
               'pipeline/progressive_em_canonical.py', 'pipeline/progressive_census.py',
               'pipeline/progressive_delivery.py', 'pipeline/release_check.py')
    module_hashes = {}
    for module in modules:
        raw, _ = read_project_file(module)
        module_hashes[module] = sha256_bytes(raw)
    return {'python_implementation': sys.implementation.name,
            'python_version': sys.version.split()[0],
            'pymupdf_version': getattr(pymupdf, 'VersionBind', None),
            'module_sha256': module_hashes}


def _evidence_file_identity(st: os.stat_result) -> dict:
    return {'dev': st.st_dev, 'ino': st.st_ino, 'uid': st.st_uid,
            'nlink': st.st_nlink, 'bytes': st.st_size, 'mtime_ns': st.st_mtime_ns}


def validate_consumer_render_admission(canonical_bytes: bytes, profile_ref: dict) -> None:
    """Keep the render path fail-closed until the canonical consumer pins /3 and this profile."""
    try:
        tree = ast.parse(canonical_bytes.decode('utf-8'))
    except (UnicodeDecodeError, SyntaxError) as error:
        raise RuntimeError('canonical consumer source cannot be parsed for admission pins') from error
    expected = {'MAT_VISUAL_RENDER_BATCH_SCHEMA_V3',
                'MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256'}
    assignments = {}
    for index, statement in enumerate(tree.body):
        if (isinstance(statement, ast.Assign) and len(statement.targets) == 1
                and isinstance(statement.targets[0], ast.Name)
                and statement.targets[0].id in expected):
            name = statement.targets[0].id
            if name in assignments:
                raise RuntimeError('canonical consumer repeats a render admission pin')
            assignments[name] = (index, statement.targets[0], statement.value)
    if set(assignments) != expected:
        raise RuntimeError('canonical consumer does not define both render pins at module scope')
    for node in ast.walk(tree):
        if (isinstance(node, ast.Name) and node.id in expected
                and isinstance(node.ctx, ast.Store)):
            assignment = assignments.get(node.id)
            if assignment is None or node is not assignment[1]:
                raise RuntimeError('canonical consumer has a nested or non-canonical render pin assignment')
    first_index = min(row[0] for row in assignments.values())
    for statement in tree.body[:first_index]:
        if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) \
                and isinstance(statement.value.value, str):
            continue
        if isinstance(statement, (ast.Import, ast.ImportFrom, ast.Assign, ast.AnnAssign)):
            continue
        raise RuntimeError('canonical render pins are not in the active module initialization prefix')
    values = {}
    for name, (_, _, value_node) in assignments.items():
        try:
            values[name] = ast.literal_eval(value_node)
        except (ValueError, TypeError) as error:
            raise RuntimeError('canonical render pins must be literal module constants') from error
    if (values.get('MAT_VISUAL_RENDER_BATCH_SCHEMA_V3') != PROOF_SCHEMA
            or values.get('MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256') != profile_ref.get('sha256')):
        raise RuntimeError('canonical consumer has not frozen the matching render /3 and profile pins')


def canonical_json(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def compact_json(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


def open_project_dir(relative: str, *, create: bool = False, mode: int = 0o700) -> int:
    """Walk project directories through directory FDs, rejecting symlink parents."""
    parts = () if relative == '.' else Path(relative).parts
    if Path(relative).is_absolute() or any(p in ('', '.', '..') for p in parts):
        raise ValueError('invalid project-relative directory')
    root_fd = os.open(ROOT, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) |
                      getattr(os, 'O_NOFOLLOW', 0))
    current = root_fd
    try:
        for part in parts:
            try:
                next_fd = os.open(part, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) |
                                  getattr(os, 'O_NOFOLLOW', 0), dir_fd=current)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(part, mode=mode, dir_fd=current)
                os.fsync(current)
                next_fd = os.open(part, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) |
                                  getattr(os, 'O_NOFOLLOW', 0), dir_fd=current)
            st = os.fstat(next_fd)
            if not stat.S_ISDIR(st.st_mode):
                os.close(next_fd)
                raise RuntimeError(f'not a real directory: {part}')
            if current != root_fd:
                os.close(current)
            current = next_fd
        if current == root_fd:
            return os.dup(root_fd)
        result = current
        current = -1
        return result
    finally:
        if current >= 0:
            os.close(current)
        os.close(root_fd)


def open_parent_fd(relative_file: str) -> tuple[int, str]:
    path = Path(relative_file)
    if path.is_absolute() or not path.name or any(p in ('', '.', '..') for p in path.parts):
        raise ValueError('invalid project-relative file path')
    if len(path.parts) == 1:
        return open_project_dir('.', create=False), path.name
    return open_project_dir(str(Path(*path.parts[:-1]))), path.name


def read_project_file(relative_file: str, expected_sha256: str | None = None,
                      max_bytes: int | None = None) -> tuple[bytes, os.stat_result]:
    parent_fd, name = open_parent_fd(relative_file)
    try:
        fd = os.open(name, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0), dir_fd=parent_fd)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise RuntimeError(f'not a regular file: {relative_file}')
            if max_bytes is not None and st.st_size > max_bytes:
                raise RuntimeError(f'file exceeds its fixed byte limit: {relative_file}')
            chunks = []
            digest = hashlib.sha256()
            while True:
                block = os.read(fd, 1024 * 1024)
                if not block:
                    break
                chunks.append(block)
                digest.update(block)
            raw = b''.join(chunks)
            if expected_sha256 and digest.hexdigest() != expected_sha256:
                raise RuntimeError(f'input hash changed: {relative_file}')
            return raw, st
        finally:
            os.close(fd)
    finally:
        os.close(parent_fd)


def write_new_at(directory_fd: int, name: str, data: bytes, mode: int = 0o600) -> None:
    if Path(name).name != name or name in ('', '.', '..'):
        raise ValueError('invalid output basename')
    temp_name = f'.{name}.{os.getpid()}.{os.urandom(8).hex()}.tmp'
    fd = os.open(temp_name, os.O_CREAT | os.O_EXCL | os.O_WRONLY |
                 getattr(os, 'O_NOFOLLOW', 0), mode, dir_fd=directory_fd)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temp_name, name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd,
                follow_symlinks=False)
        os.unlink(temp_name, dir_fd=directory_fd)
        os.fsync(directory_fd)
    finally:
        try:
            os.unlink(temp_name, dir_fd=directory_fd)
            os.fsync(directory_fd)
        except FileNotFoundError:
            pass


def create_new(path: Path, data: bytes) -> None:
    relative = path.relative_to(ROOT)
    directory_fd = open_project_dir(str(relative.parent), create=True)
    try:
        write_new_at(directory_fd, relative.name, data)
    finally:
        os.close(directory_fd)


def atomic_replace(path: Path, data: bytes) -> None:
    relative = path.relative_to(ROOT)
    directory_fd = open_project_dir(str(relative.parent), create=False)
    temp_name = f'.{relative.name}.{os.getpid()}.{os.urandom(8).hex()}.tmp'
    fd = None
    try:
        fd = os.open(temp_name, os.O_CREAT | os.O_EXCL | os.O_WRONLY |
                     getattr(os, 'O_NOFOLLOW', 0), 0o600, dir_fd=directory_fd)
        stream_fd, fd = fd, None
        with os.fdopen(stream_fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        existing = os.stat(relative.name, dir_fd=directory_fd, follow_symlinks=False)
        if not stat.S_ISREG(existing.st_mode):
            raise RuntimeError('refusing to replace non-regular destination')
        os.rename(temp_name, relative.name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
        os.fsync(directory_fd)
    finally:
        if fd is not None:
            os.close(fd)
        try:
            os.unlink(temp_name, dir_fd=directory_fd)
        except FileNotFoundError:
            pass
        os.fsync(directory_fd)
        os.close(directory_fd)


def event_envelope(sequence: int, previous_hash: str | None, payload: dict) -> dict:
    body = {'sequence': sequence, 'previous_event_sha256': previous_hash, 'event': payload}
    return {**body, 'event_sha256': sha256_bytes(compact_json(body))}


def replay_event_records(records: list[dict]) -> list[dict]:
    previous = None
    replayed = []
    for expected_sequence, row in enumerate(records, start=1):
        if set(row) != {'sequence', 'previous_event_sha256', 'event', 'event_sha256'}:
            raise ValueError('event has an unexpected keyset')
        body = {key: row[key] for key in ('sequence', 'previous_event_sha256', 'event')}
        if (row['sequence'] != expected_sequence
                or row['previous_event_sha256'] != previous
                or row['event_sha256'] != sha256_bytes(compact_json(body))):
            raise ValueError('event journal sequence/hash chain is invalid')
        previous = row['event_sha256']
        replayed.append(row)
    return replayed


EVENT_KEYS = {
    'retention-initialized': {'kind', 'at', 'initial_retention_path', 'initial_retention_sha256'},
    'operation-entry-registered': {'kind', 'at', 'operation_entry_path', 'operation_entry_sha256'},
    'registration-registered': {'kind', 'at', 'registration_path', 'registration_sha256',
                               'initial_retention', 'operation_entry'},
    'lock-acquired': {'kind', 'at', 'lock_path', 'lock_identity', 'process'},
    'consumer-code-verified': {'kind', 'at', 'path', 'sha256'},
    'workcopy-evidence-verified': {'kind', 'at', 'source_workcopy_proof', 'workcopy_ledger',
                                   'proof_identity', 'ledger_identity'},
    'inventory-before-recorded': {'kind', 'at', 'inventory', 'free_bytes'},
    'workcopy-fd-opened': {'kind', 'at', 'path', 'dev', 'ino', 'uid', 'nlink', 'bytes'},
    'workcopy-fd-verified': {'kind', 'at', 'sha256', 'bytes', 'dev', 'ino', 'uid', 'nlink'},
    'runtime-verified': {'kind', 'at', 'runtime'},
    'document-opened': {'kind', 'at', 'page_count', 'source_sha256'},
    'page-rendered': {'kind', 'at', 'page', 'path', 'sha256', 'bytes', 'width', 'height',
                      'rotation', 'page_rect_points', 'matrix', 'pHYs'},
    'workcopy-fd-reverified': {'kind', 'at', 'sha256', 'bytes', 'dev', 'ino', 'mtime_ns'},
    'workcopy-evidence-reverified': {'kind', 'at', 'source_workcopy_proof', 'workcopy_ledger',
                                     'proof_identity', 'ledger_identity'},
    'inventory-after-recorded': {'kind', 'at', 'inventory', 'free_bytes'},
    'lock-released': {'kind', 'at', 'lock_path', 'lock_identity', 'process'},
    'completed': {'kind', 'at', 'outputs', 'total_output_bytes',
                  'workcopy_sha256_after', 'retention_final_state'},
    'failed': {'kind', 'at', 'error_type', 'error'},
}


def validate_event_sequence(records: list[dict], *, require_completed: bool = False) -> list[dict]:
    rows = replay_event_records(records)
    all_events = [row['event'] for row in rows]
    for event in all_events:
        kind = event.get('kind')
        if kind not in EVENT_KEYS or set(event) != EVENT_KEYS[kind]:
            raise ValueError('event payload has an unrecognized kind or keyset')
    lock_acquired = next((event for event in all_events
                          if event.get('kind') == 'lock-acquired'), None)
    lock_released = next((event for event in all_events
                          if event.get('kind') == 'lock-released'), None)
    if lock_acquired is not None and lock_released is not None:
        for key in ('lock_path', 'lock_identity', 'process'):
            if lock_acquired[key] != lock_released[key]:
                raise ValueError(f'lock lifecycle event {key} does not match')
    failed_events = [index for index, event in enumerate(all_events)
                     if event.get('kind') == 'failed']
    if failed_events and failed_events != [len(all_events) - 1]:
        raise ValueError('failed event must be the only and final failure marker')
    failed = bool(failed_events)
    if failed and (require_completed or len(all_events) < 2):
        raise ValueError('failure journal needs a preceding admitted lifecycle event')
    if failed and all_events[0].get('kind') != 'retention-initialized':
        raise ValueError('failure prefix must begin with registered retention')
    if len(all_events) >= 3 and all_events[2].get('kind') == 'registration-registered':
        initial_ref = {'path': all_events[0].get('initial_retention_path'),
                       'sha256': all_events[0].get('initial_retention_sha256')}
        operation_entry_ref = {
            'path': all_events[1].get('operation_entry_path'),
            'sha256': all_events[1].get('operation_entry_sha256')}
        registration_event = all_events[2]
        if (registration_event.get('initial_retention') != initial_ref
                or registration_event.get('operation_entry') != operation_entry_ref):
            raise ValueError('immutable registration does not bind initial retention and operation entry')
    events = all_events
    if failed and len(events) > 1 and events[-2].get('kind') == 'completed':
        raise ValueError('failure cannot follow a completed terminal event')
    if failed:
        events = events[:-1]
    kinds = [event.get('kind') for event in events]
    expected_prefix = ['retention-initialized', 'operation-entry-registered',
                       'registration-registered', 'lock-acquired',
                       'consumer-code-verified', 'workcopy-evidence-verified',
                       'inventory-before-recorded',
                       'workcopy-fd-opened', 'workcopy-fd-verified',
                       'runtime-verified', 'document-opened']
    prefix_length = min(len(expected_prefix), len(kinds))
    if kinds[:prefix_length] != expected_prefix[:prefix_length]:
        raise ValueError('event sequence does not follow the registered render lifecycle')
    if len(kinds) < len(expected_prefix):
        if require_completed:
            raise ValueError('successful journal is incomplete')
        return rows
    cursor = len(expected_prefix)
    pages = []
    if len(events) >= len(expected_prefix):
        while cursor < len(kinds) and kinds[cursor] == 'page-rendered':
            pages.append(events[cursor]['page'])
            cursor += 1
    if pages != list(PAGES[:len(pages)]) or len(pages) > len(PAGES):
        raise ValueError('page render events are not in exact ascending page order')
    tail = ['workcopy-fd-reverified', 'workcopy-evidence-reverified',
            'inventory-after-recorded', 'lock-released', 'completed']
    remaining = kinds[cursor:]
    if remaining != tail[:len(remaining)]:
        raise ValueError('event sequence has an unexpected post-render transition')
    if require_completed and (not kinds or kinds[-1] != 'completed' or pages != list(PAGES)):
        raise ValueError('successful journal must end completed after exactly five page renders')
    if failed:
        if not events or events[0].get('kind') != 'retention-initialized':
            raise ValueError('failure prefix must begin with registered retention')
        return rows
    if kinds and kinds[-1] == 'completed':
        terminal = events[-1]
        if (terminal.get('retention_final_state') != 'completed_retained'
                or terminal.get('outputs') is None
                or [row.get('page') for row in terminal['outputs']] != list(PAGES)):
            raise ValueError('terminal event does not bind the completed retained five-page set')
    return rows


def append_event(path: Path, payload: dict) -> dict:
    relative = path.relative_to(ROOT)
    directory_fd = open_project_dir(str(relative.parent), create=False)
    try:
        try:
            fd = os.open(relative.name, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0), dir_fd=directory_fd)
        except FileNotFoundError:
            write_new_at(directory_fd, relative.name, b'')
            fd = os.open(relative.name, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0), dir_fd=directory_fd)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise RuntimeError('event journal is not a regular file')
            raw = bytearray()
            while True:
                block = os.read(fd, 1024 * 1024)
                if not block:
                    break
                raw.extend(block)
        finally:
            os.close(fd)
        records = [json.loads(line) for line in bytes(raw).splitlines() if line]
        validate_event_sequence(records)
        previous = records[-1]['event_sha256'] if records else None
        event = event_envelope(len(records) + 1, previous, payload)
        validate_event_sequence(records + [event])
        fd = os.open(relative.name, os.O_WRONLY | os.O_APPEND |
                     getattr(os, 'O_NOFOLLOW', 0), dir_fd=directory_fd)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise RuntimeError('event journal is not a regular file')
            remaining = memoryview(compact_json(event) + b'\n')
            while remaining:
                written = os.write(fd, remaining)
                if written <= 0:
                    raise OSError('short write to event journal')
                remaining = remaining[written:]
            os.fsync(fd)
        finally:
            os.close(fd)
        return event
    finally:
        os.close(directory_fd)


def renderer_contract_record(runner_sha256: str, pymupdf_version: str,
                             python_implementation: str, python_version: str) -> dict:
    """Return the observed renderer tuple bound to the independent approval profile."""
    return {
        'name': 'PyMuPDF',
        'version': pymupdf_version,
        'python_implementation': python_implementation,
        'python_version': python_version,
        'renderer_code': {'path': 'scripts/render-rs-mat-review-batch.py',
                          'sha256': runner_sha256},
        'dpi': DPI,
        'colorspace': 'RGB',
        'alpha': False,
    }


def proof_template(operation_entry: dict, retention_ref: dict, journal_ref: dict,
                   approval_ref: dict, workcopy_proof_ref: dict, source_id: str,
                   source_sha256: str, workcopy_path: str, workcopy_sha256: str,
                   page_count: int, renderer: dict, options: dict,
                   outputs: list[dict]) -> dict:
    """Closed render-batch /3 receipt; geometry is provenance-only sanity."""
    return {
        'schema': PROOF_SCHEMA,
        'status': 'completed',
        'operation_entry': operation_entry,
        'retention': retention_ref,
        'event_journal': journal_ref,
        'executor_approval': approval_ref,
        'source_workcopy_proof': workcopy_proof_ref,
        'source': {
            'source_id': source_id,
            'protected_sha256': source_sha256,
            'workcopy_path': workcopy_path,
            'workcopy_sha256': workcopy_sha256,
            'page_count': page_count,
        },
        'renderer': renderer,
        'options': options,
        'outputs': outputs,
    }


def _load_admission_profile(runner_sha: str) -> tuple[dict, dict]:
    raw, _ = read_project_file(ADMISSION_PROFILE)
    profile = strict_json_bytes(raw, 'render admission profile')
    validate_admission_profile(profile, runner_sha)
    return profile, {'path': ADMISSION_PROFILE, 'sha256': sha256_bytes(raw)}


def validate_admission_profile(profile: dict, runner_sha: str) -> None:
    keys = {'schema', 'profile_id', 'executor_path', 'executor_sha256', 'runtime',
            'dpi', 'colorspace', 'alpha', 'pages', 'matrix'}
    if not isinstance(profile, dict) or set(profile) != keys:
        raise RuntimeError('admission profile keyset is not closed')
    if (profile.get('schema') != ADMISSION_SCHEMA
            or profile.get('profile_id') != PROFILE_ID
            or profile.get('executor_path') != 'scripts/render-rs-mat-review-batch.py'
            or profile.get('executor_sha256') != runner_sha
            or profile.get('runtime') != {'python_implementation': 'cpython',
                                          'python_version': '3.11.15',
                                          'pymupdf_version': '1.26.7'}
            or profile.get('dpi') != DPI or profile.get('colorspace') != 'RGB'
            or profile.get('alpha') is not False or profile.get('pages') != list(PAGES)
            or profile.get('matrix') != MATRIX):
        raise RuntimeError('admission profile differs from fixed runner/runtime configuration')


def _inventory(label: str) -> dict:
    output = RUN_DIR / f'inventory-{label}.json'
    run_fd = open_project_dir(f'var/jobs/{RUN_ID}', create=False)
    try:
        try:
            os.stat(output.name, dir_fd=run_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise RuntimeError(f'inventory output already exists: {output.relative_to(ROOT)}')
    finally:
        os.close(run_fd)
    command = [sys.executable, INVENTORY, '--details', '--minimum-free-gib',
               str(MIN_FREE_GIB), '--output', str(output.relative_to(ROOT))]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f'resource inventory failed ({result.returncode}): {result.stderr[-1500:]}')
    raw, _ = read_project_file(str(output.relative_to(ROOT)))
    report = json.loads(raw)
    reserve = MIN_FREE_GIB * 1024**3 + ESTIMATED_PEAK_ADDITIONAL_BYTES + MAX_OUTPUT_BYTES
    if not report.get('disk', {}).get('passed'):
        raise RuntimeError('20 GiB disk reserve did not pass')
    if report.get('disk', {}).get('available_bytes', 0) < reserve:
        raise RuntimeError('free space is below 20 GiB plus estimated peak and output budget')
    if not report.get('processes', {}).get('ok'):
        raise RuntimeError('process inventory incomplete')
    for key in ('mounts', 'docker_disk', 'docker_inventory', 'var_subdirectories'):
        if not isinstance(report.get(key), dict) or report[key].get('ok') is not True:
            raise RuntimeError(f'{key} inventory incomplete')
    return {'report': report,
            'ref': {'path': str(output.relative_to(ROOT)), 'sha256': sha256_bytes(raw)},
            'free_bytes': report['disk']['available_bytes'], 'required_free_bytes': reserve}


def _lsof_absent(path: Path) -> None:
    result = subprocess.run(['lsof', '-t', str(path)], capture_output=True, text=True)
    if result.returncode == 0 and result.stdout.strip():
        raise RuntimeError(f'file has open descriptors before this runner: {path}')
    if result.returncode not in (0, 1):
        raise RuntimeError(f'lsof could not verify descriptor state for {path}')


def _check_inputs() -> tuple[dict, dict]:
    expected = {
        MANIFEST: MANIFEST_SHA256,
        WORKSPACE: WORKSPACE_SHA256_OBSERVED,
        INVENTORY: INVENTORY_SHA256_OBSERVED,
    }
    observed = {}
    for relative, wanted in expected.items():
        raw, _ = read_project_file(relative, wanted)
        observed[relative] = sha256_bytes(raw)
    manifest_raw, _ = read_project_file(MANIFEST, MANIFEST_SHA256)
    canonical_raw, _ = read_project_file(CANONICAL)
    manifest = strict_json_bytes(manifest_raw, 'pinned manifest')
    sources = manifest.get('sources')
    if not isinstance(sources, list):
        raise RuntimeError('pinned manifest has no source list')
    source_rows = [row for row in sources if row.get('id') == 'rs-rcg-em']
    if (len(source_rows) != 1 or source_rows[0].get('sha256') != SOURCE_SHA256
            or 'EM' not in source_rows[0].get('stages', [])):
        raise RuntimeError('manifest source pin does not identify rs-rcg-em EM source')
    proof_raw, proof_stat = read_project_file(WORKCOPY_PROOF, max_bytes=1024 * 1024)
    ledger_raw, ledger_stat = read_project_file(WORK_LEDGER, max_bytes=4 * 1024 * 1024)
    proof = strict_json_bytes(proof_raw, 'source workcopy proof')
    work_ledger = strict_json_bytes(ledger_raw, 'source workcopy ledger')
    proof_ref = {'path': WORKCOPY_PROOF, 'sha256': sha256_bytes(proof_raw)}
    ledger_ref = {'path': WORK_LEDGER, 'sha256': sha256_bytes(ledger_raw),
                  'run_id': WORKCOPY_JOB_ID, 'uid': os.getuid()}
    expected_workcopy_runtime = _workcopy_runtime_pin()
    validate_workcopy_binding(proof, work_ledger, manifest,
                              proof_ref=proof_ref, ledger_ref=ledger_ref,
                              expected_runtime=expected_workcopy_runtime,
                              proof_stat=proof_stat, ledger_stat=ledger_stat)
    observed[WORKCOPY_PROOF] = proof_ref['sha256']
    observed[WORK_LEDGER] = ledger_ref['sha256']
    observed[CANONICAL] = sha256_bytes(canonical_raw)
    return observed, {'proof': proof, 'proof_bytes': proof_raw,
                      'ledger': work_ledger, 'ledger_bytes': ledger_raw,
                      'proof_ref': proof_ref, 'ledger_ref': ledger_ref,
                      'proof_identity': _evidence_file_identity(proof_stat),
                      'ledger_identity': _evidence_file_identity(ledger_stat),
                      'runtime': expected_workcopy_runtime,
                      'manifest': manifest, 'manifest_bytes': manifest_raw,
                      'canonical_ref': {'path': CANONICAL,
                                        'sha256': sha256_bytes(canonical_raw)}}


def validate_workcopy_binding(proof: dict, work_ledger: dict, manifest: dict, *,
                              proof_ref: dict, ledger_ref: dict,
                              expected_runtime: dict, proof_stat=None, ledger_stat=None) -> None:
    proof_keys = {'schema', 'manifest', 'source', 'workcopy', 'workspace_ledger',
                  'owner', 'runtime', 'anchor_policy'}
    source_keys = {'id', 'uf', 'stages', 'sha256', 'bytes', 'page_count', 'declared_local_path'}
    work_keys = {'path', 'sha256', 'bytes', 'dev', 'ino', 'uid', 'nlink'}
    ledger_ref_keys = {'path', 'run_id', 'sha256', 'uid'}
    owner_keys = {'owner_actor_id', 'owner_uid'}
    if (not isinstance(proof, dict) or set(proof) != proof_keys
            or proof.get('schema') != 'curriculos/source-pdf-workcopy-proof/1'):
        raise ValueError('source workcopy proof schema/keyset is not closed')
    manifest_rows = manifest.get('sources') if isinstance(manifest, dict) else None
    matches = [row for row in (manifest_rows or [])
               if isinstance(row, dict) and row.get('id') == 'rs-rcg-em']
    if (len(matches) != 1 or matches[0].get('sha256') != SOURCE_SHA256
            or matches[0].get('uf') != 'RS' or 'EM' not in matches[0].get('stages', [])
            or matches[0].get('pages') != 287
            or manifest.get('id') != 'ca-05775771f45d98015cfe'):
        raise ValueError('manifest does not uniquely bind the fixed RS EM source')
    source_row = matches[0]
    source = proof.get('source')
    expected_source = {'id': source_row.get('id'), 'uf': source_row.get('uf'),
                       'stages': source_row.get('stages'), 'sha256': source_row.get('sha256'),
                       'bytes': source_row.get('bytes'), 'page_count': 287,
                       'declared_local_path': source_row.get('local_path')}
    if not isinstance(source, dict) or set(source) != source_keys or source != expected_source:
        raise ValueError('workcopy proof source identity differs from pinned manifest')
    if (proof.get('manifest') != {'path': MANIFEST, 'sha256': MANIFEST_SHA256,
                                  'publication': manifest.get('id')}):
        raise ValueError('workcopy proof does not bind exact pinned manifest/publication')
    work = proof.get('workcopy')
    owner = proof.get('owner')
    work_ledger_ref = proof.get('workspace_ledger')
    if (not isinstance(work, dict) or set(work) != work_keys
            or work.get('path') != WORKCOPY or work.get('sha256') != SOURCE_SHA256
            or type(work.get('bytes')) is not int or work['bytes'] != source_row.get('bytes')
            or type(work.get('dev')) is not int or type(work.get('ino')) is not int
            or type(work.get('uid')) is not int or work['uid'] != os.getuid()
            or type(work.get('nlink')) is not int or work['nlink'] != 1):
        raise ValueError('workcopy proof metadata differs from the fixed source workspace')
    if (not isinstance(owner, dict) or set(owner) != owner_keys
            or owner.get('owner_uid') != os.getuid()
            or type(owner.get('owner_uid')) is not int
            or not isinstance(owner.get('owner_actor_id'), str)
            or not owner['owner_actor_id'].strip()):
        raise ValueError('workcopy proof owner is malformed or differs from current UID')
    expected_ledger_ref = {'path': WORK_LEDGER, 'run_id': WORKCOPY_JOB_ID,
                           'sha256': ledger_ref.get('sha256'), 'uid': os.getuid()}
    if (not isinstance(work_ledger_ref, dict) or set(work_ledger_ref) != ledger_ref_keys
            or work_ledger_ref != expected_ledger_ref
            or proof_ref != {'path': WORKCOPY_PROOF, 'sha256': proof_ref.get('sha256')}
            or ledger_ref != {'path': WORK_LEDGER, 'sha256': ledger_ref.get('sha256'),
                              'run_id': WORKCOPY_JOB_ID, 'uid': os.getuid()}):
        raise ValueError('proof/ledger refs do not match the fixed workcopy paths and dynamic hashes')
    if proof.get('runtime') != expected_runtime:
        raise ValueError('workcopy proof runtime pin differs from the observed current runtime/modules')
    if proof.get('anchor_policy') != {'physical_pages': list(PAGES),
                                      'normalizer': 'whitespace-slash-casefold-v1'}:
        raise ValueError('workcopy proof anchor policy differs from the five fixed physical pages')
    ledger_keys = {'schema', 'run_id', 'owner', 'purpose', 'started_at', 'state',
        'manifest', 'manifest_sha256', 'source_id', 'source_sha256', 'declared_pdf',
        'input_pdf', 'protected_pdf', 'work_pdf', 'pdf_peak_additional_bytes',
        'finished_at', 'retention'}
    if (not isinstance(work_ledger, dict) or set(work_ledger) != ledger_keys
            or work_ledger.get('schema') != 'curriculos/source-pdf-work/1'
            or work_ledger.get('run_id') != WORKCOPY_JOB_ID
            or work_ledger.get('owner') != os.getuid()
            or work_ledger.get('purpose') != 'review'
            or work_ledger.get('state') != 'work_copy_ready'
            or work_ledger.get('manifest') != MANIFEST
            or work_ledger.get('manifest_sha256') != MANIFEST_SHA256
            or work_ledger.get('source_id') != 'rs-rcg-em'
            or work_ledger.get('source_sha256') != SOURCE_SHA256
            or work_ledger.get('declared_pdf') != source_row.get('local_path')
            or work_ledger.get('input_pdf') != f'var/source-pdfs/{SOURCE_SHA256}/source.pdf'
            or work_ledger.get('protected_pdf') != f'var/source-pdfs/{SOURCE_SHA256}/source.pdf'
            or work_ledger.get('work_pdf') != WORKCOPY
            or type(work_ledger.get('pdf_peak_additional_bytes')) is not int
            or work_ledger['pdf_peak_additional_bytes'] < source_row.get('bytes', 1)
            or not isinstance(work_ledger.get('retention'), str)
            or work_ledger.get('retention') != 'preserve protected PDF; review work file at end of job'):
        raise ValueError('workcopy ledger does not bind the exact completed review workspace')
    ledger_started = _utc_timestamp(work_ledger.get('started_at'), 'Workcopy ledger started_at')
    ledger_finished = _utc_timestamp(work_ledger.get('finished_at'), 'Workcopy ledger finished_at')
    if ledger_finished < ledger_started or ledger_finished > datetime.now(timezone.utc):
        raise ValueError('workcopy ledger completion time is invalid')
    if proof_stat is not None and (proof_stat.st_uid != os.getuid() or proof_stat.st_nlink != 1
                                   or not stat.S_ISREG(proof_stat.st_mode)):
        raise ValueError('workcopy proof file owner/type is invalid')
    if ledger_stat is not None and (ledger_stat.st_uid != os.getuid() or ledger_stat.st_nlink != 1
                                    or not stat.S_ISREG(ledger_stat.st_mode)):
        raise ValueError('workcopy ledger file owner/type is invalid')


def _revalidate_workcopy_evidence(proof_bundle: dict) -> tuple[dict, dict]:
    if _workcopy_runtime_pin() != proof_bundle['runtime']:
        raise RuntimeError('runtime/module hashes changed after workcopy proof validation')
    proof_raw, proof_stat = read_project_file(WORKCOPY_PROOF, proof_bundle['proof_ref']['sha256'],
                                               max_bytes=1024 * 1024)
    ledger_raw, ledger_stat = read_project_file(WORK_LEDGER, proof_bundle['ledger_ref']['sha256'],
                                                 max_bytes=4 * 1024 * 1024)
    proof_identity = _evidence_file_identity(proof_stat)
    ledger_identity = _evidence_file_identity(ledger_stat)
    if (proof_identity != proof_bundle['proof_identity']
            or ledger_identity != proof_bundle['ledger_identity']):
        raise RuntimeError('workcopy proof/ledger file identity changed after initial pin')
    proof = strict_json_bytes(proof_raw, 'source workcopy proof')
    ledger = strict_json_bytes(ledger_raw, 'source workcopy ledger')
    validate_workcopy_binding(proof, ledger, proof_bundle['manifest'],
                              proof_ref=proof_bundle['proof_ref'],
                              ledger_ref=proof_bundle['ledger_ref'],
                              expected_runtime=proof_bundle['runtime'],
                              proof_stat=proof_stat, ledger_stat=ledger_stat)
    return proof_identity, ledger_identity


def _budget() -> dict:
    return {
        'minimum_free_bytes': MIN_FREE_GIB * 1024**3 + ESTIMATED_PEAK_ADDITIONAL_BYTES + MAX_OUTPUT_BYTES,
        'estimated_peak_additional_bytes': ESTIMATED_PEAK_ADDITIONAL_BYTES,
        'max_output_bytes': MAX_OUTPUT_BYTES,
        'max_workers': 1,
    }


def _retention_initial(inputs: dict, executor_ref: dict) -> dict:
    at = now()
    return {
        'schema': RETENTION_SCHEMA, 'run_id': RUN_ID,
        'owner': {'actor_route': '/root/ac_dep', 'uid': os.getuid()},
        'purpose': 'Render only pinned RS MAT physical pages 191–195 for independent visual review.',
        'started_at': at, 'updated_at': at, 'state': 'admitting',
        'inputs': {**inputs, 'executor': executor_ref},
        'planned_paths': {
            'operation_entry': f'var/jobs/{RUN_ID}/operation-entry.json',
            'initial_retention': INITIAL_RETENTION_PATH,
            'preflight_failure': PREFLIGHT_FAILURE_PATH,
            'event_journal': f'var/jobs/{RUN_ID}/render-events.jsonl',
            'inventory_before': f'var/jobs/{RUN_ID}/inventory-before.json',
            'inventory_after': f'var/jobs/{RUN_ID}/inventory-after.json',
            'render_proof': f'var/jobs/{RUN_ID}/render-provenance.json',
            'outputs': [f'var/jobs/{RUN_ID}/renders-180dpi/page-{page}.png' for page in PAGES],
        },
        'budget': _budget(),
    }


def _register_initial_retention(initial: dict) -> tuple[dict, bytes]:
    """Durably pin R0 in var/jobs before creating the per-run directory."""
    raw = canonical_json(initial)
    initial_ref = {'path': INITIAL_RETENTION_PATH, 'sha256': sha256_bytes(raw)}
    jobs_fd = open_project_dir('var/jobs')
    try:
        try:
            write_new_at(jobs_fd, Path(INITIAL_RETENTION_PATH).name, raw)
        except BaseException as error:
            try:
                _record_preflight_failure(initial_ref, error)
            except BaseException:
                pass
            raise
    finally:
        os.close(jobs_fd)
    return initial_ref, raw


def _create_run_directory_after_initial_retention(initial_ref: dict) -> int:
    if (not isinstance(initial_ref, dict)
            or set(initial_ref) != {'path', 'sha256'}
            or initial_ref.get('path') != INITIAL_RETENTION_PATH
            or not isinstance(initial_ref.get('sha256'), str)):
        raise ValueError('R0 reference is not the fixed pre-registration path')
    jobs_fd = open_project_dir('var/jobs')
    try:
        fd = os.open(Path(INITIAL_RETENTION_PATH).name,
                     os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0), dir_fd=jobs_fd)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid():
                raise RuntimeError('pre-registered R0 has unsafe file identity')
            raw = bytearray()
            while True:
                block = os.read(fd, 1024 * 1024)
                if not block:
                    break
                raw.extend(block)
        finally:
            os.close(fd)
        if sha256_bytes(bytes(raw)) != initial_ref['sha256']:
            raise RuntimeError('pre-registered R0 bytes changed before run directory creation')
        initial = strict_json_bytes(bytes(raw), 'initial retention')
        if (initial.get('schema') != RETENTION_SCHEMA or initial.get('run_id') != RUN_ID
                or initial.get('state') != 'admitting'):
            raise RuntimeError('pre-registered R0 does not describe this admitted operation')
        try:
            os.stat(RUN_ID, dir_fd=jobs_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise RuntimeError(f'render run directory already exists: {RUN_ID}')
        os.mkdir(RUN_ID, mode=0o700, dir_fd=jobs_fd)
        os.fsync(jobs_fd)
        return open_project_dir(f'var/jobs/{RUN_ID}')
    finally:
        os.close(jobs_fd)


def _record_preflight_failure(initial_ref: dict, error: BaseException) -> None:
    initial_retention_status = 'unverified'
    verified_initial_ref = None
    try:
        raw, st = read_project_file(INITIAL_RETENTION_PATH, max_bytes=1024 * 1024)
        if st.st_uid == os.getuid() and st.st_nlink == 1 and stat.S_ISREG(st.st_mode):
            if sha256_bytes(raw) == initial_ref.get('sha256'):
                initial_retention_status = 'verified_present'
                verified_initial_ref = initial_ref
            else:
                initial_retention_status = 'present_hash_mismatch'
        else:
            initial_retention_status = 'present_unsafe_identity'
    except FileNotFoundError:
        initial_retention_status = 'missing'
    except BaseException:
        initial_retention_status = 'unverified'
    failure = {
        'schema': 'curriculos/rs-mat-render-preflight-failure/1',
        'run_id': RUN_ID, 'state': 'failed_retained',
        'owner': {'actor_route': '/root/ac_dep', 'uid': os.getuid()},
        'initial_retention': verified_initial_ref,
        'initial_retention_attempt': initial_ref,
        'initial_retention_status': initial_retention_status, 'updated_at': now(),
        'failure': {'type': type(error).__name__, 'message': str(error)[:1000]},
    }
    jobs_fd = open_project_dir('var/jobs')
    try:
        write_new_at(jobs_fd, Path(PREFLIGHT_FAILURE_PATH).name, canonical_json(failure))
    finally:
        os.close(jobs_fd)


def validate_registration_binding(initial_bytes: bytes, entry_bytes: bytes,
                                  registration_bytes: bytes, initial_ref: dict,
                                  entry_ref: dict, registration_ref: dict) -> None:
    if (sha256_bytes(initial_bytes) != initial_ref.get('sha256')
            or initial_ref.get('path') != INITIAL_RETENTION_PATH
            or sha256_bytes(entry_bytes) != entry_ref.get('sha256')
            or entry_ref.get('path') != f'var/jobs/{RUN_ID}/operation-entry.json'
            or sha256_bytes(registration_bytes) != registration_ref.get('sha256')
            or registration_ref.get('path') != f'var/jobs/{RUN_ID}/registration.json'):
        raise ValueError('R0/entry/registration bytes differ from fixed refs')
    initial = strict_json_bytes(initial_bytes, 'initial retention')
    entry = strict_json_bytes(entry_bytes, 'operation entry')
    registration = strict_json_bytes(registration_bytes, 'immutable registration')
    registration_keys = {'schema', 'run_id', 'initial_retention',
                         'operation_entry', 'registered_at'}
    entry_keys = {'schema', 'run_id', 'owner', 'manifest', 'source_workcopy_proof',
                  'workcopy_ledger', 'canonical_code', 'source', 'admission_profile',
                  'executor', 'runtime', 'pages', 'render_options', 'resources',
                  'budget', 'registered_at'}
    if (set(initial) != {'schema', 'run_id', 'owner', 'purpose', 'started_at',
                         'updated_at', 'state', 'inputs', 'planned_paths', 'budget'}
            or initial.get('schema') != RETENTION_SCHEMA or initial.get('run_id') != RUN_ID
            or initial.get('state') != 'admitting'
            or set(entry) != entry_keys or entry.get('schema') != OPERATION_ENTRY_SCHEMA
            or entry.get('run_id') != RUN_ID or set(registration) != registration_keys
            or registration.get('schema') != REGISTRATION_SCHEMA
            or registration.get('run_id') != RUN_ID
            or registration.get('initial_retention') != initial_ref
            or registration.get('operation_entry') != entry_ref
            or entry.get('resources', {}).get('initial_retention') != INITIAL_RETENTION_PATH):
        raise ValueError('R0/entry/registration closed binding is malformed')


def _revalidate_registration_files(initial_ref: dict, entry_ref: dict,
                                   registration_ref: dict) -> None:
    refs = ((initial_ref, 'initial retention'), (entry_ref, 'operation entry'),
            (registration_ref, 'immutable registration'))
    values = []
    for ref, label in refs:
        raw, st = read_project_file(ref['path'], ref['sha256'], max_bytes=1024 * 1024)
        if st.st_uid != os.getuid() or st.st_nlink != 1 or not stat.S_ISREG(st.st_mode):
            raise RuntimeError(f'{label} identity is unsafe after lock acquisition')
        values.append(raw)
    validate_registration_binding(*values, initial_ref, entry_ref, registration_ref)


def _retention_completed(initial: dict, registration_ref: dict,
                         initial_retention_ref: dict,
                         entry_ref: dict, journal_ref: dict,
                         inventory_before: dict, inventory_after: dict,
                         outputs: list[dict], terminal_hash: str) -> dict:
    return {
        'schema': RETENTION_SCHEMA, 'run_id': RUN_ID,
        'owner': initial['owner'], 'purpose': initial['purpose'],
        'started_at': initial['started_at'], 'updated_at': now(),
        'state': 'completed_retained', 'inputs': initial['inputs'],
        'registration': registration_ref, 'initial_retention': initial_retention_ref,
        'operation_entry': entry_ref, 'event_journal': journal_ref,
        'inventory_before': inventory_before, 'inventory_after': inventory_after,
        'output_paths': [row['path'] for row in outputs],
        'terminal_event_sha256': terminal_hash, 'budget': _budget(),
    }


def _partial_artifacts() -> list[dict]:
    paths = [INITIAL_RETENTION_PATH, PREFLIGHT_FAILURE_PATH,
             f'var/jobs/{RUN_ID}/registration.json',
             f'var/jobs/{RUN_ID}/operation-entry.json',
             f'var/jobs/{RUN_ID}/render-events.jsonl',
             f'var/jobs/{RUN_ID}/inventory-before.json',
             f'var/jobs/{RUN_ID}/inventory-after.json',
             f'var/jobs/{RUN_ID}/render-provenance.json'] + [
                 f'var/jobs/{RUN_ID}/renders-180dpi/page-{page}.png' for page in PAGES]
    found = []
    for relative in paths:
        try:
            data, st = read_project_file(relative)
        except (FileNotFoundError, NotADirectoryError):
            continue
        found.append({'path': relative, 'sha256': sha256_bytes(data), 'bytes': st.st_size})
    return found


def _append_lock(fd: int, event: dict) -> None:
    remaining = memoryview(compact_json(event) + b'\n')
    while remaining:
        written = os.write(fd, remaining)
        if written <= 0:
            raise OSError('short write to lock journal')
        remaining = remaining[written:]
    os.fsync(fd)


def _acquire_lock() -> tuple[int, dict, dict]:
    parent_fd, name = open_parent_fd(str(LOCK.relative_to(ROOT)))
    fd = None
    try:
        fd = os.open(name, os.O_RDWR | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0), dir_fd=parent_fd)
        identity = os.fstat(fd)
        named = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        if (not stat.S_ISREG(identity.st_mode) or identity.st_nlink != 1
                or identity.st_uid != os.getuid() or stat.S_IMODE(identity.st_mode) != 0o600
                or (identity.st_dev, identity.st_ino) != (named.st_dev, named.st_ino)):
            raise RuntimeError('canonical workspace lock descriptor/path identity mismatch')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        process_start = subprocess.run(['ps', '-p', str(os.getpid()), '-o', 'lstart='],
                                       capture_output=True, text=True, check=True).stdout.strip()
        process = {'host': socket.gethostname(), 'pid': os.getpid(), 'start': process_start}
        current = os.fstat(fd)
        lock_identity = {'dev': current.st_dev, 'ino': current.st_ino,
                         'uid': current.st_uid, 'gid': current.st_gid,
                         'mode': stat.S_IMODE(current.st_mode), 'nlink': current.st_nlink}
        _append_lock(fd, {'owner': '/root/ac_dep', 'run_id': RUN_ID,
                          'workspace_root': str(ROOT), 'process': process,
                          'state': 'held', 'mode': 'render-five-pages', 'at': now()})
        named_after = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        current = os.fstat(fd)
        if (named_after.st_dev, named_after.st_ino) != (current.st_dev, current.st_ino):
            raise RuntimeError('canonical lock path changed after acquisition')
        return fd, process, lock_identity
    except BaseException:
        if fd is not None:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(fd)
            except OSError:
                pass
        raise
    finally:
        os.close(parent_fd)


def _release_lock(fd: int, process: dict, lock_identity: dict) -> str | None:
    error = None
    try:
        parent_fd, name = open_parent_fd(str(LOCK.relative_to(ROOT)))
        try:
            current = os.fstat(fd)
            named = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
            if (current.st_dev, current.st_ino) != (named.st_dev, named.st_ino) or (
                    current.st_dev, current.st_ino, current.st_uid, current.st_gid,
                    stat.S_IMODE(current.st_mode), current.st_nlink) != (
                    lock_identity['dev'], lock_identity['ino'], lock_identity['uid'],
                    lock_identity['gid'], lock_identity['mode'], lock_identity['nlink']):
                raise RuntimeError('canonical lock descriptor/path identity changed before release')
        finally:
            os.close(parent_fd)
        _append_lock(fd, {'owner': '/root/ac_dep', 'run_id': RUN_ID,
                          'workspace_root': str(ROOT), 'process': process,
                          'state': 'released', 'mode': 'render-five-pages', 'at': now()})
    except BaseException as exc:
        error = f'{type(exc).__name__}: {exc}'
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)
    return error


def _cleanup_resources(mapping, work_fd, work_parent_fd, lock_fd,
                       process, lock_identity, run_fd) -> list[str]:
    """Attempt every close even when an earlier close or release-log write fails."""
    errors = []
    if mapping is not None:
        try:
            mapping.close()
        except BaseException as error:
            errors.append(f'mmap close: {type(error).__name__}: {error}')
    if work_fd is not None:
        try:
            os.close(work_fd)
        except BaseException as error:
            errors.append(f'workcopy fd close: {type(error).__name__}: {error}')
    if work_parent_fd is not None:
        try:
            os.close(work_parent_fd)
        except BaseException as error:
            errors.append(f'workcopy parent fd close: {type(error).__name__}: {error}')
    if lock_fd is not None:
        try:
            error = _release_lock(lock_fd, process, lock_identity)
            if error:
                errors.append(f'workspace lock journal: {error}')
        except BaseException as error:
            errors.append(f'workspace lock release: {type(error).__name__}: {error}')
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
            except BaseException:
                pass
            try:
                os.close(lock_fd)
            except BaseException:
                pass
    if run_fd is not None:
        try:
            os.close(run_fd)
        except BaseException as error:
            errors.append(f'run directory fd close: {type(error).__name__}: {error}')
    return errors


def _png_with_phys(data: bytes, dpi: int) -> tuple[bytes, dict]:
    signature = b'\x89PNG\r\n\x1a\n'
    if not data.startswith(signature):
        raise ValueError('renderer output is not PNG')
    chunks = []
    offset = len(signature)
    ihdr_count = phys_count = 0
    insert_at = None
    while offset < len(data):
        if offset + 12 > len(data):
            raise ValueError('truncated PNG chunk')
        length = struct.unpack('>I', data[offset:offset + 4])[0]
        end = offset + 12 + length
        if end > len(data):
            raise ValueError('truncated PNG payload')
        kind = data[offset + 4:offset + 8]
        payload = data[offset + 8:offset + 8 + length]
        crc = struct.unpack('>I', data[offset + 8 + length:end])[0]
        if zlib.crc32(kind + payload) & 0xffffffff != crc:
            raise ValueError('invalid PNG chunk CRC')
        chunk = data[offset:end]
        chunks.append((kind, chunk))
        if kind == b'IHDR':
            ihdr_count += 1
            if (len(payload) != 13 or payload[8] != 8 or payload[9] != 2
                    or payload[12] != 0):
                raise ValueError('expected non-interlaced RGB8 PNG with alpha disabled')
            insert_at = len(chunks)
        if kind == b'pHYs':
            phys_count += 1
        offset = end
        if kind == b'IEND':
            break
    if offset != len(data) or ihdr_count != 1 or phys_count != 0 or insert_at is None:
        raise ValueError('PNG has invalid chunk structure or an existing pHYs chunk')
    ppm = int(round(dpi / 0.0254))
    payload = struct.pack('>IIB', ppm, ppm, 1)
    kind = b'pHYs'
    chunk = struct.pack('>I', len(payload)) + kind + payload + struct.pack('>I', zlib.crc32(kind + payload) & 0xffffffff)
    chunks.insert(insert_at, (kind, chunk))
    return signature + b''.join(raw for _, raw in chunks), {'x_ppm': ppm, 'y_ppm': ppm, 'unit': 'meter'}


def _png_metadata(data: bytes) -> tuple[int, int, dict]:
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('output is not PNG')
    offset = 8
    width = height = None
    phys = []
    while offset < len(data):
        length = struct.unpack('>I', data[offset:offset + 4])[0]
        kind = data[offset + 4:offset + 8]
        payload = data[offset + 8:offset + 8 + length]
        crc = struct.unpack('>I', data[offset + 8 + length:offset + 12 + length])[0]
        if zlib.crc32(kind + payload) & 0xffffffff != crc:
            raise ValueError('PNG CRC mismatch')
        if kind == b'IHDR':
            width, height = struct.unpack('>II', payload[:8])
            if len(payload) != 13 or payload[8] != 8 or payload[9] != 2 or payload[12] != 0:
                raise ValueError('expected RGB8 non-interlaced PNG')
        elif kind == b'pHYs':
            if len(payload) != 9:
                raise ValueError('invalid pHYs length')
            xppm, yppm, unit = struct.unpack('>IIB', payload)
            phys.append({'x_ppm': xppm, 'y_ppm': yppm,
                         'unit': 'meter' if unit == 1 else 'unknown'})
        offset += 12 + length
        if kind == b'IEND':
            break
    if offset != len(data) or width is None or height is None or len(phys) != 1:
        raise ValueError('PNG must have one IHDR, one pHYs and one terminal IEND')
    return width, height, phys[0]


def _output_record(page_number: int, relative_path: str, png_bytes: bytes,
                   rotation: int, rect: list[float], matrix: list[float]) -> dict:
    width, height, phys = _png_metadata(png_bytes)
    expected_ppm = int(round(DPI / 0.0254))
    if phys != {'x_ppm': expected_ppm, 'y_ppm': expected_ppm, 'unit': 'meter'}:
        raise ValueError('PNG pHYs density differs from fixed render DPI')
    if type(rotation) is not int or len(rect) != 4 or len(matrix) != 6:
        raise ValueError('invalid rendered geometry metadata')
    if not all(math.isfinite(float(value)) for value in rect + matrix):
        raise ValueError('rendered geometry contains non-finite values')
    return {'page': page_number, 'path': relative_path,
            'sha256': sha256_bytes(png_bytes), 'bytes': len(png_bytes),
            'width': width, 'height': height, 'rotation': rotation,
            'page_rect_points': rect, 'matrix': matrix, 'pHYs': phys}


def execute_batch(*, _cli_confirmation: str | None = None) -> None:
    """Execute only the fixed render operation after explicit CLI scope confirmation."""
    if _cli_confirmation != RUN_ID:
        raise RuntimeError('render executor requires the exact CLI run confirmation')
    inputs, proof_bundle = _check_inputs()
    source_proof = proof_bundle['proof']
    runner_sha = sha256_path(Path(__file__))
    profile, profile_ref = _load_admission_profile(runner_sha)
    observed_runtime = {key: proof_bundle['runtime'][key] for key in
                        ('python_implementation', 'python_version', 'pymupdf_version')}
    if observed_runtime != profile['runtime']:
        raise RuntimeError(f'workcopy runtime differs from the approved render profile: {observed_runtime}')
    validate_consumer_render_admission(
        read_project_file(CANONICAL, inputs['canonical_code']['sha256'])[0], profile_ref)
    executor_ref = {'path': profile['executor_path'], 'sha256': profile['executor_sha256']}
    inputs = {
        'manifest': {'path': MANIFEST, 'sha256': MANIFEST_SHA256},
        'source_workcopy_proof': proof_bundle['proof_ref'],
        'workcopy_ledger': proof_bundle['ledger_ref'],
        'admission_profile': profile_ref,
        'executor': executor_ref,
        'canonical_code': proof_bundle['canonical_ref'],
    }
    initial = _retention_initial(inputs, executor_ref)
    initial_retention_ref, initial_bytes = _register_initial_retention(initial)
    run_fd = None
    retention_path = None
    journal_path = None
    lock_fd = work_fd = work_parent_fd = mapping = None
    process = lock_identity = None
    retention = initial
    registration_ref = entry_ref = None
    try:
        run_fd = _create_run_directory_after_initial_retention(initial_retention_ref)
        retention_path = RUN_DIR / 'retention.json'
        journal_path = RUN_DIR / 'render-events.jsonl'
        write_new_at(run_fd, 'retention.json', initial_bytes)
        append_event(journal_path, {'kind': 'retention-initialized', 'at': now(),
                                   'initial_retention_path': initial_retention_ref['path'],
                                   'initial_retention_sha256': initial_retention_ref['sha256']})

        entry = {
            'schema': OPERATION_ENTRY_SCHEMA, 'run_id': RUN_ID,
            'owner': initial['owner'], 'manifest': inputs['manifest'],
            'source_workcopy_proof': inputs['source_workcopy_proof'],
            'workcopy_ledger': inputs['workcopy_ledger'],
            'canonical_code': inputs['canonical_code'],
            'source': {'source_id': 'rs-rcg-em', 'protected_sha256': SOURCE_SHA256,
                       'workcopy_path': WORKCOPY, 'workcopy_sha256': SOURCE_SHA256,
                       'page_count': source_proof['source']['page_count']},
            'admission_profile': profile_ref, 'executor': executor_ref,
            'runtime': profile['runtime'], 'pages': list(PAGES),
            'render_options': {'dpi': DPI, 'matrix': MATRIX,
                               'matrix_derivation': 'uniform scale dpi/72 on x and y; zero shear and translation',
                               'colorspace': 'RGB', 'alpha': False},
            'resources': {'run_directory': f'var/jobs/{RUN_ID}',
                          'registration': f'var/jobs/{RUN_ID}/registration.json',
                          'initial_retention': initial_retention_ref['path'],
                          'retention': f'var/jobs/{RUN_ID}/retention.json',
                          'operation_entry': f'var/jobs/{RUN_ID}/operation-entry.json',
                          'event_journal': f'var/jobs/{RUN_ID}/render-events.jsonl',
                          'inventory_before': f'var/jobs/{RUN_ID}/inventory-before.json',
                          'inventory_after': f'var/jobs/{RUN_ID}/inventory-after.json',
                          'output_directory': f'var/jobs/{RUN_ID}/renders-180dpi',
                          'render_proof': f'var/jobs/{RUN_ID}/render-provenance.json'},
            'budget': _budget(), 'registered_at': now(),
        }
        entry_bytes = canonical_json(entry)
        write_new_at(run_fd, 'operation-entry.json', entry_bytes)
        entry_ref = {'path': f'var/jobs/{RUN_ID}/operation-entry.json',
                     'sha256': sha256_bytes(entry_bytes)}
        append_event(journal_path, {'kind': 'operation-entry-registered', 'at': now(),
                                   'operation_entry_path': entry_ref['path'],
                                   'operation_entry_sha256': entry_ref['sha256']})
        registration = {'schema': REGISTRATION_SCHEMA, 'run_id': RUN_ID,
                        'initial_retention': initial_retention_ref,
                        'operation_entry': entry_ref, 'registered_at': now()}
        registration_bytes = canonical_json(registration)
        write_new_at(run_fd, 'registration.json', registration_bytes)
        registration_ref = {'path': f'var/jobs/{RUN_ID}/registration.json',
                            'sha256': sha256_bytes(registration_bytes)}
        validate_registration_binding(initial_bytes, entry_bytes, registration_bytes,
                                      initial_retention_ref, entry_ref, registration_ref)
        append_event(journal_path, {'kind': 'registration-registered', 'at': now(),
                                   'registration_path': registration_ref['path'],
                                   'registration_sha256': registration_ref['sha256'],
                                   'initial_retention': initial_retention_ref,
                                   'operation_entry': entry_ref})
        retention['initial_retention'] = initial_retention_ref
        retention['registration'] = registration_ref
        retention['operation_entry'] = entry_ref
        retention['state'] = 'registered'
        retention['updated_at'] = now()
        atomic_replace(retention_path, canonical_json(retention))

        lock_fd, process, lock_identity = _acquire_lock()
        append_event(journal_path, {'kind': 'lock-acquired', 'at': now(),
                                   'lock_path': 'var/jobs/.rs-source-replacement.workspace.lock',
                                   'lock_identity': lock_identity, 'process': process})
        _revalidate_registration_files(initial_retention_ref, entry_ref, registration_ref)
        canonical_now, _ = read_project_file(CANONICAL)
        if sha256_bytes(canonical_now) != inputs['canonical_code']['sha256']:
            raise RuntimeError('canonical consumer changed after operation registration')
        validate_consumer_render_admission(canonical_now, profile_ref)
        append_event(journal_path, {'kind': 'consumer-code-verified', 'at': now(),
                                   'path': inputs['canonical_code']['path'],
                                   'sha256': inputs['canonical_code']['sha256']})
        proof_identity, ledger_identity = _revalidate_workcopy_evidence(proof_bundle)
        append_event(journal_path, {'kind': 'workcopy-evidence-verified', 'at': now(),
                                   'source_workcopy_proof': proof_bundle['proof_ref'],
                                   'workcopy_ledger': proof_bundle['ledger_ref'],
                                   'proof_identity': proof_identity,
                                   'ledger_identity': ledger_identity})
        retention['state'] = 'running'
        retention['updated_at'] = now()
        atomic_replace(retention_path, canonical_json(retention))

        before_inventory = _inventory('before')
        os.fsync(run_fd)
        before_inv_ref = before_inventory['ref']
        append_event(journal_path, {'kind': 'inventory-before-recorded', 'at': now(),
                                   'inventory': before_inv_ref,
                                   'free_bytes': before_inventory['free_bytes']})
        work_path = ROOT / WORKCOPY
        protected = ROOT / 'var/source-pdfs' / SOURCE_SHA256 / 'source.pdf'
        _lsof_absent(work_path)
        _lsof_absent(protected)
        qa_lock = open_parent_fd('var/qa-executor.lock.json')
        try:
            try:
                os.stat(qa_lock[1], dir_fd=qa_lock[0], follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise RuntimeError('QA executor lease exists')
        finally:
            os.close(qa_lock[0])
        work_parent_fd, work_name = open_parent_fd(WORKCOPY)
        work_fd = os.open(work_name, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0),
                          dir_fd=work_parent_fd)
        before = os.fstat(work_fd)
        expected_work = source_proof['workcopy']
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or before.st_uid != expected_work.get('uid')
                or before.st_dev != expected_work.get('dev')
                or before.st_ino != expected_work.get('ino')
                or before.st_size != expected_work.get('bytes')):
            raise RuntimeError('opened workcopy descriptor differs from pinned proof identity')
        append_event(journal_path, {'kind': 'workcopy-fd-opened', 'at': now(), 'path': WORKCOPY,
                                   'dev': before.st_dev, 'ino': before.st_ino,
                                   'uid': before.st_uid, 'nlink': before.st_nlink,
                                   'bytes': before.st_size})
        before_digest = hashlib.sha256()
        os.lseek(work_fd, 0, os.SEEK_SET)
        while True:
            block = os.read(work_fd, 1024 * 1024)
            if not block:
                break
            before_digest.update(block)
        if before_digest.hexdigest() != SOURCE_SHA256:
            raise RuntimeError('opened workcopy descriptor SHA differs from source pin')
        append_event(journal_path, {'kind': 'workcopy-fd-verified', 'at': now(),
                                   'sha256': before_digest.hexdigest(), 'bytes': before.st_size,
                                   'dev': before.st_dev, 'ino': before.st_ino,
                                   'uid': before.st_uid, 'nlink': before.st_nlink})
        os.lseek(work_fd, 0, os.SEEK_SET)
        mapping = mmap.mmap(work_fd, 0, access=mmap.ACCESS_READ)
        import pymupdf
        runtime = {'python_implementation': sys.implementation.name,
                   'python_version': '.'.join(map(str, sys.version_info[:3])),
                   'pymupdf_version': pymupdf.VersionBind}
        if runtime != profile['runtime']:
            raise RuntimeError(f'observed runtime differs from approved profile: {runtime}')
        append_event(journal_path, {'kind': 'runtime-verified', 'at': now(), 'runtime': runtime})
        renderer = renderer_contract_record(runner_sha, pymupdf.VersionBind,
                                            sys.implementation.name, runtime['python_version'])
        os.mkdir('renders-180dpi', mode=0o700, dir_fd=run_fd)
        os.fsync(run_fd)
        output_dir_fd = os.open('renders-180dpi', os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) |
                                getattr(os, 'O_NOFOLLOW', 0), dir_fd=run_fd)
        outputs = []
        try:
            with pymupdf.open(stream=mapping, filetype='pdf') as document:
                if len(document) != source_proof['source']['page_count']:
                    raise RuntimeError('PDF page count differs from pinned workcopy proof')
                append_event(journal_path, {'kind': 'document-opened', 'at': now(),
                                           'page_count': len(document),
                                           'source_sha256': SOURCE_SHA256})
                for physical_page in PAGES:
                    page = document[physical_page - 1]
                    rect = [float(page.rect.x0), float(page.rect.y0),
                            float(page.rect.x1), float(page.rect.y1)]
                    if not all(math.isfinite(value) for value in rect):
                        raise RuntimeError('page rectangle contains non-finite values')
                    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(*MATRIX),
                                             colorspace=pymupdf.csRGB, alpha=False)
                    transformed = (page.rect * pymupdf.Matrix(*MATRIX)).irect
                    if pixmap.width != transformed.width or pixmap.height != transformed.height:
                        raise RuntimeError('pixel bounds do not match transformed page rectangle')
                    png_data, _ = _png_with_phys(pixmap.tobytes('png'), DPI)
                    out_path = f'var/jobs/{RUN_ID}/renders-180dpi/page-{physical_page}.png'
                    write_new_at(output_dir_fd, f'page-{physical_page}.png', png_data)
                    row = _output_record(physical_page, out_path, png_data,
                                         page.rotation, rect, MATRIX)
                    if row['width'] != pixmap.width or row['height'] != pixmap.height:
                        raise RuntimeError('PNG pixel dimensions differ from PyMuPDF pixmap')
                    outputs.append(row)
                    append_event(journal_path, {'kind': 'page-rendered', 'at': now(), **row})
        finally:
            os.close(output_dir_fd)

        total = sum(row['bytes'] for row in outputs)
        if total > MAX_OUTPUT_BYTES:
            raise RuntimeError('aggregate PNG output exceeds output budget')
        after = os.fstat(work_fd)
        if (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) != (
                before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns):
            raise RuntimeError('workcopy descriptor metadata changed during rendering')
        os.lseek(work_fd, 0, os.SEEK_SET)
        after_digest = hashlib.sha256()
        while True:
            block = os.read(work_fd, 1024 * 1024)
            if not block:
                break
            after_digest.update(block)
        if after_digest.hexdigest() != SOURCE_SHA256:
            raise RuntimeError('workcopy descriptor content changed during rendering')
        named_work = os.stat(work_name, dir_fd=work_parent_fd, follow_symlinks=False)
        if (named_work.st_dev, named_work.st_ino) != (after.st_dev, after.st_ino):
            raise RuntimeError('workcopy path no longer resolves to the verified descriptor')
        append_event(journal_path, {'kind': 'workcopy-fd-reverified', 'at': now(),
                                   'sha256': after_digest.hexdigest(), 'bytes': after.st_size,
                                   'dev': after.st_dev, 'ino': after.st_ino,
                                   'mtime_ns': after.st_mtime_ns})
        proof_identity_after, ledger_identity_after = _revalidate_workcopy_evidence(proof_bundle)
        if (proof_identity_after != proof_bundle['proof_identity']
                or ledger_identity_after != proof_bundle['ledger_identity']):
            raise RuntimeError('workcopy proof/ledger identity changed during rendering')
        append_event(journal_path, {'kind': 'workcopy-evidence-reverified', 'at': now(),
                                   'source_workcopy_proof': proof_bundle['proof_ref'],
                                   'workcopy_ledger': proof_bundle['ledger_ref'],
                                   'proof_identity': proof_identity_after,
                                   'ledger_identity': ledger_identity_after})
        after_inventory = _inventory('after')
        os.fsync(run_fd)
        if after_inventory['free_bytes'] < _budget()['minimum_free_bytes']:
            raise RuntimeError('post-render free space fell below registered reserve')
        append_event(journal_path, {'kind': 'inventory-after-recorded', 'at': now(),
                                   'inventory': after_inventory['ref'],
                                   'free_bytes': after_inventory['free_bytes']})
        if mapping is not None:
            mapping.close()
            mapping = None
        if work_fd is not None:
            os.close(work_fd)
            work_fd = None
        if work_parent_fd is not None:
            os.close(work_parent_fd)
            work_parent_fd = None
        release_error = _release_lock(lock_fd, process, lock_identity)
        lock_fd = None
        if release_error:
            raise RuntimeError(f'canonical lock release journal failed: {release_error}')
        append_event(journal_path, {'kind': 'lock-released', 'at': now(),
                                   'lock_path': 'var/jobs/.rs-source-replacement.workspace.lock',
                                   'lock_identity': lock_identity, 'process': process})
        terminal = append_event(journal_path, {'kind': 'completed', 'at': now(),
                                              'outputs': outputs,
                                              'total_output_bytes': total,
                                              'workcopy_sha256_after': after_digest.hexdigest(),
                                              'retention_final_state': 'completed_retained'})
        journal_raw, _ = read_project_file(f'var/jobs/{RUN_ID}/render-events.jsonl')
        journal_ref = {'path': f'var/jobs/{RUN_ID}/render-events.jsonl',
                       'sha256': sha256_bytes(journal_raw)}
        retention = _retention_completed(retention, registration_ref,
                                         initial_retention_ref, entry_ref,
                                         journal_ref, before_inv_ref,
                                         after_inventory['ref'], outputs,
                                         terminal['event_sha256'])
        retention_bytes = canonical_json(retention)
        atomic_replace(retention_path, retention_bytes)
        retention_ref = {'path': f'var/jobs/{RUN_ID}/retention.json',
                         'sha256': sha256_bytes(retention_bytes)}
        options = entry['render_options']
        receipt = proof_template(
            entry_ref, retention_ref, journal_ref, profile_ref,
            proof_bundle['proof_ref'],
            'rs-rcg-em', SOURCE_SHA256, WORKCOPY, SOURCE_SHA256,
            source_proof['source']['page_count'], renderer, options, outputs)
        create_new(RUN_DIR / 'render-provenance.json', canonical_json(receipt))
    except BaseException as error:
        if retention is not None:
            if journal_path is not None:
                try:
                    append_event(journal_path, {'kind': 'failed', 'at': now(),
                                               'error_type': type(error).__name__,
                                               'error': str(error)[:1000]})
                except Exception:
                    pass
            if retention_path is not None:
                try:
                    retention.update({'state': 'failed_retained', 'updated_at': now(),
                                      'failure': {'type': type(error).__name__,
                                                  'message': str(error)[:1000],
                                                  'retained_artifacts': _partial_artifacts()}})
                    try:
                        os.stat(retention_path.name, dir_fd=run_fd, follow_symlinks=False)
                    except FileNotFoundError:
                        write_new_at(run_fd, retention_path.name, canonical_json(retention))
                    else:
                        atomic_replace(retention_path, canonical_json(retention))
                except Exception:
                    try:
                        _record_preflight_failure(initial_retention_ref, error)
                    except Exception:
                        pass
            else:
                try:
                    _record_preflight_failure(initial_retention_ref, error)
                except Exception:
                    pass
        raise
    finally:
        active_error = sys.exc_info()[1]
        cleanup_errors = _cleanup_resources(mapping, work_fd, work_parent_fd,
                                            lock_fd, process, lock_identity, run_fd)
        if cleanup_errors:
            if active_error is None:
                raise RuntimeError('resource cleanup failed: ' + '; '.join(cleanup_errors))
            if retention is not None and retention_path is not None:
                try:
                    retention.setdefault('cleanup_errors', []).extend(cleanup_errors)
                    retention['updated_at'] = now()
                    atomic_replace(retention_path, canonical_json(retention))
                except Exception:
                    pass


def synthetic_self_check() -> None:
    """Check only JSON contract shape/math; no PDF, PyMuPDF, lock, or filesystem pins."""
    fixture_raw, _ = read_project_file('pipeline/tests/fixtures/rs_mat_render_batch_contract.json')
    fixture = json.loads(fixture_raw)
    fake_renderer_sha = 'a' * 64
    renderer = renderer_contract_record(fake_renderer_sha, '1.26.7', 'cpython', '3.11.15')
    assert set(renderer) == {'name', 'version', 'python_implementation', 'python_version',
                             'renderer_code', 'dpi', 'colorspace', 'alpha'}
    assert MATRIX == [2.5, 0, 0, 2.5, 0, 0]
    assert fixture['expected_pages'] == list(PAGES)
    assert fixture['matrix'] == MATRIX
    assert fixture['dpi'] == DPI
    assert fixture['initial_retention_path'] == INITIAL_RETENTION_PATH
    assert set(fixture['registration_keys_v3']) == {
        'schema', 'run_id', 'initial_retention', 'operation_entry', 'registered_at'}
    assert fixture['pre_pdf_registration_order'] == [
        'initial-retention-R0', 'operation-entry-E',
        'immutable-registration-pinning-R0-and-E',
        'lock-acquisition-and-revalidation', 'workcopy-pdf-open']
    assert set(fixture['expected_renderer_keys_v3']) == set(renderer)
    actual_runner_sha = sha256_path(Path(__file__))
    approved_profile, approved_ref = _load_admission_profile(actual_runner_sha)
    assert approved_profile['executor_sha256'] == actual_runner_sha
    assert approved_ref['path'] == ADMISSION_PROFILE
    outputs = []
    for page in PAGES:
        outputs.append({'page': page, 'path': f'fixture/page-{page}.png',
                        'sha256': f'{page:064x}', 'bytes': 64,
                        'width': 100, 'height': 100, 'rotation': 0,
                        'page_rect_points': [0.0, 0.0, 40.0, 40.0],
                        'matrix': MATRIX,
                        'pHYs': {'x_ppm': 7087, 'y_ppm': 7087, 'unit': 'meter'}})
    ref = {'path': 'fixture/pin.json', 'sha256': 'b' * 64}
    options = {'dpi': DPI, 'colorspace': 'RGB', 'alpha': False,
               'matrix': MATRIX,
               'matrix_derivation': 'uniform scale dpi/72 on x and y; zero shear and translation'}
    proof = proof_template(ref, ref, ref, ref, ref, 'rs-rcg-em', 'c' * 64,
                           WORKCOPY, 'c' * 64, 287, renderer, options, outputs)
    assert set(proof) == set(fixture['expected_proof_keys_v3'])
    assert proof['schema'] == PROOF_SCHEMA
    assert len(proof['outputs']) == 5
    assert [row['page'] for row in proof['outputs']] == list(PAGES)
    assert all(set(row) == set(fixture['expected_output_keys_v3']) for row in outputs)
    assert MATRIX_SCALE == DPI / 72
    initial_ref = {'path': 'fixture/retention-initial.json', 'sha256': 'a' * 64}
    entry_ref = {'path': 'fixture/operation-entry.json', 'sha256': 'b' * 64}
    registration_ref = {'path': 'fixture/registration.json', 'sha256': 'd' * 64}
    evidence_identity = {'dev': 1, 'ino': 2, 'uid': 3, 'nlink': 1,
                         'bytes': 64, 'mtime_ns': 5}
    base_events = [
        {'kind': 'retention-initialized', 'at': 't',
         'initial_retention_path': initial_ref['path'],
         'initial_retention_sha256': initial_ref['sha256']},
        {'kind': 'operation-entry-registered', 'at': 't',
         'operation_entry_path': entry_ref['path'], 'operation_entry_sha256': entry_ref['sha256']},
        {'kind': 'registration-registered', 'at': 't',
         'registration_path': registration_ref['path'],
         'registration_sha256': registration_ref['sha256'],
         'initial_retention': initial_ref, 'operation_entry': entry_ref},
        {'kind': 'lock-acquired', 'at': 't', 'lock_path': 'lock',
         'lock_identity': {'dev': 1, 'ino': 2, 'uid': 3, 'gid': 4, 'mode': 384, 'nlink': 1},
         'process': {'host': 'fixture', 'pid': 1, 'start': 't'}},
        {'kind': 'consumer-code-verified', 'at': 't', 'path': 'pipeline/progressive_em_canonical.py', 'sha256': 'c' * 64},
        {'kind': 'workcopy-evidence-verified', 'at': 't',
         'source_workcopy_proof': ref, 'workcopy_ledger': ref,
         'proof_identity': evidence_identity, 'ledger_identity': evidence_identity},
        {'kind': 'inventory-before-recorded', 'at': 't', 'inventory': ref, 'free_bytes': _budget()['minimum_free_bytes']},
        {'kind': 'workcopy-fd-opened', 'at': 't', 'path': WORKCOPY, 'dev': 1, 'ino': 2, 'uid': 3, 'nlink': 1, 'bytes': 64},
        {'kind': 'workcopy-fd-verified', 'at': 't', 'sha256': 'c' * 64, 'bytes': 64, 'dev': 1, 'ino': 2, 'uid': 3, 'nlink': 1},
        {'kind': 'runtime-verified', 'at': 't', 'runtime': {'python_implementation': 'cpython', 'python_version': '3.11.15', 'pymupdf_version': '1.26.7'}},
        {'kind': 'document-opened', 'at': 't', 'page_count': 287, 'source_sha256': 'c' * 64},
    ]
    events = []
    for payload in base_events:
        events.append(event_envelope(len(events) + 1,
                                     events[-1]['event_sha256'] if events else None, payload))
    for row in outputs:
        payload = {'kind': 'page-rendered', 'at': 't', **row}
        events.append(event_envelope(len(events) + 1, events[-1]['event_sha256'], payload))
    tail = [
        {'kind': 'workcopy-fd-reverified', 'at': 't', 'sha256': 'c' * 64, 'bytes': 64, 'dev': 1, 'ino': 2, 'mtime_ns': 5},
        {'kind': 'workcopy-evidence-reverified', 'at': 't',
         'source_workcopy_proof': ref, 'workcopy_ledger': ref,
         'proof_identity': evidence_identity, 'ledger_identity': evidence_identity},
        {'kind': 'inventory-after-recorded', 'at': 't', 'inventory': ref, 'free_bytes': _budget()['minimum_free_bytes']},
        {'kind': 'lock-released', 'at': 't', 'lock_path': 'lock',
         'lock_identity': {'dev': 1, 'ino': 2, 'uid': 3, 'gid': 4, 'mode': 384, 'nlink': 1},
         'process': {'host': 'fixture', 'pid': 1, 'start': 't'}},
        {'kind': 'completed', 'at': 't', 'outputs': outputs, 'total_output_bytes': 320,
         'workcopy_sha256_after': 'c' * 64, 'retention_final_state': 'completed_retained'},
    ]
    for payload in tail:
        events.append(event_envelope(len(events) + 1, events[-1]['event_sha256'], payload))
    assert len(validate_event_sequence(events, require_completed=True)) == len(events)
    tampered = [dict(row) for row in events]
    tampered[1] = {**tampered[1], 'event': {**tampered[1]['event'], 'kind': 'altered'}}
    try:
        validate_event_sequence(tampered, require_completed=True)
    except ValueError:
        pass
    else:
        raise AssertionError('synthetic event tampering was not detected')
    encoded = canonical_json(proof)
    assert json.loads(encoded)['outputs'][0]['page'] == 191
    print('synthetic self-check passed; no PDF opened/rendered')


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--self-check', action='store_true',
                        help='run JSON/math fixture only; does not touch PDFs or locks')
    parser.add_argument('--execute-render', action='store_true',
                        help='render only the five fixed RS MAT pages after strict run confirmation')
    parser.add_argument('--confirm-run-id',
                        help='must equal the fixed run ID to confirm this specific render operation')
    args = parser.parse_args()
    if args.self_check:
        if args.execute_render:
            parser.error('--self-check and --execute-render are mutually exclusive')
        if args.confirm_run_id is not None:
            parser.error('--confirm-run-id is only valid with --execute-render')
        synthetic_self_check()
        return
    if args.execute_render:
        if args.confirm_run_id != RUN_ID:
            parser.error(f'--execute-render requires --confirm-run-id {RUN_ID}')
        execute_batch(_cli_confirmation=args.confirm_run_id)
        return
    if args.confirm_run_id is not None:
        parser.error('--confirm-run-id is only valid with --execute-render')
    parser.error('choose --self-check; real PDF execution remains disabled')


if __name__ == '__main__':
    main()
