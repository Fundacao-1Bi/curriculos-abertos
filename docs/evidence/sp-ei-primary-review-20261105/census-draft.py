import collections,hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sha=lambda b:hashlib.sha256(b).hexdigest()
def read(path,expected):
 b=(R/path).read_bytes();assert sha(b)==expected;return json.loads(b)
r=read('var/jobs/common-base-sp-refresh-20261105-r1/reconciliation/sp-curriculo-eief-isbn.json','7a50282af200c37477af43f9645c8d6cb79c41b977aa4b5feb5afbd2a93f4175')
s=read('data/manifests/uncoded/sp-eief-structured-v4-items.json','e959cb409a1cfdff60c28f25a8545ffdb71e96c0f231336ff1f0238056e0b9e7');byid={'ca:sp-curriculo-eief-isbn:section:'+x['key']:x for x in s['items']}
v=read('docs/evidence/sp-ei-primary-review-20261105/current-sample-verification.json','d85e6ce4c6253f6f3f2297d142372867b129ec08bc93d1e2eeb6966fab92d830');samples={x['item_id']:x for x in v['items']}
units=[u for u in r['document_inventory']['units'] if u['part'].startswith('EI — ') and u['unit_id'].endswith(':definitions')];output=[]
for u in units:
 component=u['part'][5:];groups=collections.defaultdict(list)
 for c in u['item_checks']:
  i=byid[c['item_id']]; assert i['kind']=='objetivo_aprendizagem';pos=next(p for p in i['positions'] if p['stage']=='EI');groups[pos['age_group']].append((c['item_id'],i))
 for age,items in sorted(groups.items()):
  choices=[(id,i) for id,i in items if id in samples];assert len(choices)==1
  id,item=choices[0];sample=samples[id];assert sample['literal_evidence_check'] and sample['draft_text_matches_current'];ev=next(e for e in sample['current_evidence'] if e.get('evidence_role')!='code_locator')
  output.append({'stage':'EI','component':component,'label':u['unit_id']+':'+age,'page_start':min(i['page'] for _,i in items),'page_end':max(i['page'] for _,i in items),'stratum':age,'excerpt':ev['excerpt'],'evidence_page':ev['page'],'expected_learning_count':len(items),'item_ids':[id for id,_ in items],'proposed_sample_id':id})
assert len(output)==15 and sum(u['expected_learning_count'] for u in output)==96
out={'schema':'sp-ei-progressive-census-proposal/1','source_sha256':r['artifact_sha256'],'bundle_sha256':'03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55','method':'historical independent primary census and existing receipt by definition; age strata bound to sidecar and common-base set verification','historical_primary_census_sha256':'6c652a2f66b47294dea83f62c38cdcb19077c902add042afe01ebe5cfcb0014a','historical_actor':r['actor_id'],'units':output,'status':'proposed_uninstalled','limits':['Stratification comes from sidecar positions, requiring independent review; proposed samples require independent position attestation and integration.','Historical censo labels and current ID set equality do not independently establish full scope of eligible uncoded learning or semantic completeness.','This is not an emitted progressive census, approval or SourceWhole update.']}
with (H/'census-draft.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print('proposed units',len(output),'learning',sum(u['expected_learning_count'] for u in output))
