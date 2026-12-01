import copy,hashlib,json,sys
from pathlib import Path
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sys.path.insert(0,str(R/'pipeline'))
from progressive_ei_typographic_equivalence import make_ei_typographic_sample_reviewer
sha=lambda b:hashlib.sha256(b).hexdigest();out=H/'ei-adversarial-fixtures-v2';out.mkdir(exist_ok=False)
d=json.loads((H/'position-delta-draft-v4.json').read_bytes());texts={x['item_id']:x for x in json.loads((H/'text-remediation-draft.json').read_bytes())['items']};report=json.loads((H/'position-attestations-corrected-report.json').read_bytes());base=json.loads((H/'ei-typographic-real-report.json').read_bytes());row=report['items'][0];x=next(x for x in d['items'] if x['item_id']==row['item_id']);item=copy.deepcopy(x['preimage']['item']);item['positions']=x['proposed_positions'];item['text']=texts[item['id']]['proposed_text'];sample=copy.deepcopy(row['sample_draft']);sample['typographic_equivalence']=copy.deepcopy(base['proof']);source={'id':'sp-curriculo-eief-isbn','uf':'SP','sha256':d['source_sha256'],'local_path':'data/raw/SP/sp-curriculo-eief-isbn.pdf'};verify=make_ei_typographic_sample_reviewer(R);assert verify(item,source,sample)
def write(name,obj):
 p=out/name;raw=json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode();p.write_bytes(raw);return {'path':str(p.relative_to(R)),'sha256':sha(raw)}
results={}
s=copy.deepcopy(sample);census=json.loads((R/s['typographic_equivalence']['component_census']['path']).read_bytes());census['organizer_rows'][0]['labels'].append('forged');s['typographic_equivalence']['component_census']=write('forged-census.json',census);results['rehashed_forged_census']=not verify(item,source,s)
s=copy.deepcopy(sample);peer=json.loads((R/s['typographic_equivalence']['review']['path']).read_bytes());peer['actor_id']=item['review_events'][0]['actor_id'];s['typographic_equivalence']['review']=write('same-actor-review.json',peer);results['rehashed_creator_as_peer']=not verify(item,source,s)
s=copy.deepcopy(sample);s['component']='wrong';results['wrong_component']=not verify(item,source,s)
i=copy.deepcopy(item);i['evidence'][0]['bbox']=[0,0,1,1];results['changed_evidence']=not verify(i,source,sample)
assert all(results.values());(out/'results.json').write_text(json.dumps(results,indent=2)+'\n');print('adversarial',sum(results.values()),'of',len(results))
