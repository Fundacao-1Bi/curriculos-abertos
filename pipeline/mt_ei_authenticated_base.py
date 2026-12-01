"""Bounded, read-only MT receipt input collection; not an executor admission.

The caller must supply a trusted immutable manifest pin and use an admitted,
isolated workspace. This module neither launches QA nor emits receipt files.
It authenticates each shard before retaining any selected record; it does not
establish mount ownership, exclude concurrent writers, or validate the PDF.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import stat
from pathlib import Path

from mt_ei_receipt_parts import SOURCE, _base_digest, _delta_digest, assemble

_MAX_MANIFEST = 64 * 1024 * 1024
_MAX_COMPRESSED = 32 * 1024 * 1024
_MAX_DECODED = 20 * 1024 * 1024
_MAX_LINE = 8 * 1024 * 1024
_MAX_PARTS = 1000
_MAX_ITEMS = 300_000
_MAX_RELATIONS = 100_000
_MAX_TOTAL_DECODED = 2 * 1024 * 1024 * 1024
_MAX_SELECTED = 20_000
_MAX_SELECTED_BYTES = 128 * 1024 * 1024
_MAX_ID_BYTES = 512
_BASE_PATH = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
_BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
_PUBLICATION = 'ca-update-eca79f490623fc39addc954989d5e83f'
_DELTA_PATH = 'docs/evidence/source-audit-mt-ei-progressive-20261105/page43-six-items-draft-v2.json'
_DELTA_SHA = '732aa5d2c086f754aec10a4d62a9cb9053cf8042c105b4992b4093165483cc66'


def _read_verified(root: Path, relative: str, expected: str, size: int | None, limit: int) -> bytes:
    if not isinstance(relative, str) or not relative or '\\' in relative:
        raise ValueError('invalid artifact path')
    parts = relative.split('/')
    if any(p in ('', '.', '..') for p in parts):
        raise ValueError('invalid artifact path')
    path = root.joinpath(*parts)
    if path.resolve(strict=True) != path:
        raise ValueError('artifact path aliases another path')
    # Non-blocking avoids hanging on a FIFO swapped in before fstat. For a
    # regular file this flag does not alter the read semantics.
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit or (size is not None and before.st_size != size):
            raise ValueError('artifact size or type mismatch')
        chunks = []
        count = 0
        digest = hashlib.sha256()
        while True:
            data = os.read(fd, min(1024 * 1024, limit + 1 - count))
            if not data:
                break
            count += len(data)
            if count > limit:
                raise ValueError('artifact exceeds bound')
            digest.update(data)
            chunks.append(data)
        after = os.fstat(fd)
        current = os.stat(path, follow_symlinks=False)
        signature = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        if signature(before) != signature(after) or signature(after) != signature(current):
            raise ValueError('artifact changed during read')
        if count != before.st_size or digest.hexdigest() != expected:
            raise ValueError('artifact checksum mismatch')
        return b''.join(chunks)
    finally:
        os.close(fd)


def collect_verified_base(root: Path, manifest_path: str, manifest_sha256: str, publication_id: str, *, target_source: str = SOURCE, target_uf: str = 'MT') -> dict:
    """Collect target items/relations and *all* BR items from a pinned bundle.

    No claim of authorization is implied: manifest_sha256 and publication_id
    must be bound independently by the future QaExecutor admission.
    """
    root = Path(root).resolve(strict=True)
    if not isinstance(target_source, str) or not target_source or not isinstance(target_uf, str) or target_uf in ('', 'BR'):
        raise ValueError('invalid target source or UF')
    if not isinstance(manifest_sha256, str) or len(manifest_sha256) != 64 or any(c not in '0123456789abcdef' for c in manifest_sha256):
        raise ValueError('invalid manifest pin')
    raw = _read_verified(root, manifest_path, manifest_sha256, None, _MAX_MANIFEST)
    manifest = json.loads(raw)
    if manifest.get('format') != 'curriculos-abertos/sharded-v1' or manifest.get('id') != publication_id:
        raise ValueError('publication identity mismatch')
    sources = manifest.get('sources')
    if not isinstance(sources, list) or any(not isinstance(s, dict) or not isinstance(s.get('id'), str) for s in sources):
        raise ValueError('invalid sources')
    source_ids = [s['id'] for s in sources]
    if len(set(source_ids)) != len(source_ids) or source_ids.count(target_source) != 1:
        raise ValueError('source inventory mismatch')
    national_sources = {s['id'] for s in sources if s.get('uf') == 'BR'}
    if not national_sources or next(s for s in sources if s['id'] == target_source).get('uf') != target_uf:
        raise ValueError('target or national sources mismatch')
    parts = manifest.get('parts')
    if not isinstance(parts, list) or not parts or len(parts) > _MAX_PARTS or len({p.get('path') for p in parts if isinstance(p, dict)}) != len(parts):
        raise ValueError('invalid part inventory')
    if (type(manifest.get('item_count')) is not int or not 0 <= manifest['item_count'] <= _MAX_ITEMS
            or type(manifest.get('relation_count')) is not int or not 0 <= manifest['relation_count'] <= _MAX_RELATIONS):
        raise ValueError('publication exceeds record budget')
    if any(not isinstance(p, dict) or type(p.get('decoded_bytes')) is not int or p['decoded_bytes'] < 0 for p in parts):
        raise ValueError('invalid decoded budget')
    if sum(p['decoded_bytes'] for p in parts) > _MAX_TOTAL_DECODED:
        raise ValueError('publication exceeds decoded budget')
    local, national, relations = [], [], []
    item_ids, relation_ids = set(), set()
    selected_bytes = 0
    counts = {'items': 0, 'relations': 0}
    for kind in ('items', 'relations'):
        for part in parts:
            if not isinstance(part, dict) or part.get('kind') not in counts:
                raise ValueError('invalid part kind')
            if part['kind'] != kind:
                continue
            for key, bound in (('bytes', _MAX_COMPRESSED), ('decoded_bytes', _MAX_DECODED), ('records', 5000)):
                if type(part.get(key)) is not int or not 0 <= part[key] <= bound:
                    raise ValueError('part exceeds bound')
            compressed = _read_verified(root, part['path'], part['sha256'], part['bytes'], _MAX_COMPRESSED)
            digest = hashlib.sha256()
            decoded = 0
            number = 0
            with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
                while True:
                    line = stream.readline(_MAX_LINE + 1)
                    if not line:
                        break
                    decoded += len(line)
                    number += 1
                    declared_total = manifest['item_count' if kind == 'items' else 'relation_count']
                    if len(line) > _MAX_LINE or decoded > _MAX_DECODED or number > 5000 or counts[kind] + number > declared_total or not line.endswith(b'\n'):
                        raise ValueError('decoded part exceeds bound')
                    digest.update(line)
                    row = json.loads(line)
                    if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not row['id'] or len(row['id'].encode('utf-8')) > _MAX_ID_BYTES:
                        raise ValueError('invalid record')
                    seen = item_ids if kind == 'items' else relation_ids
                    if row['id'] in seen:
                        raise ValueError('duplicate record identity')
                    seen.add(row['id'])
                    if kind == 'items':
                        if row.get('source_id') == target_source:
                            if row.get('uf') != target_uf: raise ValueError('target UF mismatch')
                            local.append(row)
                            selected_bytes += len(line)
                        elif row.get('source_id') in national_sources:
                            if row.get('uf') != 'BR': raise ValueError('national UF mismatch')
                            national.append(row)
                            selected_bytes += len(line)
                        elif row.get('uf') == 'BR':
                            raise ValueError('national source omitted from inventory')
                        if len(local) > _MAX_SELECTED or len(national) > _MAX_SELECTED:
                            raise ValueError('selected item budget exceeded')
                    else:
                        members = row.get('members')
                        evidence = row.get('evidence')
                        if not isinstance(members, list) or not isinstance(evidence, list):
                            raise ValueError('invalid relation')
                        if any(isinstance(m, dict) and m.get('item_id') in local_ids for m in members) or any(isinstance(e, dict) and e.get('source_id') == target_source for e in evidence):
                            relations.append(row)
                            selected_bytes += len(line)
                        if len(relations) > _MAX_SELECTED:
                            raise ValueError('selected relation budget exceeded')
                    if selected_bytes > _MAX_SELECTED_BYTES:
                        raise ValueError('selected bytes budget exceeded')
            if decoded != part['decoded_bytes'] or number != part['records'] or digest.hexdigest() != part['decoded_sha256']:
                raise ValueError('decoded part integrity mismatch')
            counts[kind] += number
        if kind == 'items':
            local_ids = {item['id'] for item in local}
    if counts['items'] != manifest.get('item_count') or counts['relations'] != manifest.get('relation_count'):
        raise ValueError('publication counts mismatch')
    if {x['source_id'] for x in national} != national_sources:
        raise ValueError('national context incomplete')
    return {'manifest': manifest, 'local': local, 'relations': relations, 'national': national,
            'national_sources': sorted(national_sources), 'base_payload_sha256': _base_digest(local, relations, national),
            'all_item_ids': item_ids, 'all_relation_ids': relation_ids}


def prepare_pinned_parts(root: Path) -> dict:
    """Prepare reviewed MT parts in memory only, from hard-pinned inputs.

    This is not an admission, receipt, or authorization to publish. The draft
    is still pending documentary and hierarchy review, and an executor-bound
    caller must separately guarantee stable mounts, capacity, and provenance.
    """
    root = Path(root).resolve(strict=True)
    delta = json.loads(_read_verified(root, _DELTA_PATH, _DELTA_SHA, None, _MAX_MANIFEST))
    if delta.get('base_manifest_sha256') != _BASE_SHA:
        raise ValueError('delta base differs')
    additions, new_relations = delta.get('additions'), delta.get('national_references')
    if not isinstance(additions, list) or not isinstance(new_relations, list):
        raise ValueError('invalid delta')
    base = collect_verified_base(root, _BASE_PATH, _BASE_SHA, _PUBLICATION)
    if any(not isinstance(x, dict) or x.get('id') in base['all_item_ids'] for x in additions):
        raise ValueError('proposed item collides with base')
    if any(not isinstance(x, dict) or x.get('id') in base['all_relation_ids'] for x in new_relations):
        raise ValueError('proposed relation collides with base')
    return assemble(base['local'], base['relations'], base['national'], additions, new_relations,
                    expected_local_ids=[x['id'] for x in base['local']],
                    expected_relation_ids=[x['id'] for x in base['relations']],
                    expected_national_ids=[x['id'] for x in base['national']],
                    expected_national_sources=base['national_sources'],
                    expected_base_payload_sha256=base['base_payload_sha256'],
                    expected_delta_payload_sha256=_delta_digest(additions, new_relations))
