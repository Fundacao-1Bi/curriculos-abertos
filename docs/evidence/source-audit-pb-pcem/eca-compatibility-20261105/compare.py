#!/usr/bin/env python3
"""Read-only comparison of a PB receipt with an immutable global ECA snapshot.

No receipt is rebased or published. Shards and collection streams are verified
against the manifest before their parsed records contribute to the report.
"""
import collections
import datetime
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
RECEIPT = ROOT / 'data/bundles/ca-ce95aa72db0a5084067e.manifest.json'
BASE = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
OUTPUT = Path(__file__).with_name('report.json')
PINS = {RECEIPT: '229be16dd485dcc7a673af08b0c16eac8a26578be9a8dbf55227fc79f75dc833', BASE: 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'}
TARGET = 'pb-pcem'


def digest_path(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def record_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


def load_manifest(path):
    if digest_path(path) != PINS[path]:
        raise ValueError('Unexpected manifest SHA: ' + str(path))
    checksum = path.with_suffix(path.suffix + '.sha256').read_text().split()[0]
    if checksum != PINS[path]:
        raise ValueError('Manifest checksum sidecar mismatch: ' + str(path))
    return json.loads(path.read_bytes())


def stream(manifest, callback):
    hashes = {kind: hashlib.sha256() for kind in ('items', 'relations')}
    for part in manifest['parts']:
        kind = part['kind']
        if kind not in hashes:
            raise ValueError('Unknown shard kind')
        path = (ROOT / part['path']).resolve()
        if not path.is_relative_to((ROOT / 'data/bundles').resolve()):
            raise ValueError('Shard path outside bundle directory')
        if digest_path(path) != part['sha256'] or path.stat().st_size != part['bytes']:
            raise ValueError('Compressed shard mismatch: ' + str(path))
        h = hashlib.sha256(); count = total = 0
        with gzip.open(path, 'rb') as f:
            for line in f:
                h.update(line); hashes[kind].update(line); total += len(line); count += 1
                callback(kind, json.loads(line))
        if (h.hexdigest() != part['decoded_sha256'] or total != part['decoded_bytes']
                or count != part['records']):
            raise ValueError('Decoded shard mismatch: ' + str(path))
    for kind, h in hashes.items():
        if h.hexdigest() != manifest['content_identity'][kind + '_jsonl_sha256']:
            raise ValueError('Collection hash mismatch: ' + kind)


def main():
    if OUTPUT.exists():
        raise RuntimeError('Report already exists; preserve immutable evidence')
    old, base = load_manifest(RECEIPT), load_manifest(BASE)
    contexts = set(old['context_source_ids'])
    if old['target_source_ids'] != [TARGET] or old['publication_kind'] != 'source_update_receipt':
        raise ValueError('Unexpected receipt scope')
    old_sources = {s['id']: s for s in old['sources']}
    base_sources = {s['id']: s for s in base['sources']}
    old_items = {}; base_context = {}; target_items = {}; relation_payload = {}
    duplicate_old_ids = []; all_target_relations = []

    def receipt_record(kind, record):
        if kind == 'items':
            item_id = record['id']
            if item_id in old_items:
                duplicate_old_ids.append(item_id)
            old_items[item_id] = record
            if record['source_id'] == TARGET:
                target_items[item_id] = record
        else:
            relation_payload[record['id']] = record
            all_target_relations.append(record)
    stream(old, receipt_record)
    target_ids = set(target_items)
    targets_parents = {x['parent_id'] for x in target_items.values() if x.get('parent_id')}
    relation_refs = {m['item_id'] for relation in all_target_relations for m in relation['members']}
    required_ids = target_ids | targets_parents | relation_refs
    eca_found = {}; base_target_ids = set(); eca_relation_ids = {}; duplicated_base_ids = []
    context_stats = collections.Counter(); base_target_parent_cross = []

    def base_record(kind, record):
        if kind == 'items':
            item_id = record['id']; source_id = record['source_id']
            if source_id in contexts:
                if item_id in base_context:
                    duplicated_base_ids.append(item_id)
                base_context[item_id] = record_hash(record); context_stats[source_id] += 1
            if source_id == TARGET:
                base_target_ids.add(item_id)
            if item_id in required_ids:
                if item_id in eca_found:
                    duplicated_base_ids.append(item_id)
                eca_found[item_id] = {'source_id': source_id, 'sha256': record_hash(record)}
        elif record['id'] in relation_payload:
            eca_relation_ids[record['id']] = record_hash(record)
    stream(base, base_record)
    old_context = {item_id: record_hash(item) for item_id, item in old_items.items()
                   if item['source_id'] in contexts}
    old_context_ids = set(old_context); base_context_ids = set(base_context)
    common = old_context_ids & base_context_ids
    mismatches = sorted(item_id for item_id in common if old_context[item_id] != base_context[item_id])
    old_target_collisions = sorted(target_ids & set(eca_found))
    foreign_collisions = [item_id for item_id in old_target_collisions if eca_found[item_id]['source_id'] != TARGET]
    target_divergent = [item_id for item_id in old_target_collisions
                        if eca_found[item_id]['sha256'] != record_hash(target_items[item_id])]
    effective_ids = target_ids | (set(eca_found) - base_target_ids)
    dangling_parents = sorted(targets_parents - effective_ids)
    dangling_relation_members = sorted(relation_refs - effective_ids)
    foreign_parent_ids = sorted(parent for parent in targets_parents if parent not in target_ids)
    report = {
        'generated_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'actor_type': 'automated', 'scope': 'read-only source-level compatibility; no rebase or publication',
        'base': {'id': base['id'], 'path': str(BASE.relative_to(ROOT)), 'sha256': PINS[BASE]},
        'receipt': {'id': old['id'], 'path': str(RECEIPT.relative_to(ROOT)), 'sha256': PINS[RECEIPT],
                    'base_publication': old['base_publication'], 'base_publication_sha256': old['base_publication_sha256'],
                    'base_artifact_sha256': old['base_artifact_sha256']},
        'shard_verification': {'receipt_parts': len(old['parts']), 'base_parts': len(base['parts']),
                               'compressed_decoded_and_collection_sha256': 'passed'},
        'context_sources': {'ids': sorted(contexts),
            'source_metadata_equal': all(old_sources.get(s) == base_sources.get(s) for s in contexts),
            'receipt_items': len(old_context_ids), 'base_items': len(base_context_ids),
            'base_counts_by_source': dict(context_stats),
            'receipt_only_count': len(old_context_ids - base_context_ids),
            'base_only_count': len(base_context_ids - old_context_ids),
            'payload_mismatch_count': len(mismatches),
            'receipt_only_sample': sorted(old_context_ids - base_context_ids)[:20],
            'base_only_sample': sorted(base_context_ids - old_context_ids)[:20],
            'payload_mismatch_sample': mismatches[:20]},
        'target': {'source_id': TARGET, 'receipt_item_count': len(target_ids),
                   'existing_base_target_item_count': len(base_target_ids),
                   'id_collisions': len(old_target_collisions), 'foreign_source_collisions': len(foreign_collisions),
                   'same_id_changed_payload': len(target_divergent),
                   'collision_sample': old_target_collisions[:20],
                   'foreign_source_collision_sample': foreign_collisions[:20],
                   'parent_ids_outside_target_count': len(foreign_parent_ids),
                   'parent_ids_outside_target_sample': foreign_parent_ids[:20],
                   'unresolved_parent_count_in_replacement': len(dangling_parents),
                   'unresolved_parent_sample': dangling_parents[:20]},
        'relations': {'receipt_count': len(all_target_relations),
                      'id_collision_count': len(eca_relation_ids),
                      'id_collision_changed_payload_count': sum(eca_relation_ids[k] != record_hash(relation_payload[k]) for k in eca_relation_ids),
                      'unresolved_member_count_in_replacement': len(dangling_relation_members),
                      'unresolved_member_sample': dangling_relation_members[:20]},
        'duplicate_ids': {'receipt': len(duplicate_old_ids), 'observed_base': len(duplicated_base_ids)},
        'limits': ['This comparison does not rebase pins or establish runtime compatibility, semantic fidelity, documentary census, source applicability, or source and national acceptance.',
                   'Base relation dependencies on replaced target items and full off-target preservation must be independently checked before composition.',
                   'Identity digests compare parsed JSON records in a shared canonical form; original compressed and decoded bytes and collection hashes are independently verified.']}
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'report': str(OUTPUT.relative_to(ROOT)), 'sha256': digest_path(OUTPUT),
                      'bytes': OUTPUT.stat().st_size, 'context': report['context_sources'],
                      'target': report['target'], 'relations': report['relations']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
