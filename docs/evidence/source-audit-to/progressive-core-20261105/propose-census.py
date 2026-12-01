#!/usr/bin/env python3
"""Build a non-installed TO-EI census proposal from pinned source-only evidence."""
import collections,hashlib,json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[4]; sys.path.insert(0,str(ROOT/'pipeline'))
import pymupdf
from ingest import evidence_check, normalize
P=pathlib.Path(__file__).resolve().parent
B=P/'eca-binding.json'; D=ROOT/'docs/evidence/source-audit-to/independent-source-denominator.json'; R=ROOT/'data/manifests/reconciliation/to-dct-ei.json'; PDF=ROOT/'data/raw/TO/to-dct-ei.pdf'; SC=ROOT/'data/manifests/uncoded/to-ei-rights-v3-items.json'; CACHE=ROOT/'data/extracted/42b3e65fce43bf993518bb6e0426d90ab8069c5ec319906b1ffcdbc87d35d3bc-page-cell-v1.5.0.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
b=json.loads(B.read_bytes());d=json.loads(D.read_bytes());r=json.loads(R.read_bytes());sc=json.loads(SC.read_bytes());cache=json.loads(CACHE.read_bytes()); pins=b['pins']
for path,key in [(D,'denominator'),(R,'receipt'),(PDF,'pdf')]:
 if sha(path)!=pins[key]:raise ValueError(f'{key} pin changed')
if sha(CACHE)!=r['v2_current_runtime_verification']['cache_sha256'] or sha(SC)!=r['v2_current_runtime_verification']['adapter_sha256']:raise ValueError('cache or sidecar changed')
if sc['artifact_sha256']!=pins['pdf']:raise ValueError('source sidecar pin mismatch')
sidecars={x['key']:x for x in sc['items']}
cells=[x for x in d['learning_cells'] if x['role']=='objective' and x['text'].strip()]; bycode={}
for x in cells:
 if x['code_context'] in bycode:raise ValueError('duplicate nonempty objective code')
 bycode[x['code_context']]=x
proposals=[]; samples=[]; issues=[]; all_count=0; soft_hyphen=[]
with pymupdf.open(PDF) as pdf:
 for field in b['fields']:
  if field['duplicate_codes'] or field['missing_codes'] or field['extra_codes']:raise ValueError('ECA objective set mismatch')
  byage=collections.defaultdict(list)
  for item in field['items']:
   key=item['id'].split(':section:',1)[1]; original=sidecars[key]; cell=bycode[item['code']]; pos=item['positions']
   if hashlib.sha256(original['text'].encode()).hexdigest()!=item['text_sha256'] or len(pos)!=1:raise ValueError('item binding mismatch')
   if cell['field']!=field['field'] or cell['age_label']!=pos[0].get('age_label') or cell['page'] not in [e.get('page') for e in item['evidence']]:raise ValueError('independent field/age/page mismatch')
   if '\u00ad' in original['text']:soft_hyphen.append(item['id'])
   byage[pos[0]['age_label']].append((item,original,cell));all_count+=1
  if len(byage)!=3:raise ValueError('age strata mismatch')
  units=[]
  for age,group in sorted(byage.items()):
   group.sort(key=lambda x:x[0]['code']); item,original,cell=group[0]; pos=item['positions'][0]; header=pos['position_evidence']['age']; field_ev=pos['position_evidence']['field']
   age_text=pdf[header['page']-1].get_text('text'); field_text=pdf[field_ev['page']-1].get_text('text'); heading_ok=normalize(header['excerpt']) in normalize(age_text) and normalize(field_ev['excerpt']) in normalize(field_text)
   # Item data and evidence are the immutable ECA values; text is reproduced from the sidecar after SHA equality.
   current={'id':item['id'],'source_id':'to-dct-ei','code':item['code'],'text':original['text'],'evidence':item['evidence']}
   literal_ok=evidence_check(current,cache,pdf)
   independent_cell_ok=normalize(cell['text'])==normalize(item['evidence'][0]['excerpt'])
   sample={'item_id':item['id'],'source_id':'to-dct-ei','uf':'TO','stage':'EI','component':field['field'],'code':item['code'],'page':item['evidence'][0]['page'],'artifact_sha256':pins['pdf'],'text_sha256':item['text_sha256'],'age_label':age,'positions':item['positions'],'evidence':item['evidence'],'selection':'first code per documented field and age stratum; EI01TS01 covers the continued organizer row','literal_text_in_page':bool(literal_ok),'field_and_age_header_literal':bool(heading_ok),'independent_cell_literal':bool(independent_cell_ok),'actor_type':'automated'}
   samples.append(sample)
   if not all((literal_ok,heading_ok,independent_cell_ok)):issues.append({'item_id':item['id'],'literal':literal_ok,'heading':heading_ok,'independent_cell':independent_cell_ok})
   pages=[x[2]['page'] for x in group]
   units.append({'label':field['field']+' / '+age,'page_start':min(pages),'page_end':max(pages),'stratum':age,'excerpt':header['excerpt'],'evidence_page':header['page'],'expected_learning_count':len(group),'item_ids':[x[0]['id'] for x in group]})
  proposals.append({'stage':'EI','component':field['field'],'artifact_sha256':pins['pdf'],'method':'Source-only independent physical table/cell census cross-checked by field, age, code, page and receipt item text binding to ECA','reviewer':'automated source-only census and ECA binding; visual review pending','independent_of_extraction':True,'units':units})
report={'source_id':'to-dct-ei','publication':b['publication'],'manifest_sha256':pins['manifest'],'source_pdf_sha256':pins['pdf'],'receipt_sha256':pins['receipt'],'independent_denominator_sha256':pins['denominator'],'binding_report_sha256':sha(B),'cache_sha256':sha(CACHE),'sidecar_sha256':sha(SC),'objective_count':all_count,'strata':len(samples),'samples':samples,'census_proposal':proposals,'soft_hyphen_item_ids':soft_hyphen,'issues':issues,'status':'proposal_not_installed_pending_typographic_and_stratified_visual_review','limitations':['Sample/source checks are automated, not human pedagogical review.','U+00AD line breaks require adjudication and explicit representation of canonical text before acceptance.','Source-only inventory supports code and physical cells; no claim of UF or national acceptance.','No item, sample, manifest, receipt or publication changed.']}
print(json.dumps(report,ensure_ascii=False,indent=2))
