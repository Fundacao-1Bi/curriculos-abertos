#!/usr/bin/env python3
"""Verify TO-EI source-only denominator against pinned ECA; no corpus writes."""
import collections, gzip, hashlib, json, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[4]
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
RECEIPT = ROOT / 'data/manifests/reconciliation/to-dct-ei.json'
DENOM = ROOT / 'docs/evidence/source-audit-to/independent-source-denominator.json'
PDF = ROOT / 'data/raw/TO/to-dct-ei.pdf'
EXPECTED = {'manifest':'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952','receipt':'19a3ce06dc99b4f39c1ebe0594284603c4fa9fc69db251473120f2ed3f684d68','denominator':'d18c1d7082429a50544412e7bb16927d4e2c1750a8542e1b4b073b86d2abef4d','pdf':'42b3e65fce43bf993518bb6e0426d90ab8069c5ec319906b1ffcdbc87d35d3bc'}
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
for name,path in [('manifest',MANIFEST),('receipt',RECEIPT),('denominator',DENOM),('pdf',PDF)]:
 if digest(path)!=EXPECTED[name]:raise ValueError(f'{name} identity mismatch')
m=json.loads(MANIFEST.read_bytes()); rec=json.loads(RECEIPT.read_bytes()); den=json.loads(DENOM.read_bytes())
if rec['artifact_sha256']!=EXPECTED['pdf'] or den['artifact_sha256']!=EXPECTED['pdf']:raise ValueError('source pin mismatch')
checks={}
for part in rec['parts']:
 for check in part.get('item_checks',[]):
  if check['item_id'] in checks:raise ValueError('duplicate receipt item check')
  checks[check['item_id']]=check['text_sha256']
items=[]; shards=0; collection=hashlib.sha256()
for part in m['parts']:
 if part['kind']!='items':continue
 path=(ROOT / part['path']).resolve()
 if not path.is_relative_to(ROOT/'data/bundles') or path.stat().st_size!=part['bytes'] or digest(path)!=part['sha256']:raise ValueError('compressed shard mismatch')
 decoded=hashlib.sha256(); size=count=0
 with gzip.open(path,'rb') as f:
  for line in f:
   decoded.update(line);collection.update(line);size+=len(line);count+=1
   obj=json.loads(line)
   if obj.get('source_id')=='to-dct-ei':items.append(obj)
 if decoded.hexdigest()!=part['decoded_sha256'] or size!=part['decoded_bytes'] or count!=part['records']:raise ValueError('decoded shard mismatch')
 shards+=1
if collection.hexdigest()!=m['content_identity']['items_jsonl_sha256']:raise ValueError('items collection digest mismatch')
if len({i['id'] for i in items})!=len(items):raise ValueError('duplicate source ids')
actual={i['id']:hashlib.sha256(i['text'].encode()).hexdigest() for i in items}
missing=sorted(set(checks)-set(actual));extra=sorted(set(actual)-set(checks));changed=sorted(k for k in checks.keys() & actual.keys() if checks[k]!=actual[k])
fields=den['coded_objectives_by_field']; objective=[i for i in items if i.get('kind')=='objetivo_aprendizagem']; grouped=collections.defaultdict(list)
for item in objective:
 for pos in item.get('positions',[]):
  if pos.get('stage')=='EI' and pos.get('component') in fields:grouped[pos['component']].append(item)
rows=[]
for field,codes in fields.items():
 group=grouped[field]; actual_codes=[i.get('code') for i in group]; expected_codes=set(codes)
 rows.append({'field':field,'expected_count':len(codes),'actual_count':len(group),'duplicate_codes':[k for k,v in collections.Counter(actual_codes).items() if v>1],'missing_codes':sorted(expected_codes-set(actual_codes)),'extra_codes':sorted(set(actual_codes)-expected_codes),'items':[{'id':i['id'],'code':i.get('code'),'text_sha256':actual[i['id']],'positions':i.get('positions',[]),'evidence':i.get('evidence',[])} for i in sorted(group,key=lambda x:x['code'])]})
report={'scope':'TO-EI ECA source-only binding, no candidate creation','pins':EXPECTED,'publication':m['id'],'source_id':'to-dct-ei','verified_item_shards':shards,'receipt_item_count':len(checks),'artifact_source_item_count':len(items),'receipt_missing_ids':missing,'receipt_extra_ids':extra,'receipt_text_mismatches':changed,'objective_total':len(objective),'fields':rows,'limitations':['Automated comparison to existing source-only denominator; not a new visual or human review.','No progressive acceptance, stratified sampling or current legal applicability established.']}
print(json.dumps(report,ensure_ascii=False,indent=2))
