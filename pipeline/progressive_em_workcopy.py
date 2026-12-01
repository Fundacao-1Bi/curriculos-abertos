"""Pinned work-copy verification for the combined progressive-em receipt /2.

This module never resolves/open()s a source PDF path. Evidence files are read
through no-follow directory/file descriptors and the parser consumes the exact
verified work-copy byte snapshot.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path, PurePosixPath
import re
import sys

PROOF_SCHEMA = 'curriculos/source-pdf-workcopy-proof/1'
# These are canonical combined receipt versions. Do not confuse this set with
# the separate source-workcopy-set/3 proof schema handled by its own module.
CANONICAL_COMBINED_RECEIPT_SCHEMAS = frozenset((
    'curriculos/progressive-em-canonical-combined-census-successor/2',
    'curriculos/progressive-em-canonical-combined-census-successor/3'))
SHA = re.compile(r'[a-f0-9]{64}')
_MAX_PROOF_BYTES = 1024 * 1024
_MAX_LEDGER_BYTES = 4 * 1024 * 1024
_MAX_MANIFEST_BYTES = 32 * 1024 * 1024
_RUN_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}')


def runtime_pin(root):
    import pymupdf
    root = Path(root).resolve()
    digest = lambda path: hashlib.sha256((root / path).read_bytes()).hexdigest()
    modules = ('pipeline/source_pdf_workspace.py', 'pipeline/progressive_em_workcopy.py',
               'pipeline/progressive_em_canonical.py', 'pipeline/progressive_census.py',
               'pipeline/progressive_delivery.py', 'pipeline/release_check.py')
    return {'python_implementation': sys.implementation.name,
            'python_version': sys.version.split()[0],
            'pymupdf_version': getattr(pymupdf, 'VersionBind', None),
            'module_sha256': {path: digest(path) for path in modules}}


def validate_gate_workcopy_optin(profile, receipt_ref, workcopy_ref, receipt):
    """Fail closed on unbound workcopy CLI opt-in; no receipt means default path."""
    if profile != 'progressive-em' and (receipt_ref is not None or workcopy_ref is not None):
        raise ValueError('Source workcopy/receipt opt-in requires progressive-em')
    combined = isinstance(receipt, dict) and receipt.get('schema') in CANONICAL_COMBINED_RECEIPT_SCHEMAS
    if workcopy_ref is None:
        if combined:
            raise ValueError('Combined receipt /2 or /3 requires explicit source-workcopy proof opt-in for this gate path')
        return None
    if receipt_ref is None:
        raise ValueError('Source-workcopy proof opt-in requires an explicit combined receipt /2 or /3')
    if not combined:
        raise ValueError('Source workcopy opt-in requires a combined receipt /2 or /3')
    if not isinstance(workcopy_ref, dict) or set(workcopy_ref) != {'path', 'sha256'}:
        raise ValueError('Malformed source workcopy opt-in reference')
    if receipt.get('source_pdf_workcopy') != workcopy_ref:
        raise ValueError('Gate workcopy opt-in differs from combined receipt pin')
    return workcopy_ref


def _strict_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('Duplicate JSON key in pinned workcopy evidence')
        out[key] = value
    return out


def _relative(value):
    if not isinstance(value, str) or not value or '\\' in value or '\x00' in value:
        raise ValueError('Invalid workcopy evidence path')
    path = PurePosixPath(value)
    if path.is_absolute() or str(path) != value or any(part in ('', '.', '..') for part in path.parts):
        raise ValueError('Workcopy evidence path is not canonical relative path')
    return path.parts


def _workspace_run_binding(proof_path, ledger_path, work_pdf_path):
    """Require all workcopy evidence to be canonical children of one jobs run."""
    proof_parts = _relative(proof_path)
    ledger_parts = _relative(ledger_path)
    work_parts = _relative(work_pdf_path)
    if (len(proof_parts) != 4 or len(ledger_parts) != 4 or len(work_parts) != 4
            or proof_parts[:2] != ('var', 'jobs')
            or ledger_parts[:2] != ('var', 'jobs')
            or work_parts[:2] != ('var', 'jobs')):
        raise ValueError('Workcopy proof, ledger and PDF must be confined to var/jobs/<run-id>')
    run_id = proof_parts[2]
    if (not _RUN_ID.fullmatch(run_id) or ledger_parts[2] != run_id or work_parts[2] != run_id
            or proof_parts != ('var', 'jobs', run_id, 'source-workcopy-proof.json')
            or ledger_parts != ('var', 'jobs', run_id, 'retention.json')
            or work_parts != ('var', 'jobs', run_id, 'source-work.pdf')):
        raise ValueError('Workcopy proof, canonical ledger and PDF must bind the same run ID')
    return run_id


def _stat_existing_at(root, value):
    """No-follow metadata lookup; never reads source/protected PDF bytes."""
    parts = _relative(value)
    flags_dir = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, 'O_CLOEXEC', 0)
    fds = []
    try:
        try:
            fd = os.open(str(Path(root).resolve()), flags_dir)
        except FileNotFoundError:
            return None
        fds.append(fd)
        for component in parts[:-1]:
            try:
                before = os.stat(component, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                return None
            if not stat.S_ISDIR(before.st_mode):
                raise ValueError('Declared source/protected path has a symlink or non-directory parent')
            try:
                child = os.open(component, flags_dir, dir_fd=fd)
            except FileNotFoundError:
                return None
            opened = os.fstat(child)
            if before.st_dev != opened.st_dev or before.st_ino != opened.st_ino:
                os.close(child)
                raise ValueError('Declared source/protected parent changed during no-follow lookup')
            fds.append(child)
            fd = child
        try:
            result = os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(result.st_mode):
            raise ValueError('Declared source/protected path is not a regular file')
        return result
    finally:
        for fd in reversed(fds):
            os.close(fd)


def _assert_workcopy_not_source_alias(root, work_pdf_path, work_stat, source, protected_path):
    candidates = [('declared local PDF', source.get('local_path')),
                  ('protected PDF', protected_path)]
    for label, path in candidates:
        if path is None:
            continue
        _relative(path)
        if path == work_pdf_path:
            raise ValueError(f'Workcopy path aliases {label}')
        observed = _stat_existing_at(root, path)
        if observed is not None and (observed.st_dev, observed.st_ino) == (work_stat.st_dev, work_stat.st_ino):
            raise ValueError(f'Workcopy inode aliases existing {label}')


def _declared_page_count(source):
    """Manifests use `pages`; tolerate historical `page_count` where present."""
    field = 'pages' if 'pages' in source else 'page_count'
    value = source.get(field)
    if value is None:
        if field in source:
            raise ValueError(f'Pinned source {field} must be a positive integer when present')
        return None
    if type(value) is not int or value < 1:
        raise ValueError('Pinned source page count must be a positive integer')
    return value


def _create_at(root, value, data):
    parts = _relative(value)
    flags_dir = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, 'O_CLOEXEC', 0)
    fds = []
    directory_entries = []
    try:
        fd = os.open(str(Path(root).resolve()), flags_dir)
        fds.append(fd)
        for component in parts[:-1]:
            before_dir = os.stat(component, dir_fd=fd, follow_symlinks=False)
            try:
                child = os.open(component, flags_dir, dir_fd=fd)
            except FileNotFoundError:
                os.mkdir(component, 0o700, dir_fd=fd)
                before_dir = os.stat(component, dir_fd=fd, follow_symlinks=False)
                child = os.open(component, flags_dir, dir_fd=fd)
            opened_dir = os.fstat(child)
            if (not stat.S_ISDIR(opened_dir.st_mode) or before_dir.st_dev != opened_dir.st_dev
                    or before_dir.st_ino != opened_dir.st_ino):
                os.close(child)
                raise ValueError('Workcopy parent directory changed during no-follow open')
            directory_entries.append((fd, component, child))
            fds.append(child)
            fd = child
        leaf = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                       | getattr(os, 'O_CLOEXEC', 0), 0o444, dir_fd=fd)
        fds.append(leaf)
        view = memoryview(data)
        while view:
            count = os.write(leaf, view)
            if count <= 0:
                raise OSError('short write creating source workcopy proof')
            view = view[count:]
        os.fsync(leaf)
        st = os.fstat(leaf)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid():
            raise ValueError('New workcopy proof file identity invalid')
        for directory_parent, directory_name, directory_fd in directory_entries:
            observed = os.stat(directory_name, dir_fd=directory_parent, follow_symlinks=False)
            opened = os.fstat(directory_fd)
            if observed.st_dev != opened.st_dev or observed.st_ino != opened.st_ino:
                raise ValueError('Workcopy proof output parent changed during exclusive create')
    finally:
        for item in reversed(fds):
            try: os.close(item)
            except OSError: pass


def _read_at(root, value, *, expected_sha256=None, owner_uid=None, max_bytes=8 * 1024 * 1024):
    """Read a regular single-link file through a no-follow dir-fd walk."""
    parts = _relative(value)
    nofollow = getattr(os, 'O_NOFOLLOW', None)
    directory = getattr(os, 'O_DIRECTORY', None)
    if nofollow is None or directory is None or os.open not in getattr(os, 'supports_dir_fd', set()):
        raise ValueError('No secure no-follow dir_fd support for workcopy /2')
    flags_dir = os.O_RDONLY | directory | nofollow | getattr(os, 'O_CLOEXEC', 0)
    flags_file = os.O_RDONLY | nofollow | getattr(os, 'O_CLOEXEC', 0) | getattr(os, 'O_NONBLOCK', 0)
    fds = []
    directory_entries = []
    try:
        fd = os.open(str(Path(root).resolve()), flags_dir)
        fds.append(fd)
        for component in parts[:-1]:
            parent_fd = fd
            before_dir = os.stat(component, dir_fd=parent_fd, follow_symlinks=False)
            child_fd = os.open(component, flags_dir, dir_fd=parent_fd)
            opened_dir = os.fstat(child_fd)
            if (not stat.S_ISDIR(opened_dir.st_mode) or before_dir.st_dev != opened_dir.st_dev
                    or before_dir.st_ino != opened_dir.st_ino):
                os.close(child_fd)
                raise ValueError('Workcopy evidence parent changed during no-follow open')
            directory_entries.append((parent_fd, component, child_fd))
            fd = child_fd
            fds.append(fd)
        parent_fd = fds[-1]
        leaf = parts[-1]
        before_name = os.stat(leaf, dir_fd=parent_fd, follow_symlinks=False)
        fd = os.open(leaf, flags_file, dir_fd=parent_fd)
        fds.append(fd)
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or (owner_uid is not None and before.st_uid != owner_uid)
                or before.st_size > max_bytes
                or before.st_dev != before_name.st_dev or before.st_ino != before_name.st_ino
                or before.st_uid != before_name.st_uid or before.st_nlink != before_name.st_nlink):
            raise ValueError('Pinned workcopy evidence file type/link/owner/identity invalid')
        chunks, total = [], 0
        while True:
            chunk = os.read(fd, min(1024 * 1024, max_bytes + 1 - total))
            if not chunk:
                break
            chunks.append(chunk); total += len(chunk)
            if total > max_bytes:
                raise ValueError('Pinned workcopy evidence exceeds byte limit')
        after = os.fstat(fd)
        after_name = os.stat(leaf, dir_fd=parent_fd, follow_symlinks=False)
        identity = lambda item: (item.st_dev, item.st_ino, item.st_uid, item.st_nlink,
                                 item.st_mode, item.st_size, item.st_mtime_ns, item.st_ctime_ns)
        if identity(before) != identity(after) or identity(after) != identity(after_name):
            raise ValueError('Pinned workcopy evidence changed during FD read')
        for directory_parent, directory_name, directory_fd in directory_entries:
            after_directory = os.stat(directory_name, dir_fd=directory_parent, follow_symlinks=False)
            opened_directory = os.fstat(directory_fd)
            if (not stat.S_ISDIR(after_directory.st_mode)
                    or after_directory.st_dev != opened_directory.st_dev
                    or after_directory.st_ino != opened_directory.st_ino):
                raise ValueError('Workcopy evidence parent path changed during FD read')
        data = b''.join(chunks)
        digest = hashlib.sha256(data).hexdigest()
        if expected_sha256 is not None and (not SHA.fullmatch(str(expected_sha256))
                                            or digest != expected_sha256):
            raise ValueError('Pinned workcopy evidence SHA-256 mismatch')
        return data, after
    except OSError as error:
        raise ValueError('Secure workcopy evidence open/read failed: ' + str(error)) from error
    finally:
        for fd in reversed(fds):
            try: os.close(fd)
            except OSError: pass


def _json_bytes(data, label):
    try:
        return json.loads(data, object_pairs_hook=_strict_pairs)
    except (ValueError, UnicodeDecodeError) as error:
        raise ValueError('Invalid strict JSON for ' + label) from error


def read_workcopy_proof_header(root, proof_ref):
    if not isinstance(proof_ref, dict) or set(proof_ref) != {'path', 'sha256'}:
        raise ValueError('Malformed source workcopy proof reference')
    raw, _ = _read_at(root, proof_ref['path'], expected_sha256=proof_ref['sha256'],
                      max_bytes=_MAX_PROOF_BYTES)
    proof = _json_bytes(raw, 'workcopy proof')
    if not isinstance(proof, dict) or proof.get('schema') != PROOF_SCHEMA:
        raise ValueError('Unsupported source workcopy proof header')
    return proof


def _pdf_document(data, opener=None):
    if not data.startswith(b'%PDF-'):
        raise ValueError('Workcopy bytes are not a PDF')
    if opener is None:
        import pymupdf
        return pymupdf.open(stream=data, filetype='pdf')
    return opener(data)


def build_workcopy_proof(root, *, manifest_path, manifest_sha256, source_id,
                         ledger_path, work_pdf_path, proof_path,
                         owner_actor_id, runtime, opener=None):
    """Create exclusive proof sidecar after verifying an existing review copy."""
    run_id = _workspace_run_binding(proof_path, ledger_path, work_pdf_path)
    manifest_raw, _ = _read_at(root, manifest_path, expected_sha256=manifest_sha256,
                               max_bytes=_MAX_MANIFEST_BYTES)
    manifest = _json_bytes(manifest_raw, 'manifest')
    sources = manifest if isinstance(manifest, list) else manifest.get('sources') if isinstance(manifest, dict) else None
    if not isinstance(sources, list):
        raise ValueError('Pinned workcopy manifest has no source list')
    matches = [row for row in sources if isinstance(row, dict) and row.get('id') == source_id]
    if len(matches) != 1:
        raise ValueError('Pinned workcopy source is absent or duplicated')
    source = matches[0]
    if (not SHA.fullmatch(str(source.get('sha256', ''))) or 'EM' not in source.get('stages', [])
            or type(source.get('bytes')) is not int or source['bytes'] < 1):
        raise ValueError('Workcopy source hash/size or EM applicability is invalid')
    if not isinstance(owner_actor_id, str) or not owner_actor_id.strip() or not isinstance(runtime, dict):
        raise ValueError('Workcopy actor/runtime pins are required')
    owner_uid = os.getuid()
    ledger_raw, ledger_stat = _read_at(root, ledger_path, owner_uid=owner_uid,
                                       max_bytes=_MAX_LEDGER_BYTES)
    ledger = _json_bytes(ledger_raw, 'workspace ledger')
    expected_ledger = {'schema': 'curriculos/source-pdf-work/1', 'purpose': 'review',
        'state': 'work_copy_ready', 'manifest': manifest_path, 'manifest_sha256': manifest_sha256,
        'source_id': source_id, 'source_sha256': source['sha256'],
        'work_pdf': work_pdf_path, 'run_id': run_id}
    expected_protected_path = f"var/source-pdfs/{source['sha256']}/source.pdf"
    expected_ledger['protected_pdf'] = expected_protected_path
    if any(ledger.get(key) != value for key, value in expected_ledger.items()) or ledger.get('owner') != owner_uid:
        raise ValueError('Workspace ledger does not bind exact manifest/source/workcopy/owner')
    work_raw, work_stat = _read_at(root, work_pdf_path, owner_uid=owner_uid,
                                   max_bytes=source.get('bytes') or 1024 * 1024 * 1024)
    _assert_workcopy_not_source_alias(root, work_pdf_path, work_stat, source,
                                      ledger.get('protected_pdf'))
    if hashlib.sha256(work_raw).hexdigest() != source['sha256'] or (source.get('bytes') is not None
                                                                     and len(work_raw) != source['bytes']):
        raise ValueError('Workcopy bytes differ from pinned source PDF')
    document = _pdf_document(work_raw, opener)
    try:
        pages = len(document)
        if not isinstance(pages, int) or pages < 195:
            raise ValueError('Invalid PDF page count')
        declared_pages = _declared_page_count(source)
        if declared_pages is not None and declared_pages != pages:
            raise ValueError('Workcopy page count differs from manifest source')
    finally:
        close = getattr(document, 'close', None)
        if callable(close): close()
    proof = {'schema': PROOF_SCHEMA,
        'manifest': {'path': manifest_path, 'sha256': manifest_sha256, 'publication': manifest.get('id') if isinstance(manifest, dict) else None},
        'source': {'id': source_id, 'uf': source.get('uf'), 'stages': source.get('stages'),
                   'sha256': source['sha256'], 'bytes': source.get('bytes'), 'page_count': pages,
                   'declared_local_path': source.get('local_path')},
        'workcopy': {'path': work_pdf_path, 'sha256': hashlib.sha256(work_raw).hexdigest(),
                     'bytes': len(work_raw), 'dev': work_stat.st_dev, 'ino': work_stat.st_ino,
                     'uid': work_stat.st_uid, 'nlink': work_stat.st_nlink},
        'workspace_ledger': {'path': ledger_path, 'sha256': hashlib.sha256(ledger_raw).hexdigest(),
                             'run_id': run_id, 'uid': ledger_stat.st_uid},
        'owner': {'owner_actor_id': owner_actor_id, 'owner_uid': owner_uid},
        'runtime': runtime,
        'anchor_policy': {'physical_pages': [191, 192, 193, 194, 195],
                          'normalizer': 'whitespace-slash-casefold-v1'}}
    _relative(proof_path)
    raw = json.dumps(proof, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    _create_at(root, proof_path, raw)
    return {'path': proof_path, 'sha256': hashlib.sha256(raw).hexdigest()}


class VerifiedWorkcopy:
    def __init__(self, proof, data, document):
        self.proof, self.data, self.document = proof, data, document

    def anchor_matches(self, source, unit):
        try:
            source_pin = self.proof['source']
            policy = self.proof['anchor_policy']
            page_number = unit.get('evidence_page')
            if (source.get('id') != source_pin['id'] or source.get('sha256') != source_pin['sha256']
                    or type(page_number) is not int or page_number not in policy['physical_pages']
                    or not unit.get('page_start') <= page_number <= unit.get('page_end')
                    or page_number > len(self.document)):
                return False
            text = self.document[page_number - 1].get_text('text', sort=False)
            normalize = lambda value: re.sub(r'\s*/\s*', '/', ' '.join(value.split())).casefold()
            excerpt = unit.get('excerpt')
            return isinstance(excerpt, str) and bool(excerpt.strip()) and normalize(excerpt) in normalize(text)
        except Exception:
            return False

    def close(self):
        close = getattr(self.document, 'close', None)
        if callable(close): close()


def load_verified_workcopy(root, proof_ref, *, manifest_path, manifest_sha256, source,
                           expected_owner_uid=None, expected_runtime=None, opener=None):
    """Verify proof/ledger/work PDF with no-follow FDs; parser gets same bytes."""
    if not isinstance(proof_ref, dict) or set(proof_ref) != {'path', 'sha256'}:
        raise ValueError('Malformed source workcopy proof reference')
    proof = read_workcopy_proof_header(root, proof_ref)
    if not isinstance(proof, dict) or set(proof) != {'schema','manifest','source','workcopy','workspace_ledger','owner','runtime','anchor_policy'} or proof.get('schema') != PROOF_SCHEMA:
        raise ValueError('Malformed source workcopy proof schema')
    run_id = _workspace_run_binding(proof_ref.get('path'),
        proof.get('workspace_ledger', {}).get('path') if isinstance(proof.get('workspace_ledger'), dict) else None,
        proof.get('workcopy', {}).get('path') if isinstance(proof.get('workcopy'), dict) else None)
    if proof.get('workspace_ledger', {}).get('run_id') != run_id:
        raise ValueError('Workcopy proof ledger run ID does not match its confined path')
    if proof['manifest'] != {'path': manifest_path, 'sha256': manifest_sha256,
                             'publication': proof['manifest'].get('publication')}:
        raise ValueError('Workcopy proof is not bound to exact predecessor manifest')
    manifest_raw, _ = _read_at(root, manifest_path, expected_sha256=manifest_sha256,
                               max_bytes=_MAX_MANIFEST_BYTES)
    manifest = _json_bytes(manifest_raw, 'predecessor manifest')
    manifest_sources = manifest if isinstance(manifest, list) else manifest.get('sources') if isinstance(manifest, dict) else None
    matches = [row for row in (manifest_sources or []) if isinstance(row, dict)
               and row.get('id') == source.get('id')]
    if len(matches) != 1 or (isinstance(manifest, dict)
                             and proof['manifest'].get('publication') != manifest.get('id')):
        raise ValueError('Workcopy proof predecessor/source identity is missing or duplicated')
    pinned_source = matches[0]
    for field in ('id', 'uf', 'stages', 'sha256', 'bytes', 'local_path'):
        if proof['source'].get('declared_local_path' if field == 'local_path' else field) != pinned_source.get(field):
            raise ValueError('Workcopy proof source metadata differs from pinned predecessor')
    declared_pages = _declared_page_count(pinned_source)
    if (declared_pages is not None and proof['source'].get('page_count') != declared_pages):
        raise ValueError('Workcopy proof page count differs from pinned predecessor')
    if proof['source'].get('id') != source.get('id') or proof['source'].get('sha256') != source.get('sha256'):
        raise ValueError('Workcopy proof is bound to another manifest source')
    owner_uid = proof['owner'].get('owner_uid')
    if type(owner_uid) is not int or (expected_owner_uid is not None and owner_uid != expected_owner_uid):
        raise ValueError('Workcopy proof owner UID mismatch')
    if expected_runtime is None:
        expected_runtime = runtime_pin(root)
    if proof.get('runtime') != expected_runtime:
        raise ValueError('Workcopy proof runtime pin mismatch')
    ledger_ref = proof['workspace_ledger']
    ledger_raw, ledger_stat = _read_at(root, ledger_ref.get('path'), expected_sha256=ledger_ref.get('sha256'),
                                       owner_uid=owner_uid, max_bytes=_MAX_LEDGER_BYTES)
    ledger = _json_bytes(ledger_raw, 'workspace ledger')
    if (ledger.get('schema') != 'curriculos/source-pdf-work/1' or ledger.get('state') != 'work_copy_ready'
            or ledger.get('purpose') != 'review' or ledger.get('owner') != owner_uid
            or ledger.get('manifest') != manifest_path or ledger.get('manifest_sha256') != manifest_sha256
            or ledger.get('source_id') != source.get('id') or ledger.get('source_sha256') != source.get('sha256')
            or ledger.get('protected_pdf') != f"var/source-pdfs/{source.get('sha256')}/source.pdf"
            or ledger.get('work_pdf') != proof['workcopy'].get('path')
            or ledger.get('run_id') != run_id or ledger_ref.get('run_id') != run_id
            or ledger_stat.st_uid != owner_uid):
        raise ValueError('Workcopy ledger identity/state mismatch')
    work_ref = proof['workcopy']
    work_path = work_ref.get('path')
    if (Path(work_path).parent.as_posix() != Path(ledger_ref['path']).parent.as_posix()
            or Path(work_path).name != 'source-work.pdf'):
        raise ValueError('Workcopy path is outside exact workspace job')
    data, st = _read_at(root, work_path, expected_sha256=source.get('sha256'), owner_uid=owner_uid,
                        max_bytes=source.get('bytes') or 1024 * 1024 * 1024)
    _assert_workcopy_not_source_alias(root, work_path, st, pinned_source, ledger.get('protected_pdf'))
    if (not data.startswith(b'%PDF-') or len(data) != work_ref.get('bytes')
            or st.st_dev != work_ref.get('dev') or st.st_ino != work_ref.get('ino')
            or st.st_uid != work_ref.get('uid') or st.st_nlink != 1 or work_ref.get('nlink') != 1
            or hashlib.sha256(data).hexdigest() != work_ref.get('sha256')):
        raise ValueError('Workcopy bytes or inode differ from pinned proof/source')
    document = _pdf_document(data, opener)
    transferred = False
    try:
        if len(document) != proof['source'].get('page_count') or len(document) < 195:
            raise ValueError('Workcopy parser page count differs from proof')
        declared_count = _declared_page_count(pinned_source)
        current_declared_count = _declared_page_count(source)
        if current_declared_count is not None and current_declared_count != declared_count:
            raise ValueError('Current source page count differs from pinned predecessor')
        if isinstance(declared_count, int) and len(document) != declared_count:
            raise ValueError('Workcopy page count differs from manifest')
        if proof['anchor_policy'] != {'physical_pages': [191,192,193,194,195],
                                      'normalizer': 'whitespace-slash-casefold-v1'}:
            raise ValueError('Unsupported workcopy anchor policy')
        verified = VerifiedWorkcopy(proof, data, document)
        transferred = True
        return verified
    finally:
        if not transferred:
            close = getattr(document, 'close', None)
            if callable(close):
                close()
