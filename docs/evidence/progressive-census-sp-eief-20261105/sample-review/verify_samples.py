#!/usr/bin/env python3
"""Evaluate a deterministic SP EF sample against pinned ECA shards and PDF.

This only creates a source-level report; it does not alter a publication or
claim complete coverage, visual review, or progressive acceptance.
"""
import collections, gzip, hashlib, json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'pipeline'))
from ingest import evidence_check
import pymupdf

SOURCE='sp-curriculo-eief-isbn'
MANIFEST=ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
SIDECAR=ROOT/'data/manifests/uncoded/sp-eief-structured-v4-items.json'
RECEIPT=ROOT/'var/jobs/qa-sp-overlay-normalized-20261101t1752z/reconciliation/sp-curriculo-eief-isbn.json'
OUTPUT=Path(__file__).with_name('sample-report.json')

def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
 return h.hexdigest()

def load(p):return json.loads(p.read_text())

if OUTPUT.exists():raise SystemExit('output exists; preserve evidence')
m=load(MANIFEST); sidecar=load(SIDECAR); receipt=load(RECEIPT)
assert digest(MANIFEST)=='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
assert digest(RECEIPT)=='1ae660f14d1fdad4e6000f385d878ac1c7658172bce207e6399b5bef5cc8533b'
src=next(x for x in m['sources'] if x['id']==SOURCE)
pdf_path=(ROOT/src['local_path']).resolve()
assert pdf_path.is_relative_to(ROOT) and digest(pdf_path)==src['sha256']==sidecar['artifact_sha256']==receipt['artifact_sha256']
parts=['Língua Portuguesa','Educação Física','Ciências','Ensino Religioso']
checks={x['item_id']:x for u in receipt['document_inventory']['units'] if u['unit_id'].endswith(':definitions') for x in u['item_checks']}
selection={}
for comp in parts:
 for year in range(1,10):
  choices=[]
  for item in sidecar['items']:
   item_id=f'ca:{SOURCE}:section:{item["key"]}'
   if item_id not in checks or item['kind']!='habilidade':continue
   if any(p.get('stage')=='EF' and p.get('component')==comp and year in (p.get('years') or []) for p in item.get('positions',[])):
    choices.append((hashlib.sha256((comp+'|'+str(year)+'|'+item_id).encode()).hexdigest(),item_id))
  if not choices:raise ValueError(f'No candidate for {comp}, grade {year}')
  selection[(comp,year)]=min(choices)[1]
wanted=set(selection.values()); records={}; shard_count=0
for part in m['parts']:
 if part['kind']!='items':continue
 path=(ROOT/part['path']).resolve()
 if not path.is_relative_to(ROOT/'data/bundles') or digest(path)!=part['sha256'] or path.stat().st_size!=part['bytes']:raise ValueError('shard integrity mismatch')
 shard_count+=1
 with gzip.open(path,'rb') as f:
  for line in f:
   item=json.loads(line)
   if item.get('id') in wanted:
    if item['id'] in records:raise ValueError('duplicate selected ID')
    records[item['id']]=item
if set(records)!=wanted:raise ValueError('selected IDs not found')
rows=[]
with pymupdf.open(pdf_path) as pdf:
 page_cache={}
 def reviewer(item):
  pages=[]
  for e in item.get('evidence',[]):
   number=e.get('page')
   if type(number)!=int or not 1<=number<=len(pdf):return False
   if number not in page_cache:page_cache[number]=pdf[number-1].get_text('text',sort=not bool(src.get('glyph_replacements')))
   pages.append({'page':number,'text':page_cache[number]})
  extracted={'source_id':SOURCE,'sha256':src['sha256'],'pages':pages,'source_text_decoding':src.get('glyph_replacements',[]),'source_native_text_order':src.get('native_text_order'),'source_native_text_order_pages':src.get('native_text_order_pages')}
  return bool(evidence_check(item,extracted,pdf))
 for (comp,year),item_id in selection.items():
  item=records[item_id]; check=checks[item_id]
  pos=[p for p in item.get('positions',[]) if p.get('stage')=='EF' and p.get('component')==comp and year in (p.get('years') or [])]
  text_hash=hashlib.sha256(item['text'].encode()).hexdigest(); bound=text_hash==check['text_sha256']
  literal=reviewer(item)
  position_verified=False
  for p in pos:
   evidence=p.get('position_evidence') or []
   if evidence:
    # Inspect each fragment against its original bbox/page; this does not prove
    # grouping semantics for multi-year labels or a visual pedagogical review.
    position_verified=all(reviewer({'source_id':SOURCE,'text':e['excerpt'],'code':None,'evidence':[e]}) for e in evidence)
    if position_verified:break
  rows.append({'component':comp,'year':year,'item_id':item_id,'code':item.get('code'),'page':item['evidence'][0]['page'],'text_sha256':text_hash,'receipt_text_hash_match':bound,'literal_pdf_check':literal,'position_evidence_literal_check':position_verified,'position':pos})
result={'publication':m['id'],'manifest_sha256':digest(MANIFEST),'source_id':SOURCE,'artifact_sha256':src['sha256'],'sidecar_sha256':digest(SIDECAR),'receipt_sha256':digest(RECEIPT),'actor_type':'automated','method':'sha256-minimum-item-id-per-component-and-year; evidence_check against current PDF and pinned ECA record; position evidence literal check','item_shards_checked':shard_count,'samples':rows,'summary':{'strata':len(rows),'unique_item_ids':len(wanted),'literal_passed':sum(r['literal_pdf_check'] for r in rows),'position_evidence_passed':sum(r['position_evidence_literal_check'] for r in rows),'receipt_binding_passed':sum(r['receipt_text_hash_match'] for r in rows)},'limits':['Sampling is automated and not a human or visual table review.','Candidate evidence only; no sample inserted into an immutable publication.','One sample per component/year does not prove completeness, table continuity, or all other risk strata.','The position evidence check is literal and does not by itself prove multi-year mapping semantics.']}
with OUTPUT.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps(result['summary'],ensure_ascii=False))
