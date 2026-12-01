#!/usr/bin/env python3
"""Verify PB Biology batch against the complete historical RAW in memory.

No candidate, adapter, cache, receipt, database or publication is written.
"""
import copy,gzip,hashlib,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'pipeline'))
from pb_biology_update import prepare_pb_biology_batch,PREFIX,SPLIT_KEY,ADDED_KEY,HYPHEN_KEYS,RAW_SHA,SOURCE_ID
from distribution import canonical
start=time.monotonic();path=ROOT/'data/bundles/ca-ce95aa72db0a5084067e.manifest.json'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
if sha(path)!=RAW_SHA:raise ValueError('receipt manifest mismatch')
m=json.loads(path.read_text());source=next(x for x in m['sources'] if x.get('id')==SOURCE_ID)
items=[];relations=[];collections={k:hashlib.sha256() for k in ('items','relations')}
for part in m['parts']:
 p=(ROOT/part['path']).resolve();h=hashlib.sha256();count=size=0
 if not p.is_relative_to(ROOT/'data/bundles') or sha(p)!=part['sha256'] or p.stat().st_size!=part['bytes']:raise ValueError('compressed shard mismatch')
 with gzip.open(p,'rb') as f:
  for line in f:
   h.update(line);collections[part['kind']].update(line);count+=1;size+=len(line)
   (items if part['kind']=='items' else relations).append(json.loads(line))
 if h.hexdigest()!=part['decoded_sha256'] or count!=part['records'] or size!=part['decoded_bytes']:raise ValueError('decoded shard mismatch')
if any(collections[k].hexdigest()!=m['content_identity'][f'{k}_jsonl_sha256'] for k in collections):raise ValueError('collection mismatch')
samples=m['verification']['samples']; before={i['id']:canonical(i) for i in items};olditems=copy.deepcopy(items);oldrels=copy.deepcopy(relations);oldsamples=copy.deepcopy(samples)
result=prepare_pb_biology_batch(ROOT,items,relations,samples,source)
if items!=olditems or relations!=oldrels or samples!=oldsamples:raise ValueError('input mutation')
ids={x['id'] for x in result['records']};expected={PREFIX+SPLIT_KEY,PREFIX+ADDED_KEY,*(PREFIX+k for k in HYPHEN_KEYS)}
if ids!=expected or len(result['records'])!=4 or len(result['sample_drafts'])!=9:raise ValueError('delta shape mismatch')
if any(x.get('literal_text_in_page') is not False or x.get('requires_successor_binding') is not True for x in result['sample_drafts']):raise ValueError('sample draft is incorrectly marked bound')
changed={x['id']:x for x in result['records']}; old=PREFIX+SPLIT_KEY
if changed[old]['text']+' '+changed[PREFIX+ADDED_KEY]['text']!=json.loads(before[old])['text']:raise ValueError('split text lost')
for key in HYPHEN_KEYS:
 before_item=json.loads(before[PREFIX+key]);after=changed[PREFIX+key]
 if any(before_item.get(k)!=after.get(k) for k in ('id','source_id','code','positions','evidence','parent_id','source_order')):raise ValueError('protected field mismatch')

controls=[]
def check(name,mutate,needle):
 altered_items=list(items);altered_relations=copy.deepcopy(relations);altered_samples=copy.deepcopy(samples);altered_source=copy.deepcopy(source)
 mutate(altered_items,altered_relations,altered_samples,altered_source)
 try:prepare_pb_biology_batch(ROOT,altered_items,altered_relations,altered_samples,altered_source)
 except (ValueError,KeyError,TypeError) as e:
  if needle not in str(e):raise ValueError('wrong negative rejection for '+name+': '+str(e))
  controls.append({'name':name,'rejected':True,'reason':str(e)});return
 raise ValueError('mutation accepted '+name)
def edit_id(i,field,value):
 index=next(n for n,x in enumerate(i) if x['id']==PREFIX+SPLIT_KEY);i[index]=copy.deepcopy(i[index]);i[index][field]=value
check('preimage_text',lambda i,r,s,src:edit_id(i,'text','alterado'),'RAW items record mismatch')
check('source_hash',lambda i,r,s,src:src.update(sha256='0'*64),'RAW source metadata mismatch')
check('new_id_collision',lambda i,r,s,src:i.append({'id':PREFIX+ADDED_KEY,'source_id':'BR'}),'RAW collection counts')
check('split_relation',lambda i,r,s,src:r.append({'members':[{'item_id':old}]}),'RAW collection counts')
check('split_sample',lambda i,r,s,src:s.append({'item_id':old}),'RAW sample collection mismatch')
check('split_child',lambda i,r,s,src:i.append({'id':'test-child','source_id':'BR','parent_id':old}),'RAW collection counts')
def collide_order(i):
 index=next(n for n,x in enumerate(i) if x['id']==PREFIX+'pb-pcem-fgbx-biologia-linha-025-obj-01');i[index]=copy.deepcopy(i[index]);i[index]['source_order']=3017.5
check('order_collision',lambda i,r,s,src:collide_order(i),'RAW items record mismatch')
# Reject both fabricated items and an attacker omitting all relations/samples.
def fabricate(i):
 selected=set(json.loads((ROOT/'var/jobs/pb-biology-finalized-preimages-20261105/preimages.json').read_text())['items'])
 for n,x in enumerate(i):
  if x.get('source_id')=='pb-pcem' and x['id'] not in selected:i[n]={'id':'fabricated-'+str(n),'source_id':'pb-pcem'}
check('invented_unselected_pb_items',lambda i,r,s,src:fabricate(i),'RAW items record mismatch')
check('omitted_relations_and_samples',lambda i,r,s,src:(r.clear(),s.clear()),'RAW collection counts')
# The public entry point rejects omission rather than accepting a partial source.
check('missing_pb_item',lambda i,r,s,src:i.pop(next(n for n,x in enumerate(i) if x.get('source_id')=='pb-pcem')),'RAW collection counts')
report={'status':'passed_source_delta_only_not_receipt','source_id':SOURCE_ID,'raw_receipt_id':m['id'],'raw_receipt_sha256':RAW_SHA,
 'source_items':sum(i.get('source_id')==SOURCE_ID for i in items),'total_items':len(items),'relations':len(relations),'historic_samples':len(samples),
 'transformed_records':len(result['records']),'unbound_sample_drafts':len(result['sample_drafts']),'decisions':result['decisions'],'delta_sha256':result['delta_sha256'],'input_raw_binding':result['input_raw_binding'],
 'producer':result['producer'],'proof_pins':result['producer_pins'],'negative_controls':controls,'elapsed_seconds':round(time.monotonic()-start,2),
 'limits':result['limits']+['This verification operates on the historical RAW, not on a current ECA transaction or new receipt.',
 'The public transformer is not connected to the worker/writer; it cannot bypass the stale-cache guard or the source-receipt resource lease.',
 'No end-to-end preservation, publication, progressive census completion or human review is claimed.']}
out=ROOT/'var/jobs/pb-biology-source-batch-check-v2-20261105/report.json'
with out.open('x') as f:json.dump(report,f,indent=2,ensure_ascii=False);f.write('\n')
print(json.dumps({'report':str(out.relative_to(ROOT)),'sha256':sha(out),'status':report['status'],'elapsed_seconds':report['elapsed_seconds'],'negative_controls':len(controls)}))
