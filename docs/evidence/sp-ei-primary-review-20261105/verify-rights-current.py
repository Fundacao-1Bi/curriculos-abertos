import gzip,hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sha=lambda b:hashlib.sha256(b).hexdigest();canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
m=(R/'data/bundles/common-base-20261105/snapshot.manifest.json').read_bytes();assert sha(m)=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
s=(R/'data/manifests/uncoded/sp-eief-structured-v4-items.json').read_bytes();assert sha(s)=='e959cb409a1cfdff60c28f25a8545ffdb71e96c0f231336ff1f0238056e0b9e7';items=[x for x in json.loads(s)['items'] if x['kind']=='direito_aprendizagem']; assert len(items)==36
expected={'ca:sp-curriculo-eief-isbn:section:'+x['key']:x for x in items}; found={};relations=[];counts={}
for p in json.loads(m)['parts']:
 if p['kind'] not in ('items','relations'):continue
 b=(R/p['path']).read_bytes();assert sha(b)==p['sha256'];d=gzip.decompress(b);assert sha(d)==p['decoded_sha256'];lines=d.splitlines();assert len(lines)==p['records'];counts[p['kind']]=counts.get(p['kind'],0)+1
 for line in lines:
  if b'ei-rights:' not in line and b'ei-field-rights:' not in line:continue
  x=json.loads(line)
  if p['kind']=='items' and x.get('id') in expected:found[x['id']]=x
  elif p['kind']=='relations':
   text=line.decode();matches=[id for id in expected if id in text]
   if matches:relations.append({'relation':x,'matched_right_ids':matches,'raw_sha256':sha(line)})
assert set(found)==set(expected)
rows=[]
for id,x in found.items():
 old=expected[id];rows.append({'id':id,'current_item':x,'current_canonical_sha256':sha(canon(x)),'sidecar_text_sha256':sha(old['text'].encode()),'current_text_matches_sidecar':old['text']==x['text'],'sidecar_key':old['key'],'sidecar_parent_key':old.get('parent_key'),'sidecar_positions':old['positions']})
out={'manifest_sha256':sha(m),'sidecar_sha256':sha(s),'shards_checked':counts,'rights':rows,'relations':relations,'limits':['Payload identity comparison against historical sidecar; not semantic classification, exhaustive primary census or proof of full text against the PDF.','Relation string match inventories explicit direct mentions, not all indirect hierarchy or inferred associations.']}
with (H/'rights-current-verification.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print('rights',len(rows),'text matches',sum(x['current_text_matches_sidecar'] for x in rows),'direct relations',len(relations),'shards',counts)
