#!/usr/bin/env python3
"""Preview source-specific PB edits entirely in memory; do not write an adapter.

This intentionally feeds the existing cache to literal checks for diagnostics,
not to the incremental ingest CLI. Its stale configuration must still be
recomputed under the ordinary guarded workflow before a source receipt exists.
"""
import collections,copy,gzip,hashlib,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[4]; D=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'pipeline'))
import ingest
S='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8'; A='c80a391d15199fbe0a713c53e847dd26b07dcb07e7432715eef6d9a889348557'; P='4a35b7b5516f18a45b4005a639b9bc3ecdf52618d187140d48d3063603d3bbc2'; C='6ccc3f20b4fc19f332a1e477d8038ae6625eee3273431c6067e8e732f5780a13'; R='229be16dd485dcc7a673af08b0c16eac8a26578be9a8dbf55227fc79f75dc833'
pins={ROOT/'data/raw/PB/pb-pcem.pdf':S,ROOT/'data/manifests/uncoded/pb-pcem-items.json':A,
 ROOT/'data/manifests/uncoded/pb-pcem-part-fgb-exatas-humanas.json':P,
 ROOT/f'data/extracted/{S}-page-cell-v1.5.0.json':C, ROOT/'data/bundles/ca-ce95aa72db0a5084067e.manifest.json':R,
 D/'p322-delta-candidate.json':'27c9feb5509904029f098250116370f75198b487b345dc0061489ff230d18c28',
 D/'p322-delta-verification.json':'37be0d036a9b87c7acc69955b47353551cda9d2988b2d071b68987d0e04b6e3f',
 D/'p325-hyphen-delta-candidate.json':'6192aa0a10b5c8d9b883a0e9e3f4d4047d00f2842d4e9f1ce965e243e58b7ab6',
 D/'p325-hyphen-verification.json':'2acba3af0ab4ad60aeda3ebec07314ce14d3ed46f9456443922cf259d0c13408'}
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
 return h.hexdigest()
def canon(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
for p,pin in pins.items():
 if digest(p)!=pin:raise ValueError('input pin mismatch '+str(p))
start=time.monotonic();source=next(x for x in ingest.load_sources() if x['id']=='pb-pcem')
if source['sha256']!=S:raise ValueError('source hash mismatch')
cache=ingest.read_extraction_cache(ROOT/f'data/extracted/{S}-page-cell-v1.5.0.json')
if not cache:raise ValueError('cache checksum invalid')
original=json.loads((ROOT/'data/manifests/uncoded/pb-pcem-items.json').read_text());part=json.loads((ROOT/'data/manifests/uncoded/pb-pcem-part-fgb-exatas-humanas.json').read_text())
split=json.loads((D/'p322-delta-candidate.json').read_text());hyphen=json.loads((D/'p325-hyphen-delta-candidate.json').read_text())
for report_path in ('p322-delta-verification.json','p325-hyphen-verification.json'):
 report=json.loads((D/report_path).read_text())
 if not report.get('candidate_passed') or any(not x.get('rejected') for x in report['negative_controls']):raise ValueError('proof incomplete')
base={x['key']:x for x in original['items']}; partbase={x['key']:x for x in part['items']}
if len(base)!=len(original['items']) or len(partbase)!=len(part['items']) or len(base)!=6750 or len(partbase)!=1625:raise ValueError('adapter cardinality/key mismatch')
if any(k not in base or {key:value for key,value in base[k].items() if key!='source_order'}!=rec for k,rec in partbase.items()):raise ValueError('part is not exact aggregate subset')
replaced=split['replacement'];added=split['addition']; key=replaced['key'];newkey=added['key']
if base.get(key)!=replaced['preimage'] or newkey in base or newkey in partbase:raise ValueError('split preimage/collision')
changed=[key]+[v['key'] for v in hyphen['changes']]
if len(set(changed+[newkey]))!=4:raise ValueError('overlapping edits')
for c in hyphen['changes']:
 if base.get(c['key'])!=c['preimage']:raise ValueError('typographic preimage mismatch')
# The merged adapter uses numeric source_order. Insert the new paragraph
# between existing adjacent orders while preserving all other records verbatim.
idx=next(i for i,v in enumerate(original['items']) if v['key']==key)
old_order=original['items'][idx]['source_order'];following=original['items'][idx+1]['source_order'];new_order=(old_order+following)/2
if old_order!=3017 or following!=3018 or not old_order<new_order<following or any(v.get('source_order')==new_order for v in original['items']):raise ValueError('order preconditions failed')
newpart=copy.deepcopy(part); newmain=copy.deepcopy(original)
def patch_records(records,aggregate):
 result=[]
 for record in records:
  k=record['key']
  if k==key:
   v=copy.deepcopy(replaced['value']);w=copy.deepcopy(added['value'])
   if aggregate:v['source_order']=old_order;w['source_order']=new_order
   result.extend((v,w))
  elif k in changed:
   c=next(v for v in hyphen['changes'] if v['key']==k);v=copy.deepcopy(record);v['text']=c['text_after'];result.append(v)
  else:result.append(record)
 return result
newpart['items']=patch_records(newpart['items'],False);newmain['items']=patch_records(newmain['items'],True)
part_bytes=(json.dumps(newpart,ensure_ascii=False,indent=1)+'\n').encode();part_sha=hashlib.sha256(part_bytes).hexdigest()
parts=[p for p in newmain['parts'] if p.get('path')=='data/manifests/uncoded/pb-pcem-part-fgb-exatas-humanas.json']
if len(parts)!=1 or parts[0]['sha256']!=P or parts[0]['records']!=1625:raise ValueError('part descriptor mismatch')
parts[0]['sha256']=part_sha;parts[0]['records']=1626
virtual_bytes=(json.dumps(newmain,ensure_ascii=False,indent=1)+'\n').encode();virtual_sha=hashlib.sha256(virtual_bytes).hexdigest()
newby={x['key']:x for x in newmain['items']}; untouched=[k for k in base if k not in changed]
if len(newby)!=6751 or set(newby)!=set(base)|{newkey} or any(newby[k]!=base[k] for k in untouched):raise ValueError('out-of-target record changed')
partby={x['key']:x for x in newpart['items']}
if len(partby)!=1626 or any({k:v for k,v in newby[key].items() if k!='source_order'}!=value for key,value in partby.items()):raise ValueError('part/aggregate divergence')
# Scope an ephemeral adapter reader to a sentinel; no candidate bytes reach disk.
class MemoryFile:
 def read_text(self,*args,**kwargs):return virtual_bytes.decode()
sentinel='__pb_biology_preview_in_memory__.json'; original_safe=ingest.safe_path
virtual_source=copy.deepcopy(source);virtual_source['uncoded_items_path']=sentinel
def fake_safe(path,*args,**kwargs):return MemoryFile() if path==sentinel else original_safe(path,*args,**kwargs)
ingest.safe_path=fake_safe
try:
 errors=[];uncoded=ingest.source_uncoded_items([virtual_source],{'pb-pcem':cache},errors)
 expected_bad={f'ca:pb-pcem:section:{k}' for k in changed if k!=key}
 if {e.get('id') for e in errors}!=expected_bad or len(errors)!=2:raise ValueError('literal failures differ from expected known typographic mismatch')
 final=ingest.finalize_items(copy.deepcopy(cache['items']+uncoded),[virtual_source]); final=ingest.attach_hierarchy(final,[virtual_source]); newrecords={i['id']:i for i in final}
 if len(newrecords)!=len(final):raise ValueError('duplicate finalized ids')
finally:ingest.safe_path=original_safe
manifest=json.loads((ROOT/'data/bundles/ca-ce95aa72db0a5084067e.manifest.json').read_text());oldrecords={}
for p in manifest['parts']:
 path=ROOT/p['path'];h=hashlib.sha256();n=size=0
 if digest(path)!=p['sha256'] or path.stat().st_size!=p['bytes']:raise ValueError('receipt compressed shard mismatch')
 with gzip.open(path,'rb') as stream:
  for line in stream:
   h.update(line);n+=1;size+=len(line)
   if p['kind']=='items':
    obj=json.loads(line)
    if obj.get('source_id')=='pb-pcem':
     if obj['id'] in oldrecords:raise ValueError('duplicate receipt id')
     oldrecords[obj['id']]=obj
 if h.hexdigest()!=p['decoded_sha256'] or n!=p['records'] or size!=p['decoded_bytes']:raise ValueError('receipt decoded shard mismatch')
if len(oldrecords)!=7070:raise ValueError('unexpected receipt count')
changed_ids={f'ca:pb-pcem:section:{k}' for k in changed}; new_id=f'ca:pb-pcem:section:{newkey}'
if new_id not in newrecords or not (set(oldrecords)-changed_ids).issubset(newrecords):raise ValueError('unrelated IDs missing')
diffs=[i for i in sorted(set(oldrecords)-changed_ids) if canon(oldrecords[i])!=canon(newrecords[i])]
if diffs:raise ValueError(f'untouched finalized records changed: {len(diffs)}')
if set(newrecords)-set(oldrecords)!={new_id}:raise ValueError('unexpected new IDs')
report={'status':'preview_not_ingestible_expected_typographic_failures','source_id':'pb-pcem','source_sha256':S,'cache_sha256':C,
 'historical_receipt_sha256':R,'adapter_sha256_before':A,'part_sha256_before':P,
 'hypothetical_adapter_sha256':virtual_sha,'hypothetical_part_sha256':part_sha,
 'hypothetical_adapter_records':len(newmain['items']),'hypothetical_part_records':len(newpart['items']),
 'edited_keys':changed,'added_key':newkey,'source_order':{'previous':old_order,'new':new_order,'next':following},
 'untouched_adapter_records_identical':len(untouched),'literal_checked_adapter_records':len(uncoded),'literal_errors':errors,
 'historical_pb_record_count':len(oldrecords),'preview_finalized_record_count':len(newrecords),'untouched_finalized_records_identical':len(set(oldrecords)-changed_ids),
 'elapsed_seconds':round(time.monotonic()-start,2),
 'limitations':['No virtual adapter bytes, cache, receipt, bundle or publication were written.',
 'Two corrected p325 items are intentionally rejected by the current literal checker; DO NOT apply or package until explicit typographic equivalence is enforced and tested.',
 'This diagnostic read the stale cache only to compare source records. It does not authorize reuse or replace extraction configuration validation.',
 'Historical RAW is pinned to ca-7d; this is not an ECA transaction, relation/coverage preservation proof, or beta acceptance.',
 'The p317 segmentation is deliberately untouched and remains an editorial ambiguity.']}
out=ROOT/'var/jobs/pb-biology-memory-preview-20261105/result.json'
with out.open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'report':str(out.relative_to(ROOT)),'sha256':digest(out),'status':report['status'],'elapsed_seconds':report['elapsed_seconds'],'literal_errors':len(errors),'untouched_finalized_records_identical':report['untouched_finalized_records_identical']}))
