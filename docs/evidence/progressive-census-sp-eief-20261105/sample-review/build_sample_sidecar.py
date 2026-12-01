#!/usr/bin/env python3
"""Create a reviewable, non-published SP sample sidecar bound to ECA."""
import gzip, hashlib, json,sys
from pathlib import Path
import pymupdf
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'pipeline'))
from ingest import evidence_check
from position_evidence import verify_vertical_year_position
from progressive_delivery import _eligible_learning

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def read(p):return json.loads(p.read_text())
manifest=ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
report=read(HERE/'sample-report.json'); review=read(HERE/'vertical-position-review.json'); test=read(HERE/'vertical-checker-report.json'); m=read(manifest)
assert sha(manifest)==report['manifest_sha256']==review['manifest_sha256']==test['publication_manifest_sha256']
assert sha(HERE/'sample-report.json')==review['sample_report_sha256']==test['sample_report_sha256']
src=next(x for x in m['sources'] if x['id']==report['source_id']); pdf_path=(ROOT/src['local_path']).resolve()
assert pdf_path.is_relative_to(ROOT) and sha(pdf_path)==src['sha256']==report['artifact_sha256']
wanted={s['item_id'] for s in report['samples']}; assert len(wanted)==len(report['samples'])==36
records={}; shard_count=0
for part in m['parts']:
 if part['kind']!='items':continue
 path=(ROOT/part['path']).resolve(); assert path.is_relative_to(ROOT/'data/bundles') and sha(path)==part['sha256'] and path.stat().st_size==part['bytes']; shard_count+=1
 with gzip.open(path,'rb') as f:
  for line in f:
   item=json.loads(line)
   if item.get('id') in wanted:
    assert item['id'] not in records;records[item['id']]=item
assert set(records)==wanted
samples=[]
with pymupdf.open(pdf_path) as pdf:
 page_cache={}
 def literal(item):
  pages=[]
  for e in item.get('evidence',[]):
   n=e.get('page'); assert type(n)==int and 1<=n<=len(pdf)
   if n not in page_cache:page_cache[n]=pdf[n-1].get_text('text',sort=not bool(src.get('glyph_replacements')))
   pages.append({'page':n,'text':page_cache[n]})
  extracted={'source_id':src['id'],'sha256':src['sha256'],'pages':pages,'source_text_decoding':src.get('glyph_replacements',[]),'source_native_text_order':src.get('native_text_order'),'source_native_text_order_pages':src.get('native_text_order_pages')}
  return bool(evidence_check(item,extracted,pdf))
 for row in report['samples']:
  item=records[row['item_id']]; assert item['uf']=='SP' and item['source_id']==src['id'] and _eligible_learning(item) and item.get('code')==row['code']
  assert hashlib.sha256(item['text'].encode()).hexdigest()==row['text_sha256'] and literal(item)
  positions=[p for p in item['positions'] if p.get('stage')=='EF' and p.get('component')==row['component'] and row['year'] in (p.get('years') or [])]
  assert positions and positions==row['position']
  position_verified=False; method=None
  for pos in positions:
   evidence=pos.get('position_evidence') or []
   if evidence and all(literal({'source_id':src['id'],'text':e['excerpt'],'code':None,'evidence':[e]}) for e in evidence):
    position_verified=True;method='generic_pdf_evidence_check';break
   if verify_vertical_year_position(item,pos,src['id'],pdf):
    position_verified=True;method='verified_vertical_same_row_cell';break
  assert position_verified
  samples.append({'uf':'SP','stage':'EF','component':row['component'],'year_stratum':row['year'],'source_id':src['id'],'artifact_sha256':src['sha256'],'item_id':item['id'],'code':item['code'],'page':item['evidence'][0]['page'],'text_sha256':row['text_sha256'],'literal_text_in_page':True,'actor_type':'automated','actor_id':'agent:sp-progressive-sample-audit','method':'sha256-minimum-item-id-per-component-and-year; literal PDF check; '+method,'position_review_method':method,'position':positions,'evidence':item['evidence']})
result={'kind':'progressive-sample-sidecar-not-publication','publication':m['id'],'manifest_sha256':sha(manifest),'source_id':src['id'],'artifact_sha256':src['sha256'],'sample_report_sha256':sha(HERE/'sample-report.json'),'vertical_review_sha256':sha(HERE/'vertical-position-review.json'),'vertical_checker_sha256':sha(HERE/'vertical-checker-report.json'),'position_verifier_sha256':sha(ROOT/'pipeline/position_evidence.py'),'items_shards_verified':shard_count,'samples':samples,'limits':['Isolated source-level sample delta; it has not been merged into the immutable publication or the progressive gate.','Selection covers four components and nine years, not all risk strata or the whole source.','No human pedagogical review or proof of exhaustive curricular census is claimed.','For later integration, review independently, bind to the exact candidate and preserve other verification samples, then perform a single authorized composition and revalidate all gates.']}
out=HERE/'sample-sidecar.json'
with out.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'samples':len(samples),'vertical':sum(x['position_review_method']=='verified_vertical_same_row_cell' for x in samples),'output_sha256':sha(out)},ensure_ascii=False))
