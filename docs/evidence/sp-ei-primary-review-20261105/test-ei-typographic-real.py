import copy,hashlib,json,sys
from pathlib import Path
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sys.path.insert(0,str(R/'pipeline'))
from progressive_ei_typographic_equivalence import make_ei_typographic_sample_reviewer
sha=lambda b:hashlib.sha256(b).hexdigest()
def pin(p):
 p=R/p;return {'path':str(p.relative_to(R)),'sha256':sha(p.read_bytes())}
d=json.loads((H/'position-delta-draft-v4.json').read_bytes());by={x['item_id']:x for x in d['items']};text={x['item_id']:x for x in json.loads((H/'text-remediation-draft.json').read_bytes())['items']};r=json.loads((H/'position-attestations-corrected-report.json').read_bytes());pkg='docs/evidence/sp-ei-primary-review-20261105/typographic-package-v3-all/'
proof={'version':'reviewed-ei-line-wrap-spans/1','candidate':pin(pkg+'candidate.json'),'review':pin(pkg+'review-adapted.json'),'sample':pin(pkg+'sample.json'),'source_sidecar':pin('data/manifests/uncoded/sp-eief-structured-v4-items.json'),'component_census':pin('docs/evidence/source-audit-sp-whole/sp-eief/primary-census.json')}
source={'id':'sp-curriculo-eief-isbn','uf':'SP','sha256':d['source_sha256'],'local_path':'data/raw/SP/sp-curriculo-eief-isbn.pdf'};verify=make_ei_typographic_sample_reviewer(R);result=[]
for row in r['items']:
 x=by[row['item_id']];item=copy.deepcopy(x['preimage']['item']);item['positions']=x['proposed_positions'];item['text']=text[item['id']]['proposed_text'];s=copy.deepcopy(row['sample_draft']);s['typographic_equivalence']=proof
 accepted=verify(item,source,s);bad=copy.deepcopy(item);bad['positions'][0]['age_group']='wrong';negative=not verify(bad,source,s);result.append({'item_id':item['id'],'accepted':accepted,'wrong_age_rejected':negative})
print('accepted',sum(x['accepted'] for x in result),'negatives',sum(x['wrong_age_rejected'] for x in result))
assert len(result)==6 and all(x['accepted'] and x['wrong_age_rejected'] for x in result)
with (H/'ei-typographic-real-report.json').open('x') as f:json.dump({'results':result,'proof':proof,'limits':['Virtual corrected items only, no installation or runtime publication.']},f,ensure_ascii=False,indent=2);f.write('\n')
