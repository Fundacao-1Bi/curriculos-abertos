#!/usr/bin/env python3
"""Revalidate an isolated candidate and mutation controls; never install it."""
import copy,hashlib,json,pathlib,re,sys
ROOT=pathlib.Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'pipeline'))
import pymupdf
from ingest import evidence_check, normalize
P=pathlib.Path(__file__).resolve().parent
paths={'candidate':P/'soft-hyphen-delta-candidate.json','binding':P/'eca-binding.json','denominator':ROOT/'docs/evidence/source-audit-to/independent-source-denominator.json','receipt':ROOT/'data/manifests/reconciliation/to-dct-ei.json','pdf':ROOT/'data/raw/TO/to-dct-ei.pdf','adapter':ROOT/'data/manifests/uncoded/to-ei-rights-v3-items.json','cache':ROOT/'data/extracted/42b3e65fce43bf993518bb6e0426d90ab8069c5ec319906b1ffcdbc87d35d3bc-page-cell-v1.5.0.json'}
pins={'candidate':'0b29314bc05a837820c283aff34bd69aa8a8f4e38c8ab875a9c522a9a5a5d732','binding':'a1b34cf05b993eafe36625c4208b8d72f0276d3d950b2c6d8778a21641681cef','denominator':'d18c1d7082429a50544412e7bb16927d4e2c1750a8542e1b4b073b86d2abef4d','receipt':'19a3ce06dc99b4f39c1ebe0594284603c4fa9fc69db251473120f2ed3f684d68','pdf':'42b3e65fce43bf993518bb6e0426d90ab8069c5ec319906b1ffcdbc87d35d3bc'}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def textsha(s):return hashlib.sha256(s.encode()).hexdigest()
for k,v in pins.items():
 if digest(paths[k])!=v:raise ValueError('pinned input changed: '+k)
candidate=json.loads(paths['candidate'].read_bytes());binding=json.loads(paths['binding'].read_bytes());den=json.loads(paths['denominator'].read_bytes());rec=json.loads(paths['receipt'].read_bytes());side=json.loads(paths['adapter'].read_bytes());cache=json.loads(paths['cache'].read_bytes());
if digest(paths['adapter'])!=rec['v2_current_runtime_verification']['adapter_sha256'] or digest(paths['cache'])!=rec['v2_current_runtime_verification']['cache_sha256']:raise ValueError('adapter or cache pin changed')
items={i['id']: (f['field'],i) for f in binding['fields'] for i in f['items']}; raw={x['key']:x for x in side['items']};cell={}
for c in den['learning_cells']:
 if c['role']=='objective' and c['text'].strip():
  if c['code_context'] in cell:raise ValueError('duplicate independent code')
  cell[c['code_context']]=c
if len(items)!=93 or len(cell)!=93:raise ValueError('objective count differs')
with pymupdf.open(paths['pdf']) as pdf:
 for field,item in items.values():
  original=raw[item['id'].split(':section:',1)[1]]['text']; c=cell[item['code']]
  if textsha(original)!=item['text_sha256'] or normalize(original)!=normalize(c['text']) or c['field']!=field or c['page'] not in [e['page'] for e in item['evidence']]:raise ValueError('independent binding mismatch')
  if not evidence_check({'id':item['id'],'source_id':'to-dct-ei','code':item['code'],'text':original,'evidence':item['evidence']},cache,pdf):raise ValueError('literal source evidence failure')
pattern=re.compile(r'\u00ad[\t ]*\r?\n[\t ]*')
def validate(value):
 errors=[]
 if any(value.get(k)!=v for k,v in {'source_id':'to-dct-ei','artifact_sha256':pins['pdf'],'publication':binding['publication'],'manifest_sha256':binding['pins']['manifest'],'binding_sha256':pins['binding'],'independent_denominator_sha256':pins['denominator'],'receipt_sha256':pins['receipt'],'adapter_sha256':digest(paths['adapter']),'cache_sha256':digest(paths['cache']),'status':'candidate_not_installed_all_boundaries_pending_lexical_review'}.items()):errors.append('input_identity_or_status')
 entries=value.get('entries');entries=entries if isinstance(entries,list) else []; seen=set(); total=0
 for entry in entries:
  item_id=entry.get('item_id'); ref=items.get(item_id)
  if not ref or item_id in seen:errors.append('missing_or_duplicate_item');continue
  seen.add(item_id);field,item=ref;original=raw[item_id.split(':section:',1)[1]]['text'];c=cell[item['code']]
  if any(entry.get(k)!=v for k,v in {'code':item['code'],'field':field,'page':c['page'],'age_label':item['positions'][0]['age_label'],'before_text':original,'before_sha256':textsha(original),'literal_evidence':item['evidence'],'positions':item['positions'],'independent_cell_id':c['cell_id'],'independent_cell_bbox':c['bbox']}.items()):errors.append('preimage_or_source_binding')
  matches=list(pattern.finditer(original));expected=[]
  for m in matches:
   lm=re.search(r'[^\s]{1,50}$',original[:m.start()]);rm=re.match(r'[^\s]{1,50}',original[m.end():]);left=lm.group() if lm else '';right=rm.group() if rm else '';risk=not left or not right or left.endswith(('-', '‐', '‑')) or right.startswith(('-', '‐', '‑'))
   expected.append({'start':m.start(),'end':m.end(),'original':m.group(),'preceding_token':left,'following_token':right,'proposed_replacement':'','review_status':'pending_independent_lexical_review','risk':'adjacent_lexical_hyphen_or_boundary' if risk else 'requires_contextual_word_review'})
  proposed=pattern.sub('',original)
  if not matches or entry.get('boundaries')!=expected or entry.get('proposed_text')!=proposed or entry.get('proposed_sha256')!=textsha(proposed):errors.append('boundary_or_output_mismatch')
  total+=len(matches)
 required={item_id for item_id,(_,i) in items.items() if pattern.search(raw[item_id.split(':section:',1)[1]]['text'])}
 if seen!=required or value.get('source_objectives')!=93 or value.get('changed_item_count')!=len(required) or value.get('proposed_boundary_count')!=total:errors.append('denominator_or_coverage_mismatch')
 return sorted(set(errors))
actual=validate(candidate)
if actual:raise ValueError('candidate failed '+str(actual))
mutations={
 'source_pin':lambda x:x.update(artifact_sha256='0'*64),
 'omitted_objective':lambda x:x['entries'].pop(),
 'duplicate_objective':lambda x:x['entries'].append(copy.deepcopy(x['entries'][0])),
 'altered_code':lambda x:x['entries'][0].update(code='EI99XX99'),
 'altered_preimage':lambda x:x['entries'][0].update(before_text=x['entries'][0]['before_text']+'x'),
 'altered_proposed_text':lambda x:x['entries'][0].update(proposed_text=x['entries'][0]['proposed_text']+'x'),
 'altered_boundary':lambda x:x['entries'][0]['boundaries'][0].update(start=0),
 'altered_documentary_bbox':lambda x:x['entries'][0]['literal_evidence'][0].update(bbox=[0,0,1,1]),
 'altered_position':lambda x:x['entries'][0]['positions'][0].update(age_label='wrong'),
 'unreviewed_as_approved':lambda x:x['entries'][0]['boundaries'][0].update(review_status='approved'),
}
results={}
for name,mutate in mutations.items():
 value=copy.deepcopy(candidate);mutate(value);results[name]=validate(value)
 if not results[name]:raise ValueError('negative control unexpectedly accepted: '+name)
print(json.dumps({'actor_type':'automated','candidate_sha256':pins['candidate'],'source_objectives_bound':93,'candidate_items':len(candidate['entries']),'boundary_count':candidate['proposed_boundary_count'],'all_current_source_texts_literal':True,'candidate_structural_checks':actual,'negative_controls_rejected':len(results),'negative_controls':results,'passed':True,'limitations':['All 190 proposed lexical decisions remain pending independent review; a structural pass is not approval.','No source, cache, receipt, bundle or publication was modified.','No automated comparison proves absence of other types of text defects.']},ensure_ascii=False,indent=2))
