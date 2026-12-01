#!/usr/bin/env python3
"""Relate source-first PB FGB headings to existing receipt records and samples.

This is an extraction/sample diagnostic, never an independent learning census.
It validates compressed/decoded shard pins and does not generate any corpus.
"""
import collections,gzip,hashlib,json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'pipeline'))
from progressive_delivery import documentary_role
D=pathlib.Path(__file__).resolve().parent
receipt=ROOT/'data/bundles/ca-ce95aa72db0a5084067e.manifest.json'
inventory=D/'inventory-fgb.json';toc=D/'toc-evidence.json';historical=D.parent/'eca-compatibility-20261105/coverage-samples-replay.json'
pins={receipt:'229be16dd485dcc7a673af08b0c16eac8a26578be9a8dbf55227fc79f75dc833',inventory:'76e233df12d3b35a173024606786d2af4d6287a93326eb78ad3b8ef5260361a6',toc:'a90628e355b431fc0b417a0c45ee7c9efc5af7a03524687ed061fd51092bae3b',historical:'41e6503647bf15cf7602920c7c614d2b6a9aaae3ef7b7a6632a378c533076fde'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for path,pin in pins.items():
 if sha(path)!=pin:raise ValueError('input hash mismatch: '+str(path))
m=json.loads(receipt.read_text());scope=json.loads(inventory.read_text());items={};seen=collections.Counter(); coll={k:hashlib.sha256() for k in ('items','relations')}
for part in m['parts']:
 path=(ROOT/part['path']).resolve()
 if not path.is_relative_to(ROOT/'data/bundles') or sha(path)!=part['sha256'] or path.stat().st_size!=part['bytes']:raise ValueError('compressed shard mismatch')
 h=hashlib.sha256();count=size=0
 with gzip.open(path,'rb') as stream:
  for line in stream:
   h.update(line);coll[part['kind']].update(line);count+=1;size+=len(line)
   obj=json.loads(line)
   if part['kind']=='items' and obj.get('source_id')=='pb-pcem':
    if obj['id'] in items:raise ValueError('duplicate target id')
    items[obj['id']]=obj
 if h.hexdigest()!=part['decoded_sha256'] or count!=part['records'] or size!=part['decoded_bytes']:raise ValueError('decoded shard mismatch')
for kind in coll:
 if coll[kind].hexdigest()!=m['content_identity'][f'{kind}_jsonl_sha256']:raise ValueError('collection mismatch')
if len(items)!=7070:raise ValueError('unexpected target count')
samples=m['verification']['samples'];rows=[]
for inv in scope['source_inventory']:
 label=inv['component_or_area'];relevant=[];sampled=[]
 for item in items.values():
  if documentary_role(item)!='learning':continue
  if any(p.get('stage')=='EM' and (p.get('component') or p.get('area'))==label for p in item.get('positions',[]) if isinstance(p,dict)):
   relevant.append(item)
 relevant_ids={i['id'] for i in relevant}
 for s in samples:
  if s.get('source_id')=='pb-pcem' and s.get('stage')=='EM' and s.get('component')==label and s.get('item_id') in relevant_ids:
   sampled.append(s)
 rows.append({'scope':label,'organization':inv['organization'],'extracted_learning_record_count':len(relevant),
              'sampled_learning_record_count':len(sampled),'sample_item_ids':[s['item_id'] for s in sampled],
              'sample_literal_true_count':sum(s.get('literal_text_in_page') is True for s in sampled),
              'heading_evidence':inv['evidence']})
all_sample_items=[items.get(s.get('item_id')) for s in samples if s.get('source_id')=='pb-pcem']
role_counts=collections.Counter(documentary_role(x) if x else 'missing_item' for x in all_sample_items)
report={'source_id':'pb-pcem','source_sha256':scope['source_sha256'],'receipt':str(receipt.relative_to(ROOT)),
 'receipt_sha256':pins[receipt],'scope_inventory_sha256':pins[inventory],'toc_evidence_sha256':pins[toc],
 'historical_literal_report_sha256':pins[historical], 'actor_type':'automated','shard_integrity':'passed',
 'receipt_pb_items':len(items),'receipt_samples':len(all_sample_items),'sample_documentary_roles':dict(role_counts),'scope_analysis':rows,
 'limits':['Extracted record counts are NOT an independent source census or proof of complete FGB coverage.',
 'Historical sample literal status is reused, not a fresh source check; scope positions and text require stratified independent review.',
 'Components/areas are evidence-backed proposal, not installed in inventory or publication; ECA currently has no PB-PCEM content.',
 'Itineraries, Projeto de Vida, complements, applicability, software journeys, SourceWhole and beta acceptance are not established.']}
p=D/'scope-sample-diagnostic.json'
with p.open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'sha256':sha(p),'scopes':len(rows),'sample_roles':dict(role_counts),'scopes_without_learning_sample':[r['scope'] for r in rows if not r['sampled_learning_record_count']]},ensure_ascii=False))
