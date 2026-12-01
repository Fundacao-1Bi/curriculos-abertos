#!/usr/bin/env python3
"""Verify p322 candidate and negative controls; no modification of active data."""
import copy,hashlib,json,pathlib,sys
import pymupdf
ROOT=pathlib.Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'pipeline'))
from ingest import evidence_check,make_item,finalize_items,read_extraction_cache,normalize
from validate_artifact import validators
D=pathlib.Path(__file__).resolve().parent
SOURCE='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8';ADAPTER='c80a391d15199fbe0a713c53e847dd26b07dcb07e7432715eef6d9a889348557';CACHE='6ccc3f20b4fc19f332a1e477d8038ae6625eee3273431c6067e8e732f5780a13';DELTA='27c9feb5509904029f098250116370f75198b487b345dc0061489ff230d18c28';PEER='3d19f2d1725f69edfcdd3533f37a81bf78ab415d2dd122339f964568aee1aa2e'
pdfpath=ROOT/'data/raw/PB/pb-pcem.pdf';apath=ROOT/'data/manifests/uncoded/pb-pcem-items.json';cpath=ROOT/f'data/extracted/{SOURCE}-page-cell-v1.5.0.json';delta=D/'p322-delta-candidate.json';peer=ROOT/'var/jobs/pb-pcem-biology-peer-20261105/p322-delta-peer-review.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for p,v in [(pdfpath,SOURCE),(apath,ADAPTER),(cpath,CACHE),(delta,DELTA),(peer,PEER)]:
 if sha(p)!=v:raise ValueError('pin mismatch: '+str(p))
records=json.loads(apath.read_text())['items'];by={i['key']:i for i in records}
if len(by)!=len(records):raise ValueError('duplicate key')
key='pb-pcem-fgbx-biologia-linha-025-obj-03';newkey='pb-pcem-fgbx-biologia-linha-025-obj-04';old=by[key]
if newkey in by:raise ValueError('new key already exists')
source=next(s for s in json.loads((ROOT/'data/manifests/northeast.json').read_text()) if s.get('id')=='pb-pcem')
cache=read_extraction_cache(cpath);schema=validators(ROOT,'1.1.0'); candidate=json.loads(delta.read_text())
if not cache or source.get('sha256')!=SOURCE:raise ValueError('source/cache invalid')

def verify(candidate):
 try:
  if candidate.get('source_id')!='pb-pcem' or candidate.get('source_sha256')!=SOURCE or candidate.get('adapter_sha256')!=ADAPTER:return False
  rep=candidate['replacement'];add=candidate['addition'];a=rep['value'];b=add['value']
  if rep['key']!=key or rep['preimage']!=old or add['key']!=newkey or a['key']!=key or b['key']!=newkey:return False
  for item in (a,b):
   if any(item.get(k)!=old.get(k) for k in ('source_id','artifact_sha256','kind','code','parent_key','positions','page')):return False
  if a['text']+' '+b['text']!=old['text'] or not a['text'].endswith('alimentar.') or not b['text'].startswith('relacionar '):return False
  if [e['page'] for e in a['evidence']]!=[322] or [e['page'] for e in b['evidence']]!=[322,323]:return False
  with pymupdf.open(pdfpath) as pdf:
   for rec in (a,b):
    for e in rec['evidence']:
     if e.get('source_id')!='pb-pcem' or e.get('artifact_sha256')!=SOURCE or not e.get('excerpt'):return False
     box=pymupdf.Rect(e['bbox']); clipped=pdf[e['page']-1].get_text('text',clip=box,sort=True)
     if normalize(e['excerpt'])!=normalize(clipped):return False
    item=make_item(source,None,rec['text'],322,'document-specific-uncoded-adapter',rec['locator'],quality='literal_text_and_explicit_context_checked')
    item.update(kind=rec['kind'],positions=rec['positions'],document_specific_adapter=True,structural_key=rec['key'],
      id=f'ca:pb-pcem:section:{rec["key"]}',parent_id=f'ca:pb-pcem:section:{rec["parent_key"]}',
      evidence=rec['evidence'],source_context=rec['source_context'],publication_status='source_attributed')
    item.pop('position_unknown_reason',None)
    if not evidence_check(item,cache,pdf):return False
    fin=finalize_items([item],[source]);
    if len(fin)!=1:return False
    schema['Learning'].validate(fin[0])
  return True
 except Exception:return False
if not verify(candidate):raise ValueError('candidate verification failed')
controls=[]
def test(name,mutate):
 v=copy.deepcopy(candidate);mutate(v);passed=not verify(v);controls.append({'name':name,'rejected':passed});
 if not passed:raise ValueError('negative control accepted: '+name)
test('changed_source_hash',lambda v:v.update(source_sha256='0'*64))
test('changed_preimage',lambda v:v['replacement']['preimage'].update(text='altered'))
test('new_key_collision',lambda v:v['addition'].update(key=key))
test('text_loss',lambda v:v['addition']['value'].update(text='relacionar'))
test('wrong_parent',lambda v:v['addition']['value'].update(parent_key='wrong'))
test('wrong_year',lambda v:v['addition']['value']['positions'][0].update(years=[1]))
test('wrong_page',lambda v:v['addition']['value']['evidence'][1].update(page=322))
test('wrong_bbox',lambda v:v['addition']['value']['evidence'][0].update(bbox=[0,0,1,1]))
test('wrong_excerpt',lambda v:v['addition']['value']['evidence'][0].update(excerpt='anything'))
report={'source_id':'pb-pcem','source_sha256':SOURCE,'adapter_sha256':ADAPTER,'cache_sha256':CACHE,'delta_sha256':DELTA,
 'peer_report_sha256':PEER,'peer_review_path':str(peer.relative_to(ROOT)),'candidate_passed':True,'negative_controls':controls,
 'limits':['Verification is source-only, not a receipt, publication, progressive acceptance or human review.',
 'Old and new ID references, source_order, samples and out-of-target preservation require validation during integration.']}
p=D/'p322-delta-verification.json'
with p.open('x') as f:json.dump(report,f,indent=2,ensure_ascii=False);f.write('\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'sha256':sha(p),'negative_controls':len(controls),'passed':True}))
