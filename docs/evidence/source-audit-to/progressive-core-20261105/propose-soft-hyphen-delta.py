#!/usr/bin/env python3
"""TO-EI uninstalled, unapproved soft-hyphen boundary proposal; read-only inputs."""
import collections, hashlib, json, pathlib, re, sys
ROOT=pathlib.Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'pipeline'))
import pymupdf
from ingest import evidence_check, normalize
P=pathlib.Path(__file__).resolve().parent
B=P/'eca-binding.json';D=ROOT/'docs/evidence/source-audit-to/independent-source-denominator.json';R=ROOT/'data/manifests/reconciliation/to-dct-ei.json';PDF=ROOT/'data/raw/TO/to-dct-ei.pdf';SC=ROOT/'data/manifests/uncoded/to-ei-rights-v3-items.json';CACHE=ROOT/'data/extracted/42b3e65fce43bf993518bb6e0426d90ab8069c5ec319906b1ffcdbc87d35d3bc-page-cell-v1.5.0.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def shastr(s):return hashlib.sha256(s.encode()).hexdigest()
b=json.loads(B.read_bytes());den=json.loads(D.read_bytes());receipt=json.loads(R.read_bytes());sidecar=json.loads(SC.read_bytes());cache=json.loads(CACHE.read_bytes());pins=b['pins']
for path,key in [(D,'denominator'),(R,'receipt'),(PDF,'pdf')]:
 if sha(path)!=pins[key]:raise ValueError('input pin mismatch '+key)
if sha(SC)!=receipt['v2_current_runtime_verification']['adapter_sha256'] or sha(CACHE)!=receipt['v2_current_runtime_verification']['cache_sha256']:raise ValueError('sidecar/cache pin mismatch')
side={r['key']:r for r in sidecar['items']};cells={}
for c in den['learning_cells']:
 if c['role']=='objective' and c['text'].strip():
  if c['code_context'] in cells:raise ValueError('independent code repeated')
  cells[c['code_context']]=c
pattern=re.compile(r'\u00ad[\t ]*\r?\n[\t ]*');entries=[];unusual=[];all_items=0
with pymupdf.open(PDF) as pdf:
 for group in b['fields']:
  if any(group[k] for k in ('missing_codes','extra_codes','duplicate_codes')):raise ValueError('objective code census mismatch')
  for i in group['items']:
   all_items+=1;key=i['id'].split(':section:',1)[1];orig=side[key];text=orig['text'];cell=cells[i['code']]
   if shastr(text)!=i['text_sha256'] or normalize(text)!=normalize(cell['text']) or cell['field']!=group['field'] or cell['page'] not in [e['page'] for e in i['evidence']]:raise ValueError('ECA and primary cell mismatch: '+i['id'])
   if not evidence_check({'id':i['id'],'source_id':'to-dct-ei','code':i['code'],'text':text,'evidence':i['evidence']},cache,pdf):raise ValueError('literal failure '+i['id'])
   boundaries=[]
   for m in pattern.finditer(text):
    left=re.search(r'[^\s]{1,50}$',text[:m.start()]);right=re.match(r'[^\s]{1,50}',text[m.end():]);left=left.group() if left else '';right=right.group() if right else ''
    risk=not left or not right or left.endswith(('-', '‐', '‑')) or right.startswith(('-', '‐', '‑'))
    boundaries.append({'start':m.start(),'end':m.end(),'original':m.group(),'preceding_token':left,'following_token':right,'proposed_replacement':'','review_status':'pending_independent_lexical_review','risk':'adjacent_lexical_hyphen_or_boundary' if risk else 'requires_contextual_word_review'})
   if text.count('\u00ad')!=len(boundaries):unusual.append(i['id'])
   proposed=pattern.sub('',text)
   if boundaries:entries.append({'item_id':i['id'],'code':i['code'],'field':group['field'],'page':cell['page'],'age_label':i['positions'][0]['age_label'],'before_text':text,'before_sha256':shastr(text),'proposed_text':proposed,'proposed_sha256':shastr(proposed),'literal_evidence':i['evidence'],'positions':i['positions'],'independent_cell_id':cell['cell_id'],'independent_cell_bbox':cell['bbox'],'boundaries':boundaries})
if all_items!=93 or len(cells)!=93:raise ValueError('unexpected objective count')
print(json.dumps({'source_id':'to-dct-ei','artifact_sha256':pins['pdf'],'publication':b['publication'],'manifest_sha256':pins['manifest'],'binding_sha256':sha(B),'independent_denominator_sha256':pins['denominator'],'receipt_sha256':pins['receipt'],'adapter_sha256':sha(SC),'cache_sha256':sha(CACHE),'source_objectives':all_items,'changed_item_count':len(entries),'proposed_boundary_count':sum(len(x['boundaries']) for x in entries),'risky_boundaries':sum(x['risk']!='requires_contextual_word_review' for entry in entries for x in entry['boundaries']),'unmatched_soft_hyphen_item_ids':unusual,'actor_type':'automated','status':'candidate_not_installed_all_boundaries_pending_lexical_review','method':'Only U+00AD at a physical newline is proposed for removal; every preceding/following token is recorded. All other bytes, including ordinary lexical hyphens and newlines, are preserved.','entries':entries,'limitations':['A U+00AD line boundary is not sufficient by itself to approve the word; review every decision against source and context.','Position, code, source, evidence and hierarchy are not changed.','Candidate has not been applied to any adapter, receipt, bundle or sample.','Automated literal and independent cell checks are not human review or national beta acceptance.']},ensure_ascii=False,indent=2))
