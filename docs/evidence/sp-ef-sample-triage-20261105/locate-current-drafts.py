#!/usr/bin/env python3
import hashlib,json,gzip
from pathlib import Path
R=Path(__file__).resolve().parents[3];D=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
m=R/'data/bundles/common-base-20261105/snapshot.manifest.json';assert sha(m.read_bytes())=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
s=R/'docs/evidence/progressive-census-sp-eief-20261105/sample-review/sample-sidecar.json';z=json.loads(s.read_text());wanted={x['item_id']:x for x in z['samples']}; found={}; parts=[]
for part in json.loads(m.read_text())['parts']:
 if part['kind']!='items':continue
 p=R/part['path'];data=p.read_bytes();assert sha(data)==part['sha256']; raw=gzip.decompress(data);assert sha(raw)==part['decoded_sha256']; lines=raw.splitlines();assert len(lines)==part['records']
 parts.append({'path':part['path'],'sha256':part['sha256'],'decoded_sha256':part['decoded_sha256']})
 for line in lines:
  x=json.loads(line)
  if x['id'] in wanted:
   assert x['id'] not in found
   found[x['id']]={'shard':part['path'],'canonical_sha256':sha(canon(x)),'text_sha256':sha(x['text'].encode()),'text_hash_matches_draft':sha(x['text'].encode())==wanted[x['id']]['text_sha256'],'item':x}
assert set(found)==set(wanted)
out={'manifest_sha256':sha(m.read_bytes()),'sample_sidecar_sha256':sha(s.read_bytes()),'items_count':len(found),'text_hash_matches_count':sum(x['text_hash_matches_draft'] for x in found.values()),'shards':parts,'items':found,'limits':['Exact payload identity and matching draft hashes do not prove visual correctness, positions, scope or progressive acceptance.']}
with (D/'current-ef-drafts.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print(len(found),out['text_hash_matches_count'])
