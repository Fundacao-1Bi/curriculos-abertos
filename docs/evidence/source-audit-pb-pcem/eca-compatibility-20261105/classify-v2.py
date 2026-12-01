#!/usr/bin/env python3
"""Classify payload differences between independently hash-verified BR records."""
import collections
import datetime
import hashlib
import json
from pathlib import Path
import compare

OUTPUT = Path(__file__).with_name('context-differences-v2.json')
if OUTPUT.exists():
    raise RuntimeError('Report exists; preserve immutable evidence')
receipt, base = compare.load_manifest(compare.RECEIPT), compare.load_manifest(compare.BASE)
contexts = set(receipt['context_source_ids'])
old = {}; rel_refs = set()

def read_receipt(kind, item):
    if kind == 'items' and item['source_id'] in contexts:
        old[item['id']] = item
    elif kind == 'relations':
        rel_refs.update(m['item_id'] for m in item['members'])

compare.stream(receipt, read_receipt)
diffs = []; matched = set(); field_counts = collections.Counter(); source_counts = collections.Counter()
referenced = []

def read_base(kind, item):
    if kind != 'items' or item.get('id') not in old:
        return
    item_id = item['id']; original = old[item_id]; matched.add(item_id)
    fields = sorted(k for k in original.keys() | item.keys() if (k in original) != (k in item) or (k in original and k in item and compare.record_hash(original[k]) != compare.record_hash(item[k])))
    if fields:
        field_counts.update(fields); source_counts[item['source_id']] += 1
        row = {'id': item_id, 'source_id': item['source_id'], 'fields': fields,
               'used_by_receipt_relation': item_id in rel_refs, 'values': {k: {'receipt': original.get(k), 'base': item.get(k)} for k in fields if k not in {'text', 'evidence', 'positions', 'review_events'}}}
        if item_id in rel_refs:
            referenced.append(row)
        diffs.append(row)

compare.stream(base, read_base)
report = {'generated_at': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'actor_type': 'automated',
          'base_sha256': compare.PINS[compare.BASE], 'receipt_sha256': compare.PINS[compare.RECEIPT],
          'method': 'Per-field exact parsed JSON comparison over all context items; all manifest, compressed, decoded and collection hashes validated.',
          'context_items': len(old), 'matched': len(matched), 'unmatched_receipt_ids': sorted(set(old)-matched),
          'different_items': len(diffs), 'changed_fields_by_record_count': dict(field_counts),
          'different_items_by_source': dict(source_counts), 'different_items_referenced_by_receipt_relations': len(referenced),
          'referenced_differences': referenced, 'differences': diffs,
          'limits': ['Field-level differences do not adjudicate whether a change is semantically equivalent.',
                     'A new receipt must be generated or reconciled against ECA rather than mutating old pins.',
                     'No code, content, review, installation or publication changes.']}
OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'report': str(OUTPUT.relative_to(compare.ROOT)), 'sha256': hashlib.sha256(OUTPUT.read_bytes()).hexdigest(),
                  'bytes': OUTPUT.stat().st_size, 'different_items': len(diffs), 'fields': dict(field_counts),
                  'sources': dict(source_counts), 'referenced_differences': len(referenced)}, ensure_ascii=False))
