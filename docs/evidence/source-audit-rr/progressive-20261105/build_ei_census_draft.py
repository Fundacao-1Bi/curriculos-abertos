#!/usr/bin/env python3
"""Bind prior independent RR EI physical census to source-level items, no mutation.

This is a review draft, not an active manifest or beta gate approval. Granularity:
one complete printed objective, with continuing fragments, per census anchor.
"""
import collections, hashlib, json, sys
from pathlib import Path
import fitz
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'pipeline'))
import ingest
PINS={
 'pdf':('data/raw/RR/rr-dcr-ei-ef.pdf','e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112'),
 'sidecar':('data/manifests/uncoded/rr-ei-organizers-age-v2-items.json','98992856b485be462bac63fdaaf071c8c375d7584f8a01cadab70bedcc60a206'),
 'census':('docs/evidence/source-audit-rr/independent-source-census-page-grid.json','5836ec0180b589ee5bca242890af43db4cc79d49b4292f2b92e7c8987f4d4544'),
 'audit':('docs/evidence/source-audit-rr/independent-final-summary.json','0b6393d9c4d51de12a553945002804f8a778f8eb156de726fa0e0b58652c896d'),
 'cache':('data/extracted/e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112-page-cell-v1.5.0.json','83bb0cf2a7ec9ea816eae7784f9b1b68aebeb3722df8f9b986b5157d4067b7b2'),
 'prior_binding':('var/jobs/rr-ei-progressive-check-20261105/report.json','ff376190bd8eb0dbe4f03df5b31c7258052f4b16df83a127d8e92ccbbe534107'),
}
def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()
def require(v,msg):
 if not v: raise ValueError(msg)
paths={k:ROOT/p for k,(p,_) in PINS.items()}
hashes={k:sha(p) for k,p in paths.items()}
for k,(_,expected) in PINS.items(): require(expected is None or hashes[k]==expected,'changed '+k)
previous=json.loads(paths['prior_binding'].read_text())
require(previous['base_manifest_sha256']=='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952' and previous['sidecar_sha256']==hashes['sidecar'] and previous['expected_ids_found_in_eca']==346 and not previous['expected_ids_missing_from_eca'] and not previous['collisions'] and not previous['field_differences_for_shared_ids'],'prior binding incompatible')
census=json.loads(paths['census'].read_text()); audit=json.loads(paths['audit'].read_text())
require(census['counts']['objective_anchors']==90 and len(census['primary_organizers'])==15 and audit['failed_checks']==0 and audit['candidate_sha256']==hashes['sidecar'],'census/audit incompatible')
source=next(s for s in ingest.load_sources() if s['id']=='rr-dcr-ei-ef')
require(source['sha256']==hashes['pdf'],'source changed')
cache=json.loads(paths['cache'].read_text()); failures=[]
items=ingest.finalize_items(ingest.source_uncoded_items([source],{source['id']:cache},failures),[source])
require(not failures and len(items)==346,'source loader failure')
objectives=[i for i in items if i['kind']=='objetivo_aprendizagem']; require(len(objectives)==90,'unexpected objectives')
by_anchor=collections.defaultdict(list)
for item in objectives:
 for page in {e['page'] for e in item['evidence']}: by_anchor[(page,item['code'])].append(item)
physical_rows={(r['page'],r['table'],r['row']):r for r in census['physical_rows']}
organizers={x['id']:x for x in census['primary_organizers']}
bound=collections.defaultdict(list); used=set()
for a in census['objective_code_anchors']:
 key=(a['page'],a['code']); matches=by_anchor[key]
 require(len(matches)==1,'ambiguous anchor '+str(key)); item=matches[0]
 require(item['id'] not in used,'item bound twice'); used.add(item['id'])
 row=physical_rows[(a['page'],a['table'],a['row'])]; organizer=organizers[row['organizer']]
 position=item['positions'][0]; require(position['position_evidence']['field']['page']==organizer['page'],'field-page mismatch')
 bound[organizer['id']].append(item)
require(len(used)==90 and len(bound)==15,'incomplete one-to-one binding')
units=[]; drafts=[]
with fitz.open(paths['pdf']) as doc:
 for org in census['primary_organizers']:
  records=bound[org['id']]; records.sort(key=lambda x:x['id']); p=records[0]['positions'][0]
  require(all(x['positions'][0]['component']==p['component'] and x['positions'][0]['age_group']==p['age_group'] for x in records),'stratum mixed')
  unit={'organizer':org['id'],'field_header_page':org['page'],'field_header':org['field_heading'],'age_heading':org['group_heading'],'source_field_label':p['component'],'age_group':p['age_group'],'age_min_months':p['age_min_months'],'age_max_months':p['age_max_months'],'expected_learning_count':len(records),'item_ids':[x['id'] for x in records]}
  units.append(unit)
  sample=records[0]; ok=ingest.evidence_check(sample,cache,doc)
  drafts.append({'item_id':sample['id'],'code':sample['code'],'text_sha256':hashlib.sha256(sample['text'].encode()).hexdigest(),'positions':sample['positions'],'evidence':sample['evidence'],'pdf_normalized_evidence_check':ok,'selection':'lexicographically first item ID in physical organizer','stratum':org['id']})
 # Directed risk samples: printed code anomaly and objective continued on next page.
 for item_id in ('ca:rr-dcr-ei-ef:section:objective-p95-t0-r0','ca:rr-dcr-ei-ef:section:objective-p78-t0-r6'):
  found=[x for x in objectives if x['id']==item_id]; require(len(found)==1,'risk item missing'); sample=found[0]
  require(sample['code'] in ('E103ET04','EI03CG02'),'risk code changed')
  drafts.append({'item_id':sample['id'],'code':sample['code'],'text_sha256':hashlib.sha256(sample['text'].encode()).hexdigest(),'positions':sample['positions'],'evidence':sample['evidence'],'pdf_normalized_evidence_check':ingest.evidence_check(sample,cache,doc),'selection':'directed source risk: anomalous printed code or multipage continuation','stratum':'directed-risk'})
require(sum(x['expected_learning_count'] for x in units)==90,'bad total')
out={'status':'source_level_draft_not_gate_binding','actor':'automated independent continuation','source_id':source['id'],'artifact_sha256':hashes['pdf'],'base_publication':previous['base_publication'],'base_manifest_sha256':previous['base_manifest_sha256'],'input_sha256':hashes,'independent_unit':'printed learning objective with continuing fragments, one per source-only physical anchor','units':units,'sample_drafts':drafts,'counts':{'objectives':90,'organizers':15,'normalized_evidence_checks_passed':sum(x['pdf_normalized_evidence_check'] for x in drafts)},'limits':['The source-only blind census was frozen before candidate review; the page-grid census used here corrects geometry after comparison with the candidate, preserving the original pin. Current selection and binding are automated.','The referenced ECA binding is historical, not a new read of the candidate in this execution.','Evidence checks compare normalized text and may use page-wide matching; the item text hash pins exact bytes but is not itself a literal PDF attestation. Position, bounding boxes and age scope require separate review.','Four exact source labels remain proposed contextual mappings, not gate aliases.','The census covers only EI pp.28–99; not EF, EM, whole RR, human pedagogical review, or beta acceptance.']}
output=Path(__file__).with_name('ei-census-and-samples-draft-v4.json')
payload=json.dumps(out,ensure_ascii=False,indent=2)+'\n'
if output.exists():
 require(output.read_text()==payload,'existing immutable output differs')
else:
 with output.open('x') as f: f.write(payload)
print(output,sha(output),out['counts'])
