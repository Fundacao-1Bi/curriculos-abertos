#!/usr/bin/env python3
"""Read-only replay of PB source reconciliation, coverage and literal samples.
Uses previously validated PB records and relations; creates no candidate or cache.
"""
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

OUTPUT = Path(__file__).with_name('coverage-samples-replay.json')
if OUTPUT.exists(): raise RuntimeError('Output exists')
started=time.monotonic(); receipt=compare.load_manifest(compare.RECEIPT)
source=next(s for s in ingest.load_sources() if s['id']=='pb-pcem')
cache_path=ROOT/'data/extracted'/f"{source['sha256']}-{ingest.EXTRACTION_REVISION}.json"
cache=ingest.read_extraction_cache(cache_path)
if cache is None: raise ValueError('Cache or sidecar invalid')
pdf=ROOT/source['local_path']
if ingest.sha_file(pdf)!=source['sha256']: raise ValueError('PDF hash differs')
source['status']='extracted_pending_reconciliation'
source['extraction']={'revision':cache['extraction_revision'],'page_count':cache['page_count'],
    'code_mentions':cache['code_mentions'],'coded_items':cache['coded_items'],
    'reconciliation_status':cache['reconciliation_status'],
    'extraction_config_sha256':cache.get('extraction_config_sha256'),
    'parser_fingerprint':cache.get('parser_fingerprint'),'runtime':cache.get('runtime'),
    'ocr_pending':cache.get('ocr_pending'),'quality':cache.get('quality')}
contexts=set(receipt['context_source_ids'])
sources=[source]+[s for s in receipt['sources'] if s['id'] in contexts]
items=[];relations=[]
def read_receipt(kind,row):
    (items if kind=='items' else relations).append(row)
compare.stream(receipt,read_receipt)
if len(items)!=11625 or len(relations)!=223: raise ValueError('Unexpected record count')
extracted={'pb-pcem':cache}
reconciliation=ingest.source_reconciliation_reports(sources,extracted,items)
rows=ingest.coverage_for(sources,extracted,items,relations,reconciliation)
pb_rows=[r for r in rows if r['uf']=='PB']
old_rows=[r for r in receipt['coverage'] if r['uf']=='PB']
target_items=[i for i in items if i['source_id']=='pb-pcem']
samples=ingest.stratified_samples(target_items,extracted,sources)
old_samples=receipt.get('verification',{}).get('samples',[])
def key(s):return (s['uf'],s['stage'],s['component'],s['item_id'])
old_by_key={key(s):s for s in old_samples};new_by_key={key(s):s for s in samples}
if len(old_by_key)!=len(old_samples) or len(new_by_key)!=len(samples):raise ValueError('Duplicate sample key')
common=old_by_key.keys()&new_by_key.keys()
different=sorted((k for k in common if compare.record_hash(old_by_key[k])!=compare.record_hash(new_by_key[k])),key=str)
fields=collections.Counter()
for k in different:
 a,b=old_by_key[k],new_by_key[k]
 fields.update(field for field in a.keys()|b.keys() if (field in a)!=(field in b) or (field in a and field in b and compare.record_hash(a[field])!=compare.record_hash(b[field])))
r=reconciliation['pb-pcem']
report={'generated_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'actor_type':'automated',
 'receipt_sha256':compare.PINS[compare.RECEIPT], 'source_sha256':source['sha256'],
 'cache_sha256':ingest.sha_file(cache_path),'pdf_sha256':ingest.sha_file(pdf),
 'ingest_sha256':ingest.sha_file(ROOT/'pipeline/ingest.py'),'reconciliation_code_sha256':ingest.sha_file(ROOT/'pipeline/reconciliation.py'),
 'mapping_evidence':ingest.coverage_scope_part_mappings(sources)[1],
 'source_reconciliation':{k:v for k,v in r.items() if k not in ('unaccounted_item_ids','item_checks')},
 'unaccounted_item_count':len(r.get('unaccounted_item_ids',[])),
 'old_pb_coverage':old_rows, 'current_pb_coverage':pb_rows,
 'coverage_scope_counts':{'old':len(old_rows),'current':len(pb_rows),'old_ready':sum(x.get('ready') is True for x in old_rows),'current_ready':sum(x.get('ready') is True for x in pb_rows)},
 'samples':{'old_count':len(old_samples),'current_count':len(samples),'common_key_count':len(common),
            'old_only_keys':[list(k) for k in sorted(old_by_key.keys()-new_by_key.keys(),key=str)],
            'current_only_keys':[list(k) for k in sorted(new_by_key.keys()-old_by_key.keys(),key=str)],
            'different_payload_count':len(different),'different_fields_by_sample':dict(fields),
            'old_literal_failure_count':sum(s.get('literal_text_in_page') is not True for s in old_samples),
            'current_literal_failure_count':sum(s.get('literal_text_in_page') is not True for s in samples),
            'current_failure_samples':[s for s in samples if s.get('literal_text_in_page') is not True],
            'current_samples':samples},
 'elapsed_seconds':round(time.monotonic()-started,2),
 'scope':'Current source reconciliation, coverage projection, and deterministic literal samples replayed in memory on existing receipt items and relations; no extraction or artifact write.',
 'limits':['Historic PB receipt includes placeholder coverage rows for all UFs; only PB rows were analyzed.',
           'Relational equivalence to ECA is separately proven on the immutable snapshot, not on a transactional DB export.',
           'Current stale-cache admission guard was not bypassed by this diagnostic and no new cache or receipt was created.',
           'A sample with a literal result does not prove a complete independent learning census, applicability, pedagogy or beta acceptance.']}
OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'path':str(OUTPUT.relative_to(ROOT)), 'sha256':hashlib.sha256(OUTPUT.read_bytes()).hexdigest(),
 'bytes':OUTPUT.stat().st_size,'coverage':report['coverage_scope_counts'],
 'samples':{k:v for k,v in report['samples'].items() if k not in ('current_samples','old_only_keys','current_only_keys','current_failure_samples')},
 'reconciliation_issues':r.get('issues'),'elapsed_seconds':report['elapsed_seconds']},ensure_ascii=False))
