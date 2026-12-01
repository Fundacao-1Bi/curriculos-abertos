#!/usr/bin/env python3
"""Verify the 162 MS postpositions against a pinned shard; write nothing."""
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from ms_ei_position_update import apply_position_delta
from ms_ei_receipt_scope import (BASE_PATH, BASE, BASE_SHA, DELTA_PATH, DELTA_SHA,
    BINDING_PATH, BINDING_SHA, SOURCE, PDF_SHA, normalize_reviewed_age_groups,
    bind_sample_drafts)
from validate_artifact import validators

ROOT = Path(__file__).resolve().parents[4]

def sha(value):
    return hashlib.sha256(value).hexdigest()

def main():
    manifest_bytes = (ROOT / BASE_PATH).read_bytes()
    delta_bytes = (ROOT / DELTA_PATH).read_bytes()
    binding_bytes = (ROOT / BINDING_PATH).read_bytes()
    if (sha(manifest_bytes), sha(delta_bytes), sha(binding_bytes)) != (BASE_SHA, DELTA_SHA, BINDING_SHA):
        raise ValueError('pinned input changed')
    manifest = json.loads(manifest_bytes)
    parts = [p for p in manifest['parts'] if p['kind'] == 'items' and p['path'].endswith('/items-00029.jsonl.gz')]
    if len(parts) != 1:
        raise ValueError('ambiguous part')
    part = parts[0]; compressed = (ROOT / part['path']).read_bytes(); decoded = gzip.decompress(compressed)
    if (sha(compressed) != part['sha256'] or sha(decoded) != part['decoded_sha256']
            or len(compressed) != part['bytes'] or len(decoded) != part['decoded_bytes']):
        raise ValueError('part integrity mismatch')
    rows = [json.loads(line) for line in decoded.splitlines()]
    if len(rows) != part['records']:
        raise ValueError('part count mismatch')
    schema_path = ROOT / manifest['schema_path']
    if sha(schema_path.read_bytes()) != manifest['schema_sha256']:
        raise ValueError('schema hash mismatch')
    target = [item for item in rows if item.get('source_id') == SOURCE]
    updated = apply_position_delta(target, delta_bytes, expected_sha256=DELTA_SHA,
                                   base_id=BASE, base_sha256=BASE_SHA)
    normalized = normalize_reviewed_age_groups(updated, json.loads(delta_bytes))
    indexes = {item['id']: item for item in normalized}
    patches = json.loads(delta_bytes)['patch']
    validator = validators(ROOT, manifest['schema_version'])['Learning']
    for patch in patches:
        validator.validate(indexes[patch['item_id']])
    sources = [s for s in manifest['sources'] if s['id'] == SOURCE]
    if len(sources) != 1 or sources[0]['sha256'] != PDF_SHA:
        raise ValueError('source identity mismatch')
    drafts = bind_sample_drafts(json.loads(binding_bytes), normalized, sources[0],
        expected_source=SOURCE, expected_base=BASE, expected_base_sha=BASE_SHA)
    return {'source_items': len(target), 'validated_postimages': len(patches), 'sample_drafts': len(drafts),
        'age_counts': dict(sorted(Counter(indexes[p['item_id']]['positions'][0]['age_group'] for p in patches).items())),
        'shard_sha256': sha(compressed), 'decoded_sha256': sha(decoded), 'manifest_sha256': sha(manifest_bytes),
        'delta_sha256': sha(delta_bytes), 'binding_sha256': sha(binding_bytes),
        'schema_sha256': sha(schema_path.read_bytes()), 'script_sha256': sha(Path(__file__).read_bytes()),
        'scope_sha256': sha((ROOT / 'pipeline/ms_ei_receipt_scope.py').read_bytes()),
        'no_receipt_created': True,
        'limitations': ['No global uniqueness, relations, successor, review acceptance or PostgreSQL filter execution.',
                        'Samples remain unaccepted drafts; month bounds were not inferred.']}

if __name__ == '__main__':
    print(json.dumps(main(), ensure_ascii=False, indent=2, sort_keys=True))
