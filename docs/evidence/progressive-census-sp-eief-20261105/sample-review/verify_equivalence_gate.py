#!/usr/bin/env python3
"""Validate reviewed SP sample equivalence against ECA without changing corpus."""
import copy, gzip, hashlib, json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'pipeline'))
from progressive_typographic_equivalence import make_typographic_sample_reviewer

def sha(b):return hashlib.sha256(b).hexdigest()
def fsha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
 return h.hexdigest()
base='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
manifest_sha='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
dir='docs/evidence/progressive-census-sp-eief-20261105/sample-review/'
pins={'candidate':{'path':dir+'hyphenation-delta-candidate.json','sha256':'47cb2a3009103968752e197228cb1d27a058da480c32deea13e7f94ea2ce6d65'},
      'review':{'path':'var/jobs/sp-hyphen-peer-20261105/peer-review.json','sha256':'12b71800f7bbc57701d4c076adc318fc1f91c99e80edb3697b1e74af07b39cdb'},
      'sample':{'path':dir+'sample-sidecar.json','sha256':'2496baed76fb397efd30a4faead391160a2f619801f81142db7f9d5afbbf7109'},
      'source_sidecar':{'path':'data/manifests/uncoded/sp-eief-structured-v4-items.json','sha256':'e959cb409a1cfdff60c28f25a8545ffdb71e96c0f231336ff1f0238056e0b9e7'},
      'component_census':{'path':'docs/evidence/source-audit-sp-whole/sp-eief/primary-census.json','sha256':'6c652a2f66b47294dea83f62c38cdcb19077c902add042afe01ebe5cfcb0014a'}}
assert fsha(ROOT/base)==manifest_sha
m=json.loads((ROOT/base).read_text()); assert m['id']=='ca-update-eca79f490623fc39addc954989d5e83f'
for pin in pins.values():assert fsha(ROOT/pin['path'])==pin['sha256']
candidate=json.loads((ROOT/pins['candidate']['path']).read_text());old=json.loads((ROOT/pins['sample']['path']).read_text())
proposals={i['item_id']:i for i in candidate['items']};samples={s['item_id']:s for s in old['samples']};assert len(proposals)==19 and set(proposals)<=set(samples)
source=next(s for s in m['sources'] if s['id']==candidate['source_id']);assert source['sha256']==candidate['source_sha256']
items={};collection=hashlib.sha256();shards=0
for part in m['parts']:
 if part['kind']!='items':continue
 path=ROOT/part['path'];assert fsha(path)==part['sha256'] and path.stat().st_size==part['bytes']
 decoded=hashlib.sha256();size=count=0
 with gzip.open(path,'rb') as stream:
  for line in stream:
   decoded.update(line);collection.update(line);size+=len(line);count+=1
   item=json.loads(line)
   if item.get('id') in proposals:
    assert item['id'] not in items;items[item['id']]=item
 assert decoded.hexdigest()==part['decoded_sha256'] and size==part['decoded_bytes'] and count==part['records'];shards+=1
assert collection.hexdigest()==m['content_identity']['items_jsonl_sha256'] and set(items)==set(proposals)
verify=make_typographic_sample_reviewer(ROOT);ok=0;negative=0
for item_id,p in proposals.items():
 item=copy.deepcopy(items[item_id]);sample=copy.deepcopy(samples[item_id]);assert sha(item['text'].encode())==p['before_text_sha256']
 item['text']=p['proposed_text'];sample['text_sha256']=p['proposed_text_sha256'];sample['literal_text_in_page']=False
 sample['typographic_equivalence']={'version':'reviewed-line-wrap-spans/1',**pins}
 assert verify(item,source,sample),item_id
 ok+=1
 for name in ('text','code','evidence','position','page','year','pin'):
  changed=copy.deepcopy(item);s=copy.deepcopy(sample)
  if name=='text':changed['text']+='!'
  elif name=='code':changed['code']='incorrect'
  elif name=='evidence':changed['evidence']=[]
  elif name=='position':changed['positions']=[]
  elif name=='page':s['page']+=1
  elif name=='year':s['year_stratum']=99
  else:s['typographic_equivalence']['review']['sha256']='0'*64
  assert not verify(changed,source,s),(item_id,name);negative+=1
report={'actor_type':'automated','method':'Verified ECA items and reviewed typographic proof; proposed text only in memory, original evidence preserved; seven negatives per item.', 'base_publication':m['id'],'manifest_sha256':manifest_sha,'source_id':source['id'],'source_sha256':source['sha256'],'pins':pins,'reviewer_sha256':fsha(ROOT/'pipeline/progressive_typographic_equivalence.py'),'base_items_shards_checked':shards,'reviewed_items_passed':ok,'negative_controls_rejected':negative,'published_data_changed':False,'limits':['In-memory proof only; no corrected receipt, candidate, corpus or publication created.','Does not verify outside-target preservation, full census or execution of the ingestion path.','The 19 lexical judgments depend on the pinned independent automated review.']}
out=ROOT/dir/'equivalence-gate-eca-verification-v5.json'
with out.open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'items':ok,'negative_controls':negative,'shards':shards,'report':str(out.relative_to(ROOT)),'sha256':fsha(out)}))
