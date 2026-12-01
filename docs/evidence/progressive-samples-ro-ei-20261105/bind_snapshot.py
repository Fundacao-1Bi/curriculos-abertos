#!/usr/bin/env python3
"""Bind proposed RO EI samples to one checksum-pinned immutable ECA shard."""
import gzip,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
base='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65'
manifest=f'{base}/snapshot.manifest.json';shard=f'{base}/items-00050.jsonl.gz'
sidepath='data/manifests/uncoded/ro-ei-complete-primary.json'
proppath='docs/evidence/progressive-samples-ro-ei-20261105/proposals.json'
def digest(p):
 h=hashlib.sha256()
 with (ROOT/p).open('rb') as f:
  for c in iter(lambda:f.read(1048576),b''):h.update(c)
 return h.hexdigest()
def read(p):return json.loads((ROOT/p).read_text())
m,side,proposal=map(read,(manifest,sidepath,proppath))
assert digest(manifest)==proposal['snapshot_manifest_sha256']
assert digest(sidepath)==proposal['sidecar_sha256']
part=next(p for p in m['parts'] if p['path']==shard and p['kind']=='items')
assert digest(shard)==part['sha256']
wanted={x['item_id']:x for x in proposal['samples']}; assert len(wanted)==20
adapter={'ca:ro-rcro-ei:section:'+i['key']:i for i in side['items']}
found={};duplicate=[]
with gzip.open(ROOT/shard,'rt',encoding='utf-8') as f:
 for line in f:
  item=json.loads(line);key=item['id']
  if key in wanted:
   if key in found:duplicate.append(key)
   found[key]=item
out=[]
for key, sample in wanted.items():
 item=found.get(key);original=adapter.get(key); checks={}
 if item and original:
  checks={'id':item['id']==key,'source':item.get('source_id')==sample['source_id'],
          'uf':item.get('uf')==sample['uf'],
          'text':hashlib.sha256(item['text'].encode()).hexdigest()==sample['text_sha256']==hashlib.sha256(original['text'].encode()).hexdigest(),
          'code':item.get('code')==sample['code']==original.get('code'),
          'positions':item.get('positions')==original.get('positions') and any(p.get('stage')==sample['stage'] and p.get('component')==sample['component'] for p in item['positions']),
          'page':any(e.get('source_id')==sample['source_id'] and e.get('page')==sample['page'] for e in item.get('evidence',[]))}
 out.append({'item_id':key,'checks':checks,'passed':bool(checks) and all(checks.values()),'item_present':bool(item),'adapter_item_present':bool(original)})
result={'snapshot_id':m['id'],'snapshot_manifest_sha256':digest(manifest),'shard':shard,'shard_sha256':digest(shard),
        'proposals_sha256':digest(proppath),'sidecar_sha256':digest(sidepath),'source_id':'ro-rcro-ei',
        'samples':out,'duplicates_in_shard':duplicate,'passed':all(x['passed'] for x in out) and not duplicate,
        'limits':['Checks this pinned shard only; selected IDs present there, not a whole-corpus duplicate-ID audit.', 'Primary-PDF literal checks are recorded separately in proposals.json; automated verification is not independent pedagogical review.', 'No samples inserted into bundle, census or publication; stratified coverage still needs assessment.']}
p=Path(__file__).with_name('snapshot-binding.json')
if p.exists():raise SystemExit('report exists; preserve evidence')
p.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'passed':result['passed'],'matched':sum(x['passed'] for x in out),'count':len(out),'duplicates':len(duplicate),'shard_sha256':result['shard_sha256']}))
