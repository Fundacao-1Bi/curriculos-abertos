#!/usr/bin/env python3
import json,hashlib,sys
from pathlib import Path
R=Path(__file__).resolve().parents[3]; D=Path(__file__).parent;sys.path.insert(0,str(R/'pipeline'))
from progressive_literal_attestation import verify_literal_attestation
sha=lambda b:hashlib.sha256(b).hexdigest()
pin=lambda p:{'path':str(p.relative_to(R)),'sha256':sha(p.read_bytes())}
d=json.loads((D/'ef12lp06a-attestation-draft.json').read_text()); a=d['attestation']
for x in a['anchors']:
 if x['role'] in ('stage','component','area'): x['visual_review']=pin(D/f"ef12lp06a-anchor-{x['role']}-peer.json")
a['scope_review']=pin(D/'ef12lp06a-scope-peer.json')
ap=D/'ef12lp06a-attestation-proposed.json'
with ap.open('x') as f:json.dump(a,f,ensure_ascii=False,indent=2);f.write('\n')
x=json.loads((D/'current-ef-drafts.json').read_text())['items']['ca:sp-curriculo-eief-isbn:section:org:lp:p89:t0:r5:EF12LP06A']['item']; x['positions']=json.loads((D/'ef12lp06a-position-delta-proposed.json').read_text())['proposed_positions']
s={'item_id':x['id'],'source_id':x['source_id'],'uf':'SP','code':x['code'],'text_sha256':a['text_sha256'],'artifact_sha256':a['artifact_sha256'],'page':89,'stage':'EF','component':'Língua Portuguesa','year_stratum':2,'literal_text_in_page':True,'position_attestation':pin(ap)}
source={'id':x['source_id'],'uf':'SP','sha256':a['artifact_sha256'],'local_path':'data/raw/SP/sp-curriculo-eief-isbn.pdf'}
ok=verify_literal_attestation(R,x,source,s,position_only=True)
r={'passed':ok,'status':'virtual_proposed_item_not_installed','attestation':pin(ap),'limits':['Validates only position against virtual postimage, not transaction, real sample installation, census completeness, literal text or acceptance.']}
with (D/'ef12lp06a-formal-draft-verification.json').open('x') as f:json.dump(r,f,ensure_ascii=False,indent=2);f.write('\n')
print(r)
