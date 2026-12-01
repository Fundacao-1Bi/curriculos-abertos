"""Validate explicit, source-specific attestations for third-party landing URLs.

An attestation binds a local authority document and a local source artifact to
an independently reviewed capture. It proves the cited URL occurs on the pinned
authority page; provenance of the captured authority document and remote bytes
remains a documentary review obligation, not a cryptographic assertion.
"""
from __future__ import annotations

import datetime
import hashlib
import html
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlparse


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def official_government_url(value):
    if not isinstance(value, str) or not value.startswith('https://'):
        return False
    try:
        parsed = urlparse(value)
        host = (parsed.hostname or '').lower().rstrip('.')
        return (parsed.scheme == 'https' and not parsed.username and not parsed.password
                and parsed.port in (None, 443) and bool(host)
                and (host in {'gov.br', 'leg.br'} or host.endswith(('.gov.br', '.leg.br'))))
    except ValueError:
        return False


def _safe_file(root, relative):
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        return None
    try:
        candidate = (root / relative).resolve()
        return candidate if candidate.is_relative_to(root) and candidate.is_file() else None
    except (OSError, ValueError, RuntimeError):
        return None


def _page_cites_url(text, url):
    # PDF text may wrap a URL over lines and represent accented URL characters
    # either literally or percent-encoded. No host/path/query is broadened.
    text = unicodedata.normalize('NFC', unquote(text))
    target = unicodedata.normalize('NFC', unquote(url))
    if not target or any(char.isspace() for char in target):
        return False
    pattern = r'\s*'.join(re.escape(char) for char in target)
    return re.search(r'(?<![A-Za-z0-9_~%/?#=&+.-])' + pattern + r'(?![A-Za-z0-9_~%/?#=&+.-])', text) is not None


def verify_official_url_attestation(source, current, root):
    """Fail closed unless the exact source and URL are backed by a pinned PDF.

    ``current`` is the active inventory entry. Publication identity must also
    be checked by the caller. This function does not modify either entry.
    """
    root = Path(root).resolve()
    att = current.get('official_url_attestation')
    if not isinstance(att, dict):
        return False
    if (att.get('source_id') != source.get('id') or current.get('id') != source.get('id')
            or att.get('source_sha256') != source.get('sha256') or not _sha(source.get('sha256'))
            or att.get('official_url') != source.get('official_url')
            or att.get('artifact_url') != source.get('artifact_url')
            or not isinstance(att.get('artifact_url'), str) or not att['artifact_url'].startswith('https://')
            or not isinstance(att.get('reviewer'), str) or not att['reviewer'].strip()
            or not isinstance(att.get('method'), str) or not att['method'].strip()):
        return False
    try:
        datetime.date.fromisoformat(att.get('reviewed_on', ''))
    except (TypeError, ValueError):
        return False
    for url in (source.get('official_url'), source.get('artifact_url')):
        try:
            parsed = urlparse(url)
            if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                    or parsed.port not in (None, 443)):
                return False
        except (TypeError, ValueError):
            return False
    capture = att.get('landing_capture')
    if (not isinstance(capture, dict) or capture.get('url') != source.get('official_url')
            or not _sha(capture.get('sha256'))):
        return False
    capture_path = _safe_file(root, capture.get('local_path'))
    if capture_path is None:
        return False
    evidence = att.get('authority')
    if not isinstance(evidence, dict) or not official_government_url(evidence.get('url')):
        return False
    if not _sha(evidence.get('sha256')) or type(evidence.get('page')) is not int or evidence['page'] < 1:
        return False
    artifact = _safe_file(root, source.get('local_path'))
    authority = _safe_file(root, evidence.get('local_path'))
    if artifact is None or authority is None:
        return False
    try:
        if (_digest(artifact) != source['sha256'] or _digest(authority) != evidence['sha256']
                or capture_path.stat().st_size > 10 * 1024 * 1024
                or _digest(capture_path) != capture['sha256']):
            return False
        landing = html.unescape(capture_path.read_text(encoding='utf-8'))
        if not _page_cites_url(landing, source['artifact_url']):
            return False
        import pymupdf
        with pymupdf.open(authority) as document:
            if evidence['page'] > len(document):
                return False
            return _page_cites_url(document[evidence['page'] - 1].get_text('text'), source['official_url'])
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, UnicodeError):
        return False
