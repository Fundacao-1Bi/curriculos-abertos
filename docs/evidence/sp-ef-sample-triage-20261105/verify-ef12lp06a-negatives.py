#!/usr/bin/env python3
import json,hashlib,sys,copy
from pathlib import Path
R=Path(__file__).resolve().parents[3]; D=Path(__file__).parent;sys.path.insert(0,str(R/'pipeline'))
from progressive_literal_attestation import verify_literal_attestation
sha=lambda b:hashlib.sha256(b).hexdigest()
a=json.loads((D/'ef12lp06a-attestation-proposed.json').read_text());x=json.loads((D/'current-ef-drafts.json').read_text())['items']['ca:sp-curriculo-eief-isbn:section:org:lp:p89:t0:r5:EF12LP06A']['item'];x['positions']=json.loads((D/'ef12lp06a-position-delta-proposed.json').read_text())['proposed_positions']
s={'item_id':x['id'],'source_id':x['source_id'],'uf':'SP','code':x['code'],'text_sha256':a['text_sha256'],'artifact_sha256':a['artifact_sha256'],'page':89,'stage':'EF','component':'Língua Portuguesa','year_stratum':2,'literal_text_in_page':True,'position_attestation':{'path':str((D/'ef12lp06a-attestation-proposed.json').relative_to(R)),'sha256':sha((D/'ef12lp06a-attestation-proposed.json').read_bytes())}}
t={'id':x['source_id'],'uf':'SP','sha256':a['artifact_sha256'],'local_path':'data/raw/SP/sp-curriculo-eief-isbn.pdf'}
assert verify_literal_attestation(R,x,t,s,position_only=True)
results={}
for name in ['text','years','component','code','pdf_hash','attestation_hash','page']:
 i,j,k=copy.deepcopy(x),copy.deepcopy(s),copy.deepcopy(t)
 if name=='text':i['text']+='x'
 if name=='years':i['positions'][0]['years']=[2]
 if name=='component':i['positions'][0]['component']='Arte'
 if name=='code':j['code']='EF12LP18'
 if name=='pdf_hash':k['sha256']='0'*64
 if name=='attestation_hash':j['position_attestation']['sha256']='0'*64
 if name=='page':j['page']=88
 results[name]=not verify_literal_attestation(R,i,k,j,position_only=True)
assert all(results.values())
with (D/'ef12lp06a-negative-controls.json').open('x') as f:json.dump({'passed':True,'controls_rejected':results,'limits':['Mutations are in-memory; no integrated ingestion or actual candidate proof.']},f,indent=2);f.write('\n')
print(results)
