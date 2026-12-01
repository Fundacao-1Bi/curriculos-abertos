"""Experimental receipt writer using an already admitted ReceiptClaim.

This is deliberately not a CLI or an ingestion entry point. It cannot acquire
its own lease, advertise a publication, resume a failed write, or replace any
existing artifact. The caller must own the QA lease and must retain/reconcile
all resources after any exception. Full executor/watchdog integration remains
required before use on real data.
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import io
import json
import re
from pathlib import Path

import distribution
from receipt_resource_plan import plan_receipt_resources
from receipt_producer_fingerprint import guarded_producer_fingerprint


def write_claimed_receipt(claim, metadata, items, relations):
    """Write a fixed receipt through a matching pre-journaled claim.

    The production serializer, relation scope and chunk limits are shared with
    distribution. Each output is an exclusive write controlled by the claim;
    no existing manifest, shard or checksum is reused or overwritten.
    """
    version=metadata.get('schema_version')
    if not isinstance(version,str) or not re.fullmatch(r'\d+\.\d+\.\d+',version) or metadata.get('schema_path')!=f'data/schema/{version}.json':
        raise ValueError('Invalid schema version/path')
    schema_path=claim.root / metadata['schema_path']
    if metadata.get('guarded_receipt_producer') != guarded_producer_fingerprint(schema_path):
        raise ValueError('Guarded receipt producer fingerprint mismatch')
    plan = plan_receipt_resources(metadata, items, relations)
    if claim.plan != plan:
        raise ValueError('Claimed resource plan differs from writer inputs')
    input_metadata, input_items, input_relations = metadata, items, relations
    metadata, items, relations = copy.deepcopy(metadata), copy.deepcopy(items), copy.deepcopy(relations)
    if plan_receipt_resources(metadata, items, relations) != plan:
        raise ValueError('Receipt inputs changed while being snapshotted')
    scoped = distribution.scoped_receipt_relations(relations, items, set(metadata['target_source_ids']))
    identity_metadata = {key: value for key, value in metadata.items() if key not in ('id', 'created_at')}
    publication, identity_payload = distribution.identity(identity_metadata, items, scoped)
    if publication != plan['publication']:
        raise ValueError('Receipt identity changed before write')
    rows = []
    remaining = iter(plan['shards'])
    for kind, records in (('items', items), ('relations', scoped)):
        index = 0
        while index < len(records):
            spec = next(remaining)
            if spec['kind'] != kind:
                raise ValueError('Receipt shard order differs from plan')
            subset = records[index:index + spec['records']]
            decoded_hash = hashlib.sha256()
            decoded_bytes = 0
            output = io.BytesIO()
            with gzip.GzipFile(filename='', mode='wb', fileobj=output, mtime=0, compresslevel=6) as zipped:
                for record in subset:
                    line = distribution.canonical(record) + b'\n'
                    decoded_hash.update(line)
                    decoded_bytes += len(line)
                    zipped.write(line)
            if decoded_bytes != spec['decoded_bytes']:
                raise ValueError('Receipt records changed after planning')
            data = output.getvalue()
            digest = hashlib.sha256(data).hexdigest()
            claim.create(spec['path'], data)
            claim.create(spec['checksum_path'], f"{digest}  {Path(spec['path']).name}\n".encode())
            rows.append({'kind': kind, 'path': spec['path'], 'sha256': digest, 'bytes': len(data),
                         'decoded_sha256': decoded_hash.hexdigest(), 'decoded_bytes': decoded_bytes,
                         'records': len(subset)})
            index += len(subset)
    if next(remaining, None) is not None:
        raise ValueError('Receipt plan contains unwritten shards')
    # A mutation with the same decoded length is detected before publication.
    if plan_receipt_resources(input_metadata, input_items, input_relations) != plan:
        raise ValueError('Receipt inputs changed during write')
    manifest = {**metadata, 'format': distribution.FORMAT, 'id': publication,
                'item_count': len(items), 'source_count': len(metadata['sources']),
                'relation_count': len(scoped), 'parts': rows,
                'content_identity': {'algorithm': 'sha256-of-canonical-metadata-and-jsonl-collection-digests',
                    'sha256': hashlib.sha256(distribution.canonical(identity_payload)).hexdigest(),
                    'items_jsonl_sha256': identity_payload['items_jsonl_sha256'],
                    'relations_jsonl_sha256': identity_payload['relations_jsonl_sha256']}}
    if metadata.get('guarded_receipt_producer') != guarded_producer_fingerprint(schema_path):
        raise ValueError('Guarded receipt producer changed before commit')
    data = distribution.canonical(manifest)
    digest = hashlib.sha256(data).hexdigest()
    claim.create(plan['manifest_temporary_path'], data)
    claim.create(plan['manifest_checksum_path'], f"{digest}  {Path(plan['manifest_path']).name}\n".encode())
    claim.commit_manifest()
    return manifest, digest
