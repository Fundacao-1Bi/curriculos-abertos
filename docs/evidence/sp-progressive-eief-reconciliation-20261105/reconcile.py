#!/usr/bin/env python3
"""Reconcile historical PDF counts and checked item IDs; do not emit a census."""
import collections, hashlib, json
from pathlib import Path
R=Path(__file__).resolve().parents[3]
paths={'sidecar':'data/manifests/uncoded/sp-eief-structured-v4-items.json','receipt':'var/jobs/common-base-sp-refresh-20261105-r1/reconciliation/sp-curriculo-eief-isbn.json','primary':'docs/evidence/source-audit-sp-whole/sp-eief/primary-census.json','lists':'var/jobs/sp-ace01-eief-receipt-current-20261101T1650Z/receipt-output/primary-census-lists.json','preservation':'docs/evidence/common-base-20261105/sp-preservation.json','gate':'docs/evidence/common-base-20261105/progressive-release-check.json','manifest':'data/bundles/common-base-20261105/snapshot.manifest.json'}
def read(p):return json.loads((R/p).read_bytes())
def digest(p):return hashlib.sha256((R/p).read_bytes()).hexdigest()
x={k:read(v) for k,v in paths.items()}; source='sp-curriculo-eief-isbn'
assert digest(paths['manifest'])=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
assert digest(paths['sidecar'])=='e959cb409a1cfdff60c28f25a8545ffdb71e96c0f231336ff1f0238056e0b9e7'
assert digest(paths['lists'])=='56ec7026d5a63f0d2583c2a1c0b8202135d0aa871b6db0471761a7b448abc8c2'
assert x['preservation']['comparisons']['items']['passed'] and x['preservation']['candidate']['sha256']==digest(paths['manifest'])
assert x['sidecar']['artifact_sha256']==x['receipt']['artifact_sha256']==x['primary']['summary']['source_sha256']==x['lists']['artifact_sha256']
byid={'ca:'+source+':section:'+i['key']:i for i in x['sidecar']['items']}
units=x['receipt']['document_inventory']['units']
scopes=[s for s in x['gate']['scope_readiness'] if s['uf']=='SP' and s['stage'] in {'EI','EF'}]
rows=[]
for scope in scopes:
 stage,component=scope['stage'],scope['component']; part=stage+' — '+component
 u=next(u for u in units if u['part']==part and u['unit_id'].endswith(':definitions'))
 expected=x['primary']['summary']['definition_labels_by_part'][part]
 defs={i['item_id']:i for i in u['item_checks']}
 assert len(defs)==expected==u['expected_record_count']
 compunits=[u for u in units if u['part']==part and u['unit_id'].endswith(':competencies')]
 # Natureza competency records are assigned to the area, not Ciências component.
 comps={i['item_id']:i for u in compunits for i in u['item_checks'] if any(p.get('stage')==stage and p.get('component')==component for p in byid[i['item_id']]['positions'])}
 ids={**defs,**comps}
 position_mismatches=[]
 for iid,check in ids.items():
  item=byid[iid];assert hashlib.sha256(item['text'].encode()).hexdigest()==check['text_sha256'], (part,iid,'text')
  if not any(p.get('stage')==stage and ' '.join((p.get('component') or p.get('area') or '').split()).casefold()==' '.join(component.split()).casefold() for p in item['positions']): position_mismatches.append({'item_id':iid,'sidecar_positions':item['positions']})
 assert len(ids)==scope['item_count']
 lists=[]
 for u2 in compunits:
  for pr in u2['page_ranges']:
   lists += [a for a in x['lists']['competency_lists'] if a['heading_page']>=pr[0] and a['heading_page']<=pr[1]]
 rows.append({'stage':stage,'component':component,'pdf_definition_count':expected,'receipt_definition_ids':len(defs),'receipt_component_competency_ids':len(comps),'pdf_competency_lists':[{'heading':a['heading'],'page':a['heading_page'],'items':a['items']} for a in lists],'ids_and_text_hashes_match_sidecar':len(ids),'sidecar_position_label_mismatches':position_mismatches,'gate_scope_count':scope['item_count'],'gate_issues':scope['issues']})
result={'base_manifest_sha256':digest(paths['manifest']),'source_sha256':x['sidecar']['artifact_sha256'],'inputs':{k:{'path':v,'sha256':digest(v)} for k,v in paths.items()},'method':'Compare independently counted PDF definition labels and numbered lists with historical receipt IDs and text hashes, sidecar positions, preserved SP checkpoint and reported progressive scope counts. No new PDF review or bundle item traversal.','scopes':rows,'totals':{'definition_ids':sum(r['receipt_definition_ids'] for r in rows),'component_competency_ids':sum(r['receipt_component_competency_ids'] for r in rows),'gate_scope_records':sum(r['gate_scope_count'] for r in rows)},'limitations':['The historical automated PDF count and positions are not a fresh independent documentary or pedagogical review.','The preservation report is relied upon for unchanged SP payloads; this check does not independently read current shards.','Equality of counts and text hashes does not establish equality of scoped item sets, exhaustive eligible learning census, correct segmentation, literal positions, stratified samples, or complete primary review.','An area-level list is not assigned to a component by inference; source scope and inventory still need separate review.','No progressive census, source receipt, publication or candidate is issued.'],'progressive_census_emitted':False}
out=Path(__file__).with_name('reconciliation.json')
with out.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps(result['totals'],ensure_ascii=False))
