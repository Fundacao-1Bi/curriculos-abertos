"""Pure planning for source-update artifacts; this module does not acquire leases or write files.

The returned paths are an intent, not an allocation or proof of isolation. A
future guarded executor must journal them before calling the writer and must
independently enforce exclusivity, collision safety, capacity and interruption
reconciliation. Do not call the writer on the basis of this plan alone.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import PurePosixPath

import distribution


def _chunks(records):
    chunks = []
    count = size = 0
    for record in records:
        line_size = len(distribution.canonical(record)) + 1
        if line_size > 8 * 1024 * 1024:
            raise ValueError('Single record exceeds bounded writer size')
        if count and (count >= distribution.MAX_RECORDS or size + line_size > distribution.MAX_DECODED):
            chunks.append({'records': count, 'decoded_bytes': size})
            count = size = 0
        count += 1
        size += line_size
    if count:
        chunks.append({'records': count, 'decoded_bytes': size})
    return chunks


def plan_receipt_resources(metadata, items, relations):
    """Compute the current writer's identity and exact prospective paths in memory.

    Only source-update receipts are supported. Inputs must remain unchanged
    between this call and any future guarded write. Shard byte sizes are not
    predicted because gzip compression and the manifest are produced later.
    """
    if not isinstance(metadata, dict) or metadata.get('publication_kind') != 'source_update_receipt':
        raise ValueError('A source-update receipt is required')
    reserved = {'id','format','item_count','source_count','relation_count','parts','content_identity'}
    if reserved.intersection(metadata):
        raise ValueError('Metadata contains writer-owned fields')
    targets = metadata.get('target_source_ids')
    if not isinstance(targets, list) or not targets or any(not isinstance(x, str) or not x for x in targets) or len(set(targets)) != len(targets):
        raise ValueError('Explicit unique source targets are required')
    if not isinstance(items, list) or not isinstance(relations, list):
        raise TypeError('Receipt records must be stable in-memory lists')
    item_ids = [item.get('id') for item in items if isinstance(item, dict)]
    if (len(item_ids) != len(items) or any(not isinstance(x, str) or not x for x in item_ids)
            or len(set(item_ids)) != len(item_ids)
            or any(not isinstance(item.get('source_id'), str) or not item['source_id'] for item in items)):
        raise ValueError('Receipt item identities must be unique and complete')
    item_id_set = set(item_ids)
    relation_ids = set()
    for relation in relations:
        if (not isinstance(relation, dict) or not isinstance(relation.get('id'), str) or not relation['id']
                or relation['id'] in relation_ids or not isinstance(relation.get('members'), list)
                or not relation['members'] or any(not isinstance(member, dict)
                    or member.get('item_id') not in item_id_set for member in relation['members'])):
            raise ValueError('Receipt relation identities and item references must be valid before scoping')
        relation_ids.add(relation['id'])
    scoped = distribution.scoped_receipt_relations(relations, items, set(targets))
    identity_metadata = {key: value for key, value in metadata.items() if key not in ('id', 'created_at')}
    publication, payload = distribution.identity(identity_metadata, items, scoped)
    if not re.fullmatch(r'ca-[a-f0-9]{20}', publication):
        raise ValueError('Unsafe publication identity')
    directory = PurePosixPath('data/bundles') / publication
    manifest = PurePosixPath('data/bundles') / f'{publication}.manifest.json'
    shards = []
    for kind, records in (('items', items), ('relations', scoped)):
        for index, chunk in enumerate(_chunks(records), 1):
            path = directory / f'{kind}-{index:04d}.jsonl.gz'
            shards.append({'kind': kind, 'path': str(path), 'temporary_path': str(path.with_suffix('.gz.tmp')),
                           'checksum_path': str(path.with_suffix('.gz.sha256')), **chunk})
    return {'publication': publication,
            'metadata_sha256': hashlib.sha256(distribution.canonical(metadata)).hexdigest(),
            'identity_payload_sha256': hashlib.sha256(distribution.canonical(payload)).hexdigest(),
            'items_jsonl_sha256': payload['items_jsonl_sha256'],
            'relations_jsonl_sha256': payload['relations_jsonl_sha256'],
            'directory': str(directory), 'manifest_path': str(manifest),
            'manifest_temporary_path': str(manifest.with_suffix('.json.tmp')),
            'manifest_checksum_path': str(manifest.with_suffix('.json.sha256')),
            'target_source_ids': sorted(targets), 'shards': shards,
            'item_count': len(items), 'relation_count': len(scoped),
            'total_decoded_bytes': sum(chunk['decoded_bytes'] for chunk in shards)}
