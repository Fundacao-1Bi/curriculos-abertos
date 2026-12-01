#!/usr/bin/env python3
"""Locate explicit PB-source evidence dependencies in the pinned ECA snapshot."""
import datetime
import hashlib
import json
import time
from pathlib import Path
import compare

OUTPUT = Path(__file__).with_name('reverse-dependencies.json')
if OUTPUT.exists(): raise RuntimeError('Report exists')
start = time.monotonic(); base = compare.load_manifest(compare.BASE)
item_refs = []; relation_refs = []; source_inventory_refs = []
for source in base['sources']:
    if source['id'] == compare.TARGET:
        continue
    for e in source.get('evidence', []):
        if isinstance(e, dict) and e.get('source_id') == compare.TARGET:
            source_inventory_refs.append(source['id'])

def inspect(kind, record):
    if kind == 'items' and record.get('source_id') == compare.TARGET:
        return
    if any(isinstance(e, dict) and e.get('source_id') == compare.TARGET for e in record.get('evidence', [])):
        (item_refs if kind == 'items' else relation_refs).append(record['id'])

compare.stream(base, inspect)
report={'generated_at':datetime.datetime.now(datetime.timezone.utc).isoformat(), 'actor_type':'automated',
        'base_sha256':compare.PINS[compare.BASE], 'target_source_id':compare.TARGET,
        'off_target_items_citing_source_in_evidence':len(item_refs), 'item_ids':item_refs,
        'base_relations_citing_source_in_evidence':len(relation_refs),'relation_ids':relation_refs,
        'other_source_metadata_evidence_citing_source':len(source_inventory_refs),'source_ids':source_inventory_refs,
        'elapsed_seconds':round(time.monotonic()-start,2),
        'limits':['Only explicit source_id fields inside top-level evidence arrays were inspected; this does not detect implicit semantic dependencies or every other metadata field.',
                  'This is a pinned snapshot check and does not replace transactional DB proof or preservation checks.']}
OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'path':str(OUTPUT.relative_to(compare.ROOT)), 'sha256':hashlib.sha256(OUTPUT.read_bytes()).hexdigest(),
                  'bytes':OUTPUT.stat().st_size,'item_refs':len(item_refs),'relation_refs':len(relation_refs),'source_refs':len(source_inventory_refs), 'elapsed_seconds':report['elapsed_seconds']}))
