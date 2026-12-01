#!/usr/bin/env python3
"""Propose 22 source-anchored joins; never change an active artifact."""
import copy, hashlib, json,re
from pathlib import Path
import pymupdf
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
SOURCE='sp-curriculo-eief-isbn'
PDF=ROOT/'data/raw/SP/sp-curriculo-eief-isbn.pdf'
SIDE=ROOT/'data/manifests/uncoded/sp-eief-structured-v4-items.json'
SAMPLES=HERE/'sample-sidecar.json'
DIAG=HERE/'hyphenation-diagnostic.json'
OUT=HERE/'hyphenation-delta-candidate-v2.json'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def shatext(s):return hashlib.sha256(s.encode()).hexdigest()
def load(p):return json.loads(p.read_text())

def reconstruct(before, changes):
 """Only replace individually pinned, non-overlapping text ranges."""
 previous=0; chunks=[]
 for c in sorted(changes,key=lambda x:x['start']):
  start,end=c['start'],c['end']
  if type(start)!=int or type(end)!=int or start<previous or end<=start or before[start:end]!=c['printed_flattened']:
   raise ValueError('invalid span or previous text')
  if c['decision']!='join' or c['replacement']!=c['printed_flattened'].replace('- ','',1):
   raise ValueError('unauthorized transformation')
  chunks.extend((before[previous:start],c['replacement'])); previous=end
 return ''.join(chunks)+before[previous:]

if OUT.exists():raise SystemExit('output exists; preserve evidence')
samples=load(SAMPLES);side=load(SIDE);diag=load(DIAG)
assert sha(SAMPLES)=='2496baed76fb397efd30a4faead391160a2f619801f81142db7f9d5afbbf7109'
assert sha(DIAG)=='719dcfad5e4a7bed97c585dc9e141c363534727169ebb2b31b0c074dd0616cbf'
assert sha(PDF)==diag['source_sha256']==samples['artifact_sha256'] and sha(SIDE)==diag['sidecar_sha256']
items={f'ca:{SOURCE}:section:{v["key"]}':v for v in side['items']}
samplemap={s['item_id']:s for s in samples['samples']}
# Each join is an explicit, agent-reviewed linguistic decision in its full item
# context. Nothing outside this allowlist is transformed. No human review is claimed.
allow={
'EF01EF02':['im- portância'], 'EF02EF12':['consti- tutivos','mani- festações'],
'EF03EF13':['indí- gena'], 'EF05EF07':['gi- nástica'], 'EF06EF05':['mar- ca'],
'EF07EF08':['solici- tem'], 'EF08EF09':['ren- dimento'], 'EF09EF16':['movimen- tos'],
'EF01CI04':['importân- cia'], 'EF02CI06':['re- lações'], 'EF03CI02':['transpa- rentes'],
'EF04CI05':['compo- nentes'], 'EF05CI06B':['con- siderados'],
'EF06CI04':['cientí- fico','avalian- do'], 'EF03ER06':['ele- mentos'],
'EF04ER03':['passa- gem','casa- mento'], 'EF06ER01':['ensina- mentos'],
'EF07ER08':['cons- ciência'], 'EF08ER07':['tec- nologias']}
rows=[]
with pymupdf.open(PDF) as pdf:
 for record in diag['sample_items']:
  item=items[record['item_id']]; sample=samplemap[record['item_id']];before=item['text']
  assert record['code']==item['code']==sample['code'] and shatext(before)==record['text_sha256']==sample['text_sha256']
  assert [c['flattened'] for c in record['candidates']]==allow[item['code']]
  changes=[]
  for entry in record['candidates']:
   original=entry['flattened']; assert before.count(original)==1
   left,right=original.split('- ',1); start=before.index(original)
   proofs=[]
   for e in sample['evidence']:
    if e.get('evidence_role')=='code_locator' or not e.get('bbox'):continue
    raw=pdf[e['page']-1].get_text('text',clip=pymupdf.Rect(e['bbox']))
    match=re.search(re.escape(left)+r'-[ \t]*\n[ \t]*'+re.escape(right),raw,re.IGNORECASE)
    if match:
     proofs.append({'source_id':SOURCE,'page':e['page'],'bbox':e['bbox'],'literal_physical_boundary':match.group(0),'clip_text_sha256':shatext(raw)})
   assert proofs
   changes.append({'start':start,'end':start+len(original),'printed_flattened':original,'replacement':entry['candidate_join'],'decision':'join','decision_actor_type':'automated','decision_actor_id':'agent:sp-eief-hyphen-triage','decision_reason':'Quebra silábica na palavra em seu contexto completo; hífen tipográfico de fim de linha, sujeito a revisão independente.','primary_evidence':proofs})
  after=reconstruct(before,changes)
  rows.append({'item_id':item['source_id'] and record['item_id'],'source_id':SOURCE,'code':item['code'],'before_text':before,'before_text_sha256':shatext(before),'proposed_text':after,'proposed_text_sha256':shatext(after),'changes':changes,'position_change':False,'code_change':False,'review_status':'pending_independent_review'})
assert len(rows)==19 and sum(len(r['changes']) for r in rows)==22 and len(allow)==19
# Concrete controls: immutable source/hash, spans and unrelated hyphens.
base='Resolver situações-proble- ma e pré-conceito; im- incompleto e bem-estar.'
start=base.index('proble- ma'); valid=[{'start':start,'end':start+len('proble- ma'),'printed_flattened':'proble- ma','replacement':'problema','decision':'join'}]
assert reconstruct(base,valid)=='Resolver situações-problema e pré-conceito; im- incompleto e bem-estar.'
def reject(before, edits):
 try: reconstruct(before,edits)
 except ValueError:return True
 return False
bad_span=copy.deepcopy(valid);bad_span[0]['start']+=1
bad_original=copy.deepcopy(valid);bad_original[0]['printed_flattened']='bad'
bad_decision=copy.deepcopy(valid);bad_decision[0]['decision']='unresolved'
bad_replacement=copy.deepcopy(valid);bad_replacement[0]['replacement']='other'
controls={'invalid_offset_rejected':reject(base,bad_span),'wrong_original_rejected':reject(base,bad_original),'unresolved_rejected':reject(base,bad_decision),'unauthorized_replacement_rejected':reject(base,bad_replacement),'preserves_lexical_hyphens_and_inline_prefix':reconstruct(base,valid)=='Resolver situações-problema e pré-conceito; im- incompleto e bem-estar.'}
assert all(controls.values())
result={'kind':'isolated-proposal-not-integrated','base_publication':samples['publication'],'base_manifest_sha256':samples['manifest_sha256'],'source_id':SOURCE,'source_sha256':sha(PDF),'input_sidecar_sha256':sha(SIDE),'sample_sidecar_sha256':sha(SAMPLES),'diagnostic_sha256':sha(DIAG),'actor_type':'automated','method':'Explicit per-item linguistic decisions, evidence of physical cell line breaks, and exact reconstruction from original text; lexical decision subject to independent review.','items':rows,'summary':{'items':len(rows),'join_decisions':sum(len(r['changes']) for r in rows),'unresolved_in_this_sample':0},'negative_controls':controls,'limits':['The 22 join decisions were made by an automated agent and require independent review before acceptance.','A physical line break alone cannot prove that its hyphen is discretionary; this allowlist is based on the complete contextual words, not an automatic global rule.','This sample does not cover the other candidate hyphenation patterns, source content, or UFs.','No active adapter, PDF, cache, receipt, bundle, gate or publication was changed.']}
with OUT.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'items':len(rows),'joins':22,'controls_passed':sum(controls.values()),'sha256':sha(OUT)}))
