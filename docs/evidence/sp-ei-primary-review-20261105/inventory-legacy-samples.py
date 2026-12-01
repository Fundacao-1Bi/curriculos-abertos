import gzip,hashlib,json,collections
from pathlib import Path
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sha=lambda b:hashlib.sha256(b).hexdigest();canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
raw=(R/'data/bundles/common-base-20261105/snapshot.manifest.json').read_bytes();assert sha(raw)=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55';m=json.loads(raw);samples=[s for s in m['verification']['samples'] if s.get('uf')=='SP'];ids={s['item_id'] for s in samples};found={}
for p in m['parts']:
 if p['kind']!='items':continue
 b=(R/p['path']).read_bytes();assert sha(b)==p['sha256'];z=gzip.decompress(b);assert sha(z)==p['decoded_sha256'];lines=z.splitlines();assert len(lines)==p['records']
 for line in lines:
  if b'sp-' not in line:continue
  item=json.loads(line);id=item.get('id')
  if id in ids:
   assert id not in found;found[id]={'item':item,'canonical_sha256':sha(canon(item)),'raw_jsonl_sha256':sha(line)}
missing=sorted(ids-set(found));out={'manifest_sha256':sha(raw),'sample_count':len(samples),'unique_ids':len(ids),'samples':samples,'preimages':found,'missing_ids':missing,'limits':['Records and original sample objects preserved for review; no invalidation or installation.','Samples can be context and are not automatically eligible learning.']}
with (H/'legacy-sp-sample-inventory.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print('samples',len(samples),'unique',len(ids),'found',len(found),'missing',len(missing))
