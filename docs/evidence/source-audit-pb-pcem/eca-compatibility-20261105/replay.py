#!/usr/bin/env python3
"""Compare historical/current PB finalizers on identical in-memory cache input.
No PDF extraction, cache writes, receipt generation, database or publication.
"""
import collections
import copy
import datetime
import hashlib
import json
import subprocess
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT/'pipeline'))
import ingest
import compare

OUTPUT = Path(__file__).with_name('replay.json')
if OUTPUT.exists(): raise RuntimeError('Replay output already exists')
start = time.monotonic()
old_code = subprocess.check_output(['git', 'show', '9ffddef0ac74:pipeline/ingest.py'], cwd=ROOT)
if hashlib.sha256(old_code).hexdigest() != '43596d25adc3db4ae40b54bf16ff1b78ff789cff0ab37f89d559866a8aa32368':
    raise ValueError('Historical parser differs from cache pin')
old = types.ModuleType('pb_replay_historical_ingest')
old.__file__ = str(ROOT/'pipeline/ingest.py')
exec(compile(old_code, old.__file__, 'exec'), old.__dict__)
source = next(source for source in ingest.load_sources() if source['id'] == 'pb-pcem')
cache_path = ROOT/'data/extracted'/f"{source['sha256']}-{ingest.EXTRACTION_REVISION}.json"
cache = ingest.read_extraction_cache(cache_path)
if cache is None: raise ValueError('Cache is invalid')
pdf = ROOT/source['local_path']; adapter = ROOT/source['uncoded_items_path']
if ingest.sha_file(pdf) != source['sha256']: raise ValueError('PDF hash differs')
receipt = compare.load_manifest(compare.RECEIPT)
receipt_items = {}
def get_receipt(kind, item):
    if kind == 'items' and item['source_id'] == source['id']:
        if item['id'] in receipt_items: raise ValueError('Duplicate receipt item')
        receipt_items[item['id']] = item
compare.stream(receipt, get_receipt)
errors = []
uncoded = ingest.source_uncoded_items([source], {source['id']: cache}, errors)
if errors: raise ValueError(f'{len(errors)} literal adapter checks failed')
raw = cache['items'] + uncoded

def finalize(module):
    records = module.finalize_items(copy.deepcopy(raw), [source])
    records = module.attach_hierarchy(records, [source])
    result = {}
    for item in records:
        if item['id'] in result: raise ValueError('Duplicate finalized ID: ' + item['id'])
        result[item['id']] = item
    return result

historic = finalize(old); current = finalize(ingest)
def summary(a,b):
    common = a.keys() & b.keys()
    different = sorted(k for k in common if compare.record_hash(a[k]) != compare.record_hash(b[k]))
    fields = collections.Counter()
    for key in different:
        left, right = a[key], b[key]
        fields.update(k for k in left.keys() | right.keys()
                      if (k in left) != (k in right) or (k in left and k in right and compare.record_hash(left[k]) != compare.record_hash(right[k])))
    return {'left_count': len(a),'right_count': len(b),'common_count':len(common),
            'left_only_count':len(a.keys()-b.keys()),'right_only_count':len(b.keys()-a.keys()),
            'different_payload_count':len(different),'different_fields_by_record_count':dict(fields),
            'left_only_sample':sorted(a.keys()-b.keys())[:20], 'right_only_sample':sorted(b.keys()-a.keys())[:20],
            'different_payload_sample':different[:20]}

report = {'generated_at':datetime.datetime.now(datetime.timezone.utc).isoformat(), 'actor_type':'automated',
    'historical_ingest_sha256':hashlib.sha256(old_code).hexdigest(),
    'current_ingest_sha256':ingest.sha_file(ROOT/'pipeline/ingest.py'),
    'source_id':source['id'], 'pdf_sha256':ingest.sha_file(pdf), 'cache_sha256':ingest.sha_file(cache_path),
    'sidecar_sha256':ingest.sha_file(adapter), 'receipt_sha256':compare.PINS[compare.RECEIPT],
    'raw_cache_items':len(cache['items']), 'adapter_items_checked':len(uncoded), 'literal_errors':len(errors),
    'old_vs_current':summary(historic,current),'historical_replay_vs_receipt':summary(historic,receipt_items),
    'current_vs_receipt':summary(current,receipt_items), 'elapsed_seconds':round(time.monotonic()-start,2),
    'scope':'Identical source, cache and sidecar supplied in memory to historical and current finalizers/hierarchy; no extraction, cache writes, receipt rebase or database.',
    'limits':['Current literal checker is used in both paths; this is not a historical implementation comparison of PDF extraction.',
              'Does not compare national BR context, regenerated relations, coverage, samples or whole-source reconciliation.',
              'Does not override the current stale-cache rejection or authorize integration.']}
OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'path':str(OUTPUT.relative_to(ROOT)), 'sha256':hashlib.sha256(OUTPUT.read_bytes()).hexdigest(),
                  'bytes':OUTPUT.stat().st_size, **{k:report[k] for k in ('raw_cache_items','adapter_items_checked','literal_errors','old_vs_current','historical_replay_vs_receipt','current_vs_receipt','elapsed_seconds')}},ensure_ascii=False))
