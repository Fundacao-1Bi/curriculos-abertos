#!/usr/bin/env python3
"""Read-only independent check of sample selection and a single pinned shard."""
import collections,gzip,hashlib,json,unicodedata
from pathlib import Path
import fitz
root=Path(__file__).resolve().parents[3]; here=Path(__file__).resolve().parent
base=root/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65'
read=lambda p:json.loads(p.read_text())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
norm=lambda s:' '.join(unicodedata.normalize('NFC',s).split())
p=read(here/'proposals.json'); binding=read(here/'snapshot-binding.json'); side=read(root/'data/manifests/uncoded/ro-ei-complete-primary.json'); inv=read(root/'docs/evidence/source-audit-ro/ei-whole-primary-inventory.json'); mf=base/'snapshot.manifest.json'; m=read(mf); pdf=root/'data/raw/RO/ro-rcro-ei.pdf'; shard=base/'items-00050.jsonl.gz'
assert sha(pdf)==p['artifact_sha256'] and sha(mf)==p['snapshot_manifest_sha256']==binding['snapshot_manifest_sha256']
assert sha(here/'proposals.json')==binding['proposals_sha256'] and sha(root/'data/manifests/uncoded/ro-ei-complete-primary.json')==p['sidecar_sha256']==binding['sidecar_sha256']
assert sha(shard)==binding['shard_sha256']==next(x['sha256'] for x in m['parts'] if x['path'].endswith('/items-00050.jsonl.gz') and x['kind']=='items')
primary={x['key'] for x in inv['primary_code_occurrences']};synthesis={x['key'] for x in inv['synthesis']}; groups=collections.defaultdict(list); bykey={x['key']:x for x in side['items']}
for i in side['items']:
 if i['kind']!='objetivo_aprendizagem' or len(i['positions'])!=1:continue
 pos=i['positions'][0]; age=pos.get('age_group'); risk='sintese' if i['key'] in synthesis else age if i['key'] in primary and age else None
 if pos.get('component') and risk:groups[pos['component'],risk].append(i['key'])
assert len(p['samples'])==20 and len({(x['component'],x['stratum']) for x in p['samples']})==20
wanted={x['item_id']:x for x in p['samples']}; found={};duplicates=[]
with gzip.open(shard,'rt',encoding='utf-8') as f:
 for line in f:
  item=json.loads(line)
  if item['id'] in wanted:
   if item['id'] in found:duplicates.append(item['id'])
   found[item['id']]=item
assert len(found)==20 and not duplicates
pdfdoc=fitz.open(pdf); rows=[]
for key,s in wanted.items():
 k=key.split(':section:',1)[1]; a=bykey[k]; b=found[key]; group=groups[s['component'],s['stratum']]; ranked=sorted(group,key=lambda z:hashlib.sha256(z.encode()).hexdigest())
 assert ranked[0]==k and len(group)==s['expected_count_in_stratum']
 # Explicit predicates avoid trusting the prior binding verdict.
 assert b['id']==key and b['source_id']==s['source_id'] and b['uf']==s['uf']
 assert b['code']==s['code']==a['code'] and b['text']==a['text'] and b['positions']==a['positions']
 assert hashlib.sha256(b['text'].encode()).hexdigest()==s['text_sha256']
 assert any(e.get('source_id')==s['source_id'] and e.get('page')==s['page'] for e in b['evidence'])
 assert norm(a['text']) in norm(pdfdoc[s['page']-1].get_text())
 if s['code']: assert s['code'] in norm(pdfdoc[s['page']-1].get_text())
 issue='footer_77_in_text' if k=='code-p74-17-1' else 'age_position_conflict' if k=='code-p98-3-1' else None
 rows.append({'item_id':key,'physical_page':s['page'],'stratum':s['stratum'],'selection_rank':1,'selection_pool_count':len(group),'literal_text_present':True,'snapshot_fields_match':True,'issue':issue})
result={'review':'independent_automated_sample_review','source_sha256':sha(pdf),'manifest_sha256':sha(mf),'shard_sha256':sha(shard),'proposal_sha256':sha(here/'proposals.json'),'binding_sha256':sha(here/'snapshot-binding.json'),'samples':rows,'issues':2,'limits':['Single shard, not a global duplicate audit.','Literal presence does not exclude decoration from extracted text.','Age and synthesis positions need physical layout review; source ambiguity remains.','Selection pools rely on the existing sidecar and primary inventory.']}
out=here/'independent-review.json';assert not out.exists();out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(sha(out))
