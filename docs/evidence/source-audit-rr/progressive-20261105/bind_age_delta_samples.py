#!/usr/bin/env python3
"""Bind draft RR samples to the virtual age-label delta, never to a successor."""
import copy,hashlib,json
from pathlib import Path
here=Path(__file__).resolve().parent; sha=lambda b:hashlib.sha256(b).hexdigest()
def require(ok,msg):
 if not ok:raise ValueError(msg)
files={'draft':here/'ei-census-and-samples-draft-v4.json','binding':here/'ei-eca-binding-v2-20261105.json','delta':here/'rr-ei-age-label-source-delta-20261105.json'}
pins={'draft':'d0638a3f34a9ebe451853ed7102fa92f9eafe1bf89c1c06898e5fc82aef88885','binding':'eea259704a5c841035df6710a90988b45bbda0c66e2a91cef962d52ec836907f','delta':'db948879a309cf6af280b57801f4f9ffc9e9be738247b3957a49f5c1bc232fc0'}
for k,p in files.items():require(sha(p.read_bytes())==pins[k],k+' changed')
d=json.loads(files['draft'].read_bytes());b=json.loads(files['binding'].read_bytes());delta=json.loads(files['delta'].read_bytes())
require(d['base_manifest_sha256']==b['manifest_sha256']==delta['base_manifest_sha256'] and b['draft_sha256']==pins['draft'],'base mismatch')
changes={c['item_id']:c for c in delta['changes']};require(len(changes)==32,'duplicates in delta')
samples=copy.deepcopy(d['sample_drafts']);modified=[]
for sample in samples:
 c=changes.get(sample['item_id'])
 if c is None:continue
 before,after=c['before'],c['after']
 require(before['positions']==sample['positions'] and before['evidence']==sample['evidence'] and before['code']==sample['code'] and sha(before['text'].encode())==sample['text_sha256'],'sample preimage mismatch')
 require(after['evidence']==before['evidence'] and after['text']==before['text'] and after['code']==before['code'],'unexpected changed fields')
 sample['positions']=copy.deepcopy(after['positions']);modified.append(sample['item_id'])
require(modified==['ca:rr-dcr-ei-ef:section:objective-p67-t0-r5'] and len(samples)==17,'unexpected modified sample')
out={'status':'virtual_sample_binding_not_receipt_not_successor','base_publication':d['base_publication'],'base_manifest_sha256':d['base_manifest_sha256'],'inputs_sha256':pins,'script_sha256':sha(Path(__file__).read_bytes()),'sample_count':len(samples),'samples_updated':modified,'sample_drafts':samples,'limits':['16 unchanged samples use the pinned original ECA binding; one is bound to the virtual delta postimage.','No actual successor, source receipt, sample acceptance, census approval, or evidence of relation preservation.','Contextual mappings remain unactivated and independent full census, positions, and source applicability remain pending.']}
payload=json.dumps(out,ensure_ascii=False,indent=2)+'\n';path=here/'rr-ei-age-delta-sample-binding-20261105.json'
if path.exists():require(path.read_text()==payload,'immutable output differs')
else:
 with path.open('x') as f:f.write(payload)
print(path,sha(payload.encode()),len(samples),len(modified))
