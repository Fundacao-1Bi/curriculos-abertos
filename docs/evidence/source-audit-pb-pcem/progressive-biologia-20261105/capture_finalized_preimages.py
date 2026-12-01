#!/usr/bin/env python3
"""Capture selected PB RAW records with verified shard/collection hashes.

This creates no corpus, adapter, candidate or receipt. The output remains a
selective preimage, with its identity tied to the historical receipt.
"""
import gzip,hashlib,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[4]; D=pathlib.Path(__file__).resolve().parent
R='229be16dd485dcc7a673af08b0c16eac8a26578be9a8dbf55227fc79f75dc833';SC='0eb250dc466f4e0ba3d514b9c30c13107f7a7cf945661110fdceed4514cebf41';S='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8'
manifest=ROOT/'data/bundles/ca-ce95aa72db0a5084067e.manifest.json';sidecar=D/'biology-sample-sidecar.json'
def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
if sha(manifest)!=R or sha(sidecar)!=SC:raise ValueError('input pin mismatch')
m=json.loads(manifest.read_text());s=json.loads(sidecar.read_text());source=[x for x in m['sources'] if x.get('id')=='pb-pcem']
if len(source)!=1 or source[0].get('sha256')!=S or s.get('manifest_sha256')!=R or s.get('publication')!=m['id'] or s.get('artifact_sha256')!=S:raise ValueError('source or receipt mismatch')
keys=['pb-pcem-fgbx-biologia-linha-025-obj-03','pb-pcem-fgbx-biologia-linha-036-obj-02','pb-pcem-fgbx-biologia-linha-036-obj-04',
      'pb-pcem-fgbx-biologia-linha-025-obj-02','pb-pcem-fgbx-biologia-linha-025-objeto','pb-pcem-fgbx-biologia-linha-018']
required={f'ca:pb-pcem:section:{key}' for key in keys}|{x['item_id'] for x in s['samples']}
selected={};collection={k:hashlib.sha256() for k in ('items','relations')}
for part in m['parts']:
 path=(ROOT/part['path']).resolve();decoded=hashlib.sha256();count=size=0
 if not path.is_relative_to(ROOT/'data/bundles') or sha(path)!=part['sha256'] or path.stat().st_size!=part['bytes']:raise ValueError('shard checksum mismatch')
 with gzip.open(path,'rb') as stream:
  for line in stream:
   decoded.update(line);collection[part['kind']].update(line);count+=1;size+=len(line)
   if part['kind']=='items':
    row=json.loads(line)
    if row.get('id') in required:
     if row['id'] in selected or row.get('source_id')!='pb-pcem':raise ValueError('duplicate or wrong source')
     selected[row['id']]={'payload':row,'semantic_sha256':hashlib.sha256(canonical(row)).hexdigest()}
 if decoded.hexdigest()!=part['decoded_sha256'] or count!=part['records'] or size!=part['decoded_bytes']:raise ValueError('decoded shard mismatch')
if any(collection[k].hexdigest()!=m['content_identity'][f'{k}_jsonl_sha256'] for k in collection) or set(selected)!=required:raise ValueError('collection or selected ID mismatch')
result={'kind':'selective-preimages-not-publication','source_id':'pb-pcem','source_sha256':S,
 'historical_receipt':m['id'],'historical_receipt_sha256':R,'sample_sidecar_sha256':SC,
 'source_metadata_sha256':hashlib.sha256(canonical(source[0])).hexdigest(),'items':selected,
 'limits':['Only selected records; no corpus, source receipt, candidate or ECA binding is created.',
 'Historical receipt is pinned to ca-7d; input to a future transformer must match every complete preimage and the effective ECA transaction.',
 'No sample, relation, candidate, or publication is accepted by this capture.']}
out=ROOT/'var/jobs/pb-biology-finalized-preimages-20261105/preimages.json'
with out.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'path':str(out.relative_to(ROOT)),'sha256':sha(out),'records':len(selected)}))
