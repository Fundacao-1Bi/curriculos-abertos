import gzip,hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parents[3]; here=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
m=(R/'data/bundles/common-base-20261105/snapshot.manifest.json').read_bytes();assert sha(m)=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
v=(here/'position-delta-draft.json').read_bytes();assert sha(v)=='fac7cd47f2b4f7fb30a4b837336fec58924f7ce067bac1e87fbf421c2ed2ccfe'
ids={x['item_id']:x for x in json.loads(v)['items']};found={}
for p in json.loads(m)['parts']:
 if p['kind']!='items':continue
 b=(R/p['path']).read_bytes();assert sha(b)==p['sha256'];d=gzip.decompress(b);assert sha(d)==p['decoded_sha256'];lines=d.splitlines();assert len(lines)==p['records']
 for line in lines:
  if b'sp-curriculo-eief-isbn' not in line:continue
  x=json.loads(line);id=x.get('id')
  if id in ids:
   assert id not in found and x['positions']==ids[id]['current_positions'];found[id]={'item':x,'raw_jsonl_sha256':sha(line),'canonical_item_sha256':sha(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())}
assert set(found)==set(ids)
out={'manifest_sha256':sha(m),'position_draft_sha256':sha(v),'preimages':found,'limits':['Identidade e payload, sem revisão independente documental ou instalação.']}
with (here/'current-preimages.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print('complete preimages',len(found))
