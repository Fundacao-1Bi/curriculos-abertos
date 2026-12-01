"""Reuse versioned national BNCC text with a located state occurrence.

This additive EM-beta route never edits an item and does not infer a local
grade, semester or table position. Native PDFs need no new review report:
an entire code token and the complete canonical wording must occur on the
sampled page. Image-only sources can instead carry a pinned occurrence review.
The caller limits this route to progressive-em; legacy gates remain unchanged.
"""
from __future__ import annotations

import datetime
import copy
import hashlib
import json
import math
import os
import re
import stat
import sys
import struct
import unicodedata
import zlib
from pathlib import Path

VERSION = 'national-bncc-reference/1'
NATIVE_METHOD = 'native-page-code-and-canonical-text/1'
REVIEW_METHOD = 'reviewed-national-occurrence/1'
PORTABLE_REVIEW_METHOD = 'reviewed-national-occurrence-metadata-successor/1'
NATIONAL_SOURCES = frozenset(('br-bncc-2018', 'br-bncc-computacao-2022'))
PORTABILITY_SCHEMA = 'curriculos/progressive-em-canonical-metadata-successor/1'
COMBINED_PORTABILITY_SCHEMA = 'curriculos/progressive-em-canonical-combined-census-successor/2'
COMBINED_PORTABILITY_SCHEMA_V2 = COMBINED_PORTABILITY_SCHEMA
COMBINED_PORTABILITY_SCHEMA_V3 = 'curriculos/progressive-em-canonical-combined-census-successor/3'
COMBINED_PORTABILITY_SCHEMAS = frozenset((COMBINED_PORTABILITY_SCHEMA_V2,
                                          COMBINED_PORTABILITY_SCHEMA_V3))
MAT_VISUAL_REVIEW_PROOF_SCHEMA_V3 = 'curriculos/progressive-em-mat-visual-review-proof/3'
MAT_P195_ADDENDUM_PROOF_SCHEMA_V3 = 'curriculos/progressive-em-mat-p195-addendum-proof/3'
MAT_VISUAL_RENDER_BATCH_SCHEMA_V1 = 'curriculos/rs-mat-page-render-batch/1'
MAT_VISUAL_RENDER_BATCH_SCHEMA_V2 = 'curriculos/rs-mat-page-render-batch/2'
MAT_VISUAL_RENDER_BATCH_SCHEMA_V3 = 'curriculos/rs-mat-page-render-batch/3'
MAT_VISUAL_RENDER_ADMISSION_PROFILE_PATH = 'pipeline/rs_mat_page_render_admission.json'
# The unversioned name is the active runner admission pin; /2 remains separately frozen.
MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256 = '9e5077ca70119b336844a4916c75ce33e238be9d6684ff7622391e1a951b65bc'
MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256_V2 = '0e4af46a44195cb8dffb5c538f07435f1949909ba26628791bc3a967257c8a3c'
MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256_V3 = MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256
MAT_VISUAL_RENDER_EXECUTOR_PATH = 'scripts/render-rs-mat-review-batch.py'
MAT_VISUAL_RENDER_RUN_ID = 'em-rs-mat-render-20261119-r1'
MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3 = 'em-rs-mat-callback-workcopy-runtime-20261119-r1'
MAT_VISUAL_RENDER_INITIAL_RETENTION_PATH_V3 = 'var/jobs/em-rs-mat-render-20261119-r1.retention-initial.json'
MAT_VISUAL_RENDER_MANIFEST_PATH_V3 = 'data/bundles/em-go-p494-position-ca-a0ac-20261118-r5/snapshot.manifest.json'
MAT_VISUAL_RENDER_MANIFEST_SHA256_V3 = '9b03d19977f17d51cfa1961e71d85ba463c681f87a60ef8ed3fdc27b2f9769da'
MAT_VISUAL_REVIEW_PAGES = (191, 192, 193, 194, 195)


def digest_object(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode('utf8')).hexdigest()


def text_digest(value):
    return hashlib.sha256(value.encode('utf8')).hexdigest()


def _normal(value):
    # No punctuation, hyphen, accent, case or lexical repair is licensed here.
    return ' '.join(unicodedata.normalize('NFC', value).split())


def _safe_file(root, value):
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise ValueError('Invalid relative evidence path')
    result = (root / value).resolve()
    if not result.is_relative_to(root) or not result.is_file():
        raise ValueError('Evidence path missing or outside workspace')
    return result


def _file_digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(part)
    return value.hexdigest()


def _sha(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value) is not None


_MANIFEST_DERIVED = {'id', 'format', 'parts', 'content_identity', 'item_count',
                     'relation_count', 'source_count'}
_COMPOSER_ALLOWED_PLAN_FIELDS = {
    'version', 'base', 'output_directory', 'ancillary_inputs', 'sample_replacements',
    'created_at', 'actor_id', 'provenance', 'ancestors', 'execution',
}
_COMBINED_PLAN_FIELDS = _COMPOSER_ALLOWED_PLAN_FIELDS | {'source_metadata'}
_COMBINED_EVIDENCE_PINS = frozenset({
    'mat_proposal', 'mat_independent_audit', 'mat_visual_review',
    'mat_p195_addendum', 'mat_crosswalk', 'mat_p191_callback',
    'mat_p191_audit', 'go_review', 'rs_source_workcopy',
})


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON object key')
        result[key] = value
    return result


def _load_pinned_json_strict(root, path_value, expected_sha, limit=32 * 1024 * 1024):
    path = _safe_file(Path(root).resolve(), path_value)
    if not _sha(expected_sha) or path.stat().st_size > limit:
        raise ValueError('Invalid or oversized pinned JSON evidence')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha:
        raise ValueError('Pinned JSON evidence SHA mismatch')
    value = json.loads(raw, object_pairs_hook=_strict_object,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid JSON number')))
    if not isinstance(value, (dict, list)):
        raise ValueError('Pinned JSON evidence must be an object or array')
    return path, value


def _strict_evidence_path(root, path_value):
    """Resolve a canonical relative evidence path without following symlinks."""
    from pathlib import PurePosixPath
    if (not isinstance(path_value, str) or not path_value or '\\' in path_value
            or '\x00' in path_value):
        raise ValueError('Invalid visual evidence path')
    relative = PurePosixPath(path_value)
    if (relative.is_absolute() or str(relative) != path_value
            or any(part in ('', '.', '..') for part in relative.parts)):
        raise ValueError('Visual evidence path must be canonical and relative')
    root = Path(root).resolve(strict=True)
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError('Visual evidence path contains a symlink')
    target = current.resolve(strict=True)
    if not target.is_relative_to(root) or not target.is_file():
        raise ValueError('Visual evidence path is missing or outside workspace')
    return target


def _validate_png_rgb8(raw, label):
    """Decode-bounded structural validation for the RGB8 page renders in /3."""
    if not isinstance(raw, bytes) or not raw.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('Pinned page render is not a PNG: ' + label)
    offset = 8
    width = height = None
    idat = bytearray()
    seen_ihdr = seen_idat = seen_iend = False
    phys = None
    while offset < len(raw):
        if len(raw) - offset < 12:
            raise ValueError('Truncated PNG chunk: ' + label)
        length = struct.unpack('>I', raw[offset:offset + 4])[0]
        chunk_type = raw[offset + 4:offset + 8]
        end = offset + 12 + length
        if end > len(raw):
            raise ValueError('PNG chunk exceeds pinned bytes: ' + label)
        data = raw[offset + 8:offset + 8 + length]
        crc = struct.unpack('>I', raw[offset + 8 + length:end])[0]
        if zlib.crc32(chunk_type + data) & 0xffffffff != crc:
            raise ValueError('PNG chunk CRC mismatch: ' + label)
        if not seen_ihdr:
            if chunk_type != b'IHDR' or length != 13:
                raise ValueError('PNG must begin with one canonical IHDR: ' + label)
            width, height, bit_depth, color_type, compression, filtering, interlace = struct.unpack(
                '>IIBBBBB', data)
            if (width < 1 or height < 1 or width > 12000 or height > 12000
                    or width * height > 16_000_000
                    or (bit_depth, color_type, compression, filtering, interlace) != (8, 2, 0, 0, 0)):
                raise ValueError('PNG dimensions or RGB8 format are outside render limits: ' + label)
            seen_ihdr = True
        elif chunk_type == b'IHDR':
            raise ValueError('Duplicate PNG IHDR: ' + label)
        elif chunk_type == b'pHYs' and not seen_idat and length == 9:
            if phys is not None:
                raise ValueError('Duplicate PNG pHYs chunk: ' + label)
            x_ppm, y_ppm, unit = struct.unpack('>IIB', data)
            if x_ppm < 1 or y_ppm < 1 or unit not in (0, 1):
                raise ValueError('Invalid PNG pHYs values: ' + label)
            phys = {'x_ppm': x_ppm, 'y_ppm': y_ppm,
                    'unit': 'meter' if unit == 1 else 'unknown'}
        elif chunk_type == b'IDAT':
            if seen_iend or len(idat) + length > 8 * 1024 * 1024:
                raise ValueError('PNG IDAT is out of order or exceeds limit: ' + label)
            seen_idat = True
            idat.extend(data)
        elif chunk_type == b'IEND':
            if length != 0 or not seen_idat or end != len(raw):
                raise ValueError('Malformed PNG IEND or trailing bytes: ' + label)
            seen_iend = True
        else:
            raise ValueError('Unexpected ancillary/critical PNG chunk for canonical render: ' + label)
        offset = end
        if seen_iend:
            break
    if not (seen_ihdr and seen_idat and seen_iend):
        raise ValueError('PNG is missing required chunks: ' + label)
    expected_size = (width * 3 + 1) * height
    if expected_size > 64 * 1024 * 1024:
        raise ValueError('PNG decoded image exceeds memory limit: ' + label)
    try:
        decoder = zlib.decompressobj()
        decoded = decoder.decompress(bytes(idat), expected_size + 1)
    except zlib.error as error:
        raise ValueError('PNG image data cannot be decompressed: ' + label) from error
    if (len(decoded) != expected_size or not decoder.eof or decoder.unused_data
            or decoder.unconsumed_tail
            or any(decoded[row * (width * 3 + 1)] > 4 for row in range(height))):
        raise ValueError('PNG scanline data is incomplete or invalid: ' + label)
    return {'width': width, 'height': height, 'decoded_bytes': expected_size, 'pHYs': phys}


def _read_pinned_evidence_bytes(root, reference, label, *, limit, png=False):
    if (not isinstance(reference, dict) or set(reference) != {'path', 'sha256'}
            or not _sha(reference.get('sha256'))):
        raise ValueError('Malformed direct visual evidence pin: ' + label)
    target = _strict_evidence_path(root, reference['path'])
    before = target.stat()
    if before.st_size > limit:
        raise ValueError('Oversized visual evidence file: ' + label)
    raw = target.read_bytes()
    after = target.stat()
    if (before.st_dev != after.st_dev or before.st_ino != after.st_ino
            or before.st_size != after.st_size or len(raw) != after.st_size
            or hashlib.sha256(raw).hexdigest() != reference['sha256']):
        raise ValueError('Visual evidence bytes or identity differ from direct pin: ' + label)
    if png:
        _validate_png_rgb8(raw, label)
    return target, raw


def _load_pinned_visual_json(root, reference):
    path, raw = _read_pinned_evidence_bytes(root, reference, 'review_json', limit=4 * 1024 * 1024)
    value = json.loads(raw, object_pairs_hook=_strict_object,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid JSON number')))
    if not isinstance(value, dict):
        raise ValueError('Pinned structured visual review must be an object')
    return path, value


def _strict_pinned_json(root, reference, label, *, limit=2 * 1024 * 1024):
    path, raw = _read_pinned_evidence_bytes(root, reference, label, limit=limit)
    value = json.loads(raw, object_pairs_hook=_strict_object,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid JSON number')))
    if not isinstance(value, dict):
        raise ValueError(label + ' must be a JSON object')
    return path, raw, value


def _receipt_ref(root, reference, label):
    if (not isinstance(reference, dict) or set(reference) != {'path', 'sha256'}
            or not isinstance(reference.get('path'), str) or not _sha(reference.get('sha256'))):
        raise ValueError('Malformed ' + label + ' pin')
    return reference


def _utc_timestamp(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(label + ' timestamp is missing')
    try:
        parsed = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as error:
        raise ValueError(label + ' timestamp is invalid') from error
    if parsed.tzinfo is None:
        raise ValueError(label + ' timestamp must include a timezone')
    return parsed


def _load_render_event_journal(root, reference):
    path, raw = _read_pinned_evidence_bytes(root, reference, 'render_event_journal',
                                             limit=4 * 1024 * 1024)
    records = []
    for line_number, line in enumerate(raw.splitlines(), start=1):
        if not line:
            raise ValueError('Render event journal contains a blank line')
        row = json.loads(line, object_pairs_hook=_strict_object,
                         parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid JSON number')))
        if not isinstance(row, dict) or set(row) != {
                'sequence', 'previous_event_sha256', 'event', 'event_sha256'}:
            raise ValueError(f'Render event journal row {line_number} has unknown/missing fields')
        body = {key: row[key] for key in ('sequence', 'previous_event_sha256', 'event')}
        expected = hashlib.sha256(canonical_bytes(body)).hexdigest()
        if (type(row.get('sequence')) is not int or row['sequence'] != line_number
                or row.get('previous_event_sha256') != (records[-1]['event_sha256'] if records else None)
                or row.get('event_sha256') != expected):
            raise ValueError('Render event journal sequence or hash chain is invalid')
        if not isinstance(row.get('event'), dict):
            raise ValueError('Render journal event payload is not an object')
        records.append(row)
    if not records:
        raise ValueError('Render event journal is empty')
    return path, raw, records


def _validate_render_event_shapes(records, run_id, source, profile, operation_entry,
                                  retention, normalized_renders, workcopy):
    common_keys = {'kind', 'at'}
    expected_kinds = ['retention-registered', 'operation-entry-registered', 'lock-acquired',
        'consumer-code-verified', 'inventory-before-recorded', 'workcopy-fd-opened', 'workcopy-fd-verified',
        'runtime-verified', 'document-opened',
        *(['page-rendered'] * len(MAT_VISUAL_REVIEW_PAGES)),
        'workcopy-fd-reverified', 'inventory-after-recorded', 'lock-released', 'completed']
    events = [row['event'] for row in records]
    if [event.get('kind') for event in events] != expected_kinds:
        raise ValueError('Render event journal sequence does not match the closed operation protocol')
    expected_fields = {
        'retention-registered': {'registration_path', 'registration_sha256'},
        'operation-entry-registered': {'operation_entry_path', 'operation_entry_sha256'},
        'lock-acquired': {'lock_path', 'lock_identity', 'process'},
        'consumer-code-verified': {'path', 'sha256'},
        'inventory-before-recorded': {'inventory', 'free_bytes'},
        'workcopy-fd-opened': {'path', 'dev', 'ino', 'uid', 'nlink', 'bytes'},
        'workcopy-fd-verified': {'sha256', 'bytes', 'dev', 'ino', 'uid', 'nlink'},
        'runtime-verified': {'runtime'},
        'document-opened': {'page_count', 'source_sha256'},
        'page-rendered': {'page', 'path', 'sha256', 'bytes', 'width', 'height',
                          'rotation', 'page_rect_points', 'matrix', 'pHYs'},
        'workcopy-fd-reverified': {'sha256', 'bytes', 'dev', 'ino', 'mtime_ns'},
        'inventory-after-recorded': {'inventory', 'free_bytes'},
        'lock-released': {'lock_path', 'lock_identity', 'process'},
        'completed': {'outputs', 'total_output_bytes', 'workcopy_sha256_after',
                      'retention_final_state'},
    }
    for event in events:
        kind = event['kind']
        if set(event) != common_keys | expected_fields[kind]:
            raise ValueError('Render journal event has an open or incomplete payload keyset: ' + kind)
        _utc_timestamp(event['at'], 'Render journal ' + kind)
    job_prefix = f'var/jobs/{run_id}/'
    registration_path = job_prefix + 'registration.json'
    entry_path = job_prefix + 'operation-entry.json'
    inventory_before_ref = retention['inventory_before']
    inventory_after_ref = retention['inventory_after']
    if (events[0].get('registration_path') != registration_path
            or not _sha(events[0].get('registration_sha256'))):
        raise ValueError('Render journal does not record immutable registration')
    if events[1].get('operation_entry_path') != entry_path:
        raise ValueError('Render journal operation entry path differs from the run directory')
    entry_sha = retention.get('operation_entry', {}).get('sha256')
    if events[1].get('operation_entry_sha256') != entry_sha:
        raise ValueError('Render journal does not bind the operation entry bytes')
    lock = events[2]
    lock_identity = lock.get('lock_identity')
    process = lock.get('process')
    if (lock.get('lock_path') != 'var/jobs/.rs-source-replacement.workspace.lock'
            or not isinstance(lock_identity, dict)
            or set(lock_identity) != {'dev', 'ino', 'uid', 'gid', 'mode', 'nlink'}
            or not isinstance(process, dict) or set(process) != {'host', 'pid', 'start'}
            or not isinstance(process.get('host'), str) or not process['host'].strip()
            or type(process.get('pid')) is not int or process['pid'] <= 0
            or not isinstance(process.get('start'), str) or not process['start'].strip()
            or type(lock_identity.get('nlink')) is not int or lock_identity['nlink'] != 1
            or type(lock_identity.get('mode')) is not int
            or not stat.S_ISREG(lock_identity['mode'])
            or lock_identity.get('uid') != operation_entry['owner']['uid']
            or stat.S_IMODE(lock_identity['mode']) & 0o022):
        raise ValueError('Render journal canonical lock event is malformed or unsafe')
    if (events[3].get('path') != 'pipeline/progressive_em_canonical.py'
            or not _sha(events[3].get('sha256'))
            or events[3].get('sha256') != operation_entry.get('canonical_code', {}).get('sha256')):
        raise ValueError('Render journal does not bind the canonical consumer bytes')
    if events[4].get('inventory') != inventory_before_ref:
        raise ValueError('Render journal before-inventory event differs from operation entry')
    copy_identity = workcopy['workcopy']
    opened, verified = events[5], events[6]
    expected_fd = {'path': copy_identity['path'], 'dev': copy_identity['dev'],
                   'ino': copy_identity['ino'], 'uid': copy_identity['uid'],
                   'nlink': copy_identity['nlink'], 'bytes': copy_identity['bytes']}
    if any(opened.get(key) != value for key, value in expected_fd.items()):
        raise ValueError('Render journal opened-FD event differs from the pinned workcopy proof')
    if (verified.get('sha256') != source.get('sha256')
            or any(verified.get(key) != expected_fd[key]
                   for key in ('bytes', 'dev', 'ino', 'uid', 'nlink'))):
        raise ValueError('Render journal verified-FD event differs from the pinned source/workcopy')
    expected_runtime = profile.get('runtime')
    if (not isinstance(expected_runtime, dict)
            or events[7].get('runtime') != expected_runtime
            or operation_entry.get('runtime') != expected_runtime):
        raise ValueError('Observed render runtime differs from the approved profile/operation entry')
    if (events[8].get('page_count') != workcopy.get('source', {}).get('page_count')
            or events[8].get('source_sha256') != source.get('sha256')):
        raise ValueError('Opened document event differs from the pinned source identity')
    rendered = events[9:14]
    if [event.get('page') for event in rendered] != list(MAT_VISUAL_REVIEW_PAGES):
        raise ValueError('Render journal does not contain the exact ascending page set')
    for event, row in zip(rendered, normalized_renders):
        for key in ('page', 'path', 'sha256', 'bytes', 'width', 'height',
                    'rotation', 'page_rect_points', 'matrix', 'pHYs'):
            if event.get(key) != row.get(key):
                raise ValueError('Render journal page output differs from the consumed render proof')
    reverified = events[14]
    if (reverified.get('sha256') != source.get('sha256')
            or reverified.get('bytes') != expected_fd['bytes']
            or reverified.get('dev') != expected_fd['dev']
            or reverified.get('ino') != expected_fd['ino']
            or type(reverified.get('mtime_ns')) is not int or reverified['mtime_ns'] < 0):
        raise ValueError('Render journal post-render FD check differs from the pinned workcopy')
    after = events[15]
    if after.get('inventory') != inventory_after_ref:
        raise ValueError('Render journal after-inventory event differs from operation entry')
    released = events[16]
    if (released.get('lock_path') != lock.get('lock_path')
            or released.get('lock_identity') != lock.get('lock_identity')
            or released.get('process') != lock.get('process')):
        raise ValueError('Render lock release event differs from acquired lock identity')
    terminal = events[17]
    if (terminal.get('outputs') != normalized_renders
            or terminal.get('total_output_bytes') != sum(row['bytes'] for row in normalized_renders)
            or terminal.get('workcopy_sha256_after') != source.get('sha256')
            or terminal.get('retention_final_state') != 'completed_retained'
            or records[-1]['event_sha256'] != retention.get('terminal_event_sha256')):
        raise ValueError('Render journal terminal event differs from final retained batch')
    timestamps = [_utc_timestamp(event['at'], 'Render journal event') for event in events]
    if any(left > right for left, right in zip(timestamps, timestamps[1:])):
        raise ValueError('Render journal event timestamps are not monotonic')


def _validate_render_batch_v2(root, visual_ref, render_proof, expected_workcopy_ref,
                              source, workcopy, normalized_renders):
    proof_keys = {'schema', 'status', 'operation_entry', 'retention', 'event_journal',
                  'executor_approval', 'source_workcopy_proof', 'source', 'renderer',
                  'options', 'outputs'}
    if (not isinstance(render_proof, dict) or set(render_proof) != proof_keys
            or render_proof.get('schema') != MAT_VISUAL_RENDER_BATCH_SCHEMA_V2
            or render_proof.get('status') != 'completed'
            or render_proof.get('source_workcopy_proof') != expected_workcopy_ref):
        raise ValueError('Malformed or incomplete render batch v2 proof')
    if (not isinstance(visual_ref, dict) or set(visual_ref) != {'path', 'sha256'}
            or not isinstance(visual_ref.get('path'), str)):
        raise ValueError('Render receipt reference is malformed')
    run_parts = Path(visual_ref['path']).parts
    if (len(run_parts) != 4 or run_parts[:2] != ('var', 'jobs')
            or run_parts[2] != MAT_VISUAL_RENDER_RUN_ID
            or run_parts[3] != 'render-provenance.json'):
        raise ValueError('Render batch proof must be inside one canonical var/jobs/<run-id>')
    run_id = run_parts[2]
    run_prefix = f'var/jobs/{run_id}/'
    if not _sha(MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256_V2):
        raise ValueError('Approved render admission profile SHA is not frozen in canonical validator')
    profile_ref = {'path': MAT_VISUAL_RENDER_ADMISSION_PROFILE_PATH,
                   'sha256': MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256_V2}
    if render_proof.get('executor_approval') != profile_ref:
        raise ValueError('Render batch does not pin the fixed approved executor profile')
    _, _, profile = _strict_pinned_json(root, profile_ref, 'render admission profile', limit=256 * 1024)
    profile_keys = {'schema', 'profile_id', 'executor_path', 'executor_sha256',
                    'runtime', 'dpi', 'colorspace', 'alpha', 'pages', 'matrix'}
    if (set(profile) != profile_keys
            or profile.get('schema') != 'curriculos/rs-mat-render-admission/1'
            or profile.get('profile_id') != 'rs-mat-180dpi-v1'
            or profile.get('executor_path') != MAT_VISUAL_RENDER_EXECUTOR_PATH
            or not _sha(profile.get('executor_sha256'))
            or profile.get('pages') != list(MAT_VISUAL_REVIEW_PAGES)
            or profile.get('dpi') != 180 or profile.get('colorspace') != 'RGB'
            or profile.get('alpha') is not False
            or profile.get('matrix') != [2.5, 0, 0, 2.5, 0, 0]
            or profile.get('runtime') != {'python_implementation': 'cpython',
                'python_version': '3.11.15', 'pymupdf_version': '1.26.7'}):
        raise ValueError('Pinned render admission profile differs from the fixed reviewed profile')
    executor_path = _strict_evidence_path(root, profile['executor_path'])
    executor_sha = _file_digest(executor_path)
    if executor_sha != profile['executor_sha256']:
        raise ValueError('Approved render executor bytes differ from the fixed profile')

    proof_source = {'source_id': source.get('id'), 'protected_sha256': source.get('sha256'),
        'workcopy_path': workcopy['workcopy'].get('path'),
        'workcopy_sha256': workcopy['workcopy'].get('sha256'),
        'page_count': workcopy['source'].get('page_count')}
    if (render_proof.get('source') != proof_source
            or render_proof.get('options') != {'dpi': profile['dpi'], 'matrix': profile['matrix'],
                'matrix_derivation': 'uniform scale dpi/72 on x and y; zero shear and translation',
                'colorspace': profile['colorspace'], 'alpha': profile['alpha']}):
        raise ValueError('Render batch source/options differ from the approved workcopy/profile')
    renderer = render_proof.get('renderer')
    renderer_keys = {'name', 'version', 'python_implementation', 'python_version',
                     'renderer_code', 'dpi', 'colorspace', 'alpha'}
    if (not isinstance(renderer, dict) or set(renderer) != renderer_keys
            or renderer.get('name') != 'PyMuPDF'
            or renderer.get('version') != profile['runtime']['pymupdf_version']
            or renderer.get('python_implementation') != profile['runtime']['python_implementation']
            or renderer.get('python_version') != profile['runtime']['python_version']
            or renderer.get('renderer_code') != {'path': profile['executor_path'],
                                                  'sha256': profile['executor_sha256']}
            or renderer.get('dpi') != profile['dpi']
            or renderer.get('colorspace') != profile['colorspace']
            or renderer.get('alpha') is not profile['alpha']):
        raise ValueError('Render batch renderer declaration differs from the approved executor profile')
    option_keys = {'dpi', 'colorspace', 'alpha', 'matrix', 'matrix_derivation'}
    if (not isinstance(render_proof.get('options'), dict)
            or set(render_proof['options']) != option_keys
            or render_proof['options'] != {'dpi': profile['dpi'],
                'colorspace': profile['colorspace'], 'alpha': profile['alpha'],
                'matrix': profile['matrix'],
                'matrix_derivation': 'uniform scale dpi/72 on x and y; zero shear and translation'}):
        raise ValueError('Render options differ from the fixed profile derivation')
    expected_output_keys = {'page', 'path', 'sha256', 'bytes', 'width', 'height',
                            'rotation', 'page_rect_points', 'matrix', 'pHYs'}
    if not isinstance(render_proof.get('outputs'), list) or len(render_proof['outputs']) != 5:
        raise ValueError('Render batch output list does not have the exact five pages')
    total_output_bytes = 0
    for expected_page, direct, output in zip(MAT_VISUAL_REVIEW_PAGES,
                                              normalized_renders, render_proof['outputs']):
        if (not isinstance(output, dict) or set(output) != expected_output_keys
                or output.get('page') != expected_page
                or output.get('path') != direct.get('path')
                or output.get('sha256') != direct.get('sha256')
                or output.get('bytes') != direct.get('bytes')
                or output.get('width') != direct.get('width')
                or output.get('height') != direct.get('height')
                or output.get('pHYs') != direct.get('pHYs')):
            raise ValueError('Render output row differs from its direct page-image pin')
        if (output['path'] != f"var/jobs/{Path(visual_ref['path']).parts[2]}/renders-180dpi/page-{expected_page}.png"
                or not _sha(output.get('sha256'))
                or type(output.get('bytes')) is not int or not 64 <= output['bytes'] <= 8 * 1024 * 1024
                or type(output.get('width')) is not int or type(output.get('height')) is not int
                or output['width'] < 1 or output['height'] < 1
                or type(output.get('rotation')) is not int or output['rotation'] not in (0, 90, 180, 270)
                or output.get('matrix') != profile['matrix']
                or not isinstance(output.get('page_rect_points'), list)
                or len(output['page_rect_points']) != 4
                or any(type(value) not in (int, float) or not math.isfinite(value)
                       for value in output['page_rect_points'])
                or output['page_rect_points'][2] <= output['page_rect_points'][0]
                or output['page_rect_points'][3] <= output['page_rect_points'][1]
                or output.get('pHYs') != {'x_ppm': 7087, 'y_ppm': 7087, 'unit': 'meter'}):
            raise ValueError('Render output geometry/DPI sanity metadata is invalid')
        rect = output['page_rect_points']
        expected_width = math.ceil(rect[2] * profile['matrix'][0]) - math.floor(rect[0] * profile['matrix'][0])
        expected_height = math.ceil(rect[3] * profile['matrix'][3]) - math.floor(rect[1] * profile['matrix'][3])
        if output['width'] != expected_width or output['height'] != expected_height:
            raise ValueError('Rendered dimensions are inconsistent with page geometry and scale')
        total_output_bytes += output['bytes']
        if total_output_bytes > 32 * 1024 * 1024:
            raise ValueError('Render batch output exceeds its fixed aggregate byte cap')
    if render_proof['outputs'] != normalized_renders:
        raise ValueError('Render batch output rows differ from direct visual evidence pins')

    refs = {name: _receipt_ref(root, render_proof.get(name), name)
            for name in ('operation_entry', 'retention', 'event_journal')}
    expected_paths = {
        'operation_entry': run_prefix + 'operation-entry.json',
        'retention': run_prefix + 'retention.json',
        'event_journal': run_prefix + 'render-events.jsonl'}
    if any(refs[name]['path'] != expected_paths[name] for name in refs):
        raise ValueError('Render batch operation/retention/journal refs do not share the receipt run ID')
    _, _, entry = _strict_pinned_json(root, refs['operation_entry'], 'render operation entry')
    _, _, retention = _strict_pinned_json(root, refs['retention'], 'render retention')
    journal_path, journal_raw, events = _load_render_event_journal(root, refs['event_journal'])
    expected_entry_keys = {'schema', 'run_id', 'owner', 'manifest', 'source_workcopy_proof',
        'workcopy_ledger', 'canonical_code', 'source', 'admission_profile', 'executor', 'runtime', 'pages',
        'render_options', 'resources', 'budget', 'registered_at'}
    if (set(entry) != expected_entry_keys
            or entry.get('schema') != 'curriculos/rs-mat-render-operation-entry/1'
            or entry.get('run_id') != run_id
            or entry.get('source_workcopy_proof') != expected_workcopy_ref
            or entry.get('admission_profile') != profile_ref
            or entry.get('canonical_code') != retention.get('inputs', {}).get('canonical_code')
            or entry.get('executor') != {'path': profile['executor_path'],
                                          'sha256': profile['executor_sha256']}
            or entry.get('runtime') != profile['runtime']
            or entry.get('pages') != list(MAT_VISUAL_REVIEW_PAGES)
            or entry.get('render_options') != render_proof['options']
            or entry.get('source') != proof_source
            or entry.get('workcopy_ledger') != workcopy.get('workspace_ledger')
            or entry.get('owner') != retention.get('owner')):
        raise ValueError('Render operation entry differs from the approved receipt/source/runtime')
    canonical_ref = entry.get('canonical_code')
    if (not isinstance(canonical_ref, dict) or set(canonical_ref) != {'path', 'sha256'}
            or canonical_ref.get('path') != 'pipeline/progressive_em_canonical.py'
            or not _sha(canonical_ref.get('sha256'))
            or _file_digest(_strict_evidence_path(root, canonical_ref['path'])) != canonical_ref['sha256']):
        raise ValueError('Operation entry does not pin current canonical consumer bytes')
    entry_manifest = _receipt_ref(root, entry.get('manifest'), 'operation manifest')
    workcopy_manifest = workcopy.get('manifest')
    if (manifest_ref != {'path': MAT_VISUAL_RENDER_MANIFEST_PATH_V3,
                         'sha256': MAT_VISUAL_RENDER_MANIFEST_SHA256_V3}
            or not isinstance(workcopy_manifest, dict)
            or entry_manifest != {key: workcopy_manifest.get(key) for key in ('path', 'sha256')}):
        raise ValueError('Render operation entry manifest differs from the pinned workcopy proof')
    _, _, manifest = _strict_pinned_json(root, entry_manifest, 'source predecessor manifest',
                                          limit=32 * 1024 * 1024)
    manifest_sources = manifest if isinstance(manifest, list) else manifest.get('sources') if isinstance(manifest, dict) else None
    matched_sources = [row for row in (manifest_sources or [])
                       if isinstance(row, dict) and row.get('id') == source.get('id')]
    if (not isinstance(manifest_sources, list) or len(matched_sources) != 1
            or (isinstance(manifest, dict)
                and workcopy_manifest.get('publication') != manifest.get('id'))):
        raise ValueError('Pinned predecessor manifest does not uniquely identify the source')
    manifest_source = matched_sources[0]
    for field in ('id', 'uf', 'stages', 'sha256', 'bytes', 'local_path'):
        proof_field = 'declared_local_path' if field == 'local_path' else field
        if (manifest_source.get(field) != source.get(field)
                or workcopy.get('source', {}).get(proof_field) != manifest_source.get(field)):
            raise ValueError('Predecessor source metadata differs from candidate/workcopy proof')
    declared_pages = manifest_source.get('pages') if 'pages' in manifest_source else manifest_source.get('page_count')
    if (('pages' in manifest_source or 'page_count' in manifest_source)
            and (type(declared_pages) is not int or declared_pages < 1
                 or declared_pages != workcopy['source'].get('page_count'))):
        raise ValueError('Workcopy proof page count differs from pinned manifest source')
    resources = entry.get('resources')
    expected_resources = {
        'run_directory': f'var/jobs/{run_id}', 'registration': run_prefix + 'registration.json',
        'retention': expected_paths['retention'],
        'operation_entry': expected_paths['operation_entry'],
        'event_journal': expected_paths['event_journal'],
        'inventory_before': run_prefix + 'inventory-before.json',
        'inventory_after': run_prefix + 'inventory-after.json',
        'output_directory': run_prefix + 'renders-180dpi',
        'render_proof': run_prefix + 'render-provenance.json'}
    if resources != expected_resources:
        raise ValueError('Render operation entry resource paths differ from the fixed run layout')
    budget = entry.get('budget')
    budget_keys = {'minimum_free_bytes', 'estimated_peak_additional_bytes',
                   'max_output_bytes', 'max_workers'}
    if (not isinstance(budget, dict) or set(budget) != budget_keys
            or any(type(budget.get(key)) is not int or budget[key] <= 0 for key in budget_keys)
            or budget['minimum_free_bytes'] < 20 * 1024 ** 3
                + budget['estimated_peak_additional_bytes'] + budget['max_output_bytes']
            or budget['max_output_bytes'] > 32 * 1024 ** 2
            or budget['max_workers'] != 1):
        raise ValueError('Render operation budget is malformed or below reserve policy')
    if (not isinstance(entry.get('owner'), dict)
            or set(entry['owner']) != {'actor_route', 'uid'}
            or not isinstance(entry['owner'].get('actor_route'), str)
            or not entry['owner']['actor_route'].strip()
            or type(entry['owner'].get('uid')) is not int or entry['owner']['uid'] < 0):
        raise ValueError('Render operation owner identity is malformed')
    if entry.get('owner', {}).get('uid') != retention.get('owner', {}).get('uid'):
        raise ValueError('Render owner differs between operation entry and retention')
    if retention.get('schema') != 'curriculos/rs-mat-render-retention/2' \
            or retention.get('run_id') != run_id or retention.get('state') != 'completed_retained' \
            or retention.get('budget') != budget:
        raise ValueError('Render retention is not the exact completed run/budget')
    retention_keys = {'schema', 'run_id', 'owner', 'purpose', 'started_at', 'updated_at',
        'state', 'inputs', 'registration', 'operation_entry', 'event_journal', 'inventory_before',
        'inventory_after', 'output_paths', 'terminal_event_sha256', 'budget'}
    if set(retention) != retention_keys:
        raise ValueError('Render retention has unknown or missing fields')
    if (retention.get('registration') != {'path': resources['registration'],
                                         'sha256': events[0]['event'].get('registration_sha256')}
            or retention.get('operation_entry') != refs['operation_entry']
            or retention.get('event_journal') != refs['event_journal']):
        raise ValueError('Final retention does not bind registration/entry/journal')
    for name in ('inventory_before', 'inventory_after'):
        if (not isinstance(retention.get(name), dict)
                or retention[name].get('path') != resources[name]
                or not _sha(retention[name].get('sha256'))):
            raise ValueError('Final retention inventory pin is malformed: ' + name)
    inputs = retention.get('inputs')
    expected_inputs = {'manifest': entry_manifest,
        'source_workcopy_proof': expected_workcopy_ref,
        'workcopy_ledger': workcopy.get('workspace_ledger'),
        'admission_profile': profile_ref,
        'executor': {'path': profile['executor_path'], 'sha256': profile['executor_sha256']},
        'canonical_code': entry.get('canonical_code')}
    if inputs != expected_inputs or retention.get('owner') != entry.get('owner'):
        raise ValueError('Render retention inputs/owner differ from admitted operation')
    expected_outputs = normalized_renders
    if retention.get('output_paths') != [row['path'] for row in expected_outputs]:
        raise ValueError('Render retention output path list differs from receipt')
    for field in ('started_at', 'updated_at'):
        _utc_timestamp(retention[field], 'Render retention ' + field)
    if _utc_timestamp(retention['updated_at'], 'Render retention updated_at') < \
            _utc_timestamp(retention['started_at'], 'Render retention started_at'):
        raise ValueError('Render retention timestamps are not monotonic')

    inventory_refs = {'inventory_before': retention['inventory_before'],
                      'inventory_after': retention['inventory_after']}
    inventory_values = {}
    for name, reference in inventory_refs.items():
        expected_path = resources[name]
        if reference.get('path') != expected_path:
            raise ValueError('Render inventory path differs from operation entry')
        _, _, inventory = _strict_pinned_json(root, reference, name, limit=8 * 1024 * 1024)
        disk = inventory.get('disk')
        if (not isinstance(disk, dict) or disk.get('passed') is not True
                or type(disk.get('available_bytes')) is not int
                or disk['available_bytes'] < budget['minimum_free_bytes']):
            raise ValueError('Render inventory failed disk/reserve validation')
        if any(inventory.get(key, {}).get('ok') is not True for key in
               ('processes', 'mounts', 'docker_disk', 'docker_inventory', 'var_subdirectories')):
            raise ValueError('Render inventory has incomplete process/mount/container checks')
        inventory_values[name] = inventory
    if any(events[index]['event']['inventory'] != inventory_refs[name]
           for index, name in ((4, 'inventory_before'), (15, 'inventory_after'))):
        raise ValueError('Render journal inventory pins differ from retained inventories')
    if (events[4]['event']['free_bytes'] != inventory_values['inventory_before']['disk']['available_bytes']
            or events[15]['event']['free_bytes'] != inventory_values['inventory_after']['disk']['available_bytes']):
        raise ValueError('Render journal inventory free-space observations differ from pinned reports')
    if (inventory_values['inventory_before']['disk']['available_bytes']
            < budget['minimum_free_bytes']):
        raise ValueError('Render preflight free space does not cover reserve, peak, and output budget')

    registration_ref = retention.get('registration')
    _, registration_raw, registration = _strict_pinned_json(
        root, registration_ref, 'immutable render registration', limit=512 * 1024)
    registration_keys = {'schema', 'run_id', 'owner', 'purpose', 'started_at',
                         'updated_at', 'state', 'inputs', 'planned_paths', 'budget'}
    expected_registration_paths = {
        'operation_entry': resources['operation_entry'],
        'event_journal': resources['event_journal'],
        'inventory_before': resources['inventory_before'],
        'inventory_after': resources['inventory_after'],
        'render_proof': resources['render_proof'],
        'outputs': [row['path'] for row in normalized_renders]}
    if (set(registration) != registration_keys
            or registration.get('schema') != 'curriculos/rs-mat-render-retention/2'
            or registration.get('run_id') != run_id or registration.get('state') != 'admitting'
            or registration.get('owner') != entry.get('owner')
            or registration.get('inputs') != expected_inputs
            or registration.get('planned_paths') != expected_registration_paths
            or registration.get('budget') != budget
            or registration.get('started_at') != retention.get('started_at')
            or registration.get('updated_at') != registration.get('started_at')
            or registration.get('purpose') != retention.get('purpose')):
        raise ValueError('Immutable registration does not bind the exact admitted render run')
    registered_at = _utc_timestamp(entry.get('registered_at'), 'Render operation entry registered_at')
    start_at = _utc_timestamp(retention['started_at'], 'Render retention started_at')
    end_at = _utc_timestamp(retention['updated_at'], 'Render retention updated_at')
    event_times = [_utc_timestamp(row['event']['at'], 'Render journal event') for row in events]
    if (registered_at < start_at or registered_at > event_times[1]
            or event_times[0] < start_at or event_times[-1] > end_at):
        raise ValueError('Render registration, operation-entry, journal, and retention times do not align')
    if events[0]['event'].get('registration_sha256') != hashlib.sha256(registration_raw).hexdigest():
        raise ValueError('Render journal registration hash differs from immutable bytes')

    work_ledger_ref = workcopy.get('workspace_ledger')
    if (not isinstance(work_ledger_ref, dict)
            or set(work_ledger_ref) != {'path', 'sha256', 'run_id', 'uid'}):
        raise ValueError('Source workcopy ledger reference has an open or incomplete keyset')
    _, _, work_ledger = _strict_pinned_json(
        root, {'path': work_ledger_ref['path'], 'sha256': work_ledger_ref['sha256']},
        'source workcopy ledger')
    ledger_keys = {'schema', 'run_id', 'owner', 'purpose', 'started_at', 'state',
        'manifest', 'manifest_sha256', 'source_id', 'source_sha256', 'declared_pdf',
        'input_pdf', 'protected_pdf', 'work_pdf', 'pdf_peak_additional_bytes',
        'finished_at', 'retention'}
    if (set(work_ledger) != ledger_keys
            or work_ledger.get('schema') != 'curriculos/source-pdf-work/1'
            or work_ledger.get('run_id') != work_ledger_ref.get('run_id')
            or work_ledger.get('state') != 'work_copy_ready'
            or work_ledger.get('purpose') != 'review'
            or work_ledger.get('owner') != work_ledger_ref.get('uid')
            or work_ledger.get('source_id') != source.get('id')
            or work_ledger.get('source_sha256') != source.get('sha256')
            or work_ledger.get('work_pdf') != workcopy['workcopy'].get('path')
            or work_ledger.get('manifest') != entry_manifest.get('path')
            or work_ledger.get('manifest_sha256') != entry_manifest.get('sha256')
            or work_ledger.get('declared_pdf') != manifest_source.get('local_path')
            or work_ledger.get('protected_pdf') != f"var/source-pdfs/{source.get('sha256')}/source.pdf"
            or type(work_ledger.get('pdf_peak_additional_bytes')) is not int
            or work_ledger['pdf_peak_additional_bytes'] <= 0
            or not isinstance(work_ledger.get('started_at'), str)
            or not isinstance(work_ledger.get('finished_at'), str)
            or not isinstance(work_ledger.get('retention'), str)):
        raise ValueError('Source workcopy ledger does not bind its proof/source/manifest')
    ledger_started = _utc_timestamp(work_ledger['started_at'], 'Source workcopy ledger started_at')
    ledger_finished = _utc_timestamp(work_ledger['finished_at'], 'Source workcopy ledger finished_at')
    render_started = _utc_timestamp(retention['started_at'], 'Render retention started_at')
    if ledger_finished < ledger_started or ledger_finished > render_started:
        raise ValueError('Source workcopy ledger was not ready before the render operation')
    _validate_render_event_shapes(events, run_id, source, profile, entry, retention,
                                  normalized_renders, workcopy)
    if len(journal_raw) > 4 * 1024 * 1024 or not journal_path.is_file():
        raise ValueError('Render event journal path/size is invalid')
    return {'run_id': run_id, 'event_journal_sha256': refs['event_journal']['sha256'],
            'operation_entry_sha256': refs['operation_entry']['sha256'],
            'retention_sha256': refs['retention']['sha256'],
            'executor_sha256': profile['executor_sha256'],
            'profile_id': profile['profile_id']}


def _render_v3_file_identity(root, reference, label):
    """Read and identify a runner-pinned JSON file through one no-follow FD."""
    if (not isinstance(reference, dict) or set(reference) != {'path', 'sha256'}
            or not _sha(reference.get('sha256'))):
        raise ValueError('Malformed render v3 ' + label + ' reference')
    path = _strict_evidence_path(root, reference['path'])
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(path, flags)
    try:
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or before.st_uid != os.getuid() or before.st_size > 4 * 1024 * 1024):
            raise ValueError('Unsafe render v3 ' + label + ' identity')
        chunks = []
        digest = hashlib.sha256()
        while True:
            block = os.read(fd, 1024 * 1024)
            if not block:
                break
            chunks.append(block)
            digest.update(block)
        after = os.fstat(fd)
        raw = b''.join(chunks)
        if (digest.hexdigest() != reference['sha256'] or before.st_dev != after.st_dev
                or before.st_ino != after.st_ino or before.st_size != after.st_size
                or len(raw) != after.st_size):
            raise ValueError('Render v3 ' + label + ' bytes/identity differ from pinned reference')
        identity = {'dev': after.st_dev, 'ino': after.st_ino, 'uid': after.st_uid,
                    'nlink': after.st_nlink, 'bytes': after.st_size,
                    'mtime_ns': after.st_mtime_ns}
        return raw, identity
    finally:
        os.close(fd)


def _validate_render_v3_registration_binding(initial_raw, entry_raw, registration_raw,
                                             initial_ref, entry_ref, registration_ref):
    """Validate the immutable R0 → entry → registration chain without reserializing bytes."""
    expected_initial_path = MAT_VISUAL_RENDER_INITIAL_RETENTION_PATH_V3
    expected_entry_path = f'var/jobs/{MAT_VISUAL_RENDER_RUN_ID}/operation-entry.json'
    expected_registration_path = f'var/jobs/{MAT_VISUAL_RENDER_RUN_ID}/registration.json'
    if (not isinstance(initial_ref, dict) or set(initial_ref) != {'path', 'sha256'}
            or initial_ref.get('path') != expected_initial_path
            or hashlib.sha256(initial_raw).hexdigest() != initial_ref.get('sha256')
            or not isinstance(entry_ref, dict) or set(entry_ref) != {'path', 'sha256'}
            or entry_ref.get('path') != expected_entry_path
            or hashlib.sha256(entry_raw).hexdigest() != entry_ref.get('sha256')
            or not isinstance(registration_ref, dict) or set(registration_ref) != {'path', 'sha256'}
            or registration_ref.get('path') != expected_registration_path
            or hashlib.sha256(registration_raw).hexdigest() != registration_ref.get('sha256')):
        raise ValueError('Render v3 R0/entry/registration references do not match immutable bytes')
    initial = json.loads(initial_raw, object_pairs_hook=_strict_object)
    entry = json.loads(entry_raw, object_pairs_hook=_strict_object)
    registration = json.loads(registration_raw, object_pairs_hook=_strict_object)
    initial_keys = {'schema', 'run_id', 'owner', 'purpose', 'started_at', 'updated_at',
                    'state', 'inputs', 'planned_paths', 'budget'}
    entry_keys = {'schema', 'run_id', 'owner', 'manifest', 'source_workcopy_proof',
                  'workcopy_ledger', 'canonical_code', 'source', 'admission_profile',
                  'executor', 'runtime', 'pages', 'render_options', 'resources', 'budget',
                  'registered_at'}
    registration_keys = {'schema', 'run_id', 'initial_retention', 'operation_entry', 'registered_at'}
    proof_ref = entry.get('source_workcopy_proof') if isinstance(entry, dict) else None
    ledger_ref = entry.get('workcopy_ledger') if isinstance(entry, dict) else None
    if (not isinstance(initial, dict) or set(initial) != initial_keys
            or initial.get('schema') != 'curriculos/rs-mat-render-retention/3'
            or initial.get('run_id') != MAT_VISUAL_RENDER_RUN_ID or initial.get('state') != 'admitting'
            or not isinstance(entry, dict) or set(entry) != entry_keys
            or entry.get('schema') != 'curriculos/rs-mat-render-operation-entry/2'
            or entry.get('run_id') != MAT_VISUAL_RENDER_RUN_ID
            or not isinstance(registration, dict) or set(registration) != registration_keys
            or registration.get('schema') != 'curriculos/rs-mat-render-registration/3'
            or registration.get('run_id') != MAT_VISUAL_RENDER_RUN_ID
            or registration.get('initial_retention') != initial_ref
            or registration.get('operation_entry') != entry_ref
            or not isinstance(entry.get('resources'), dict)
            or entry.get('resources', {}).get('initial_retention') != expected_initial_path
            or entry.get('owner') != initial.get('owner')
            or entry.get('inputs') is not None
            or not isinstance(proof_ref, dict) or set(proof_ref) != {'path', 'sha256'}
            or proof_ref != {
                'path': f'var/jobs/{MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3}/source-workcopy-proof.json',
                'sha256': proof_ref.get('sha256')}
            or not _sha(proof_ref.get('sha256'))
            or not isinstance(ledger_ref, dict) or set(ledger_ref) != {'path', 'sha256', 'run_id', 'uid'}
            or ledger_ref.get('path') !=
                f'var/jobs/{MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3}/retention.json'
            or ledger_ref.get('run_id') != MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3
            or type(ledger_ref.get('uid')) is not int or not _sha(ledger_ref.get('sha256'))):
        raise ValueError('Render v3 R0 → operation-entry → immutable-registration binding is malformed')
    _utc_timestamp(initial.get('started_at'), 'Render v3 initial retention started_at')
    _utc_timestamp(initial.get('updated_at'), 'Render v3 initial retention updated_at')
    entry_at = _utc_timestamp(entry.get('registered_at'), 'Render v3 operation entry registered_at')
    registration_at = _utc_timestamp(registration.get('registered_at'), 'Render v3 registration registered_at')
    initial_at = _utc_timestamp(initial.get('started_at'), 'Render v3 initial retention started_at')
    if entry_at < initial_at or registration_at < entry_at:
        raise ValueError('Render v3 R0/entry/registration timestamps are out of order')
    if initial.get('updated_at') != initial.get('started_at'):
        raise ValueError('Render v3 initial retention must preserve its admitting timestamp')
    return initial, entry, registration


def _validate_render_v3_registration_events(events, initial_ref, entry_ref, registration_ref):
    if len(events) < 3:
        raise ValueError('Render v3 journal lacks its registration prefix')
    if (events[0].get('kind') != 'retention-initialized'
            or events[0].get('initial_retention_path') != initial_ref.get('path')
            or events[0].get('initial_retention_sha256') != initial_ref.get('sha256')
            or events[1].get('kind') != 'operation-entry-registered'
            or events[1].get('operation_entry_path') != entry_ref.get('path')
            or events[1].get('operation_entry_sha256') != entry_ref.get('sha256')
            or events[2].get('kind') != 'registration-registered'
            or events[2].get('registration_path') != registration_ref.get('path')
            or events[2].get('registration_sha256') != registration_ref.get('sha256')
            or events[2].get('initial_retention') != initial_ref
            or events[2].get('operation_entry') != entry_ref):
        raise ValueError('Render v3 journal registration events differ from immutable refs')


def _validate_render_batch_v3(root, visual_ref, render_proof, expected_workcopy_ref,
                              source, workcopy, normalized_renders):
    """Validate the closed runner /3 receipt, including its dynamic proof binding."""
    receipt_keys = {'schema', 'status', 'operation_entry', 'retention', 'event_journal',
                    'executor_approval', 'source_workcopy_proof', 'source', 'renderer',
                    'options', 'outputs'}
    if (not isinstance(render_proof, dict) or set(render_proof) != receipt_keys
            or render_proof.get('schema') != MAT_VISUAL_RENDER_BATCH_SCHEMA_V3
            or render_proof.get('status') != 'completed'
            or render_proof.get('source_workcopy_proof') != expected_workcopy_ref):
        raise ValueError('Malformed render batch v3 proof or dynamic workcopy reference mismatch')
    if (not isinstance(visual_ref, dict) or set(visual_ref) != {'path', 'sha256'}
            or not _sha(visual_ref.get('sha256'))):
        raise ValueError('Render v3 receipt pin is malformed')
    run_parts = Path(visual_ref['path']).parts
    if (run_parts != ('var', 'jobs', MAT_VISUAL_RENDER_RUN_ID, 'render-provenance.json')):
        raise ValueError('Render v3 receipt is outside its fixed operation run')
    run_id = run_parts[2]
    prefix = f'var/jobs/{run_id}/'
    if not _sha(MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256_V3):
        raise ValueError('Render v3 admission profile SHA is not frozen')
    profile_ref = {'path': MAT_VISUAL_RENDER_ADMISSION_PROFILE_PATH,
                   'sha256': MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256_V3}
    if render_proof.get('executor_approval') != profile_ref:
        raise ValueError('Render v3 receipt does not bind the reviewed admission profile')
    _, profile_raw, profile = _strict_pinned_json(
        root, profile_ref, 'render v3 admission profile', limit=256 * 1024)
    profile_keys = {'schema', 'profile_id', 'executor_path', 'executor_sha256',
                    'runtime', 'dpi', 'colorspace', 'alpha', 'pages', 'matrix'}
    if (set(profile) != profile_keys
            or profile.get('schema') != 'curriculos/rs-mat-render-admission/2'
            or profile.get('profile_id') != 'rs-mat-180dpi-v2'
            or profile.get('executor_path') != MAT_VISUAL_RENDER_EXECUTOR_PATH
            or profile.get('executor_sha256') != '9be7eaf63433314c93f24991479e65f6eb407789e99be7d19d740c5b653a4a23'
            or profile.get('pages') != list(MAT_VISUAL_REVIEW_PAGES)
            or profile.get('dpi') != 180 or profile.get('colorspace') != 'RGB'
            or profile.get('alpha') is not False or profile.get('matrix') != [2.5, 0, 0, 2.5, 0, 0]
            or profile.get('runtime') != {'python_implementation': 'cpython',
                'python_version': '3.11.15', 'pymupdf_version': '1.26.7'}):
        raise ValueError('Render v3 admission profile differs from the frozen runner contract')
    executor_path = _strict_evidence_path(root, profile['executor_path'])
    if _file_digest(executor_path) != profile['executor_sha256']:
        raise ValueError('Render v3 runner bytes differ from the frozen profile')

    proof_source = {'source_id': source.get('id'), 'protected_sha256': source.get('sha256'),
        'workcopy_path': workcopy['workcopy'].get('path'),
        'workcopy_sha256': workcopy['workcopy'].get('sha256'),
        'page_count': workcopy['source'].get('page_count')}
    expected_options = {'dpi': profile['dpi'], 'matrix': profile['matrix'],
        'matrix_derivation': 'uniform scale dpi/72 on x and y; zero shear and translation',
        'colorspace': profile['colorspace'], 'alpha': profile['alpha']}
    if (render_proof.get('source') != proof_source
            or render_proof.get('options') != expected_options):
        raise ValueError('Render v3 source/options differ from workcopy/profile')
    renderer = render_proof.get('renderer')
    renderer_keys = {'name', 'version', 'python_implementation', 'python_version',
                     'renderer_code', 'dpi', 'colorspace', 'alpha'}
    if (not isinstance(renderer, dict) or set(renderer) != renderer_keys
            or renderer != {'name': 'PyMuPDF', 'version': profile['runtime']['pymupdf_version'],
                'python_implementation': profile['runtime']['python_implementation'],
                'python_version': profile['runtime']['python_version'],
                'renderer_code': {'path': profile['executor_path'], 'sha256': profile['executor_sha256']},
                'dpi': profile['dpi'], 'colorspace': profile['colorspace'], 'alpha': profile['alpha']}):
        raise ValueError('Render v3 renderer declaration differs from the reviewed profile')
    if not isinstance(render_proof.get('outputs'), list) or render_proof['outputs'] != normalized_renders:
        raise ValueError('Render v3 outputs differ from directly pinned PNG bytes')
    output_keys = {'page', 'path', 'sha256', 'bytes', 'width', 'height', 'rotation',
                   'page_rect_points', 'matrix', 'pHYs'}
    total_output_bytes = 0
    for page, output, direct in zip(MAT_VISUAL_REVIEW_PAGES,
                                    render_proof['outputs'], normalized_renders):
        if not isinstance(output, dict) or set(output) != output_keys:
            raise ValueError('Render v3 output row has an open/incomplete keyset')
        if (output.get('page') != page or any(output.get(key) != direct.get(key)
                for key in ('path', 'sha256', 'bytes', 'width', 'height', 'pHYs'))
                or output.get('path') != f'{prefix}renders-180dpi/page-{page}.png'
                or output.get('matrix') != profile['matrix']
                or type(output.get('rotation')) is not int
                or output['rotation'] not in (0, 90, 180, 270)
                or output.get('pHYs') != {'x_ppm': 7087, 'y_ppm': 7087, 'unit': 'meter'}):
            raise ValueError('Render v3 page output does not bind direct PNG/profile values')
        rect = output.get('page_rect_points')
        if (not isinstance(rect, list) or len(rect) != 4
                or any(type(value) not in (int, float) or not math.isfinite(value) for value in rect)
                or rect[2] <= rect[0] or rect[3] <= rect[1]
                or output.get('width') != math.ceil(rect[2] * 2.5) - math.floor(rect[0] * 2.5)
                or output.get('height') != math.ceil(rect[3] * 2.5) - math.floor(rect[1] * 2.5)):
            raise ValueError('Render v3 page geometry sanity check failed')
        total_output_bytes += output['bytes']
    if total_output_bytes > 32 * 1024 * 1024:
        raise ValueError('Render v3 output set exceeds the fixed aggregate cap')

    refs = {name: _receipt_ref(root, render_proof.get(name), name)
            for name in ('operation_entry', 'retention', 'event_journal')}
    expected_paths = {'operation_entry': prefix + 'operation-entry.json',
                      'retention': prefix + 'retention.json',
                      'event_journal': prefix + 'render-events.jsonl'}
    if any(refs[name]['path'] != expected_paths[name] for name in refs):
        raise ValueError('Render v3 entry/retention/journal paths differ from fixed run')
    _, _, entry = _strict_pinned_json(root, refs['operation_entry'], 'render v3 operation entry')
    _, _, retention = _strict_pinned_json(root, refs['retention'], 'render v3 final retention')
    _, journal_raw, records = _load_render_event_journal(root, refs['event_journal'])
    events = [row['event'] for row in records]
    expected_kinds = ['retention-initialized', 'operation-entry-registered',
        'registration-registered', 'lock-acquired', 'consumer-code-verified',
        'workcopy-evidence-verified', 'inventory-before-recorded', 'workcopy-fd-opened',
        'workcopy-fd-verified', 'runtime-verified', 'document-opened',
        *(['page-rendered'] * 5), 'workcopy-fd-reverified',
        'workcopy-evidence-reverified', 'inventory-after-recorded', 'lock-released', 'completed']
    if [event.get('kind') for event in events] != expected_kinds:
        raise ValueError('Render v3 event journal does not follow the closed operation sequence')

    entry_keys = {'schema', 'run_id', 'owner', 'manifest', 'source_workcopy_proof',
        'workcopy_ledger', 'canonical_code', 'source', 'admission_profile', 'executor',
        'runtime', 'pages', 'render_options', 'resources', 'budget', 'registered_at'}
    source_copy = workcopy.get('workcopy')
    work_ledger_ref = workcopy.get('workspace_ledger')
    proof_parts = Path(expected_workcopy_ref['path']).parts
    entry_ledger_ref = entry.get('workcopy_ledger')
    if (not isinstance(work_ledger_ref, dict)
            or set(work_ledger_ref) != {'path', 'sha256', 'run_id', 'uid'}
            or not isinstance(entry_ledger_ref, dict)
            or set(entry_ledger_ref) != {'path', 'sha256', 'run_id', 'uid'}
            or not _sha(entry_ledger_ref.get('sha256'))
            or proof_parts != ('var', 'jobs', MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3,
                        'source-workcopy-proof.json')
            or work_ledger_ref != {'path': f'var/jobs/{MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3}/retention.json',
                'sha256': entry_ledger_ref.get('sha256'),
                'run_id': MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3, 'uid': os.getuid()}
            or source_copy.get('path') != f'var/jobs/{MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3}/source-work.pdf'):
        raise ValueError('Render v3 dynamic proof/ledger/PDF must use the fixed new workcopy run')
    expected_source_workcopy = {'path': expected_workcopy_ref['path'], 'sha256': expected_workcopy_ref['sha256']}
    if (set(entry) != entry_keys or entry.get('schema') != 'curriculos/rs-mat-render-operation-entry/2'
            or entry.get('run_id') != run_id or entry.get('source_workcopy_proof') != expected_source_workcopy
            or entry.get('workcopy_ledger') != work_ledger_ref or entry.get('source') != proof_source
            or entry.get('admission_profile') != profile_ref
            or entry.get('executor') != {'path': profile['executor_path'], 'sha256': profile['executor_sha256']}
            or entry.get('runtime') != profile['runtime'] or entry.get('pages') != list(MAT_VISUAL_REVIEW_PAGES)
            or entry.get('render_options') != expected_options or entry.get('owner') != retention.get('owner')):
        raise ValueError('Render v3 operation entry differs from the pinned proof/profile/source')
    canonical_ref = entry.get('canonical_code')
    if (not isinstance(canonical_ref, dict) or set(canonical_ref) != {'path', 'sha256'}
            or canonical_ref.get('path') != 'pipeline/progressive_em_canonical.py'
            or _file_digest(_strict_evidence_path(root, canonical_ref['path'])) != canonical_ref.get('sha256')
            or workcopy.get('runtime', {}).get('module_sha256', {}).get(canonical_ref['path']) != canonical_ref.get('sha256')):
        raise ValueError('Render v3 operation entry does not match current canonical/workcopy runtime pins')
    manifest_ref = _receipt_ref(root, entry.get('manifest'), 'render v3 manifest')
    if (not isinstance(workcopy.get('manifest'), dict)
            or set(workcopy['manifest']) != {'path', 'sha256', 'publication'}
            or {key: workcopy['manifest'].get(key) for key in ('path', 'sha256')} != manifest_ref):
        raise ValueError('Render v3 operation manifest differs from the workcopy proof')
    _, _, manifest = _strict_pinned_json(root, manifest_ref, 'render v3 source manifest', limit=32 * 1024 * 1024)
    manifest_sources = manifest.get('sources') if isinstance(manifest, dict) else None
    rows = [row for row in (manifest_sources or []) if isinstance(row, dict) and row.get('id') == source.get('id')]
    if (len(rows) != 1 or rows[0].get('sha256') != source.get('sha256')
            or rows[0].get('pages') != workcopy.get('source', {}).get('page_count')
            or manifest.get('id') != workcopy['manifest'].get('publication')):
        raise ValueError('Render v3 source manifest does not uniquely bind the pinned source')

    resources = {'run_directory': f'var/jobs/{run_id}', 'registration': prefix + 'registration.json',
        'initial_retention': MAT_VISUAL_RENDER_INITIAL_RETENTION_PATH_V3,
        'retention': prefix + 'retention.json', 'operation_entry': prefix + 'operation-entry.json',
        'event_journal': prefix + 'render-events.jsonl', 'inventory_before': prefix + 'inventory-before.json',
        'inventory_after': prefix + 'inventory-after.json', 'output_directory': prefix + 'renders-180dpi',
        'render_proof': prefix + 'render-provenance.json'}
    budget = entry.get('budget')
    budget_keys = {'minimum_free_bytes', 'estimated_peak_additional_bytes', 'max_output_bytes', 'max_workers'}
    if (entry.get('resources') != resources or not isinstance(budget, dict) or set(budget) != budget_keys
            or any(type(budget.get(key)) is not int or budget[key] <= 0 for key in budget_keys)
            or budget['minimum_free_bytes'] < 20 * 1024**3 + budget['estimated_peak_additional_bytes'] + budget['max_output_bytes']
            or budget['max_output_bytes'] > 32 * 1024**2 or budget['max_workers'] != 1):
        raise ValueError('Render v3 operation resources/budget differ from fixed contract')
    retention_keys = {'schema', 'run_id', 'owner', 'purpose', 'started_at', 'updated_at', 'state',
        'inputs', 'registration', 'initial_retention', 'operation_entry', 'event_journal',
        'inventory_before', 'inventory_after', 'output_paths', 'terminal_event_sha256', 'budget'}
    if (set(retention) != retention_keys or retention.get('schema') != 'curriculos/rs-mat-render-retention/3'
            or retention.get('run_id') != run_id or retention.get('state') != 'completed_retained'
            or retention.get('budget') != budget or retention.get('operation_entry') != refs['operation_entry']
            or retention.get('event_journal') != refs['event_journal']
            or retention.get('output_paths') != [row['path'] for row in normalized_renders]):
        raise ValueError('Render v3 final retention is malformed or does not bind completed receipt')
    inputs = {'manifest': manifest_ref, 'source_workcopy_proof': expected_source_workcopy,
        'workcopy_ledger': work_ledger_ref,
        'admission_profile': profile_ref, 'executor': {'path': profile['executor_path'],
                                                       'sha256': profile['executor_sha256']},
        'canonical_code': canonical_ref}
    if (retention.get('inputs') != inputs or retention.get('owner') != entry.get('owner')
            or retention.get('registration', {}).get('path') != resources['registration']
            or not _sha(retention.get('registration', {}).get('sha256'))
            or retention.get('initial_retention', {}).get('path') != MAT_VISUAL_RENDER_INITIAL_RETENTION_PATH_V3):
        raise ValueError('Render v3 retention inputs/registration/R0 binding is malformed')
    for field in ('started_at', 'updated_at'):
        _utc_timestamp(retention.get(field), 'Render v3 retention ' + field)
    if _utc_timestamp(retention['updated_at'], 'Render v3 retention updated_at') < _utc_timestamp(
            retention['started_at'], 'Render v3 retention started_at'):
        raise ValueError('Render v3 retention timestamps are not monotonic')
    inventory_values = {}
    inventory_refs = {'inventory_before': retention.get('inventory_before'),
                      'inventory_after': retention.get('inventory_after')}
    for name, reference in inventory_refs.items():
        if (not isinstance(reference, dict) or set(reference) != {'path', 'sha256'}
                or reference.get('path') != resources[name] or not _sha(reference.get('sha256'))):
            raise ValueError('Render v3 inventory reference is malformed: ' + name)
        _, _, inventory = _strict_pinned_json(root, reference, 'render v3 ' + name,
                                               limit=8 * 1024 * 1024)
        disk = inventory.get('disk') if isinstance(inventory, dict) else None
        if (not isinstance(disk, dict) or disk.get('passed') is not True
                or type(disk.get('available_bytes')) is not int
                or disk['available_bytes'] < budget['minimum_free_bytes']
                or any(not isinstance(inventory.get(key), dict)
                       or inventory[key].get('ok') is not True
                       for key in ('processes', 'mounts', 'docker_disk', 'docker_inventory',
                                   'var_subdirectories'))):
            raise ValueError('Render v3 inventory is incomplete or below reserved capacity: ' + name)
        inventory_values[name] = inventory

    initial_ref = retention.get('initial_retention')
    _, initial_raw, initial = _strict_pinned_json(root, initial_ref, 'render v3 initial retention', limit=1024 * 1024)
    registration_ref = retention.get('registration')
    _, registration_raw, registration = _strict_pinned_json(
        root, registration_ref, 'render v3 immutable registration', limit=512 * 1024)
    checked_initial, checked_entry, checked_registration = _validate_render_v3_registration_binding(
        initial_raw, _strict_pinned_json(root, refs['operation_entry'], 'render v3 operation entry')[1],
        registration_raw, initial_ref, refs['operation_entry'], registration_ref)
    if (checked_initial != initial or checked_entry != entry or checked_registration != registration
            or initial.get('run_id') != run_id or initial.get('owner') != retention.get('owner')
            or initial.get('inputs') != inputs or initial.get('budget') != budget
            or retention.get('started_at') != initial.get('started_at')
            or initial.get('planned_paths') != {
                'operation_entry': resources['operation_entry'],
                'initial_retention': MAT_VISUAL_RENDER_INITIAL_RETENTION_PATH_V3,
                'preflight_failure': f'var/jobs/{run_id}.retention-failure.json',
                'event_journal': resources['event_journal'],
                'inventory_before': resources['inventory_before'],
                'inventory_after': resources['inventory_after'],
                'render_proof': resources['render_proof'],
                'outputs': [row['path'] for row in normalized_renders]}
            or registration_ref != {'path': resources['registration'],
                                    'sha256': hashlib.sha256(registration_raw).hexdigest()}):
        raise ValueError('Render v3 initial retention or immutable registration does not bind R0 and entry')
    _validate_render_v3_registration_events(events, initial_ref, refs['operation_entry'], registration_ref)
    initial_at = _utc_timestamp(initial.get('started_at'), 'Render v3 initial retention started_at')
    entry_at = _utc_timestamp(entry.get('registered_at'), 'Render v3 operation-entry registered_at')
    registration_at = _utc_timestamp(registration.get('registered_at'), 'Render v3 registration registered_at')
    event_times = [_utc_timestamp(event['at'], 'Render v3 journal event') for event in events]
    final_at = _utc_timestamp(retention.get('updated_at'), 'Render v3 final retention updated_at')
    if (entry_at < initial_at or registration_at < entry_at
            or event_times[0] < initial_at or event_times[1] < entry_at
            or event_times[2] < registration_at or event_times[-1] > final_at):
        raise ValueError('Render v3 R0/entry/registration/journal timestamps do not align')

    event_fields = {
        'retention-initialized': {'initial_retention_path', 'initial_retention_sha256'},
        'operation-entry-registered': {'operation_entry_path', 'operation_entry_sha256'},
        'registration-registered': {'registration_path', 'registration_sha256', 'initial_retention', 'operation_entry'},
        'lock-acquired': {'lock_path', 'lock_identity', 'process'},
        'consumer-code-verified': {'path', 'sha256'},
        'workcopy-evidence-verified': {'source_workcopy_proof', 'workcopy_ledger', 'proof_identity', 'ledger_identity'},
        'inventory-before-recorded': {'inventory', 'free_bytes'},
        'workcopy-fd-opened': {'path', 'dev', 'ino', 'uid', 'nlink', 'bytes'},
        'workcopy-fd-verified': {'sha256', 'bytes', 'dev', 'ino', 'uid', 'nlink'},
        'runtime-verified': {'runtime'}, 'document-opened': {'page_count', 'source_sha256'},
        'page-rendered': {'page', 'path', 'sha256', 'bytes', 'width', 'height', 'rotation',
                          'page_rect_points', 'matrix', 'pHYs'},
        'workcopy-fd-reverified': {'sha256', 'bytes', 'dev', 'ino', 'mtime_ns'},
        'workcopy-evidence-reverified': {'source_workcopy_proof', 'workcopy_ledger', 'proof_identity', 'ledger_identity'},
        'inventory-after-recorded': {'inventory', 'free_bytes'},
        'lock-released': {'lock_path', 'lock_identity', 'process'},
        'completed': {'outputs', 'total_output_bytes', 'workcopy_sha256_after', 'retention_final_state'}}
    for event in events:
        if set(event) != {'kind', 'at'} | event_fields[event['kind']]:
            raise ValueError('Render v3 event payload keyset is not closed')
        _utc_timestamp(event.get('at'), 'Render v3 journal event')
    lock = events[3]
    lock_identity, process = lock.get('lock_identity'), lock.get('process')
    if (lock.get('lock_path') != 'var/jobs/.rs-source-replacement.workspace.lock'
            or not isinstance(lock_identity, dict)
            or set(lock_identity) != {'dev', 'ino', 'uid', 'gid', 'mode', 'nlink'}
            or not isinstance(process, dict) or set(process) != {'host', 'pid', 'start'}
            or type(process.get('pid')) is not int or process['pid'] <= 0
            or not isinstance(process.get('host'), str) or not process['host'].strip()
            or not isinstance(process.get('start'), str) or not process['start'].strip()
            or lock_identity.get('uid') != entry.get('owner', {}).get('uid')
            or lock_identity.get('nlink') != 1 or type(lock_identity.get('mode')) is not int
            or not stat.S_ISREG(lock_identity['mode']) or stat.S_IMODE(lock_identity['mode']) & 0o022
            or events[19].get('lock_identity') != lock_identity
            or events[19].get('process') != process or events[19].get('lock_path') != lock.get('lock_path')):
        raise ValueError('Render v3 lock lifecycle is malformed or inconsistent')
    if (events[4].get('path') != 'pipeline/progressive_em_canonical.py'
            or events[4].get('sha256') != canonical_ref.get('sha256')):
        raise ValueError('Render v3 journal does not pin the consumer bytes')
    proof_raw, proof_identity = _render_v3_file_identity(root, expected_source_workcopy, 'workcopy proof')
    ledger_raw, ledger_identity = _render_v3_file_identity(
        root, {'path': work_ledger_ref['path'], 'sha256': work_ledger_ref['sha256']}, 'workcopy ledger')
    if (events[5].get('source_workcopy_proof') != expected_source_workcopy
            or events[5].get('workcopy_ledger') != work_ledger_ref
            or events[5].get('proof_identity') != proof_identity or events[5].get('ledger_identity') != ledger_identity
            or events[17].get('source_workcopy_proof') != expected_source_workcopy
            or events[17].get('workcopy_ledger') != work_ledger_ref
            or events[17].get('proof_identity') != proof_identity or events[17].get('ledger_identity') != ledger_identity):
        raise ValueError('Render v3 journal does not bind stable proof/ledger files before and after render')
    verified_identity = workcopy['workcopy']
    fd_events = (events[7], events[8], events[16])
    if (fd_events[0].get('path') != verified_identity.get('path')
            or any(fd_events[0].get(key) != verified_identity.get(key) for key in ('dev', 'ino', 'uid', 'nlink', 'bytes'))
            or fd_events[1].get('sha256') != source.get('sha256')
            or any(fd_events[1].get(key) != verified_identity.get(key) for key in ('bytes', 'dev', 'ino', 'uid', 'nlink'))
            or fd_events[2].get('sha256') != source.get('sha256')
            or any(fd_events[2].get(key) != verified_identity.get(key) for key in ('bytes', 'dev', 'ino'))):
        raise ValueError('Render v3 workcopy FD events differ from the source proof')
    if (events[9].get('runtime') != profile.get('runtime')
            or events[10].get('page_count') != workcopy['source'].get('page_count')
            or events[10].get('source_sha256') != source.get('sha256')):
        raise ValueError('Render v3 observed runtime/document differs from source/profile')
    for event, output in zip(events[11:16], normalized_renders):
        if any(event.get(key) != output.get(key) for key in output):
            raise ValueError('Render v3 page event differs from direct image evidence')
    if (events[6].get('inventory') != inventory_refs['inventory_before']
            or events[18].get('inventory') != inventory_refs['inventory_after']
            or events[6].get('free_bytes') != inventory_values['inventory_before']['disk']['available_bytes']
            or events[18].get('free_bytes') != inventory_values['inventory_after']['disk']['available_bytes']
            or events[20].get('outputs') != normalized_renders
            or events[20].get('total_output_bytes') != total_output_bytes
            or events[20].get('workcopy_sha256_after') != source.get('sha256')
            or events[20].get('retention_final_state') != 'completed_retained'
            or records[-1].get('event_sha256') != retention.get('terminal_event_sha256')):
        raise ValueError('Render v3 terminal/inventory events differ from retained receipt')
    times = [_utc_timestamp(event['at'], 'Render v3 event timestamp') for event in events]
    if any(left > right for left, right in zip(times, times[1:])):
        raise ValueError('Render v3 event timestamps are not monotonic')
    if _file_digest(executor_path) != profile['executor_sha256']:
        raise ValueError('Render v3 runner changed during validation')


def _validate_visual_review_chain_v3(root, source, census, source_items, item_ids,
                                     visual, addendum, visual_ref, expected_workcopy_ref):
    """Verify direct pins and structured occurrence mapping for canonical /3.

    The review's text strings are retained and hash-bound in its JSON, but are
    not compared to candidate text here: this proof establishes traceability,
    not literal equality or that a reviewer actually viewed each image.
    """
    units = census.get('units') if isinstance(census, dict) else None
    if (not isinstance(census, dict)
            or census.get('artifact_sha256') != source.get('sha256')
            or not isinstance(units, list) or len(units) != 1
            or not isinstance(units[0], dict)
            or units[0].get('item_ids') != item_ids
            or not isinstance(item_ids, list) or len(item_ids) != 43
            or len(item_ids) != len(set(item_ids))
            or len(source_items) != 43
            or {item.get('id') for item in source_items} != set(item_ids)):
        raise ValueError('MAT visual evidence must bind the exact 43 unique source IDs')
    visual_keys = {'schema', 'source_sha256', 'item_ids_sha256', 'record_count',
                   'independent_of_extraction', 'reviewer', 'pages', 'review_mode',
                   'source_documents'}
    if not isinstance(visual, dict) or set(visual) != visual_keys:
        raise ValueError('Malformed closed MAT visual proof /3 keyset')
    if (visual.get('schema') != MAT_VISUAL_REVIEW_PROOF_SCHEMA_V3
            or visual.get('source_sha256') != source.get('sha256')
            or visual.get('item_ids_sha256') != digest_object(sorted(item_ids))
            or visual.get('record_count') != 43
            or visual.get('independent_of_extraction') is not True
            or visual.get('pages') != list(MAT_VISUAL_REVIEW_PAGES)
            or visual.get('review_mode') != 'assisted_not_blind'
            or not isinstance(visual.get('reviewer'), str) or not visual['reviewer'].strip()):
        raise ValueError('MAT visual proof /3 does not bind source, 43 IDs, pages, reviewer or non-blind mode')
    documents = visual.get('source_documents')
    if not isinstance(documents, dict) or set(documents) != {
            'report', 'review_json', 'page_renders', 'render_provenance'}:
        raise ValueError('MAT visual source_documents /3 keyset is incomplete or extended')
    if (not isinstance(documents.get('report'), dict)
            or set(documents['report']) != {'path', 'sha256'}
            or not isinstance(documents.get('review_json'), dict)
            or set(documents['review_json']) != {'path', 'sha256'}):
        raise ValueError('MAT visual report/review JSON pin has unknown or missing fields')
    _, report_bytes = _read_pinned_evidence_bytes(root, documents['report'], 'visual_report',
                                                   limit=4 * 1024 * 1024)
    review_path, review = _load_pinned_visual_json(root, documents['review_json'])
    if len(report_bytes) == 0:
        raise ValueError('Pinned visual report is empty')
    expected_review_keys = {'schema', 'status', 'reviewer_identity', 'method', 'source',
                            'images', 'heading', 'counts_by_page', 'occurrences',
                            'ambiguities', 'limits'}
    if set(review) != expected_review_keys:
        raise ValueError('Pinned structured visual review has unknown or missing fields')
    if (review.get('schema') != 'curriculos/rs-mat-independent-visual-review/1'
            or review.get('status') != 'reviewed_visual_with_one_literal_code_ambiguity'
            or review.get('reviewer_identity') != visual.get('reviewer')
            or not isinstance(review.get('method'), str)
            or 'comparison aid' not in review['method'].lower()
            or not isinstance(review.get('ambiguities'), list)
            or not isinstance(review.get('limits'), list)):
        raise ValueError('Pinned visual review provenance or non-blind comparison disclosure mismatch')
    review_source = review.get('source')
    if (not isinstance(review_source, dict)
            or set(review_source) != {'source_id', 'edition', 'protected_path',
                                      'working_copy_path', 'sha256'}
            or review_source.get('source_id') != source.get('id')
            or review_source.get('sha256') != source.get('sha256')):
        raise ValueError('Pinned visual review source identity differs from census source')
    render_refs = documents.get('page_renders')
    if not isinstance(render_refs, list) or len(render_refs) != len(MAT_VISUAL_REVIEW_PAGES):
        raise ValueError('MAT visual proof /3 requires five direct page-render pins')
    expected_render_keys = {'page', 'path', 'sha256'}
    normalized_renders = []
    total_render_bytes = 0
    seen_paths = set()
    for expected_page, render in zip(MAT_VISUAL_REVIEW_PAGES, render_refs):
        if (not isinstance(render, dict) or set(render) != expected_render_keys
                or type(render.get('page')) is not int or render.get('page') != expected_page):
            raise ValueError('MAT visual page-render pin has wrong page or keyset')
        if render['path'] in seen_paths:
            raise ValueError('Duplicate MAT visual page-render path')
        seen_paths.add(render['path'])
        render_path, render_bytes = _read_pinned_evidence_bytes(
            root, {'path': render['path'], 'sha256': render['sha256']},
            'page_' + str(expected_page), limit=8 * 1024 * 1024, png=True)
        total_render_bytes += len(render_bytes)
        if total_render_bytes > 32 * 1024 * 1024:
            raise ValueError('MAT visual page renders exceed aggregate byte limit')
        png_info = _validate_png_rgb8(render_bytes, 'page_' + str(expected_page))
        normalized_renders.append({'page': expected_page,
                                   'path': str(render_path.relative_to(Path(root).resolve())),
                                   'sha256': render['sha256'], 'bytes': len(render_bytes),
                                   'width': png_info['width'], 'height': png_info['height'],
                                   'pHYs': png_info['pHYs']})
    render_proof_ref = documents.get('render_provenance')
    _, render_proof = _load_pinned_visual_json(root, render_proof_ref)
    workcopy_bytes = _read_pinned_evidence_bytes(
        root, expected_workcopy_ref, 'source_workcopy_proof', limit=1024 * 1024)[1]
    workcopy = json.loads(workcopy_bytes, object_pairs_hook=_strict_object)
    proof_source = workcopy.get('source') if isinstance(workcopy, dict) else None
    proof_copy = workcopy.get('workcopy') if isinstance(workcopy, dict) else None
    render_source = render_proof.get('source')
    if (not isinstance(workcopy, dict)
            or set(workcopy) != {'schema', 'manifest', 'source', 'workcopy',
                                 'workspace_ledger', 'owner', 'runtime', 'anchor_policy'}
            or workcopy.get('schema') != 'curriculos/source-pdf-workcopy-proof/1'
            or not isinstance(proof_source, dict) or not isinstance(proof_copy, dict)
            or set(proof_source) != {'id', 'uf', 'stages', 'sha256', 'bytes',
                                     'page_count', 'declared_local_path'}
            or set(proof_copy) != {'path', 'sha256', 'bytes', 'dev', 'ino', 'uid', 'nlink'}
            or not isinstance(workcopy.get('manifest'), dict)
            or set(workcopy['manifest']) != {'path', 'sha256', 'publication'}
            or not isinstance(workcopy.get('workspace_ledger'), dict)
            or set(workcopy['workspace_ledger']) != {'path', 'sha256', 'run_id', 'uid'}
            or not isinstance(workcopy.get('owner'), dict)
            or set(workcopy['owner']) != {'owner_actor_id', 'owner_uid'}
            or type(workcopy['owner'].get('owner_uid')) is not int
            or not isinstance(workcopy['owner'].get('owner_actor_id'), str)
            or not isinstance(workcopy.get('runtime'), dict)
            or set(workcopy['runtime']) != {'python_implementation', 'python_version',
                                             'pymupdf_version', 'module_sha256'}
            or not isinstance(workcopy.get('anchor_policy'), dict)
            or workcopy['anchor_policy'] != {'physical_pages': list(MAT_VISUAL_REVIEW_PAGES),
                                              'normalizer': 'whitespace-slash-casefold-v1'}
            or not isinstance(workcopy['runtime'].get('module_sha256'), dict)
            or set(workcopy['runtime']['module_sha256']) != {
                'pipeline/source_pdf_workspace.py', 'pipeline/progressive_em_workcopy.py',
                'pipeline/progressive_em_canonical.py', 'pipeline/progressive_census.py',
                'pipeline/progressive_delivery.py', 'pipeline/release_check.py'}
            or any(not _sha(value) for value in workcopy['runtime']['module_sha256'].values())
            or not isinstance(render_source, dict)
            or set(render_source) != {'source_id', 'protected_sha256', 'workcopy_path',
                                      'workcopy_sha256', 'page_count'}
            or render_source.get('source_id') != source.get('id')
            or proof_source.get('id') != source.get('id')
            or render_source.get('protected_sha256') != source.get('sha256')
            or render_source.get('workcopy_sha256') != proof_copy.get('sha256')
            or render_source.get('protected_sha256') != proof_source.get('sha256')
            or render_source.get('workcopy_path') != proof_copy.get('path')
            or render_source.get('page_count') != proof_source.get('page_count')
            or type(render_source.get('page_count')) is not int
            or max(MAT_VISUAL_REVIEW_PAGES) > render_source['page_count']):
        raise ValueError('Visual render provenance does not bind the exact pinned source workcopy and pages')
    proof_parts = Path(expected_workcopy_ref['path']).parts
    ledger_ref = workcopy['workspace_ledger']
    ledger_parts = Path(ledger_ref['path']).parts
    work_parts = Path(proof_copy['path']).parts
    if (len(proof_parts) != 4 or proof_parts[:2] != ('var', 'jobs')
            or proof_parts[3] != 'source-workcopy-proof.json'
            or ledger_parts != ('var', 'jobs', proof_parts[2], 'retention.json')
            or work_parts != ('var', 'jobs', proof_parts[2], 'source-work.pdf')
            or ledger_ref.get('run_id') != proof_parts[2]
            or type(ledger_ref.get('uid')) is not int
            or ledger_ref['uid'] != workcopy.get('owner', {}).get('owner_uid')
            or proof_copy.get('nlink') != 1 or type(proof_copy.get('nlink')) is not int
            or type(proof_copy.get('bytes')) is not int or proof_copy['bytes'] <= 0
            or type(proof_copy.get('uid')) is not int or proof_copy['uid'] != ledger_ref['uid']):
        raise ValueError('Source workcopy proof/ledger/PDF paths and owner are not run-confined')
    output_rows = render_proof.get('outputs')
    if not isinstance(output_rows, list) or len(output_rows) != len(normalized_renders):
        raise ValueError('Render batch v2 output rows are missing or incomplete')
    for direct, output in zip(normalized_renders, output_rows):
        if not isinstance(output, dict) or set(output) != {
                'page', 'path', 'sha256', 'bytes', 'width', 'height', 'rotation',
                'page_rect_points', 'matrix', 'pHYs'}:
            raise ValueError('Render batch v2 output row has an open or incomplete keyset')
        if any(output.get(key) != direct[key]
               for key in ('page', 'path', 'sha256', 'bytes', 'width', 'height', 'pHYs')):
            raise ValueError('Render batch v2 output differs from directly pinned PNG bytes')
        direct.update({key: output[key] for key in ('rotation', 'page_rect_points', 'matrix')})
    render_schema = render_proof.get('schema') if isinstance(render_proof, dict) else None
    if render_schema == MAT_VISUAL_RENDER_BATCH_SCHEMA_V2:
        _validate_render_batch_v2(root, render_proof_ref, render_proof, expected_workcopy_ref,
                                  source, workcopy, normalized_renders)
    elif render_schema == MAT_VISUAL_RENDER_BATCH_SCHEMA_V3:
        _validate_render_batch_v3(root, render_proof_ref, render_proof, expected_workcopy_ref,
                                  source, workcopy, normalized_renders)
    else:
        raise ValueError('Unsupported MAT visual render batch schema')
    images = review.get('images')
    image_keys = {'page', 'path', 'sha256', 'bytes'}
    if (not isinstance(images, list) or len(images) != len(normalized_renders)
            or any(not isinstance(image, dict) or set(image) != image_keys for image in images)):
        raise ValueError('Pinned visual review image list has wrong shape')
    normalized_images = [
        {'page': image['page'], 'path': image['path'], 'sha256': image['sha256'],
         'bytes': image['bytes']} for image in images]
    direct_image_rows = [{key: row[key] for key in ('page', 'path', 'sha256', 'bytes')}
                         for row in normalized_renders]
    if normalized_images != direct_image_rows:
        raise ValueError('Visual review image list differs from direct page-render pins')
    expected_counts = {'191': 6, '192': 9, '193': 9, '194': 9, '195': 10}
    if review.get('counts_by_page') != expected_counts:
        raise ValueError('Pinned visual review page counts differ from the declared 43-item unit')
    heading = review.get('heading')
    if (not isinstance(heading, dict) or set(heading) != {'page', 'title', 'column'}
            or heading.get('page') != 191
            or heading.get('column') != 'Habilidades da BNCC para a Área de Matemática e suas Tecnologias.'):
        raise ValueError('Pinned visual review does not identify the census unit heading')
    expected_pairs = {}
    for item in source_items:
        code = item.get('code')
        evidence = [row for row in item.get('evidence', []) if isinstance(row, dict)
                    and row.get('source_id') == source.get('id')]
        pages = {row.get('page') for row in evidence if type(row.get('page')) is int}
        if not isinstance(code, str) or not code or len(pages) != 1:
            raise ValueError('MAT source record lacks one code/page mapping for visual review')
        pair = (code, next(iter(pages)))
        if pair in expected_pairs:
            raise ValueError('Duplicate MAT source code/page pair')
        expected_pairs[pair] = item.get('id')
    if set(expected_pairs.values()) != set(item_ids) or len(expected_pairs) != 43:
        raise ValueError('MAT source code/page mapping does not cover the exact 43 census IDs')
    occurrences = review.get('occurrences')
    occurrence_keys = {'page', 'normalized_catalog_code', 'literal_code_as_seen',
                       'text_as_visually_read', 'review_status', 'note'}
    if (not isinstance(occurrences, list) or len(occurrences) != 43
            or any(not isinstance(row, dict) or set(row) != occurrence_keys for row in occurrences)):
        raise ValueError('Pinned visual review occurrence list must have 43 closed rows')
    actual_pairs = []
    for row in occurrences:
        if (type(row.get('page')) is not int or row['page'] not in MAT_VISUAL_REVIEW_PAGES
                or not isinstance(row.get('normalized_catalog_code'), str)
                or not row['normalized_catalog_code'].strip()
                or not isinstance(row.get('literal_code_as_seen'), str)
                or not isinstance(row.get('text_as_visually_read'), str)
                or not row['text_as_visually_read'].strip()
                or row.get('review_status') not in {
                    'visual_code_and_statement_match',
                    'statement_legible_code_prefix_not_printed'}
                or not isinstance(row.get('note'), str)):
            raise ValueError('Pinned visual review occurrence contains invalid typed fields')
        actual_pairs.append((row['normalized_catalog_code'], row['page']))
    if len(actual_pairs) != len(set(actual_pairs)) or set(actual_pairs) != set(expected_pairs):
        raise ValueError('Pinned visual review code/page rows differ from the exact census records')
    literal_mismatches = [row for row in occurrences
                          if row['literal_code_as_seen'] not in
                          (row['normalized_catalog_code'], '(' + row['normalized_catalog_code'] + ')')]
    p195_codes = [code for code, page in expected_pairs if page == 195]
    if (len(p195_codes) != 10 or len(literal_mismatches) != 1
            or literal_mismatches[0]['page'] != 195
            or literal_mismatches[0]['normalized_catalog_code'] not in p195_codes
            or literal_mismatches[0]['review_status'] != 'statement_legible_code_prefix_not_printed'):
        raise ValueError('Visual code ambiguity must remain explicit and limited to one p195 marker')
    if any(row['review_status'] != 'visual_code_and_statement_match'
           for row in occurrences if row is not literal_mismatches[0]):
        raise ValueError('MAT visual review contains unresolved or non-accepted occurrence statuses')
    addendum_keys = {'schema', 'source_sha256', 'item_ids_sha256', 'record_count',
                     'independent_of_extraction', 'reviewer', 'page',
                     'visual_review_proof_sha256', 'visual_review_report_sha256',
                     'visual_review_json_sha256', 'reread_report', 'p195_render', 'correction'}
    if not isinstance(addendum, dict) or set(addendum) != addendum_keys:
        raise ValueError('Malformed closed MAT p195 addendum /3 keyset')
    if (addendum.get('schema') != MAT_P195_ADDENDUM_PROOF_SCHEMA_V3
            or addendum.get('source_sha256') != source.get('sha256')
            or addendum.get('item_ids_sha256') != digest_object(sorted(item_ids))
            or addendum.get('record_count') != 43
            or addendum.get('independent_of_extraction') is not True
            or addendum.get('reviewer') != visual.get('reviewer')
            or addendum.get('page') != 195
            or addendum.get('visual_review_proof_sha256') != visual_ref.get('sha256')
            or addendum.get('visual_review_report_sha256') != documents['report'].get('sha256')
            or addendum.get('visual_review_json_sha256') != documents['review_json'].get('sha256')):
        raise ValueError('MAT p195 addendum does not bind exact visual/source proof pins')
    reread = addendum.get('reread_report')
    p195 = addendum.get('p195_render')
    ref_keys = {'path', 'sha256'}
    if (not isinstance(reread, dict) or set(reread) != ref_keys
            or not isinstance(p195, dict) or set(p195) != {'page', 'path', 'sha256'}
            or type(p195.get('page')) is not int or p195.get('page') != 195):
        raise ValueError('MAT p195 addendum direct reread/render pins are malformed')
    correction = addendum.get('correction')
    expected_reread_code = '(' + literal_mismatches[0]['normalized_catalog_code'] + ')'
    if (not isinstance(correction, dict)
            or set(correction) != {'initial_literal_code', 'reread_literal_code', 'scope'}
            or correction != {'initial_literal_code': literal_mismatches[0]['literal_code_as_seen'],
                              'reread_literal_code': expected_reread_code,
                              'scope': 'code_marker_only'}):
        raise ValueError('MAT p195 addendum correction must resolve only the identified code marker')
    reread_path, reread_bytes = _read_pinned_evidence_bytes(
        root, reread, 'p195_reread_report', limit=2 * 1024 * 1024)
    if (expected_reread_code.encode('utf8') not in reread_bytes
            or correction['initial_literal_code'].encode('utf8') not in reread_bytes):
        raise ValueError('Pinned p195 reread does not record both the original and corrected literal codes')
    page195_ref = normalized_renders[-1]
    p195_path, p195_bytes = _read_pinned_evidence_bytes(
        root, {'path': p195.get('path'), 'sha256': p195.get('sha256')},
        'p195_addendum_render', limit=8 * 1024 * 1024, png=True)
    if (p195_path != root_path_join(root, page195_ref['path'])
            or hashlib.sha256(p195_bytes).hexdigest() != page195_ref['sha256']):
        raise ValueError('MAT p195 addendum render differs from the directly pinned visual p195 page')
    return {'visual_report_sha256': documents['report']['sha256'],
            'visual_json_sha256': documents['review_json']['sha256'],
            'p195_reread_sha256': reread['sha256'],
            'p195_render_sha256': p195['sha256'],
            'reviewer': visual['reviewer'], 'review_mode': visual['review_mode'],
            'record_count': 43}


def root_path_join(root, relative):
    """Return the no-follow resolved path previously checked by the evidence reader."""
    return _strict_evidence_path(root, relative)


def _load_pinned_json(root, path_value, expected_sha, limit=32 * 1024 * 1024):
    path = _safe_file(Path(root).resolve(), path_value)
    if not _sha(expected_sha) or path.stat().st_size > limit:
        raise ValueError('Invalid or oversized pinned JSON evidence')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha:
        raise ValueError('Pinned JSON evidence SHA mismatch')
    value = json.loads(raw)
    if not isinstance(value, (dict, list)):
        raise ValueError('Pinned JSON evidence must be an object or array')
    return path, value


def _manifest_content_identity(manifest):
    identity = manifest.get('content_identity')
    if not isinstance(identity, dict) or identity.get('algorithm') != 'common-base-exact-jsonl-sha256/1':
        raise ValueError('Unsupported or missing sharded content identity')
    for key in ('items_jsonl_sha256', 'relations_jsonl_sha256', 'sha256'):
        if not _sha(identity.get(key)):
            raise ValueError('Malformed sharded collection identity')
    payload = {key: value for key, value in manifest.items()
               if key not in _MANIFEST_DERIVED and key != 'created_at'}
    payload.update({key: identity[key] for key in ('items_jsonl_sha256', 'relations_jsonl_sha256')})
    payload.update(item_count=manifest.get('item_count'), relation_count=manifest.get('relation_count'))
    calculated = digest_object(payload)
    if calculated != identity['sha256'] or manifest.get('id') != 'ca-' + calculated[:20]:
        raise ValueError('Manifest publication identity does not reproduce')
    return identity


def _is_reviewed_portable_reuse_sample_delta(old, new):
    """Allow only the legacy-literal to reviewed-BNCC metadata transition.

    This is deliberately narrower than the existing canonical metadata add:
    the predecessor must lack both reuse metadata and a text digest while
    carrying the legacy literal flag. The caller later binds the new digest to
    the actual item text and validates the pinned predecessor review.
    """
    if (not isinstance(old, dict) or not isinstance(new, dict)
            or old.get('literal_text_in_page') is not True
            or 'text_sha256' in old or 'canonical_bncc_reuse' in old):
        return False
    declaration = new.get('canonical_bncc_reuse')
    expected_keys = {'version', 'method', 'national_item_id', 'national_item_sha256',
                     'national_text_sha256', 'source_dataset_commit', 'review'}
    if (not isinstance(declaration, dict) or set(declaration) != expected_keys
            or declaration.get('version') != VERSION
            or declaration.get('method') != PORTABLE_REVIEW_METHOD
            or not isinstance(declaration.get('national_item_id'), str)
            or not declaration['national_item_id'].strip()
            or not _sha(declaration.get('national_item_sha256'))
            or not _sha(declaration.get('national_text_sha256'))
            or not isinstance(declaration.get('source_dataset_commit'), str)
            or re.fullmatch('[a-f0-9]{40}', declaration['source_dataset_commit']) is None
            or not isinstance(declaration.get('review'), dict)
            or set(declaration['review']) != {'path', 'sha256'}
            or not isinstance(declaration['review'].get('path'), str)
            or not declaration['review']['path'].strip()
            or not _sha(declaration['review'].get('sha256'))
            or not _sha(new.get('text_sha256'))):
        return False
    expected = copy.deepcopy(old)
    expected['text_sha256'] = new['text_sha256']
    expected['literal_text_in_page'] = False
    expected['canonical_bncc_reuse'] = declaration
    return expected == new


def _sample_sha(sample):
    return digest_object(sample)


def _sample_selector_rows(items):
    """Recompute the deterministic selector in memory without opening PDFs."""
    from ingest import stratified_samples
    return stratified_samples(items, {}, sources=[])


def _target_samples(samples, item_ids):
    if not isinstance(samples, list):
        raise ValueError('Manifest verification.samples must be an array')
    found = {}
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError('Malformed verification sample')
        item_id = sample.get('item_id')
        if item_id in item_ids:
            if item_id in found:
                raise ValueError('Duplicate target sample in manifest')
            found[item_id] = sample
    if set(found) != set(item_ids):
        raise ValueError('Target sample set differs between manifest and receipt')
    return found


def _expected_composer_metadata(root, parent, child, plan, plan_path, plan_sha, parent_sha,
                                child_path=None, *, allow_source_metadata=False,
                                expected_sources=None, source_metadata_target_ids=None):
    """Reproduce every metadata change made by the sample-only composer route."""
    allowed_plan_fields = _COMBINED_PLAN_FIELDS if allow_source_metadata else _COMPOSER_ALLOWED_PLAN_FIELDS
    if set(plan) - allowed_plan_fields:
        raise ValueError('Composition plan contains fields outside the pinned metadata-only contract')
    forbidden_plan_keys = ('source_replacements', 'relation_replacements',
                           'coverage_replacements', 'reconciliation_replacements')
    if not allow_source_metadata:
        forbidden_plan_keys += ('source_metadata',)
    for key in forbidden_plan_keys:
        if plan.get(key, []) != []:
            raise ValueError('Metadata successor plan contains a non-sample composer input')
    created_at = plan.get('created_at')
    if not isinstance(created_at, str) or not created_at.strip():
        raise ValueError('Successor plan must pin created_at; legacy wall-clock metadata is not portable')
    try:
        datetime.datetime.fromisoformat(created_at.replace('Z', '+00:00'))
    except ValueError as error:
        raise ValueError('Successor plan created_at must be an ISO timestamp') from error
    if not isinstance(plan.get('provenance', {}), dict):
        raise ValueError('Successor plan provenance must be an object')
    output_directory = plan.get('output_directory')
    if not isinstance(output_directory, str) or not output_directory:
        raise ValueError('Successor plan must pin the composer output directory')
    output_path = (Path(root).resolve() / output_directory).resolve()
    bundles_root = (Path(root).resolve() / 'data/bundles').resolve()
    if not output_path.is_relative_to(bundles_root) or output_path == bundles_root:
        raise ValueError('Composer output directory must remain below data/bundles')
    if child_path is not None and Path(child_path).resolve() != output_path / 'snapshot.manifest.json':
        raise ValueError('Successor manifest is outside the exact composer output location')
    actor_id = plan.get('actor_id', 'curriculos-abertos:common-base-composer')
    if not isinstance(actor_id, str) or not actor_id.strip():
        raise ValueError('Successor plan actor_id must be a nonempty string')
    ancestors = []
    for pin in plan.get('ancestors', []):
        if not isinstance(pin, dict) or set(pin) != {'path', 'sha256'}:
            raise ValueError('Malformed composer ancestor pin')
        ancestor_path, ancestor = _load_pinned_json(root, pin['path'], pin['sha256'])
        ancestors.append({'path': str(ancestor_path.relative_to(Path(root).resolve())),
                          'sha256': pin['sha256'], 'publication': ancestor.get('id')})
    composer_sha = _file_digest(_safe_file(Path(root).resolve(), 'scripts/compose-common-base.py'))
    metadata = {key: copy.deepcopy(value) for key, value in parent.items()
                if key not in _MANIFEST_DERIVED}
    if expected_sources is not None:
        metadata['sources'] = copy.deepcopy(expected_sources)
    old_provenance = {key: metadata.pop(key) for key in
                      ('orchestration_provenance', 'orchestration_sha256',
                       'technical_identity_payload', 'technical_events_sha256') if key in metadata}
    inherited_build = {key: metadata.pop(key) for key in
                       ('producer_fingerprint', 'build_context', 'changelog',
                        'coverage_statement') if key in metadata}
    metadata['verification'] = copy.deepcopy(child.get('verification'))
    metadata['parent_publication'] = parent['id']
    metadata['parent_content_identity'] = copy.deepcopy(parent.get('content_identity'))
    metadata['created_at'] = created_at
    metadata['national_release_ready'] = False
    metadata['publication_kind'] = 'global_source_update_candidate'
    metadata['update_scope'] = {
        'version': 'common-base-composition/1', 'mode': 'reviewed-source-delta-union',
        'base_publication': parent['id'], 'base_artifact_sha256': parent_sha,
        'target_source_ids': [], 'source_metadata_target_ids': sorted(source_metadata_target_ids or []),
        'actor_id': actor_id, 'actor_type': 'automated', 'plan_sha256': plan_sha,
    }
    metadata['producer_fingerprint'] = {
        'algorithm': 'sha256-of-composer-file-bytes', 'path': 'scripts/compose-common-base.py',
        'sha256': composer_sha,
        'scope': 'Artifact composition only; not the current extraction parser or a new extraction.',
    }
    metadata['build_context'] = {
        'operation': 'common-base-composition/1', 'plan_sha256': plan_sha,
        'actor_id': actor_id, 'actor_type': 'automated', 'base_manifest_sha256': parent_sha,
        'staging': 'private filesystem candidate; no database import or default promotion',
        'new_extraction_performed': False,
        'runtime': {'implementation': sys.implementation.name, 'python': sys.version.split()[0]},
        'historical_input_build_context': 'common_base_consolidation.inherited_build_metadata',
    }
    metadata['changelog'] = [{
        'type': 'common_base_composition', 'base_publication': parent['id'],
        'plan_sha256': plan_sha, 'source_replacement_ids': [],
        'source_metadata_target_ids': sorted(source_metadata_target_ids or []),
        'description': 'Private union of explicitly pinned reviewed source deltas; historical changelog is retained separately.',
    }]
    metadata['coverage_statement'] = (
        'Private common continuation base with explicitly scoped deltas. '
        'SP curriculum records are inherited unchanged from the pinned base; historical SP acceptance remains tied to its original evidence. '
        'Composition does not establish new documentary or pedagogical acceptance, progressive readiness or national release.')
    metadata['common_base_consolidation'] = {
        'version': 'common-base-composition/1',
        'plan_path': str(plan_path.relative_to(Path(root).resolve())),
        'plan_sha256': plan_sha, 'composer_sha256': composer_sha,
        'base_manifest_sha256': parent_sha, 'ancestors': ancestors,
        'inherited_historical_provenance': old_provenance,
        'inherited_build_metadata': inherited_build,
        'provenance': plan.get('provenance', {}),
        'acceptance': 'No new documentary, pedagogical, runtime or national acceptance is asserted by composition.',
    }
    return metadata


def _verify_plan_scope(root, plan_ref, parent_path, parent_sha, child_manifest,
                       parent_manifest, target_ids, pre_samples, post_samples, *, strict=False):
    loader = _load_pinned_json_strict if strict else _load_pinned_json
    _, plan = loader(root, plan_ref.get('path'), plan_ref.get('sha256'))
    if plan.get('version') != 1 or plan.get('base') != {
            'path': str(parent_path.relative_to(Path(root).resolve())), 'sha256': parent_sha}:
        raise ValueError('Composition plan does not pin the exact predecessor')
    sample_replacements = plan.get('sample_replacements')
    if not isinstance(sample_replacements, list) or not sample_replacements:
        raise ValueError('Metadata successor requires pinned sample replacement plan')
    before = parent_manifest.get('verification', {}).get('samples')
    after = child_manifest.get('verification', {}).get('samples')
    before_map = {sid: [x for x in before if x.get('source_id') == sid]
                  for sid in {x.get('source_id') for x in before}}
    after_map = {sid: [x for x in after if x.get('source_id') == sid]
                 for sid in {x.get('source_id') for x in after}}
    target_sources = {sample['source_id'] for sample in post_samples.values()}
    replacement_sources = []
    for row in sample_replacements:
        source_id = row.get('source_id') if isinstance(row, dict) else None
        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError('Plan sample replacement source IDs must be nonempty strings')
        replacement_sources.append(source_id)
    if len(replacement_sources) != len(set(replacement_sources)):
        raise ValueError('Plan must contain exactly one sample replacement row per source')
    if set(replacement_sources) != target_sources:
        raise ValueError('Plan sample replacement sources do not match exact receipt targets')
    declared_target_ids = set()
    for row in sample_replacements:
        source_id = row.get('source_id')
        old_rows, new_rows = before_map.get(source_id, []), after_map.get(source_id, [])
        if digest_object(old_rows) != row.get('preimage_sha256'):
            raise ValueError('Sample plan preimage does not match predecessor samples')
        _, payload = loader(root, row.get('path'), row.get('sha256'))
        if not isinstance(payload, list) or canonical_bytes(payload) != canonical_bytes(new_rows):
            raise ValueError('Pinned replacement payload differs from successor samples')
        changed = []
        old_by_id = {x.get('item_id'): x for x in old_rows}
        new_by_id = {x.get('item_id'): x for x in new_rows}
        if len(old_by_id) != len(old_rows) or len(new_by_id) != len(new_rows) or set(old_by_id) != set(new_by_id):
            raise ValueError('Sample replacement changed sample membership')
        for item_id in old_by_id:
            old, new = old_by_id[item_id], new_by_id[item_id]
            if old != new:
                changed.append(item_id)
                if item_id not in target_ids:
                    raise ValueError('Sample plan changes an item outside receipt targets')
                portable_delta = _is_reviewed_portable_reuse_sample_delta(old, new)
                expected = copy.deepcopy(old)
                expected['canonical_bncc_reuse'] = new.get('canonical_bncc_reuse')
                canonical_only_delta = (expected == new
                                        and old.get('canonical_bncc_reuse') is None)
                if not (portable_delta or canonical_only_delta):
                    raise ValueError('Sample delta is outside the pinned canonical reuse metadata transitions')
        invalidations = row.get('invalidations')
        expected_invalidations = sorted(digest_object(old_by_id[item_id]) for item_id in changed)
        if (not isinstance(invalidations, list)
                or sorted(x.get('preimage_sha256') for x in invalidations if isinstance(x, dict)) != expected_invalidations
                or any(not isinstance(x, dict) or not isinstance(x.get('reason'), str) or not x['reason'].strip()
                       for x in invalidations)):
            raise ValueError('Sample invalidations do not exactly document changed preimages')
        declared_target_ids.update(changed)
    if declared_target_ids != target_ids:
        raise ValueError('Plan changed-sample set does not equal exact receipt targets')


def _selector_report_check(root, selector_ref, parent_manifest, parent_sha, items, target_rows,
                           *, strict=False):
    loader = _load_pinned_json_strict if strict else _load_pinned_json
    selector_path, report = loader(root, selector_ref.get('path'), selector_ref.get('sha256'))
    candidate = report.get('candidate', {})
    if (candidate.get('publication') != parent_manifest.get('id')
            or candidate.get('manifest_sha256') != parent_sha
            or selector_ref.get('parent_manifest_sha256') != parent_sha
            or report.get('selector', {}).get('method') != 'stratified-hash-first-last-v1'):
        raise ValueError('Selector replay is not pinned to the exact predecessor and method')
    implementation = _safe_file(Path(root).resolve(), 'pipeline/ingest.py')
    if _file_digest(implementation) != selector_ref.get('implementation_sha256'):
        raise ValueError('Selector implementation pin differs from current code')
    recomputed = _sample_selector_rows(items)
    replay_rows = report.get('selector_output', {}).get('selected_ids_all')
    if not isinstance(replay_rows, list):
        raise ValueError('Selector replay lacks selected sample rows')
    key = lambda row: (row.get('item_id'), row.get('source_id'), row.get('uf'), row.get('stage'),
                       row.get('component'), row.get('code'), row.get('page'))
    recomputed_keys = {key(x) for x in recomputed}
    replay_keys = {key(x) for x in replay_rows}
    if len(replay_keys) != len(replay_rows) or recomputed_keys != replay_keys:
        raise ValueError('Pinned selector replay differs from deterministic current selection')
    for item_id, sample in target_rows.items():
        if key(sample) not in recomputed_keys:
            raise ValueError('Portable target is not selected by the pinned current selector')
    return selector_path


def _contains_nul(value):
    if isinstance(value, str):
        return '\x00' in value
    if isinstance(value, list):
        return any(_contains_nul(child) for child in value)
    if isinstance(value, dict):
        return any(_contains_nul(child) for child in value.values())
    return False


def _combined_source_census(root, parent, parent_sha, child, plan, receipt_source, items,
                            expected_workcopy_ref=None, expected_workcopy_runtime=None,
                            receipt_schema=COMBINED_PORTABILITY_SCHEMA_V2):
    rows = plan.get('source_metadata')
    if not isinstance(rows, list) or len(rows) != 1:
        raise ValueError('Combined receipt requires exactly one source_metadata row')
    row = rows[0]
    if (not isinstance(row, dict) or set(row) !=
            {'source_id', 'preimage_sha256', 'value_path', 'value_sha256'}
            or row.get('source_id') != 'rs-rcg-em'):
        raise ValueError('Combined source metadata row must target only rs-rcg-em')
    old_sources, child_sources = parent.get('sources'), child.get('sources')
    if not isinstance(old_sources, list) or not isinstance(child_sources, list):
        raise ValueError('Combined source lists are missing')
    old_map = {s.get('id'): s for s in old_sources if isinstance(s, dict)}
    child_map = {s.get('id'): s for s in child_sources if isinstance(s, dict)}
    if len(old_map) != len(old_sources) or len(child_map) != len(child_sources):
        raise ValueError('Duplicate or malformed source identity')
    if list(old_map) != list(child_map):
        raise ValueError('Combined source order or membership changed')
    old = old_map.get('rs-rcg-em')
    if (not isinstance(old, dict) or old.get('uf') != 'RS'
            or old.get('progressive_census') not in (None,)):
        raise ValueError('RS census initialization requires absent/null predecessor census')
    if digest_object(old) != row.get('preimage_sha256'):
        raise ValueError('RS source metadata preimage mismatch')
    _, value = _load_pinned_json_strict(root, row['value_path'], row['value_sha256'])
    expected = copy.deepcopy(old)
    expected['progressive_census'] = value.get('progressive_census') if isinstance(value, dict) else None
    if value != expected or not isinstance(value.get('progressive_census'), list):
        raise ValueError('RS source value may add progressive_census only')
    if (value.get('id') != old.get('id') or value.get('uf') != 'RS'
            or value.get('sha256') != old.get('sha256')
            or value.get('stages') != old.get('stages')
            or value.get('components') != old.get('components') or _contains_nul(value)):
        raise ValueError('RS source identity, hash, scope or NUL guard failed')
    try:
        from jsonschema import Draft202012Validator
        _, schema = _load_pinned_json_strict(root, parent['schema_path'], parent['schema_sha256'])
        Draft202012Validator.check_schema(schema)
        Draft202012Validator({'$schema': schema['$schema'], '$ref': '#/$defs/Source',
                              '$defs': schema['$defs']}).validate(value)
    except Exception as error:
        raise ValueError(f'RS source does not satisfy pinned Source schema: {error}') from error
    expected_sources = [value if source.get('id') == 'rs-rcg-em' else source
                        for source in old_sources]
    if child_sources != expected_sources:
        raise ValueError('Successor source list differs outside the exact RS census delta')
    census_list = value['progressive_census']
    if len(census_list) != 1:
        raise ValueError('Combined RS source must carry exactly one census')
    census = census_list[0]
    census_keys = {'stage', 'component', 'artifact_sha256', 'method', 'reviewer',
                   'independent_of_extraction', 'units'}
    if not isinstance(census, dict) or set(census) != census_keys:
        raise ValueError('Combined census has unknown/missing fields')
    if (census.get('stage') != 'EM'
            or census.get('component') != 'Matemática e suas Tecnologias'
            or census.get('artifact_sha256') != old.get('sha256')
            or census.get('independent_of_extraction') is not True
            or not isinstance(census.get('method'), str) or not census['method'].strip()
            or not isinstance(census.get('reviewer'), str) or not census['reviewer'].strip()):
        raise ValueError('Combined census source/scope/provenance mismatch')
    units = census.get('units')
    unit_keys = {'label', 'page_start', 'page_end', 'evidence_page', 'excerpt',
                 'stratum', 'expected_learning_count', 'item_ids'}
    if (not isinstance(units, list) or len(units) != 1 or not isinstance(units[0], dict)
            or set(units[0]) != unit_keys or units[0].get('label') != 'Quadro 5'
            or units[0].get('page_start') != 191 or units[0].get('page_end') != 195
            or units[0].get('evidence_page') != 191
            or units[0].get('expected_learning_count') != 43
            or census.get('deferred_units', []) != []):
        raise ValueError('Combined census must be one complete Quadro 5 unit on pages 191-195')
    item_ids = units[0]['item_ids']
    units = census.get('units') if isinstance(census, dict) else None
    if (census.get('artifact_sha256') != old.get('sha256')
            or not isinstance(units, list) or len(units) != 1
            or units[0].get('item_ids') != item_ids
            or not isinstance(item_ids, list) or len(item_ids) != 43
            or any(not isinstance(item_id, str) or not item_id for item_id in item_ids)
            or len(item_ids) != len(set(item_ids))):
        raise ValueError('Combined census must declare 43 unique item IDs')
    source_items = [item for item in items if item.get('source_id') == 'rs-rcg-em'
                    and item.get('uf') == 'RS' and item.get('kind') == 'habilidade'
                    and any(isinstance(position, dict) and position.get('stage') == 'EM'
                            and (position.get('component') or position.get('area'))
                                == 'Matemática e suas Tecnologias'
                            for position in item.get('positions', []))]
    source_ids = [item.get('id') for item in source_items]
    if len(source_ids) != 43 or len(set(source_ids)) != 43 or set(source_ids) != set(item_ids):
        raise ValueError('MAT census IDs differ from exact source/scope learning set')
    pins = plan.get('provenance', {}).get('evidence_pins')
    if not isinstance(pins, dict) or set(pins) != _COMBINED_EVIDENCE_PINS:
        raise ValueError('Combined plan evidence pin set is incomplete or has extensions')
    proofs = {name: _load_pinned_json_strict(root, pin.get('path'), pin.get('sha256'))[1]
              for name, pin in pins.items() if isinstance(pin, dict)
              and name != 'rs_source_workcopy'
              and set(pin) == {'path', 'sha256'} and _sha(pin.get('sha256'))}
    if set(proofs) != _COMBINED_EVIDENCE_PINS - {'rs_source_workcopy'}:
        raise ValueError('Combined evidence pin is malformed')
    workcopy_ref = pins.get('rs_source_workcopy')
    if (not isinstance(workcopy_ref, dict) or set(workcopy_ref) != {'path', 'sha256'}
            or not _sha(workcopy_ref.get('sha256'))
            or (expected_workcopy_ref is not None and expected_workcopy_ref != workcopy_ref)):
        raise ValueError('Combined receipt workcopy proof pin is missing or differs from plan')
    proposal = proofs['mat_proposal']
    if (proposal.get('source_id') != 'rs-rcg-em' or proposal.get('source_sha256') != old.get('sha256')
            or proposal.get('census') != census):
        raise ValueError('MAT proposal pin differs from source census')
    crosswalk = proofs['mat_crosswalk']
    if (crosswalk.get('source_id') != 'rs-rcg-em'
            or crosswalk.get('source_sha256') != old.get('sha256')
            or crosswalk.get('parent_publication') != parent.get('id')
            or crosswalk.get('parent_manifest_sha256') != parent_sha
            or crosswalk.get('item_ids') != item_ids):
        raise ValueError('MAT crosswalk pin does not bind source, predecessor and 43 IDs')
    ids_sha = digest_object(sorted(item_ids))
    audit = proofs['mat_independent_audit']
    visual = proofs['mat_visual_review']
    addendum = proofs['mat_p195_addendum']
    for proof, label in ((audit, 'independent audit'), (visual, 'visual review'), (addendum, 'p195 addendum')):
        if (proof.get('source_sha256') != old.get('sha256')
                or proof.get('item_ids_sha256') != ids_sha or proof.get('record_count') != 43
                or proof.get('independent_of_extraction') is not True
                or not isinstance(proof.get('reviewer'), str) or not proof['reviewer'].strip()):
            raise ValueError(f'MAT {label} does not bind exact census/source')
    if (audit.get('census_sha256') != digest_object(census)
            or audit['reviewer'] == census['reviewer'] or visual['reviewer'] == census['reviewer']
            or audit['reviewer'] == visual['reviewer']):
        raise ValueError('MAT census author, auditor and visual reviewer are not independently identified')
    if receipt_schema == COMBINED_PORTABILITY_SCHEMA_V2:
        visual_sha = pins['mat_visual_review']['sha256']
        if (visual.get('pages') != [191, 192, 193, 194, 195]
                or addendum.get('reviewer') != visual.get('reviewer')
                or addendum.get('visual_review_report_sha256') != visual_sha
                or addendum.get('page') != 195):
            raise ValueError('MAT p195 addendum must correct the pinned visual report at page 195')
    elif receipt_schema == COMBINED_PORTABILITY_SCHEMA_V3:
        _validate_visual_review_chain_v3(root, old, census, source_items, item_ids,
                                         visual, addendum, pins['mat_visual_review'], workcopy_ref)
    else:
        raise ValueError('Unsupported combined census receipt schema')
    callback = proofs['mat_p191_callback']
    callback_audit = proofs['mat_p191_audit']
    from progressive_em_workcopy import load_verified_workcopy, runtime_pin
    if expected_workcopy_runtime is None:
        expected_workcopy_runtime = runtime_pin(root)
    workcopy = load_verified_workcopy(root, workcopy_ref,
        manifest_path=plan['base']['path'], manifest_sha256=parent_sha, source=old,
        expected_owner_uid=os.getuid(), expected_runtime=expected_workcopy_runtime)
    try:
        if (callback.get('source_sha256') != old.get('sha256') or callback.get('page') != 191
                or callback.get('verified') is not True or not isinstance(callback.get('excerpt'), str)
                or callback.get('excerpt') != units[0].get('excerpt')
                or callback.get('workcopy_proof_sha256') != workcopy_ref['sha256']
                or callback.get('anchor_check') != 'workcopy-native-text-v1'
                or callback_audit.get('callback_sha256') != digest_object(callback)
                or callback_audit.get('independent_review') is not True
                or callback_audit.get('reviewer') in (None, '', census['reviewer'])):
            raise ValueError('MAT p191 callback or its independent audit is not bound')
        old_samples = parent.get('verification', {}).get('samples', [])
        mat_sample_ids = {sample.get('item_id') for sample in old_samples
                          if sample.get('source_id') == 'rs-rcg-em'}
        from progressive_census import validate_scope_census
        issues = validate_scope_census(value, 'EM', 'Matemática e suas Tecnologias',
                                       source_items, mat_sample_ids, workcopy.anchor_matches)
        if issues:
            raise ValueError('MAT census structural/anchor validation failed: ' + ', '.join(issues))
    finally:
        workcopy.close()
    expected_summary = {'source_id': 'rs-rcg-em', 'preimage_sha256': digest_object(old),
                        'postimage_sha256': digest_object(value), 'artifact_sha256': old['sha256'],
                        'census_sha256': digest_object(census), 'record_count': 43,
                        'item_ids_sha256': ids_sha}
    if receipt_source is not None and receipt_source != [expected_summary]:
        raise ValueError('Receipt source_metadata summary differs from exact RS delta')
    return old, value, expected_sources, census, source_items, proofs, pins, expected_summary


def _census_anchor_matches(root, source, unit):
    try:
        from source_pdf_workspace import manifest_pdf_path
        import pymupdf
        path = manifest_pdf_path(root, source)
        if _file_digest(path) != source.get('sha256'):
            return False
        page_number = unit.get('evidence_page')
        if type(page_number) is not int or page_number < 1:
            return False
        with pymupdf.open(path) as document:
            if page_number > len(document):
                return False
            text = document[page_number - 1].get_text('text', sort=False)
        normalize = lambda value: re.sub(r'\s*/\s*', '/', ' '.join(value.split())).casefold()
        return bool(unit.get('excerpt')) and normalize(unit['excerpt']) in normalize(text)
    except Exception:
        return False


def validate_metadata_successor_receipt(root, bundle, successor_manifest_path,
                                        receipt_path, receipt_sha256):
    """Recompute a portable metadata-only successor binding; the receipt is not self-authenticating."""
    result = {'valid': False, 'issues': [], 'targets': {}}
    try:
        root = Path(root).resolve()
        child_path = _safe_file(root, str(Path(successor_manifest_path).relative_to(root)))
        child_sha = _file_digest(child_path)
        receipt_path, receipt = _load_pinned_json(root, receipt_path, receipt_sha256)
        allowed = {'schema', 'profile', 'parent', 'successor', 'composition_plan', 'selector_replay', 'targets'}
        if set(receipt) != allowed or receipt.get('schema') != PORTABILITY_SCHEMA or receipt.get('profile') != 'progressive-em':
            raise ValueError('Malformed receipt schema or wrong profile')
        parent_ref, child_ref = receipt.get('parent'), receipt.get('successor')
        if not isinstance(parent_ref, dict) or set(parent_ref) != {'path', 'sha256', 'publication', 'content_identity_sha256'}:
            raise ValueError('Malformed predecessor pin')
        if not isinstance(child_ref, dict) or set(child_ref) != {'path', 'sha256', 'publication', 'content_identity_sha256'}:
            raise ValueError('Malformed successor pin')
        if (child_ref['path'] != str(child_path.relative_to(root)) or child_ref['sha256'] != child_sha
                or child_ref['publication'] != bundle.get('id')):
            raise ValueError('Receipt successor differs from evaluated publication')
        _, parent = _load_pinned_json(root, parent_ref['path'], parent_ref['sha256'])
        _, child = _load_pinned_json(root, child_ref['path'], child_ref['sha256'])
        if child != json.loads(child_path.read_text()):
            raise ValueError('Successor manifest changed while validating')
        parent_identity = _manifest_content_identity(parent)
        child_identity = _manifest_content_identity(child)
        if (parent_ref['publication'] != parent.get('id')
                or parent_ref['content_identity_sha256'] != parent_identity['sha256']
                or child_ref['content_identity_sha256'] != child_identity['sha256']):
            raise ValueError('Manifest identity pins do not reproduce')
        if (child.get('parent_publication') != parent.get('id')
                or child.get('parent_content_identity') != parent.get('content_identity')):
            raise ValueError('Successor lineage does not point to exact predecessor identity')
        plan_path, plan = _load_pinned_json(root, receipt.get('composition_plan', {}).get('path'),
                                            receipt.get('composition_plan', {}).get('sha256'))
        expected_metadata = _expected_composer_metadata(
            root, parent, child, plan, plan_path, receipt['composition_plan']['sha256'],
            parent_ref['sha256'], child_path)
        child_metadata = {key: value for key, value in child.items() if key not in _MANIFEST_DERIVED}
        if (child_metadata != expected_metadata
                or parent.get('sources') != child.get('sources')
                or parent.get('source_count') != child.get('source_count')
                or parent.get('coverage') != child.get('coverage')
                or parent.get('source_reconciliation') != child.get('source_reconciliation')
                or parent.get('item_count') != child.get('item_count')
                or parent.get('relation_count') != child.get('relation_count')
                or parent_identity['items_jsonl_sha256'] != child_identity['items_jsonl_sha256']
                or parent_identity['relations_jsonl_sha256'] != child_identity['relations_jsonl_sha256']
                or parent.get('parts') != child.get('parts')):
            raise ValueError('Successor is not an exact metadata-only descendant')
        # The gate's bundle loader verifies every child shard. Equal part descriptors
        # make those same verified bytes the exact predecessor data as well.
        if ({k: v for k, v in child.items() if k not in ('items', 'relations')} !=
                {k: v for k, v in bundle.items() if k not in ('items', 'relations')}):
            raise ValueError('Loaded successor bundle metadata differs from pinned manifest')
        if not isinstance(bundle.get('items'), list) or not isinstance(bundle.get('relations'), list):
            raise ValueError('Loaded successor collections are unavailable')
        item_hash = hashlib.sha256(); relation_hash = hashlib.sha256()
        for collection, digest in ((bundle['items'], item_hash), (bundle['relations'], relation_hash)):
            for record in collection:
                digest.update(canonical_bytes(record)); digest.update(b'\n')
        if (item_hash.hexdigest() != child_identity['items_jsonl_sha256']
                or relation_hash.hexdigest() != child_identity['relations_jsonl_sha256']):
            raise ValueError('Loaded child records do not reproduce the pinned collection hashes')
        target_ids = receipt.get('targets')
        if not isinstance(target_ids, list) or not target_ids or any(not isinstance(x, dict) for x in target_ids):
            raise ValueError('Receipt must contain nonempty target records')
        ids = [x.get('item_id') for x in target_ids]
        if any(not isinstance(x, str) or not x for x in ids) or len(set(ids)) != len(ids):
            raise ValueError('Receipt target IDs are malformed or duplicated')
        old_samples = _target_samples(parent.get('verification', {}).get('samples'), set(ids))
        new_samples = _target_samples(child.get('verification', {}).get('samples'), set(ids))
        _verify_plan_scope(root, receipt.get('composition_plan', {}),
                           _safe_file(root, parent_ref['path']), parent_ref['sha256'], child,
                           parent, set(ids), old_samples, new_samples)
        # Every non-target sample remains byte-semantic identical and in order.
        old_non = [x for x in parent['verification']['samples'] if x.get('item_id') not in set(ids)]
        new_non = [x for x in child['verification']['samples'] if x.get('item_id') not in set(ids)]
        if old_non != new_non:
            raise ValueError('Non-target samples changed')
        item_by_id = {x.get('id'): x for x in bundle['items']}
        source_by_id = {x.get('id'): x for x in bundle['sources']}
        national_reviewer = CanonicalBnccReviewer(root, bundle)
        selector_ref = receipt.get('selector_replay')
        if (not isinstance(selector_ref, dict)
                or set(selector_ref) != {'path', 'sha256', 'method', 'implementation_sha256',
                                         'parent_manifest_sha256'}):
            raise ValueError('Malformed selector replay pin')
        if selector_ref['method'] != 'stratified-hash-first-last-v1':
            raise ValueError('Unsupported selector method')
        _selector_report_check(root, selector_ref, parent, parent_ref['sha256'], bundle['items'], new_samples)
        for target in target_ids:
            item_id = target['item_id']; item = item_by_id.get(item_id)
            old, new = old_samples[item_id], new_samples[item_id]
            exact = {'item_id', 'preimage_sample', 'preimage_sha256', 'postimage_sample',
                     'postimage_sha256', 'item_sha256', 'source_id', 'source_pdf_sha256',
                     'code', 'page', 'national_item_id', 'national_item_sha256',
                     'national_text_sha256', 'source_dataset_commit', 'review_path', 'review_sha256'}
            if set(target) != exact:
                raise ValueError('Malformed target proof fields')
            if (target['preimage_sample'] != old or target['postimage_sample'] != new
                    or target['preimage_sha256'] != digest_object(old)
                    or target['postimage_sha256'] != digest_object(new)
                    or not item or target['item_sha256'] != digest_object(item)
                    or target['source_id'] != item.get('source_id')
                    or target['source_pdf_sha256'] != source_by_id.get(item.get('source_id'), {}).get('sha256')
                    or target['code'] != item.get('code') or target['page'] != new.get('page')):
                raise ValueError('Target item/source/sample pins differ from actual records')
            national = national_reviewer.by_code.get(target['code'])
            if (not national or target['national_item_id'] != national.get('id')
                    or target['national_item_sha256'] != digest_object(national)
                    or target['national_text_sha256'] != text_digest(national['text'])
                    or target['source_dataset_commit'] != national.get('source_dataset', {}).get('commit')):
                raise ValueError('Target national BNCC identity differs from actual catalogue item')
            declaration = new.get('canonical_bncc_reuse')
            if (not isinstance(declaration, dict) or declaration.get('method') != PORTABLE_REVIEW_METHOD
                    or declaration.get('version') != VERSION or declaration.get('national_item_id') != national['id']
                    or declaration.get('national_item_sha256') != digest_object(national)
                    or declaration.get('national_text_sha256') != text_digest(national['text'])
                    or declaration.get('source_dataset_commit') != target['source_dataset_commit']
                    or declaration.get('review') != {'path': target['review_path'], 'sha256': target['review_sha256']}):
                raise ValueError('Successor sample lacks exact portable canonical declaration')
            if (target['review_path'] != declaration['review']['path']
                    or target['review_sha256'] != declaration['review']['sha256']):
                raise ValueError('Review pin mismatch')
            source = source_by_id.get(item.get('source_id'))
            if not source or not national_reviewer._binding(item, source, new):
                raise ValueError('Successor sample does not bind to current item/source/national wording')
            review_path, review = _load_pinned_json(root, target['review_path'], target['review_sha256'], 4 * 1024 * 1024)
            if review.get('publication') != parent['id']:
                raise ValueError('Portable occurrence review must remain pinned to the predecessor')
            if not national_reviewer._review_matches_for_publication(
                    {'review': {'path': str(review_path.relative_to(root)), 'sha256': target['review_sha256']}},
                    item, source, new, national, target['source_dataset_commit'], parent['id']):
                raise ValueError('Predecessor occurrence review does not bind exact current child facts')
            result['targets'][item_id] = {'valid': True, 'method': PORTABLE_REVIEW_METHOD,
                                          'parent_publication': parent['id'], 'review_sha256': target['review_sha256']}
        result.update(valid=True, parent_publication=parent['id'], successor_publication=child['id'],
                      receipt_path=str(receipt_path.relative_to(root)), receipt_sha256=receipt_sha256)
    except Exception as error:
        result['issues'].append(str(error))
        result['targets'] = {}
    return result


def validate_combined_metadata_successor_receipt(root, bundle, successor_manifest_path,
                                                receipt_path, receipt_sha256,
                                                preflight_projection=None,
                                                expected_workcopy_ref=None,
                                                expected_workcopy_runtime=None):
    """Validate a versioned combined receipt, with no /3-to-/2 fallback."""
    result = {'valid': False, 'issues': [], 'targets': {}}
    try:
        root = Path(root).resolve()
        receipt_path, receipt = _load_pinned_json_strict(root, receipt_path, receipt_sha256, 8 * 1024 * 1024)
        receipt_schema = receipt.get('schema') if isinstance(receipt, dict) else None
        if (not isinstance(receipt, dict) or receipt_schema not in COMBINED_PORTABILITY_SCHEMAS
                or receipt.get('profile') != 'progressive-em'
                or set(receipt) != {'schema', 'profile', 'parent', 'successor', 'composition_plan',
                                    'selector_replay', 'targets', 'source_metadata', 'preservation',
                                    'source_pdf_workcopy'}):
            raise ValueError('Malformed combined receipt schema/profile/keyset')
        if preflight_projection is None:
            child_path = _safe_file(root, str(Path(successor_manifest_path).relative_to(root)))
            child_bytes_sha = _file_digest(child_path)
            child = None
        else:
            required_projection = {'manifest', 'manifest_bytes', 'manifest_sha256',
                                   'preservation_report', 'preservation_report_bytes',
                                   'preservation_report_sha256'}
            if not isinstance(preflight_projection, dict) or set(preflight_projection) != required_projection:
                raise ValueError('Malformed in-memory combined preflight projection')
            child_bytes = preflight_projection['manifest_bytes']
            child_bytes_sha = hashlib.sha256(child_bytes).hexdigest()
            if (not isinstance(child_bytes, bytes) or child_bytes_sha != preflight_projection['manifest_sha256']
                    or json.loads(child_bytes) != preflight_projection['manifest']):
                raise ValueError('Projected combined successor manifest bytes/object mismatch')
            child = preflight_projection['manifest']
            relative = str(Path(successor_manifest_path).relative_to(root))
            child_path = (root / relative).resolve(strict=False)
            if not child_path.is_relative_to(root) or child_path.exists():
                raise ValueError('Preflight successor path escapes root or already exists')
            report_bytes = preflight_projection['preservation_report_bytes']
            if (not isinstance(report_bytes, bytes)
                    or hashlib.sha256(report_bytes).hexdigest() != preflight_projection['preservation_report_sha256']
                    or json.loads(report_bytes) != preflight_projection['preservation_report']):
                raise ValueError('Projected preservation report bytes/object mismatch')
        parent_ref, child_ref = receipt['parent'], receipt['successor']
        ref_keys = {'path', 'sha256', 'publication', 'content_identity_sha256'}
        if (not isinstance(parent_ref, dict) or set(parent_ref) != ref_keys
                or not isinstance(child_ref, dict) or set(child_ref) != ref_keys):
            raise ValueError('Malformed combined predecessor/successor pin')
        if (child_ref['path'] != str(child_path.relative_to(root))
                or child_ref['sha256'] != child_bytes_sha
                or child_ref['publication'] != bundle.get('id')):
            raise ValueError('Combined receipt successor differs from evaluated publication')
        parent_path, parent = _load_pinned_json_strict(root, parent_ref['path'], parent_ref['sha256'])
        if preflight_projection is None:
            pinned_child_path, child = _load_pinned_json_strict(root, child_ref['path'], child_ref['sha256'])
        else:
            pinned_child_path = child_path
        if pinned_child_path != child_path or child != {
                key: value for key, value in bundle.items() if key not in ('items', 'relations')}:
            raise ValueError('Loaded combined successor metadata differs from pinned manifest')
        parent_identity = _manifest_content_identity(parent)
        child_identity = _manifest_content_identity(child)
        if (parent_ref['publication'] != parent.get('id')
                or parent_ref['content_identity_sha256'] != parent_identity['sha256']
                or child_ref['content_identity_sha256'] != child_identity['sha256']
                or child.get('parent_publication') != parent.get('id')
                or child.get('parent_content_identity') != parent.get('content_identity')):
            raise ValueError('Combined manifest identity/lineage does not reproduce')
        if (parent.get('parts') != child.get('parts')
                or parent.get('item_count') != child.get('item_count')
                or parent.get('relation_count') != child.get('relation_count')
                or parent.get('source_count') != child.get('source_count')
                or parent.get('coverage') != child.get('coverage')
                or parent.get('source_reconciliation') != child.get('source_reconciliation')
                or parent_identity['items_jsonl_sha256'] != child_identity['items_jsonl_sha256']
                or parent_identity['relations_jsonl_sha256'] != child_identity['relations_jsonl_sha256']):
            raise ValueError('Combined successor changes corpus records, shards or unrelated scope')
        items, relations = bundle.get('items'), bundle.get('relations')
        if not isinstance(items, list) or not isinstance(relations, list):
            raise ValueError('Combined successor collections unavailable')
        for records, expected_sha in ((items, child_identity['items_jsonl_sha256']),
                                      (relations, child_identity['relations_jsonl_sha256'])):
            digest = hashlib.sha256()
            for record in records:
                digest.update(canonical_bytes(record)); digest.update(b'\n')
            if digest.hexdigest() != expected_sha:
                raise ValueError('Combined loaded shard records differ from pinned content identity')
        plan_pin = receipt['composition_plan']
        if not isinstance(plan_pin, dict) or set(plan_pin) != {'path', 'sha256'}:
            raise ValueError('Malformed combined composition-plan pin')
        plan_path, plan = _load_pinned_json_strict(root, plan_pin['path'], plan_pin['sha256'])
        if (not isinstance(plan, dict) or plan.get('version') != 1
                or set(plan) - _COMBINED_PLAN_FIELDS
                or plan.get('base') != {'path': str(parent_path.relative_to(root)),
                                        'sha256': parent_ref['sha256']}
                or plan.get('output_directory') != str(child_path.parent.relative_to(root))
                or not isinstance(plan.get('sample_replacements'), list)
                or len(plan['sample_replacements']) != 1
                or plan['sample_replacements'][0].get('source_id') != 'go-dcgoem-portal-atual'
                or any(plan.get(key, []) for key in ('source_replacements', 'relation_replacements',
                                                     'coverage_replacements', 'reconciliation_replacements'))
                or not isinstance(plan.get('provenance'), dict)
                or set(plan['provenance']) != {'evidence_pins'}):
            raise ValueError('Combined composer plan is outside the strict /2 contract')
        workcopy_pin = plan.get('provenance', {}).get('evidence_pins', {}).get('rs_source_workcopy')
        if (receipt.get('source_pdf_workcopy') != workcopy_pin
                or (expected_workcopy_ref is not None and expected_workcopy_ref != workcopy_pin)):
            raise ValueError('Combined receipt workcopy opt-in differs from exact plan proof')
        sources_before = {source.get('id'): source for source in parent.get('sources', [])}
        sources_after = {source.get('id'): source for source in child.get('sources', [])}
        old_rs, new_rs, expected_sources, census, mat_items, proofs, evidence_pins, summary = \
            _combined_source_census(root, parent, parent_ref['sha256'], child, plan,
                                    receipt.get('source_metadata'), items,
                                    expected_workcopy_ref=expected_workcopy_ref or workcopy_pin,
                                    expected_workcopy_runtime=expected_workcopy_runtime,
                                    receipt_schema=receipt_schema)
        new_source_meta = {key: value for key, value in child.items() if key not in _MANIFEST_DERIVED}
        expected_metadata = _expected_composer_metadata(
            root, parent, child, plan, plan_path, plan_pin['sha256'], parent_ref['sha256'], child_path,
            allow_source_metadata=True, expected_sources=expected_sources,
            source_metadata_target_ids=['rs-rcg-em'])
        if new_source_meta != expected_metadata:
            raise ValueError('Combined successor metadata differs from exact Composer reconstruction')
        if sources_before.keys() != sources_after.keys():
            raise ValueError('Combined source membership changed')

        targets = receipt.get('targets')
        target_id = 'ca:go-dcgoem-portal-atual:06c4e5c15498253e4d6d'
        if (not isinstance(targets, list) or len(targets) != 1
                or not isinstance(targets[0], dict) or targets[0].get('item_id') != target_id):
            raise ValueError('Combined canonical receipt must target only GO p464')
        old_rows = parent.get('verification', {}).get('samples', [])
        new_rows = child.get('verification', {}).get('samples', [])
        old_samples = _target_samples(old_rows, {target_id})
        new_samples = _target_samples(new_rows, {target_id})
        _verify_plan_scope(root, {'path': str(plan_path.relative_to(root)),
                                  'sha256': plan_pin['sha256']}, parent_path,
                           parent_ref['sha256'], child, parent, {target_id}, old_samples, new_samples,
                           strict=True)
        old_non = [sample for sample in old_rows if sample.get('item_id') != target_id]
        new_non = [sample for sample in new_rows if sample.get('item_id') != target_id]
        if old_non != new_non:
            raise ValueError('Combined successor changes samples outside GO p464')
        selector_ref = receipt['selector_replay']
        if (not isinstance(selector_ref, dict)
                or set(selector_ref) != {'path', 'sha256', 'method', 'implementation_sha256',
                                         'parent_manifest_sha256'}):
            raise ValueError('Malformed combined selector replay pin')
        target_rows = {target_id: new_samples[target_id]}
        _selector_report_check(root, selector_ref, parent, parent_ref['sha256'], items,
                               target_rows, strict=True)
        go_item = next((item for item in items if item.get('id') == target_id), None)
        go_source = sources_after.get('go-dcgoem-portal-atual')
        old, new = old_samples[target_id], new_samples[target_id]
        if not isinstance(go_item, dict) or go_item.get('source_id') != 'go-dcgoem-portal-atual' or not go_source:
            raise ValueError('GO p464 target item/source binding is missing')
        if (old.get('source_id') != go_source['id'] or old.get('page') != 464
                or old.get('literal_text_in_page') is not True
                or 'text_sha256' in old or 'canonical_bncc_reuse' in old):
            raise ValueError('Combined GO predecessor sample is not the exact p464 preimage')
        declaration = new.get('canonical_bncc_reuse')
        sample_expected = copy.deepcopy(old)
        sample_expected['text_sha256'] = text_digest(go_item['text'])
        sample_expected['literal_text_in_page'] = False
        sample_expected['canonical_bncc_reuse'] = declaration
        if (new != sample_expected or new.get('artifact_sha256') != go_source.get('sha256')
                or go_item.get('uf') != go_source.get('uf')):
            raise ValueError('Combined GO sample transition is not exact or source-bound')
        reviewer = CanonicalBnccReviewer(root, bundle, profile='progressive-em')
        national, commit, _, _ = reviewer._binding(go_item, go_source, new)
        target = targets[0]
        review_pin = declaration.get('review') if isinstance(declaration, dict) else None
        if not isinstance(review_pin, dict):
            raise ValueError('GO canonical declaration lacks pinned review')
        review_path, review = _load_pinned_json_strict(root, review_pin.get('path'),
                                                       review_pin.get('sha256'), 4 * 1024 * 1024)
        if not reviewer._review_matches_for_publication({'review': review_pin}, go_item, go_source, new,
                                                         national, commit, parent.get('id')):
            raise ValueError('GO review does not bind exact predecessor/item/source/page/national item')
        target_expected = {
            'item_id': target_id, 'preimage_sample': old, 'preimage_sha256': digest_object(old),
            'postimage_sample': new, 'postimage_sha256': digest_object(new),
            'item_sha256': digest_object(go_item), 'source_id': go_source['id'],
            'source_pdf_sha256': go_source['sha256'], 'code': go_item.get('code'), 'page': 464,
            'national_item_id': national['id'], 'national_item_sha256': digest_object(national),
            'national_text_sha256': text_digest(national['text']), 'source_dataset_commit': commit,
            'review_path': str(review_path.relative_to(root)), 'review_sha256': review_pin['sha256']}
        if target != target_expected:
            raise ValueError('Combined GO receipt target does not reproduce from real item/sample/review')
        preservation_pin = receipt['preservation']
        if (not isinstance(preservation_pin, dict) or set(preservation_pin) != {'path', 'sha256'}):
            raise ValueError('Combined preservation report pin malformed')
        if preflight_projection is None:
            _, preservation = _load_pinned_json_strict(root, preservation_pin['path'],
                                                        preservation_pin['sha256'], 16 * 1024 * 1024)
        else:
            expected_report_path = str((child_path.parent / 'preservation-report.json').relative_to(root))
            if (preservation_pin['sha256'] != preflight_projection['preservation_report_sha256']
                    or preservation_pin['path'] != expected_report_path):
                raise ValueError('Receipt preservation projection pin mismatch: path='
                    + str(preservation_pin.get('path')) + ' expected=' + expected_report_path
                    + ' sha=' + str(preservation_pin.get('sha256'))
                    + ' expected_sha=' + preflight_projection['preservation_report_sha256'])
            preservation = preflight_projection['preservation_report']
        source_change = {'source_id': 'rs-rcg-em', 'before_sha256': digest_object(old_rs),
                         'after_sha256': digest_object(new_rs)}
        untouched = [source for source in parent['sources'] if source.get('id') != 'rs-rcg-em']
        expected_preservation = {
            'version': 'common-base-preservation/1', 'plan_sha256': plan_pin['sha256'],
            'base_publication': parent['id'], 'base_manifest_sha256': parent_ref['sha256'],
            'candidate_publication': child['id'], 'candidate_manifest_sha256': child_bytes_sha,
            'item_count': child['item_count'], 'relation_count': child['relation_count'],
            'source_count': child['source_count'], 'metadata_changes': [source_change],
            'untouched_source_metadata_sha256': hashlib.sha256(canonical_bytes(untouched)).hexdigest(),
            'reconciliation_replacement_sources': [], 'coverage_replacement_scopes': [],
            'sample_replacement_sources': ['go-dcgoem-portal-atual'],
            'outside_target_jsonl_sha256': {'items': child_identity['items_jsonl_sha256'],
                                            'relations': child_identity['relations_jsonl_sha256']},
            'outside_target_before_jsonl_sha256': {'items': parent_identity['items_jsonl_sha256'],
                                                   'relations': parent_identity['relations_jsonl_sha256']},
            'outside_target_record_counts': {'items': child['item_count'],
                                             'relations': child['relation_count']},
            'outside_target_bytes_equal': True,
            'shared_shards': len(parent['parts']), 'new_shards': 0,
            'source_replacements': [], 'advertised': False, 'national_release_ready': False}
        for key, expected_value in expected_preservation.items():
            if preservation.get(key) != expected_value:
                raise ValueError('Combined Composer preservation report mismatch: ' + key)
        result.update(valid=True, targets={target_id: {'valid': True,
            'method': PORTABLE_REVIEW_METHOD, 'parent_publication': parent['id'],
            'review_sha256': review_pin['sha256']},
            'source_metadata': {'source_id': 'rs-rcg-em', 'valid': True,
                                'census_sha256': summary['census_sha256'], 'record_count': 43}},
            parent_publication=parent['id'], successor_publication=child['id'],
            receipt_path=str(receipt_path.relative_to(root)), receipt_sha256=receipt_sha256)
    except Exception as error:
        result['issues'].append(str(error))
        result['targets'] = {}
    return result


def validate_combined_metadata_preflight(root, composer, preflight_result,
                                         receipt_path, receipt_sha256):
    """Validate the complete combined /2 receipt from in-memory Composer output before mkdir."""
    root = Path(root).resolve()
    projection = combined_metadata_preflight_projection(root, composer, preflight_result)
    manifest_path = root / composer.plan['output_directory'] / 'snapshot.manifest.json'
    from distribution import read_publication
    parent_bundle = read_publication(root, composer.base_path)
    bundle = {**preflight_result['manifest'], 'items': parent_bundle['items'],
              'relations': parent_bundle['relations']}
    result = validate_combined_metadata_successor_receipt(
        root, bundle, manifest_path, receipt_path, receipt_sha256,
        preflight_projection=projection)
    if not result['valid']:
        raise ValueError('Combined /2 preflight validation failed: ' + '; '.join(result['issues']))
    return {'projection': projection, 'receipt_validation': result}


def combined_metadata_preflight_projection(root, composer, preflight_result):
    """Return deterministic manifest/report bytes for a metadata-only /2 plan."""
    root = Path(root).resolve()
    manifest_path = root / composer.plan['output_directory'] / 'snapshot.manifest.json'
    execution = composer.plan.get('execution', {})
    if preflight_result['report'].get('new_shards') != 0 or preflight_result['report'].get('source_replacements'):
        raise ValueError('Combined /2 projection requires metadata-only shared shards')
    retention_path = _safe_file(root, execution.get('retention_path'))
    if _file_digest(retention_path) != execution.get('retention_sha256'):
        raise ValueError('Combined /2 projected retention pin differs from current bytes')
    preservation = {**preflight_result['report'], 'status': 'composed_private',
        'manifest_path': str(manifest_path.relative_to(root)),
        'written_shard_bytes': 0,
        'retention_path': execution.get('retention_path'),
        'retention_sha256': execution.get('retention_sha256'),
        'inputs': dict(sorted({**composer.inputs,
            execution.get('retention_path'): execution.get('retention_sha256')}.items()))}
    manifest_bytes = preflight_result['manifest_bytes']
    preservation_bytes = canonical_bytes(preservation) + b'\n'
    projection = {'manifest': preflight_result['manifest'], 'manifest_bytes': manifest_bytes,
        'manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest(),
        'preservation_report': preservation, 'preservation_report_bytes': preservation_bytes,
        'preservation_report_sha256': hashlib.sha256(preservation_bytes).hexdigest()}
    if projection['manifest_sha256'] != preflight_result['manifest_sha256']:
        raise ValueError('Composer preflight manifest digest changed')
    return projection


def build_metadata_successor_receipt(root, parent_manifest_path, parent_manifest_sha256,
                                     successor_manifest_path, successor_manifest_sha256,
                                     composition_plan_path, composition_plan_sha256,
                                     selector_replay_path, selector_replay_sha256, item_ids):
    """Build a detached receipt envelope after a successor manifest exists.

    This function never writes a candidate or a receipt. The consumer repeats
    every semantic check against its loaded successor before using the result.
    Plans created under the earlier permissive metadata comparison are not
    portable: a new sample payload and plan with explicit ``created_at`` must
    be composed into the exact successor path before this envelope is prepared.
    """
    root = Path(root).resolve()
    parent_path, parent = _load_pinned_json(root, parent_manifest_path, parent_manifest_sha256)
    child_path, child = _load_pinned_json(root, successor_manifest_path, successor_manifest_sha256)
    plan_path, plan = _load_pinned_json(root, composition_plan_path, composition_plan_sha256)
    selector_path, selector = _load_pinned_json(root, selector_replay_path, selector_replay_sha256)
    ids = set(item_ids)
    if not ids or len(ids) != len(item_ids) or any(not isinstance(x, str) or not x for x in ids):
        raise ValueError('Explicit unique target item IDs are required')
    parent_identity = _manifest_content_identity(parent)
    child_identity = _manifest_content_identity(child)
    if (child.get('parent_publication') != parent.get('id')
            or child.get('parent_content_identity') != parent.get('content_identity')
            or parent.get('parts') != child.get('parts')
            or parent.get('sources') != child.get('sources')
            or parent.get('coverage') != child.get('coverage')
            or parent.get('source_reconciliation') != child.get('source_reconciliation')
            or parent_identity['items_jsonl_sha256'] != child_identity['items_jsonl_sha256']
            or parent_identity['relations_jsonl_sha256'] != child_identity['relations_jsonl_sha256']):
        raise ValueError('Manifests do not describe an exact metadata-only successor')
    old = _target_samples(parent.get('verification', {}).get('samples'), ids)
    new = _target_samples(child.get('verification', {}).get('samples'), ids)
    _verify_plan_scope(root, {'path': str(plan_path.relative_to(root)),
                              'sha256': composition_plan_sha256}, parent_path,
                       parent_manifest_sha256, child, parent, ids, old, new)
    expected_metadata = _expected_composer_metadata(
        root, parent, child, plan, plan_path, composition_plan_sha256,
        parent_manifest_sha256, child_path)
    if {key: value for key, value in child.items() if key not in _MANIFEST_DERIVED} != expected_metadata:
        raise ValueError('Successor metadata differs from exact composer-derived plan output')
    selector_candidate = selector.get('candidate', {})
    if (selector_candidate.get('publication') != parent.get('id')
            or selector_candidate.get('manifest_sha256') != parent_manifest_sha256
            or selector.get('selector', {}).get('method') != 'stratified-hash-first-last-v1'):
        raise ValueError('Selector replay does not pin the exact predecessor')
    targets = []
    for item_id in sorted(ids):
        sample = new[item_id]
        declaration = sample.get('canonical_bncc_reuse')
        if (not isinstance(declaration, dict) or declaration.get('method') != PORTABLE_REVIEW_METHOD
                or sample.get('literal_text_in_page') is not False):
            raise ValueError('Successor target lacks portable reviewed canonical declaration')
        review_pin = declaration.get('review')
        if not isinstance(review_pin, dict) or set(review_pin) != {'path', 'sha256'} or not _sha(review_pin.get('sha256')):
            raise ValueError('Target review pin is malformed')
        review_path, review = _load_pinned_json(root, review_pin['path'], review_pin['sha256'], 4 * 1024 * 1024)
        if (review.get('publication') != parent.get('id') or review.get('item_id') != item_id
                or review.get('source_id') != sample.get('source_id')
                or review.get('artifact_sha256') != sample.get('artifact_sha256')
                or review.get('code') != sample.get('code') or review.get('page') != sample.get('page')
                or review.get('national_item_id') != declaration.get('national_item_id')
                or review.get('national_item_sha256') != declaration.get('national_item_sha256')
                or review.get('national_text_sha256') != declaration.get('national_text_sha256')
                or review.get('source_dataset_commit') != declaration.get('source_dataset_commit')):
            raise ValueError('Parent occurrence review does not match target sample declaration')
        targets.append({
            'item_id': item_id,
            'preimage_sample': old[item_id], 'preimage_sha256': digest_object(old[item_id]),
            'postimage_sample': sample, 'postimage_sha256': digest_object(sample),
            'item_sha256': review.get('item_sha256'), 'source_id': sample.get('source_id'),
            'source_pdf_sha256': sample.get('artifact_sha256'), 'code': sample.get('code'),
            'page': sample.get('page'), 'national_item_id': declaration.get('national_item_id'),
            'national_item_sha256': declaration.get('national_item_sha256'),
            'national_text_sha256': declaration.get('national_text_sha256'),
            'source_dataset_commit': declaration.get('source_dataset_commit'),
            'review_path': str(review_path.relative_to(root)), 'review_sha256': review_pin['sha256'],
        })
    selector_ref = {
        'path': str(selector_path.relative_to(root)), 'sha256': selector_replay_sha256,
        'method': 'stratified-hash-first-last-v1',
        'implementation_sha256': _file_digest(_safe_file(root, 'pipeline/ingest.py')),
        'parent_manifest_sha256': parent_manifest_sha256,
    }
    return {
        'schema': PORTABILITY_SCHEMA, 'profile': 'progressive-em',
        'parent': {'path': str(parent_path.relative_to(root)), 'sha256': parent_manifest_sha256,
                   'publication': parent['id'], 'content_identity_sha256': parent_identity['sha256']},
        'successor': {'path': str(child_path.relative_to(root)), 'sha256': successor_manifest_sha256,
                      'publication': child['id'], 'content_identity_sha256': child_identity['sha256']},
        'composition_plan': {'path': str(plan_path.relative_to(root)), 'sha256': composition_plan_sha256},
        'selector_replay': selector_ref, 'targets': targets,
    }


def build_combined_metadata_successor_receipt(root, parent_manifest_path, parent_manifest_sha256,
                                              successor_manifest_path, successor_manifest_sha256,
                                              composition_plan_path, composition_plan_sha256,
                                              selector_replay_path, selector_replay_sha256,
                                              preservation_report_path, preservation_report_sha256,
                                              item_ids, preflight_projection=None,
                                              _receipt_schema=COMBINED_PORTABILITY_SCHEMA_V2):
    """Build a detached versioned envelope; the default remains historical /2."""
    if _receipt_schema not in COMBINED_PORTABILITY_SCHEMAS:
        raise ValueError('Unsupported combined receipt builder schema')
    root = Path(root).resolve()
    parent_path, parent = _load_pinned_json_strict(root, parent_manifest_path, parent_manifest_sha256)
    plan_path, plan = _load_pinned_json_strict(root, composition_plan_path, composition_plan_sha256)
    selector_path, selector = _load_pinned_json_strict(root, selector_replay_path,
                                                       selector_replay_sha256)
    if preflight_projection is None:
        child_path, child = _load_pinned_json_strict(root, successor_manifest_path,
                                                     successor_manifest_sha256)
        preservation_path, _ = _load_pinned_json_strict(root, preservation_report_path,
                                                        preservation_report_sha256, 16 * 1024 * 1024)
        from distribution import read_publication
        bundle = read_publication(root, child_path)
    else:
        if (not isinstance(preflight_projection, dict)
                or set(preflight_projection) != {'manifest', 'manifest_bytes', 'manifest_sha256',
                    'preservation_report', 'preservation_report_bytes', 'preservation_report_sha256'}):
            raise ValueError('Malformed combined preflight projection')
        child = preflight_projection['manifest']
        child_bytes = preflight_projection['manifest_bytes']
        if (hashlib.sha256(child_bytes).hexdigest() != successor_manifest_sha256
                or preflight_projection['manifest_sha256'] != successor_manifest_sha256
                or json.loads(child_bytes) != child):
            raise ValueError('Preflight projection does not match requested successor pin')
        child_path = (root / str(plan.get('output_directory')) / 'snapshot.manifest.json').resolve(strict=False)
        expected_relative = str(child_path.relative_to(root))
        if str(Path(successor_manifest_path)) != expected_relative or child_path.exists():
            raise ValueError('Projected successor path mismatch or already materialized')
        preservation_bytes = preflight_projection['preservation_report_bytes']
        if (hashlib.sha256(preservation_bytes).hexdigest() != preservation_report_sha256
                or preflight_projection['preservation_report_sha256'] != preservation_report_sha256
                or json.loads(preservation_bytes) != preflight_projection['preservation_report']):
            raise ValueError('Projected preservation report does not match requested pin')
        preservation_path = (child_path.parent / 'preservation-report.json')
        if str(preservation_path.relative_to(root)) != str(preservation_report_path):
            raise ValueError('Projected preservation report path mismatch')
        from distribution import read_publication
        parent_bundle = read_publication(root, parent_path)
        bundle = {**child, 'items': parent_bundle['items'], 'relations': parent_bundle['relations']}
    if not isinstance(item_ids, list) or item_ids != ['ca:go-dcgoem-portal-atual:06c4e5c15498253e4d6d']:
        raise ValueError('Combined receipt builder only accepts the selected GO p464 target ID')
    parent_sha = hashlib.sha256(parent_path.read_bytes()).hexdigest()
    if parent_sha != parent_manifest_sha256:
        raise ValueError('Combined parent manifest SHA changed during receipt build')
    old_rs, new_rs, _, census, _, proofs, _, source_summary = _combined_source_census(
        root, parent, parent_manifest_sha256, child, plan, None, bundle['items'],
        receipt_schema=_receipt_schema)
    old_samples = _target_samples(parent.get('verification', {}).get('samples'), set(item_ids))
    new_samples = _target_samples(child.get('verification', {}).get('samples'), set(item_ids))
    old, new = old_samples[item_ids[0]], new_samples[item_ids[0]]
    item = next((record for record in bundle['items'] if record.get('id') == item_ids[0]), None)
    source = next((record for record in bundle['sources']
                   if record.get('id') == 'go-dcgoem-portal-atual'), None)
    if not item or not source or item.get('source_id') != source['id']:
        raise ValueError('Combined GO p464 target/source is unavailable')
    canonical_reviewer = CanonicalBnccReviewer(root, bundle, profile='progressive-em')
    national, commit, _, _ = canonical_reviewer._binding(item, source, new)
    declaration = new.get('canonical_bncc_reuse')
    review_pin = declaration.get('review') if isinstance(declaration, dict) else None
    if not isinstance(review_pin, dict) or not canonical_reviewer._review_matches_for_publication(
            {'review': review_pin}, item, source, new, national, commit, parent.get('id')):
        raise ValueError('Combined GO review is not bound to exact predecessor occurrence')
    review_path, review = _load_pinned_json_strict(root, review_pin['path'], review_pin['sha256'],
                                                   4 * 1024 * 1024)
    if (selector.get('candidate') != {'publication': parent.get('id'),
                                      'manifest_sha256': parent_manifest_sha256}
            or selector.get('selector', {}).get('method') != 'stratified-hash-first-last-v1'):
        raise ValueError('Combined selector report does not pin exact predecessor')
    selector_ref = {'path': str(selector_path.relative_to(root)), 'sha256': selector_replay_sha256,
                    'method': 'stratified-hash-first-last-v1',
                    'implementation_sha256': _file_digest(_safe_file(root, 'pipeline/ingest.py')),
                    'parent_manifest_sha256': parent_manifest_sha256}
    target = {'item_id': item['id'], 'preimage_sample': old,
        'preimage_sha256': digest_object(old), 'postimage_sample': new,
        'postimage_sha256': digest_object(new), 'item_sha256': digest_object(item),
        'source_id': source['id'], 'source_pdf_sha256': source['sha256'],
        'code': item['code'], 'page': new['page'], 'national_item_id': national['id'],
        'national_item_sha256': digest_object(national), 'national_text_sha256': text_digest(national['text']),
        'source_dataset_commit': commit, 'review_path': str(review_path.relative_to(root)),
        'review_sha256': review_pin['sha256']}
    _selector_report_check(root,
        {'path': str(selector_path.relative_to(root)), 'sha256': selector_replay_sha256,
         'method': 'stratified-hash-first-last-v1',
         'implementation_sha256': _file_digest(_safe_file(root, 'pipeline/ingest.py')),
         'parent_manifest_sha256': parent_manifest_sha256},
        parent, parent_manifest_sha256, bundle['items'], {item['id']: new}, strict=True)
    receipt = {'schema': _receipt_schema, 'profile': 'progressive-em',
        'parent': {'path': str(parent_path.relative_to(root)), 'sha256': parent_manifest_sha256,
                   'publication': parent['id'],
                   'content_identity_sha256': _manifest_content_identity(parent)['sha256']},
        'successor': {'path': str(child_path.relative_to(root)),
                      'sha256': successor_manifest_sha256, 'publication': child['id'],
                      'content_identity_sha256': _manifest_content_identity(child)['sha256']},
        'composition_plan': {'path': str(plan_path.relative_to(root)),
                             'sha256': composition_plan_sha256},
        'selector_replay': selector_ref, 'targets': [target],
        'source_metadata': [source_summary],
        'source_pdf_workcopy': plan['provenance']['evidence_pins']['rs_source_workcopy'],
        'preservation': {'path': str(preservation_path.relative_to(root)),
                         'sha256': preservation_report_sha256}}
    return receipt


def build_combined_metadata_successor_receipt_v3(root, parent_manifest_path, parent_manifest_sha256,
                                                 successor_manifest_path, successor_manifest_sha256,
                                                 composition_plan_path, composition_plan_sha256,
                                                 selector_replay_path, selector_replay_sha256,
                                                 preservation_report_path, preservation_report_sha256,
                                                 item_ids, preflight_projection=None):
    """Build canonical combined /3; missing direct visual pins are a hard refusal."""
    return build_combined_metadata_successor_receipt(
        root, parent_manifest_path, parent_manifest_sha256,
        successor_manifest_path, successor_manifest_sha256,
        composition_plan_path, composition_plan_sha256,
        selector_replay_path, selector_replay_sha256,
        preservation_report_path, preservation_report_sha256,
        item_ids, preflight_projection=preflight_projection,
        _receipt_schema=COMBINED_PORTABILITY_SCHEMA_V3)


def canonical_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf8')


class CanonicalBnccReviewer:
    def __init__(self, root, bundle, manifest_path=None, portability_receipt_path=None,
                 portability_receipt_sha256=None, profile='progressive-em',
                 source_workcopy_ref=None, workcopy_registry=None):
        self.root = Path(root).resolve()
        self.publication = bundle.get('id')
        self.manifest_path = manifest_path
        self.profile = profile
        self.workcopy_registry = workcopy_registry
        self.portability_validation = None
        if portability_receipt_path is not None or portability_receipt_sha256 is not None:
            if (profile != 'progressive-em' or not portability_receipt_path
                    or not _sha(portability_receipt_sha256) or not manifest_path):
                self.portability_validation = {'valid': False, 'issues': ['Invalid receipt opt-in or profile']}
            else:
                try:
                    _, receipt_hint = _load_pinned_json(self.root, portability_receipt_path,
                                                        portability_receipt_sha256, 8 * 1024 * 1024)
                    combined = isinstance(receipt_hint, dict) and receipt_hint.get('schema') in COMBINED_PORTABILITY_SCHEMAS
                except Exception:
                    combined = False
                if combined and (source_workcopy_ref is None
                                 or receipt_hint.get('source_pdf_workcopy') != source_workcopy_ref):
                    self.portability_validation = {'valid': False,
                        'issues': ['Combined receipt /2 or /3 requires exact explicit source-workcopy proof opt-in']}
                elif not combined and source_workcopy_ref is not None:
                    self.portability_validation = {'valid': False,
                        'issues': ['Source-workcopy proof opt-in is only valid with combined receipt /2 or /3']}
                else:
                    validator = (validate_combined_metadata_successor_receipt if combined
                                 else validate_metadata_successor_receipt)
                    current_workcopy_runtime = None
                    if combined and workcopy_registry is not None:
                        from progressive_em_workcopy import runtime_pin
                        current_workcopy_runtime = runtime_pin(self.root)
                    self.portability_validation = (validator(
                        self.root, bundle, manifest_path, portability_receipt_path,
                        portability_receipt_sha256, expected_workcopy_ref=source_workcopy_ref,
                        # The proof's runtime field is historical, self-claimed
                        # metadata. A combined /2 receipt is admitted only when
                        # the proof matches the current strict /2 runtime.
                        expected_workcopy_runtime=current_workcopy_runtime)
                        if combined else validator(
                            self.root, bundle, manifest_path, portability_receipt_path,
                            portability_receipt_sha256))
        elif source_workcopy_ref is not None:
            self.portability_validation = {'valid': False,
                'issues': ['Source-workcopy proof opt-in requires canonical combined receipt /2 or /3']}
        self.sources = {s['id']: s for s in bundle.get('sources', [])}
        self.national = {}
        self.by_code = {}
        self.ambiguous = set()
        self.source_cache = {}
        self.page_cache = {}
        self.page_counts = {}
        self.national_cache = {}
        for item in bundle.get('items', []):
            source = self.sources.get(item.get('source_id'), {})
            if (item.get('source_id') not in NATIONAL_SOURCES or source.get('uf') != 'BR'
                    or item.get('uf') != 'BR' or item.get('kind') != 'habilidade'
                    or not item.get('code') or not item.get('text')
                    or not any(isinstance(p, dict) and p.get('stage') == 'EM'
                               for p in item.get('positions', []))):
                continue
            code = item['code']
            if code in self.by_code:
                self.ambiguous.add(code)
            self.by_code[code] = item
            self.national[item['id']] = item

    def _source_verified(self, source):
        # Verify each immutable source once; no OCR, rendering, or extraction
        # writes are performed. Stat identity invalidates cache after mutation.
        if self.profile == 'progressive-em':
            if self.workcopy_registry is not None:
                workcopy = self.workcopy_registry.workcopy_for(source)
                identity = ('workcopy', source.get('id'), workcopy.proof['workcopy']['sha256'],
                            workcopy.proof['workcopy']['bytes'])
                return workcopy, identity
            from source_pdf_workspace import manifest_pdf_path
            path = manifest_pdf_path(self.root, source)
        else:
            path = _safe_file(self.root, source.get('local_path'))
        stat = path.stat()
        key = (str(path), source.get('sha256'), stat.st_size, stat.st_mtime_ns,
               stat.st_ctime_ns)
        if key not in self.source_cache:
            self.source_cache[key] = _sha(source.get('sha256')) and _file_digest(path) == source['sha256']
        if not self.source_cache[key]:
            raise ValueError('Source PDF hash mismatch')
        return path, key

    def _binding(self, item, source, sample):
        if not all(isinstance(record, dict) for record in (item, source, sample)):
            raise ValueError('Invalid reuse records')
        if (source != self.sources.get(source.get('id')) or source.get('uf') in (None, 'BR')
                or item.get('uf') != source.get('uf') or item.get('source_id') != source.get('id')
                or item.get('kind') != 'habilidade' or sample.get('stage') != 'EM'
                or 'EM' not in source.get('stages', [])
                or sample.get('item_id') != item.get('id') or sample.get('source_id') != source['id']
                or sample.get('uf') != item.get('uf') or sample.get('code') != item.get('code')
                or sample.get('artifact_sha256') != source.get('sha256')
                or type(sample.get('page')) is not int or sample['page'] < 1
                or not isinstance(item.get('text'), str) or not item['text'].strip()
                or sample.get('text_sha256') != text_digest(item['text'])):
            raise ValueError('Unbound state learning occurrence')
        code = item.get('code')
        national = self.by_code.get(code)
        if not national or code in self.ambiguous or _normal(item['text']) != _normal(national['text']):
            raise ValueError('Unknown, ambiguous, or noncanonical national code/text')
        dataset = national.get('source_dataset', {})
        if not isinstance(dataset, dict):
            raise ValueError('Invalid canonical provenance')
        commit = dataset.get('commit')
        if (dataset.get('name') != 'bncc-dev/bncc-dados'
                or dataset.get('license') != 'CC-BY-4.0'
                or not isinstance(commit, str) or re.fullmatch('[a-f0-9]{40}', commit) is None):
            raise ValueError('Missing versioned canonical provenance')
        national_source = self.sources[national['source_id']]
        if national_source.get('upstream_commit', commit) != commit:
            raise ValueError('Inconsistent national version')
        national_path, national_identity = self._source_verified(national_source)
        national_key = (national_identity, digest_object(national))
        if national_key not in self.national_cache:
            # A commit label or primary-checked flag is not authority by
            # itself. Bind canonical wording to its national PDF once/code.
            self.national_cache[national_key] = any(
                isinstance(e, dict) and e.get('source_id') == national_source['id']
                and type(e.get('page')) is int and e['page'] > 0
                and self._native_matches(national, {'page': e['page']}, national_path, national_identity)
                for e in national.get('evidence', []))
        if not self.national_cache[national_key]:
            raise ValueError('National code/text not bound to national primary PDF')
        path, identity = self._source_verified(source)
        if identity not in self.page_counts:
            if hasattr(path, 'document'):
                self.page_counts[identity] = len(path.document)
            else:
                import pymupdf
                with pymupdf.open(path) as document:
                    self.page_counts[identity] = len(document)
        if sample['page'] > self.page_counts[identity]:
            raise ValueError('Occurrence page outside source')
        if not any(isinstance(e, dict) and e.get('source_id') == source['id'] and e.get('page') == sample['page']
                   and isinstance(e.get('excerpt'), str) and e['excerpt'].strip()
                   for e in item.get('evidence', [])):
            raise ValueError('State evidence must locate the sampled occurrence')
        return national, commit, path, identity

    def _declaration(self, national, commit, method):
        return {'version': VERSION, 'method': method, 'national_item_id': national['id'],
                'national_item_sha256': digest_object(national),
                'national_text_sha256': text_digest(national['text']),
                'source_dataset_commit': commit}

    def _native_matches(self, item, sample, path, identity):
        key = (identity, sample['page'])
        if key not in self.page_cache:
            if hasattr(path, 'document'):
                document = path.document
                if sample['page'] > len(document):
                    return False
                self.page_cache[key] = _normal(document[sample['page'] - 1].get_text('text', sort=False))
            else:
                import pymupdf
                with pymupdf.open(path) as document:
                    if sample['page'] > len(document):
                        return False
                    self.page_cache[key] = _normal(document[sample['page'] - 1].get_text('text', sort=False))
        text = self.page_cache[key]
        code = item['code']
        # A local suffix/prefix is not a national-code occurrence. Check the
        # complete token, including hyphenated extensions commonly used by UFs.
        token = re.search(r'(?<![\w/\-\u2010-\u2015])' + re.escape(code)
                          + r'(?![\w/\-\u2010-\u2015]|[.?\ufffd]\w)', text)
        body = re.search(r'(?<!\w)' + re.escape(_normal(item['text'])) + r'(?!\w)', text)
        return bool(token and body)

    def prepare_native_reuse(self, item, source, sample):
        """Return a proposed declaration, or None; never mutate caller records.

        The producer must set literal_text_in_page=False when attaching this
        proposal: it asserts national reuse rather than a legacy literal proof.
        """
        try:
            national, commit, path, identity = self._binding(item, source, sample)
            if self._native_matches(item, sample, path, identity):
                return self._declaration(national, commit, NATIVE_METHOD)
        except (ValueError, KeyError, TypeError, OSError, RuntimeError):
            pass
        return None

    def prepare_native_proposal(self, item, source, sample):
        """Propose a canonical body from native proof, preserving the preimage.

        This detached result is not an accepted delta or a mutated candidate.
        It intentionally requires the *complete national body* in the current
        source PDF, so a local adaptation cannot be repaired by similarity.
        """
        try:
            national = self.by_code.get(item.get('code'))
            if (not national or item.get('code') in self.ambiguous
                    or sample.get('text_sha256') != text_digest(item['text'])):
                return None
            proposed = copy.deepcopy(item)
            proposed.setdefault('source_text_before_canonical_reuse', item['text'])
            proposed['text'] = national['text']
            proposed['normalized_text'] = national.get('normalized_text') or ' '.join(
                unicodedata.normalize('NFKD', national['text']).encode('ascii', 'ignore').decode().casefold().split())
            proposed['text_origin'] = {'method': VERSION, 'national_item_id': national['id'],
                                       'national_text_sha256': text_digest(national['text'])}
            proposed_sample = copy.deepcopy(sample)
            proposed_sample['text_sha256'] = text_digest(proposed['text'])
            proposed_sample['literal_text_in_page'] = False
            declaration = self.prepare_native_reuse(proposed, source, proposed_sample)
            if declaration is None:
                return None
            proposed_sample['canonical_bncc_reuse'] = declaration
            return {'schema': 'curriculos/native-canonical-bncc-proposal/1',
                    'publication': self.publication, 'status': 'proposed_not_applied',
                    'item_id': item['id'], 'item_preimage_sha256': digest_object(item),
                    'item': proposed, 'sample': proposed_sample}
        except (ValueError, KeyError, TypeError, OSError, RuntimeError):
            return None

    def _review_matches_for_publication(self, proof, item, source, sample, national, commit,
                                        expected_publication):
        pin = proof.get('review')
        if not isinstance(pin, dict) or set(pin) != {'path', 'sha256'} or not _sha(pin.get('sha256')):
            return False
        path = _safe_file(self.root, pin['path'])
        if path.stat().st_size > 4 * 1024 * 1024:
            return False
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != pin['sha256']:
            return False
        review = json.loads(raw)
        if not isinstance(review, dict):
            return False
        expected = {'schema': 'curriculos/canonical-bncc-occurrence-review/1',
                    'publication': expected_publication, 'item_id': item['id'],
                    'item_sha256': digest_object(item), 'source_id': source['id'],
                    'artifact_sha256': source['sha256'], 'code': item['code'],
                    'page': sample['page'], 'national_item_id': national['id'],
                    'national_item_sha256': digest_object(national),
                    'national_text_sha256': text_digest(national['text']),
                    'source_dataset_commit': commit,
                    'occurrence_kind': 'national_learning_body',
                    'verdict': 'national_learning_occurrence_confirmed'}
        if any(review.get(k) != v for k, v in expected.items()):
            return False
        author, peer = review.get('author', {}), review.get('independent_review', {})
        for actor in (author, peer):
            if (not isinstance(actor, dict) or actor.get('actor_type') not in ('automated', 'human')
                    or not isinstance(actor.get('actor_id'), str) or not actor['actor_id'].strip()
                    or not isinstance(actor.get('rationale'), str) or not actor['rationale'].strip()):
                return False
            datetime.date.fromisoformat(actor['reviewed_on'])
        return (author['actor_id'] != peer['actor_id']
                and peer.get('independent_of_extraction') is True
                and peer.get('verdict') == 'national_learning_occurrence_confirmed')

    def _review_matches(self, proof, item, source, sample, national, commit):
        return self._review_matches_for_publication(
            proof, item, source, sample, national, commit, self.publication)

    def __call__(self, item, source, sample):
        try:
            proof = sample.get('canonical_bncc_reuse')
            if not isinstance(proof, dict) or sample.get('literal_text_in_page') is not False:
                return False
            national, commit, path, identity = self._binding(item, source, sample)
            method = proof.get('method')
            expected = self._declaration(national, commit, method)
            if any(proof.get(k) != v for k, v in expected.items()):
                return False
            if method == NATIVE_METHOD:
                if set(proof) != set(expected):
                    return False
                return self._native_matches(item, sample, path, identity)
            if method == REVIEW_METHOD:
                if set(proof) != set(expected) | {'review'}:
                    return False
                return self._review_matches(proof, item, source, sample, national, commit)
            if method == PORTABLE_REVIEW_METHOD:
                if set(proof) != set(expected) | {'review'}:
                    return False
                binding = (self.portability_validation or {}).get('targets', {}).get(item.get('id'))
                if not binding or not binding.get('valid'):
                    return False
                return self._review_matches_for_publication(
                    proof, item, source, sample, national, commit,
                    binding['parent_publication'])
        except (ValueError, KeyError, TypeError, AttributeError, OSError, RuntimeError):
            pass
        return False


def make_canonical_bncc_reviewer(root, bundle, manifest_path=None,
                                 portability_receipt_path=None,
                                 portability_receipt_sha256=None,
                                 profile='progressive-em', source_workcopy_ref=None,
                                 workcopy_registry=None):
    return CanonicalBnccReviewer(root, bundle, manifest_path, portability_receipt_path,
                                 portability_receipt_sha256, profile, source_workcopy_ref,
                                 workcopy_registry)
