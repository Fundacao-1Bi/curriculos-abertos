#!/usr/bin/env python3
"""Discriminate numeric representation and genuine changes in context evidence."""
import collections
import datetime
import hashlib
import json
from pathlib import Path
import compare

output = Path(__file__).with_name('numeric-representation.json')
if output.exists():
    raise RuntimeError('Report exists')
receipt, base = compare.load_manifest(compare.RECEIPT), compare.load_manifest(compare.BASE)
contexts = set(receipt['context_source_ids']); old = {}; refs = set()

def read_old(kind, item):
    if kind == 'items' and item['source_id'] in contexts:
        old[item['id']] = item
    elif kind == 'relations':
        refs.update(m['item_id'] for m in item['members'])

compare.stream(receipt, read_old)
changes = []; kinds = collections.Counter(); paths = collections.Counter(); referenced = set()

def walk(a, b, path, item_id):
    if compare.record_hash(a) == compare.record_hash(b):
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(a.keys() | b.keys()):
            if k not in a or k not in b:
                changes.append({'id': item_id, 'path': path + '.' + k, 'kind': 'missing_key'})
            else:
                walk(a[k], b[k], path + '.' + k, item_id)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for idx, (x, y) in enumerate(zip(a, b)):
            walk(x, y, path + f'[{idx}]', item_id)
    else:
        numeric = type(a) in (int, float) and type(b) in (int, float) and a == b
        changes.append({'id': item_id, 'path': path, 'kind': 'equal_numeric_value_different_json_representation' if numeric else 'other',
                        'receipt_type': type(a).__name__, 'base_type': type(b).__name__,
                        'receipt': a if isinstance(a, (int, float, bool, type(None))) else None,
                        'base': b if isinstance(b, (int, float, bool, type(None))) else None})

def read_base(kind, item):
    if kind != 'items' or item.get('id') not in old:
        return
    start = len(changes); walk(old[item['id']], item, '$', item['id'])
    if len(changes) != start and item['id'] in refs:
        referenced.add(item['id'])

compare.stream(base, read_base)
for c in changes:
    kinds[c['kind']] += 1; paths[c['path']] += 1
result = {'generated_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
          'base_sha256': compare.PINS[compare.BASE], 'receipt_sha256': compare.PINS[compare.RECEIPT],
          'changed_items': len({x['id'] for x in changes}), 'changed_values': len(changes),
          'kinds': dict(kinds), 'paths': dict(paths), 'changed_items_used_by_relations': len(referenced),
          'changes': changes,
          'limits': ['Equality of numeric value does not make the serialized bytes, record hashes, producer fingerprints or pinned contexts interchangeable.',
                     'No rebase, change to old receipt, validation of runtime, PDF, content or publication was performed.']}
output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'output': str(output.relative_to(compare.ROOT)), 'sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
                  'bytes': output.stat().st_size, 'items': result['changed_items'], 'values': len(changes),
                  'kinds': dict(kinds), 'paths': dict(paths), 'referenced': len(referenced)}, ensure_ascii=False))
