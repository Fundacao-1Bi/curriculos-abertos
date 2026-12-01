#!/usr/bin/env python3
import hashlib,json,collections,re
from pathlib import Path
root=Path(__file__).resolve().parents[3]
p=root/'data/manifests/uncoded/sp-eief-structured-v4-items.json'; data=p.read_bytes(); assert hashlib.sha256(data).hexdigest()=='e959cb409a1cfdff60c28f25a8545ffdb71e96c0f231336ff1f0238056e0b9e7'
items=json.loads(data)['items']; groups=collections.defaultdict(list)
for x in items:
 if x.get('kind')!='objetivo_aprendizagem': continue
 for pos in x.get('positions',[]):
  if pos.get('stage')=='EI' and pos.get('component') and pos.get('age_group'):
   component = 'Traços, sons, cores e formas' if pos['component'] == 'TRAÇOS, SONS. CORES E FORMAS' else pos['component']
   groups[(component,pos['age_group'])].append(x)
rows=[]
for (component,age),xs in sorted(groups.items()):
 clean=[x for x in xs if not re.search(r'\w-\s+\w',x['text'])]
 same=[x for x in clean if x.get('source_context',{}).get('age_header_key','').startswith('org:ei:p'+str(x['page'])+':')]
 pool=same or clean or xs
 x=min(pool,key=lambda x:hashlib.sha256((component+'|'+age+'|'+x['key']).encode()).digest())
 rows.append({'component':component,'age_group':age,'eligible_sidecar_records':len(xs),'clean_text_candidates':len(clean),'clean_same_page_candidates':len(same),'selected_contains_wrap_hyphen':bool(re.search(r'\w-\s+\w',x['text'])),'selected_same_page':x.get('source_context',{}).get('age_header_key','').startswith('org:ei:p'+str(x['page'])+':'),'selected_key':x['key'],'code':x['code'],'page':x['page'],'text_sha256':hashlib.sha256(x['text'].encode()).hexdigest(),'evidence':x['evidence'],'position':x['positions'],'source_context':x.get('source_context')})
out={'source_sha256':'f66612bba5f7a5e282a05bdcdfaad9761f34a2097b701f02b55321f1d9ffb500','sidecar_sha256':hashlib.sha256(data).hexdigest(),'method':'prefer clean same-page then clean other-page then any; sha256-first per field and age group; sidecar selection; mapping of printed TS label corroborated in current-scope-set-verification.json','strata':rows,'limits':['Draft selection, not sample or census; selection and sidecar require binding to current item, independent textual and position review, and census verification.','Sidecar age and field labels require primary evidence; no literal or position attestation is asserted.']}
with Path(__file__).with_name('stratified-draft-v4.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print(len(rows),sum(x['eligible_sidecar_records'] for x in rows))
