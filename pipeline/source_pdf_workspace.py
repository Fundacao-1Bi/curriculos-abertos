"""Prepare private review and OCR copies of PDFs from a pinned EM manifest."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile


ROOT = Path(__file__).resolve().parents[1]
STORE = Path('var/source-pdfs')
SHA = re.compile(r'[a-f0-9]{64}')
JOB_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,99}')
BLOCK_SIZE = 1024 * 1024


def _project_path(root, path):
    path = Path(os.path.abspath(root / path))
    if not path.is_relative_to(root) or path.resolve() != path:
        raise ValueError(f'Path must stay inside the project without symlinks: {path}')
    return path


def _identity(source):
    expected = source.get('sha256')
    if not isinstance(expected, str) or not SHA.fullmatch(expected):
        raise ValueError(f'{source.get("id")}: PDF SHA-256 is missing or invalid in the manifest')
    return expected


def _protected_pdf(root, source):
    return _project_path(root, STORE / _identity(source) / 'source.pdf')


def manifest_pdf_path(root, source):
    """Resolve the pinned PDF for reading, preferring an existing protected copy.

    Unstaged manifests retain their declared legacy paths. The caller checks the
    PDF digest, including when opening a protected copy.
    """
    root = Path(root).resolve()
    path = _protected_pdf(root, source)
    if path.parent.exists():
        if (not path.parent.is_dir() or path.parent.stat().st_mode & 0o222
                or not path.is_file() or path.stat().st_mode & 0o222):
            raise ValueError(f'{source["id"]}: protected PDF copy unavailable or writable: {path}')
        return path
    local = source.get('local_path')
    if not isinstance(local, str) or not local:
        raise ValueError(f'{source["id"]}: PDF path is missing from the manifest')
    path = (root / local).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f'{source["id"]}: declared PDF is missing or outside the project')
    return path


def _manifest_source(root, manifest, manifest_sha256, source_id):
    path = _project_path(root, manifest)
    if not path.is_relative_to(root / 'data/bundles') and path.parent != root / 'data/manifests':
        raise ValueError('Use a candidate manifest in data/bundles or a registry in data/manifests')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest_sha256:
        raise ValueError('Manifest SHA-256 mismatch')
    decoded = json.loads(raw)
    sources = decoded if isinstance(decoded, list) else decoded.get('sources') if isinstance(decoded, dict) else None
    if not isinstance(sources, list) or any(not isinstance(source, dict) for source in sources):
        raise ValueError('Manifest does not contain a list of sources')
    matches = [source for source in sources if source.get('id') == source_id]
    stages = matches[0].get('stages') if len(matches) == 1 else None
    if not isinstance(stages, list) or 'EM' not in stages:
        raise ValueError(f'{source_id}: expected one EM source in the manifest')
    source = matches[0]
    _identity(source)
    if 'bytes' in source and (type(source['bytes']) is not int or source['bytes'] < 1):
        raise ValueError(f'{source_id}: invalid PDF size in the manifest')
    local = source.get('local_path')
    if not isinstance(local, str) or Path(local).suffix.lower() != '.pdf':
        raise ValueError(f'{source_id}: a local PDF must be declared in the manifest')
    _project_path(root, local)
    return path, source


def _copy_verified(origin, destination, expected, expected_size=None, readonly=False):
    digest = hashlib.sha256()
    total = 0
    with origin.open('rb') as source:
        if source.read(5) != b'%PDF-':
            raise ValueError(f'Expected a PDF: {origin}')
        source.seek(0)
        with destination.open('xb') as copy:
            for block in iter(lambda: source.read(BLOCK_SIZE), b''):
                digest.update(block)
                total += len(block)
                copy.write(block)
            observed = digest.hexdigest()
            if observed != expected or (expected_size is not None and total != expected_size):
                raise ValueError(f'PDF identity mismatch for {origin}. Expected {expected}, observed {observed}')
            if readonly:
                os.fchmod(copy.fileno(), 0o444)
            copy.flush()
            os.fsync(copy.fileno())


def _seal_pdf(root, source, origin, protected):
    if not protected.parent.exists():
        protected.parent.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix='.staging-', dir=protected.parent.parent))
        try:
            _copy_verified(origin, staging / protected.name, source['sha256'], source.get('bytes'), readonly=True)
            staging.chmod(0o555)
            try:
                staging.rename(protected.parent)
            except OSError as error:
                if error.errno not in (errno.EEXIST, errno.ENOTEMPTY):
                    raise
        finally:
            if staging.is_dir():
                staging.chmod(0o700)
                shutil.rmtree(staging)
    return manifest_pdf_path(root, source)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _write_record(path, value, *, create=False):
    target = path if create else path.with_suffix('.tmp')
    with target.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    if not create:
        target.replace(path)


def prepare_work_pdf(root, manifest, manifest_sha256, source_id, job_id, *, purpose='review', recovered_copy=None):
    """Register a task and return a writable, independently copied PDF and its source."""
    root = Path(root).resolve()
    if not JOB_ID.fullmatch(job_id) or purpose not in ('review', 'ocr'):
        raise ValueError('Invalid source workspace job ID or purpose')
    manifest_path, source = _manifest_source(root, manifest, manifest_sha256, source_id)
    protected = _protected_pdf(root, source)
    if protected.parent.exists() and recovered_copy is not None:
        raise ValueError('The protected version already exists; use its regular work-copy route')
    origin = (_project_path(root, recovered_copy) if recovered_copy is not None
              else manifest_pdf_path(root, source))
    if not origin.is_file():
        raise ValueError(f'{source_id}: declared PDF is unavailable at {origin}')
    job = _project_path(root, Path('var/jobs') / job_id)
    work_pdf = job / 'source-work.pdf'
    job.parent.mkdir(parents=True, exist_ok=True)
    job.mkdir(mode=0o700)
    ledger_path = job / 'retention.json'
    ledger = {
        'schema': 'curriculos/source-pdf-work/1', 'run_id': job_id, 'owner': os.getuid(),
        'purpose': purpose, 'started_at': _now(), 'state': 'running',
        'manifest': str(manifest_path.relative_to(root)), 'manifest_sha256': manifest_sha256,
        'source_id': source_id, 'source_sha256': source['sha256'],
        'declared_pdf': source['local_path'], 'input_pdf': str(origin.relative_to(root)),
        'protected_pdf': str(protected.relative_to(root)), 'work_pdf': str(work_pdf.relative_to(root)),
        'pdf_peak_additional_bytes': origin.stat().st_size * (1 if origin == protected else 2),
    }
    _write_record(ledger_path, ledger, create=True)
    try:
        protected = _seal_pdf(root, source, origin, protected)
        _copy_verified(protected, work_pdf, source['sha256'], source.get('bytes'))
    except Exception as error:
        ledger.update(state='failed', finished_at=_now(), error=str(error),
                      retention='retain partial work file for diagnosis; protected versions are immutable')
        _write_record(ledger_path, ledger)
        raise
    ledger.update(state='work_copy_ready', finished_at=_now(),
                  retention='preserve protected PDF; review work file at end of job')
    _write_record(ledger_path, ledger)
    return work_pdf, source


def run_ocr(work_pdf, source, pages):
    import pymupdf
    from ocr import ocr_page

    # The OCR cache is keyed by canonical source hash. Use an in-memory snapshot
    # of the newly created working copy so a later edit cannot pollute that cache.
    data = work_pdf.read_bytes()
    if hashlib.sha256(data).hexdigest() != source['sha256']:
        raise ValueError('OCR work copy no longer matches the manifest PDF')
    with pymupdf.open(stream=data, filetype='pdf') as pdf:
        if not pages or any(page < 1 or page > len(pdf) for page in pages):
            raise ValueError(f'Choose physical PDF pages between 1 and {len(pdf)}')
        output = work_pdf.with_name('ocr.jsonl')
        with output.open('x', encoding='utf-8') as stream:
            for number in sorted(set(pages)):
                json.dump(ocr_page(pdf[number - 1], source, number), stream, ensure_ascii=False)
                stream.write('\n')
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('purpose', choices=('review', 'ocr'))
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--manifest-sha256', required=True)
    parser.add_argument('--source', required=True)
    parser.add_argument('--job-id', required=True)
    parser.add_argument('--recovered-copy', type=Path,
                        help='Explicit recovery copy, accepted only if the bytes match the manifest exactly')
    parser.add_argument('--page', type=int, action='append', help='Physical PDF page for OCR, repeat as needed')
    args = parser.parse_args()
    if (args.purpose == 'ocr') != bool(args.page) or any(page < 1 for page in args.page or []):
        parser.error('OCR requires positive --page values; review does not take pages')
    try:
        work_pdf, source = prepare_work_pdf(ROOT, args.manifest, args.manifest_sha256, args.source,
                                           args.job_id, purpose=args.purpose, recovered_copy=args.recovered_copy)
        result = {'source_id': source['id'], 'source_sha256': source['sha256'], 'work_pdf': str(work_pdf)}
        if args.purpose == 'ocr':
            ledger_path = work_pdf.with_name('retention.json')
            ledger = json.loads(ledger_path.read_text())
            ledger.update(state='running_ocr', pages=sorted(set(args.page)),
                          ocr_output=str(work_pdf.with_name('ocr.jsonl').relative_to(ROOT)))
            _write_record(ledger_path, ledger)
            try:
                result['ocr'] = str(run_ocr(work_pdf, source, args.page))
            except Exception as error:
                ledger.update(state='failed', finished_at=_now(), error=str(error))
                _write_record(ledger_path, ledger)
                raise
            ledger.update(state='ocr_complete', finished_at=_now())
            _write_record(ledger_path, ledger)
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f'{error}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
