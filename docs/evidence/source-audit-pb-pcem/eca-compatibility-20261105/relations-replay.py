#!/usr/bin/env python3
"""Recompute PB relations in memory against the exact ECA BR content, read-only."""
import collections
import datetime
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT/'pipeline'))
import ingest
import compare

OUTPUT = Path(__file__).with_name('relations-replay.json')
if OUTPUT.exists(): raise RuntimeError('Output exists')
start = time.monotonic(); receipt, base = compare.load_manifest(compare.RECEIPT), compare.load_manifest(compare.BASE)
contexts = set(receipt['context_source_ids']); sources = [s for s in receipt['sources'] if s['id'] == 'pb-pcem']
sources += [s for s in base['sources'] if s['id'] in contexts]
target, br, historical = [], [], {}

def read_receipt(kind, row):
    if kind == 'items' and row['source_id'] == 'pb-pcem': target.append(row)
    if kind == 'relations':
        if row['id'] in historical: raise ValueError('Duplicate receipt relation')
        historical[row['id']] = row

def read_base(kind, row):
    if kind == 'items' and row['source_id'] in contexts: br.append(row)

compare.stream(receipt, read_receipt); compare.stream(base, read_base)
if len(target) != 7070 or len(br) != 4555: raise ValueError('Unexpected item population')
br.sort(key=lambda item: item['id'])
result = ingest.relations_for(target+br, sources)
target_ids = {item['id'] for item in target}
result = [r for r in result if any(m['item_id'] in target_ids for m in r['members'])]
by_id = {}
for row in result:
    if row['id'] in by_id: raise ValueError('Duplicate replay relation')
    by_id[row['id']] = row
common = historical.keys() & by_id.keys()
diff = sorted(k for k in common if compare.record_hash(historical[k]) != compare.record_hash(by_id[k]))
fields = collections.Counter()
for key in diff:
    a,b=historical[key],by_id[key]
    fields.update(k for k in a.keys() | b.keys()
                  if (k in a) != (k in b) or (k in a and k in b and compare.record_hash(a[k]) != compare.record_hash(b[k])))
all_ids = target_ids | {item['id'] for item in br}
dangling = sorted({m['item_id'] for relation in result for m in relation['members']} - all_ids)
report = {'generated_at':datetime.datetime.now(datetime.timezone.utc).isoformat(), 'actor_type':'automated',
          'base_sha256':compare.PINS[compare.BASE], 'receipt_sha256':compare.PINS[compare.RECEIPT],
          'current_ingest_sha256':ingest.sha_file(ROOT/'pipeline/ingest.py'),
          'correspondence_sha256':ingest.sha_file(ROOT/'pipeline/correspondence.py'),
          'pb_items':len(target),'br_items':len(br),'br_order':'item_id ascending as exportIngestionBase',
          'historical_relations':len(historical),'replayed_target_relations':len(by_id),
          'common_ids':len(common),'historical_only':len(historical.keys()-by_id.keys()),
          'replayed_only':len(by_id.keys()-historical.keys()),'payload_differences':len(diff),
          'differing_fields_by_relation':dict(fields),'historical_only_sample':sorted(historical.keys()-by_id.keys())[:20],
          'replayed_only_sample':sorted(by_id.keys()-historical.keys())[:20],'payload_difference_sample':diff[:20],
          'dangling_members':dangling,'elapsed_seconds':round(time.monotonic()-start,2),
          'limits':['Uses the PB items from the old validated receipt, not a newly emitted RAW.',
                    'BR context is read from the ECA snapshot and sorted as the database exporter; no current DB snapshot read.',
                    'Does not prove preservation of out-of-target relations, refreshed source metadata, coverage, samples, current cache acceptance or release readiness.']}
OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'path':str(OUTPUT.relative_to(ROOT)), 'sha256':hashlib.sha256(OUTPUT.read_bytes()).hexdigest(),
                  'bytes':OUTPUT.stat().st_size, **{k:report[k] for k in ('historical_relations','replayed_target_relations','common_ids','historical_only','replayed_only','payload_differences','differing_fields_by_relation','dangling_members','elapsed_seconds')}},ensure_ascii=False))
