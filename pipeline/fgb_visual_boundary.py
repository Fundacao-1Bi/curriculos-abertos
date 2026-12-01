"""Pinned, independently reviewed image excerpts for FGB boundary evidence.

This contract proves only the named documentary heading/paragraph in its source
region. It never certifies learning text, curriculum positions, census coverage,
whole-source reconciliation or the truth of a reviewer's documentary judgment.
"""
import hashlib
import json
import math
import struct
from datetime import date
from pathlib import Path

SCOPE = 'documentary_heading_or_boundary_only'
METHOD = 'primary-region-visual-boundary-v1'
PEER_METHOD = 'independent-primary-region-visual-boundary-peer-v1'
RENDER_METHOD = 'pymupdf-rgb-144dpi-v1'


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def attestation_core_sha256(attestation):
    """The peer binds all author decisions without a circular hash reference."""
    return digest(canonical({key: value for key, value in attestation.items() if key != 'peer_review'}))


def _sha(value):
    return (isinstance(value, str) and len(value) == 64
            and all(char in '0123456789abcdef' for char in value))


def _file_hash(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def _path(root, value):
    if not isinstance(value, str) or not value:
        raise ValueError('Missing proof path')
    path = (root / value).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError('Proof path is outside the workspace')
    return path


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate visual boundary proof key')
        result[key] = value
    return result


def _pinned(root, ref, limit=4 * 1024 * 1024):
    if not isinstance(ref, dict) or set(ref) != {'path', 'sha256'} or not _sha(ref['sha256']):
        raise ValueError('Invalid proof reference')
    path = _path(root, ref['path'])
    if path.stat().st_size > limit:
        raise ValueError('Oversized visual boundary proof')
    raw = path.read_bytes()
    if digest(raw) != ref['sha256']:
        raise ValueError('Visual boundary proof hash mismatch')
    return json.loads(raw, object_pairs_hook=_pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid number')))


def _review(value, method):
    for key in ('reviewer', 'reviewed_at', 'rationale', 'excerpt'):
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise ValueError('Missing named textual review')
    if (value.get('scope') != SCOPE or value.get('method') != method
            or value.get('actor_type') not in ('automated', 'human')
            or value.get('verdict') != 'excerpt_matches_region'
            or len(value['rationale'].strip()) < 20
            or date.fromisoformat(value['reviewed_at']).isoformat() != value['reviewed_at']
            or date.fromisoformat(value['reviewed_at']) > date.today()):
        raise ValueError('Unsupported visual boundary review')


def verify_visual_boundary_attestation(root, source, evidence, *, artifact_path=None):
    """Fail closed for an explicit visual proof, including a false/stale peer.

    Hashes reproduce what the reviewers saw; two distinct named decisions are
    still documentary attestations, not algorithmic text recognition.
    """
    try:
        if (not isinstance(source, dict) or not isinstance(evidence, dict)
                or type(evidence.get('page')) is not int or
                not isinstance(evidence.get('excerpt'), str) or not evidence['excerpt'].strip()):
            return False
        root = Path(root).resolve(strict=True)
        proof = _pinned(root, evidence['visual_boundary_attestation'])
        if (not isinstance(proof, dict) or set(proof) != {
                'schema', 'scope', 'method', 'source_id', 'artifact_sha256', 'page', 'bbox',
                'excerpt', 'reviewer', 'actor_type', 'reviewed_at', 'verdict', 'rationale',
                'render', 'peer_review'} or
                proof['schema'] != 'curriculos/fgb-visual-boundary-attestation/1'):
            return False
        _review(proof, METHOD)
        if (proof['source_id'] != source.get('id') or evidence.get('source_id') != source.get('id')
                or not _sha(source.get('sha256')) or proof['artifact_sha256'] != source['sha256']
                or type(proof['page']) is not int or proof['page'] < 1
                or proof['page'] != evidence.get('page')
                or ' '.join(proof['excerpt'].split()) != ' '.join(evidence['excerpt'].split())):
            return False
        artifact = _path(root, str(artifact_path) if artifact_path is not None else source['local_path'])
        if _file_hash(artifact) != source['sha256']:
            return False
        box = proof['bbox']
        if (not isinstance(box, list) or len(box) != 4
                or any(type(number) not in (int, float) or not math.isfinite(number) for number in box)
                or box[0] >= box[2] or box[1] >= box[3]):
            return False
        render = proof['render']
        if (not isinstance(render, dict) or set(render) != {
                'method', 'dpi', 'colorspace', 'alpha', 'width', 'height', 'pixel_sha256', 'path', 'sha256'}
                or render['method'] != RENDER_METHOD or type(render['dpi']) is not int or render['dpi'] != 144
                or render['colorspace'] != 'RGB' or render['alpha'] is not False
                or type(render['width']) is not int or type(render['height']) is not int
                or render['width'] <= 0 or render['height'] <= 0
                or render['width'] * render['height'] > 20_000_000
                or not _sha(render['pixel_sha256']) or not _sha(render['sha256'])):
            return False
        picture = _path(root, render['path'])
        if picture.stat().st_size > 16 * 1024 * 1024 or _file_hash(picture) != render['sha256']:
            return False
        with picture.open('rb') as stream:
            header = stream.read(24)
        if (len(header) != 24 or header[:8] != b'\x89PNG\r\n\x1a\n' or header[12:16] != b'IHDR'
                or struct.unpack('>II', header[16:24]) != (render['width'], render['height'])):
            return False
        import pymupdf
        with pymupdf.open(artifact) as document:
            if proof['page'] > len(document):
                return False
            page = document[proof['page'] - 1]
            rect = page.rect
            if box[0] < rect.x0 or box[1] < rect.y0 or box[2] > rect.x1 or box[3] > rect.y1:
                return False
            expected_rect = (pymupdf.Rect(box) * pymupdf.Matrix(2, 2)).irect
            if (expected_rect.width != render['width'] or expected_rect.height != render['height']
                    or expected_rect.width * expected_rect.height > 20_000_000):
                return False
            pixels = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=pymupdf.Rect(box),
                                     colorspace=pymupdf.csRGB, alpha=False)
        stored = pymupdf.Pixmap(picture)
        if (pixels.width != render['width'] or pixels.height != render['height']
                or digest(pixels.samples) != render['pixel_sha256']
                or stored.width != pixels.width or stored.height != pixels.height
                or stored.n != 3 or stored.alpha or digest(stored.samples) != render['pixel_sha256']):
            return False
        peer = _pinned(root, proof['peer_review'])
        if (not isinstance(peer, dict) or set(peer) != {
                'schema', 'scope', 'method', 'source_id', 'artifact_sha256', 'page',
                'excerpt', 'reviewer', 'actor_type', 'reviewed_at', 'verdict', 'rationale',
                'attestation_core_sha256'} or peer['schema'] != 'curriculos/fgb-visual-boundary-peer/1'):
            return False
        _review(peer, PEER_METHOD)
        return (' '.join(peer['reviewer'].split()).casefold() != ' '.join(proof['reviewer'].split()).casefold()
                and peer['reviewed_at'] >= proof['reviewed_at']
                and peer['source_id'] == proof['source_id']
                and peer['artifact_sha256'] == proof['artifact_sha256']
                and type(peer['page']) is int and peer['page'] == proof['page']
                and peer['excerpt'] == proof['excerpt']
                and peer['attestation_core_sha256'] == attestation_core_sha256(proof))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, OverflowError):
        return False
