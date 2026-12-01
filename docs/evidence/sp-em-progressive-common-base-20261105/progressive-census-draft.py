#!/usr/bin/env python3
"""Draft progressive scope reconciliation; every scope remains unapproved."""
import collections,gzip,hashlib,json,sys
from pathlib import Path
D=Path(__file__).parent;R=D.resolve().parents[2];sys.path.insert(0,str(R/'pipeline'))
from progressive_delivery import _eligible_learning,_item_scopes
M=R/'data/bundles/common-base-20261105/snapshot.manifest.json';G=D/'census-scopes.json';U=D/'uncoded-reconciliation.json';S=D/'sample-review.json';T=D/'document-stage-review.json';O=D/'progressive-census-draft.json'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
assert not O.exists() and sha(M)=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
m=json.loads(M.read_text());g=json.loads(G.read_text());u=json.loads(U.read_text());s=json.loads(S.read_text());t=json.loads(T.read_text());assert g['manifest_sha256']==u['manifest_sha256']==sha(M) and t['artifact_sha256']==g['pdf_sha256']
items={}
for part in m['parts']:
 if part['kind']!='items':continue
 p=R/part['path'];assert sha(p)==part['sha256']
 with gzip.open(p,'rt',encoding='utf8') as f:
  for line in f:
   i=json.loads(line)
   if i.get('source_id')=='sp-curriculo-em-isbn' and _eligible_learning(i):assert i['id'] not in items;items[i['id']]=i
required=['Ciências Humanas e Sociais Aplicadas','Ciências da Natureza e suas Tecnologias','Linguagens e suas Tecnologias','Língua Portuguesa','Matemática e suas Tecnologias']; scopes=[]
for component in required:
 ids={id for id,i in items.items() if ('SP','EM',component) in _item_scopes(i)}; groups=[];assigned=[]
 for unit in g['sections']:
  selected=ids.intersection(unit['item_ids'])
  if not selected:continue
  assigned.extend(selected);mixed=len(unit['candidate_scope_counts'])>1
  general=unit['census_column']==0 and 'itiner' in unit['section'].casefold()
  groups.append({'unit_type':'printed_code_column','source_section':unit['section'],'source_column':unit['census_column'],'independent_source_column_count':unit['source_label_occurrences'],'candidate_scope_item_count':len(selected),'scope_item_ids':sorted(selected),'scope_proof_status':('mixed_column_candidate_assignment_unverified' if mixed else 'general_column_context_under_review' if general else 'candidate_assignment_not_independently_accepted')})
 for unit in u['units']:
  selected=ids.intersection(unit['ids'])
  if not selected:continue
  assigned.extend(selected);groups.append({'unit_type':'uncoded_competencies','receipt_unit_id':unit['unit_id'],'source_unit_occurrences':unit['uncoded_learning_count'],'candidate_scope_item_count':len(selected),'scope_item_ids':sorted(selected),'scope_proof_status':'candidate_assignment_not_independently_accepted'})
 counts=collections.Counter(assigned);sample_rows=[x for x in s['rows'] if x['component']==component]
 scopes.append({'uf':'SP','stage':'EM','component':component,'candidate_learning_count':len(ids),'assigned_count':len(counts),'missing_item_ids':sorted(ids-counts.keys()),'repeated_item_ids':sorted(i for i,n in counts.items() if n!=1),'groups':groups,'legacy_learning_sample_count':len(sample_rows),'legacy_learning_sample_ids':[x['item_id'] for x in sample_rows],'status':'draft_unapproved'})
report={'schema':'sp-em-progressive-census-candidate-draft/1','status':'draft_unapproved','source_id':'sp-curriculo-em-isbn','artifact_sha256':g['pdf_sha256'],'candidate':m['id'],'manifest_sha256':sha(M),'inputs':{'organizer_census_binding_sha256':sha(G),'uncoded_unit_binding_sha256':sha(U),'legacy_sample_review_sha256':sha(S),'document_stage_evidence_sha256':sha(T)},'scopes':scopes,'limitations':['Grouping starts from exact primary-label census but distributes IDs by candidate positions, not an independent proof of the component assignment.','The mixed FGB Linguagens column includes LP; the primary source distinction of each skill requires an independently verified mapping.','General skills in a single-area itinerary are contextual, not necessarily area-specific; delivery denominator semantics must be resolved.','Receipt count of competencies counts source occurrences, not unique concepts; repeated CNT list and organizer occurrences remain preserved.','Positions and sample stratification are unverified, so these drafts must not be installed as progressive_census or used for acceptance.']}
O.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps([{'component':x['component'],'items':x['candidate_learning_count'],'groups':len(x['groups']),'missing':len(x['missing_item_ids']),'repeated':len(x['repeated_item_ids']),'legacy_learning_samples':x['legacy_learning_sample_count']} for x in scopes],ensure_ascii=False))
