#!/usr/bin/env python3
"""Check the PB source delta against pinned ECA without composing a corpus.

This is a compatibility report only. It neither rebases the historic receipt
nor creates a RAW, candidate, database, or publication.
"""
import collections
import gzip
import hashlib
import json
import os
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'pipeline'))
from json_exact_values import diagnostic_json_bytes, json_values_equal
from pb_eca_integrity import external_parent_ids
BASE = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
RAW = ROOT / 'data/bundles/ca-ce95aa72db0a5084067e.manifest.json'
DELTA = ROOT / 'var/jobs/pb-biology-source-delta-20261105/source-delta.json'
OUTPUT = ROOT / 'var/jobs/pb-biology-eca-portability-v2-20261105/report.json'
PINS = {BASE: 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',
        RAW: '229be16dd485dcc7a673af08b0c16eac8a26578be9a8dbf55227fc79f75dc833',
        DELTA: '35d4b3f5c1c8c494315e9dccff5cbb2deb62332eda3f121eb445d52c4284de98'}
TARGET = 'pb-pcem'

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def stable(value):
    return diagnostic_json_bytes(value)

def load(path):
    if sha(path) != PINS[path]:
        raise ValueError('Pinned input changed: ' + str(path))
    return json.loads(path.read_bytes(), parse_float=Decimal)

def stream(manifest, callback):
    collections_hash = {k: hashlib.sha256() for k in ('items', 'relations')}
    for part in manifest['parts']:
        kind = part['kind']
        if kind not in collections_hash:
            raise ValueError('Unexpected shard kind')
        path = (ROOT / part['path']).resolve()
        if not path.is_relative_to((ROOT / 'data/bundles').resolve()) or not path.is_file():
            raise ValueError('Shard outside bundle storage')
        if path.stat().st_size != part['bytes'] or sha(path) != part['sha256']:
            raise ValueError('Compressed shard mismatch')
        decoded = hashlib.sha256(); count = size = 0
        with gzip.open(path, 'rb') as f:
            for line in f:
                decoded.update(line); collections_hash[kind].update(line)
                count += 1; size += len(line)
                callback(kind, json.loads(line, parse_float=Decimal))
        if (count != part['records'] or size != part['decoded_bytes']
                or decoded.hexdigest() != part['decoded_sha256']):
            raise ValueError('Decoded shard mismatch')
    for kind, digest in collections_hash.items():
        if digest.hexdigest() != manifest['content_identity'][kind + '_jsonl_sha256']:
            raise ValueError('Collection digest mismatch')

base, raw, delta = load(BASE), load(RAW), load(DELTA)
if (base['id'] != 'ca-update-eca79f490623fc39addc954989d5e83f'
        or raw['id'] != 'ca-ce95aa72db0a5084067e'
        or raw['publication_kind'] != 'source_update_receipt'
        or raw['target_source_ids'] != [TARGET]
        or delta['kind'] != 'verified-source-delta-not-receipt'
        or delta['source_id'] != TARGET or delta['historical_receipt_sha256'] != PINS[RAW]):
    raise ValueError('Artifact identities or roles mismatch')
records = delta['records']; drafts = delta['sample_drafts']
patch = {row['id']: row for row in records}
if len(records) != 4 or len(patch) != 4 or len(drafts) != 9:
    raise ValueError('Unexpected delta shape')
if any(s.get('requires_successor_binding') is not True for s in drafts):
    raise ValueError('A sample draft is incorrectly marked as bound')
new_id = 'ca:pb-pcem:section:pb-pcem-fgbx-biologia-linha-025-obj-04'
split_id = 'ca:pb-pcem:section:pb-pcem-fgbx-biologia-linha-025-obj-03'
if new_id not in patch or split_id not in patch:
    raise ValueError('Split identities absent')

contexts = set(raw['context_source_ids']); old_context = {}; base_context = {}
target_ids = set(); raw_relation_members = set(); raw_relation_ids = set(); raw_parent_ids = set()
target_hash = hashlib.sha256(); target_count = 0; raw_duplicates = []
target_seen = set(); raw_items_by_id = {}
def raw_record(kind, row):
    global target_count
    if kind == 'items':
        item_id = row['id']
        if row.get('source_id') in contexts:
            if item_id in old_context: raise ValueError('Duplicate RAW context ID')
            old_context[item_id] = row
        elif row.get('source_id') == TARGET:
            if item_id in target_seen: raw_duplicates.append(item_id)
            target_seen.add(item_id); target_ids.add(item_id)
            if row.get('parent_id'): raw_parent_ids.add(row['parent_id'])
            if item_id in patch: raw_items_by_id[item_id] = row
            replacement = patch.get(item_id, row)
            target_hash.update(stable(replacement) + b'\n'); target_count += 1
            if item_id == split_id:
                target_hash.update(stable(patch[new_id]) + b'\n'); target_count += 1
        else:
            raise ValueError('RAW item outside target/context')
    else:
        if row['id'] in raw_relation_ids: raise ValueError('Duplicate RAW relation ID')
        raw_relation_ids.add(row['id'])
        raw_relation_members.update(m['item_id'] for m in row['members'])
stream(raw, raw_record)
if raw_duplicates or len(target_ids) != 7070 or target_count != 7071 or new_id in target_ids:
    raise ValueError('RAW target count, duplicate or new ID collision')
if set(raw_items_by_id) != set(patch) - {new_id}:
    raise ValueError('Patch preimages not present in historical RAW')
if any(row.get('source_id') != TARGET for row in records):
    raise ValueError('Foreign source in delta')
effective_target = target_ids | {new_id}
# Check projected payloads too: replacements can point to a different parent.
external_parents = external_parent_ids(raw_parent_ids, records, effective_target)
if split_id in raw_relation_members:
    raise ValueError('Split item has a relation requiring review')

base_target = []; collisions = []; base_relation_collisions = []; foreign_parent_refs = []
foreign_evidence_refs = []; eca_all_referenced = set(); base_ids_needed = (raw_relation_members - effective_target) | external_parents
def base_record(kind, row):
    if kind == 'items':
        item_id = row['id']
        if row.get('source_id') in contexts:
            if item_id in base_context: raise ValueError('Duplicate ECA context ID')
            base_context[item_id] = row
        if row.get('source_id') == TARGET: base_target.append(item_id)
        if item_id in effective_target: collisions.append(item_id)
        if item_id in base_ids_needed: eca_all_referenced.add(item_id)
        if row.get('source_id') != TARGET and row.get('parent_id') in effective_target:
            foreign_parent_refs.append(item_id)
        if row.get('source_id') != TARGET and any(isinstance(e, dict) and e.get('source_id') == TARGET
                                                  for e in row.get('evidence', [])):
            foreign_evidence_refs.append(item_id)
    else:
        if row['id'] in raw_relation_ids: base_relation_collisions.append(row['id'])
        if any(m.get('item_id') in effective_target for m in row.get('members', [])):
            raise ValueError('ECA relation already references the PB target')
stream(base, base_record)
if base_target or collisions or base_relation_collisions or foreign_evidence_refs or foreign_parent_refs:
    raise ValueError('ECA already contains target records or explicit dependencies')
if base_ids_needed - eca_all_referenced:
    raise ValueError('A RAW relation member is not in PB or ECA')
if set(old_context) != set(base_context): raise ValueError('National context IDs differ')
# Parse decimal values exactly and distinguish booleans from numbers. This is
# still a local artifact comparison, not a PostgreSQL transaction.
different = [item_id for item_id in old_context if not json_values_equal(old_context[item_id], base_context[item_id])]
if different: raise ValueError('National context payload values differ: ' + str(different[:3]))
raw_sources = {s['id']: s for s in raw['sources']}; base_sources = {s['id']: s for s in base['sources']}
if any(not json_values_equal(raw_sources.get(s), base_sources.get(s)) for s in contexts):
    raise ValueError('National source metadata differs')
if TARGET not in base_sources or base_sources[TARGET].get('uf') != 'PB':
    raise ValueError('Target source missing or moved in ECA')
report = {'status': 'passed_read_only_not_receipt', 'actor_type': 'automated',
          'base': {'id': base['id'], 'sha256': PINS[BASE]}, 'historical_raw': {'id': raw['id'], 'sha256': PINS[RAW], 'base_publication': raw['base_publication']},
          'source_delta_sha256': PINS[DELTA], 'target_source': TARGET,
          'raw_target_items': len(target_ids), 'virtual_target_items': target_count,
          'virtual_target_stream_sha256': target_hash.hexdigest(), 'replacements': len(patch),
          'virtual_target_digest_method': 'typed-json-decimal-scale-preserving-v1; not a publication identity',
          'context_items_value_equal': len(old_context), 'context_source_ids': sorted(contexts),
          'raw_relations_checked': len(raw_relation_ids), 'missing_relation_members': 0,
          'eca_target_items': 0, 'target_id_collisions': 0, 'relation_id_collisions': 0,
          'foreign_item_evidence_references': 0, 'foreign_item_parent_references': 0,
          'missing_parent_and_relation_members': 0, 'unbound_sample_drafts': len(drafts),
          'limits': ['Read-only compatibility against pinned artifacts; this is not a RAW or ECA receipt.',
                     'The previous RAW is pinned to another base; no receipt pins are changed.',
                     'No SQL transaction, current cache validation, publication, source-wide reconciliation or beta acceptance was performed.',
                     'Foreign references are checked only in top-level item evidence, parent IDs and relation members; unrelated duplicate IDs and other dependency fields are not audited.',
                     'Numeric values are compared using exact decimals with booleans distinct; this is not a PostgreSQL JSONB transaction.',
                     'The virtual target digest is not the identity of a materialized or published candidate.']}
encoded = json.dumps(report, ensure_ascii=False, indent=2).encode() + b'\n'
fd = os.open(OUTPUT, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, 'wb') as out:
    out.write(encoded); out.flush(); os.fsync(out.fileno())
print(json.dumps({'report': str(OUTPUT.relative_to(ROOT)), 'sha256': hashlib.sha256(encoded).hexdigest(), 'bytes': len(encoded)}))
