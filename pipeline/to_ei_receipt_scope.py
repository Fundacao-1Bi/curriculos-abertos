"""Build the existing-relation scope for a reviewed source-update receipt.

Pure in-memory preparation; it does not create a receipt, acquire a lease or
write an artifact. The caller must use the guarded executor/writer and create
valid source-update metadata, samples, coverage and reconciliation separately.
"""
from __future__ import annotations
import copy
import gzip
import hashlib
import io
import json
from pathlib import Path
from to_ei_delta_apply import apply_source, BASE, BASE_SHA, SOURCE

DELTA_SHA = '97db4be22c1a8d61c966df11a2dea4b0a19e3a3a9a22bf0dee7b804776e3b512'
EVIDENCE_SHA = '0b29314bc05a837820c283aff34bd69aa8a8f4e38c8ab875a9c522a9a5a5d732'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare_scope(manifest_bytes, part_reader, delta_bytes, evidence_bytes, *,
                  expected_manifest_sha, expected_base, target_source, transform):
    """Read authenticated base shards and preserve all affected relations.

    `part_reader` must return the exact compressed bytes for a manifest path.
    Hashes and lengths of compressed and decoded content are checked here. The
    passed manifest hash is an external trust anchor, never derived internally.
    An affected relation without a target member cannot be represented by the
    existing ingestion contract and is rejected rather than silently dropped.
    The target receipt may only contain target and national-context items.
    """
    if sha(manifest_bytes) != expected_manifest_sha:
        raise ValueError('base manifest hash mismatch')
    manifest = json.loads(manifest_bytes)
    if manifest.get('format') != 'curriculos-abertos/sharded-v1' or manifest.get('id') != expected_base:
        raise ValueError('base identity mismatch')
    sources = manifest.get('sources')
    if not isinstance(sources, list): raise ValueError('missing source inventory')
    by_source = {}
    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get('id'), str) or source['id'] in by_source:
            raise ValueError('invalid source inventory')
        by_source[source['id']] = source
    if target_source not in by_source or by_source[target_source].get('uf') == 'BR':
        raise ValueError('invalid target source')
    context_ids = {key for key, value in by_source.items() if value.get('uf') == 'BR'}
    if not context_ids: raise ValueError('national context missing')
    item_source = {}; selected = []; affected = []; relation_ids = set()
    totals = {'items': 0, 'relations': 0}; hashes = {k: hashlib.sha256() for k in totals}
    parts = manifest.get('parts')
    if not isinstance(parts, list) or not parts: raise ValueError('missing parts')
    paths = set()
    for kind in ('items', 'relations'):
        for part in parts:
            if part.get('kind') != kind: continue
            path = part.get('path')
            if not isinstance(path, str) or path in paths: raise ValueError('duplicate or invalid part')
            paths.add(path)
            compressed = part_reader(path)
            if len(compressed) != part.get('bytes') or sha(compressed) != part.get('sha256'):
                raise ValueError('compressed shard mismatch')
            digest = hashlib.sha256(); size = count = 0
            with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
                for line in stream:
                    if not line.endswith(b'\n') or len(line) > 8*1024*1024:
                        raise ValueError('invalid JSONL record')
                    digest.update(line); hashes[kind].update(line); size += len(line); count += 1
                    row = json.loads(line)
                    if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not row['id']:
                        raise ValueError('invalid record identity')
                    if kind == 'items':
                        sid = row.get('source_id')
                        if sid not in by_source or row['id'] in item_source: raise ValueError('duplicate item or missing source')
                        item_source[row['id']] = sid
                        if sid in context_ids or sid == target_source: selected.append(row)
                    else:
                        if row['id'] in relation_ids: raise ValueError('duplicate relation')
                        relation_ids.add(row['id'])
                        members, evidence = row.get('members'), row.get('evidence')
                        if not isinstance(members,list) or not members or not isinstance(evidence,list): raise ValueError('invalid relation')
                        member_ids = [m.get('item_id') if isinstance(m,dict) else None for m in members]
                        if any(mid not in item_source for mid in member_ids): raise ValueError('dangling relation member')
                        target_member = any(item_source[mid] == target_source for mid in member_ids)
                        target_evidence = any(isinstance(e,dict) and e.get('source_id') == target_source for e in evidence)
                        if target_member or target_evidence:
                            if not target_member: raise ValueError('target-evidence-only relation cannot be represented')
                            if any(item_source[mid] not in context_ids | {target_source} for mid in member_ids):
                                raise ValueError('cross-source relation cannot be represented')
                            affected.append(row)
            if (digest.hexdigest() != part.get('decoded_sha256') or size != part.get('decoded_bytes')
                    or count != part.get('records')): raise ValueError('decoded shard mismatch')
            totals[kind] += count
    if len(paths) != len(parts): raise ValueError('unknown or missing shard kind')
    identity = manifest.get('content_identity', {})
    for kind in totals:
        if totals[kind] != manifest.get('item_count' if kind == 'items' else 'relation_count'):
            raise ValueError('collection count mismatch')
        if hashes[kind].hexdigest() != identity.get(kind + '_jsonl_sha256'):
            raise ValueError('collection digest mismatch')
    target = [item for item in selected if item['source_id'] == target_source]
    context = [item for item in selected if item['source_id'] in context_ids]
    if not context: raise ValueError('national context items missing')
    if not target: raise ValueError('target items missing')
    # Keep the original set before calling a transformation: a mutating
    # callback must not be able to alter both sides of the comparison.
    target_ids = {i['id'] for i in target}
    changed = transform(copy.deepcopy(target), json.loads(delta_bytes), json.loads(evidence_bytes))
    if (not isinstance(changed, list) or len(changed) != len(target)
            or any(not isinstance(i,dict) or i.get('source_id') != target_source
                   or not isinstance(i.get('id'),str) for i in changed)
            or {i['id'] for i in changed} != target_ids):
        raise ValueError('transform changed target identity')
    selected_ids = target_ids | {i['id'] for i in context}
    if any(member['item_id'] not in selected_ids for relation in affected for member in relation['members']):
        raise ValueError('receipt relation member missing')
    return {'sources': copy.deepcopy([s for s in sources if s['id'] in context_ids | {target_source}]),
            'context_source_ids': sorted(context_ids), 'target_source_ids': [target_source],
            'items': copy.deepcopy(context + changed), 'relations': copy.deepcopy(affected),
            'base_manifest_sha256': expected_manifest_sha,
            'preservation': {'target_item_count': len(target), 'context_item_count': len(context),
                             'affected_relation_count': len(affected), 'base_item_count': totals['items'],
                             'base_relation_count': totals['relations'], 'method': 'exact-base-relations'}}


def prepare_reviewed_to(root: Path):
    """Use only the reviewed immutable ECA, delta and documentary evidence."""
    root = root.resolve()
    manifest = root/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
    delta = (root/'var/jobs/to-ei-stage-extract-20261105/to-ei-source-delta.json').read_bytes()
    evidence = (root/'docs/evidence/source-audit-to/progressive-core-20261105/soft-hyphen-delta-candidate.json').read_bytes()
    if sha(delta) != DELTA_SHA or sha(evidence) != EVIDENCE_SHA: raise ValueError('reviewed inputs changed')
    def read_part(path):
        candidate = (root/path).resolve()
        if not candidate.is_relative_to(root/'data/bundles'): raise ValueError('unsafe shard path')
        return candidate.read_bytes()
    return prepare_scope(manifest.read_bytes(), read_part, delta, evidence,
                         expected_manifest_sha=BASE_SHA, expected_base=BASE,
                         target_source=SOURCE, transform=apply_source)
