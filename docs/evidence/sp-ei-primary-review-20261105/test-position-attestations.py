import copy,hashlib,json,sys
from pathlib import Path
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sys.path.insert(0,str(R/'pipeline'))
from progressive_literal_attestation import verify_literal_attestation
sha=lambda b:hashlib.sha256(b).hexdigest();d=json.loads((H/'position-delta-draft-v4.json').read_bytes());r=json.loads((H/'position-attestations-report.json').read_bytes());by={x['item_id']:x for x in d['items']};source={'id':'sp-curriculo-eief-isbn','uf':'SP','sha256':d['source_sha256'],'local_path':'data/raw/SP/sp-curriculo-eief-isbn.pdf'};out=[]
for row in r['items']:
 x=by[row['item_id']];item=copy.deepcopy(x['preimage']['item']);item['positions']=x['proposed_positions'];s=row['sample_draft'];assert verify_literal_attestation(R,item,source,s,position_only=True)
 cases={}
 for case in ('position','code','component','page','pin','source'):
  i=copy.deepcopy(item);sample=copy.deepcopy(s);src=copy.deepcopy(source)
  if case=='position':i['positions'][0]['age_group']='wrong'
  if case=='code':i['code']='wrong'
  if case=='component':sample['component']='wrong'
  if case=='page':sample['page']+=1
  if case=='pin':sample['position_attestation']['sha256']='0'*64
  if case=='source':src['sha256']='0'*64
  cases[case]=not verify_literal_attestation(R,i,src,sample,position_only=True)
 out.append({'item_id':item['id'],'negative_controls':cases})
report={'position_report_sha256':sha((H/'position-attestations-report.json').read_bytes()),'items':out,'limit':'Negative controls establish rejection of changed bindings, not correctness of reviewer judgment or installation.'}
with (H/'position-attestations-negatives.json').open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print('negative controls passed',sum(sum(x['negative_controls'].values()) for x in out),'of',len(out)*6)
