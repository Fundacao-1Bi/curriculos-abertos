#!/usr/bin/env python3
"""Independently check proposed SP text-only changes and negative controls."""
import copy,hashlib,json,sys
from pathlib import Path
import pymupdf
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
def reconstruct(before, changes):
 previous=0; chunks=[]
 for c in sorted(changes,key=lambda x:x['start']):
  start,end=c['start'],c['end']
  if type(start)!=int or type(end)!=int or start<previous or end<=start or before[start:end]!=c['printed_flattened']:
   raise ValueError('invalid span or previous text')
  if c['decision']!='join' or c['replacement']!=c['printed_flattened'].replace('- ','',1):
   raise ValueError('unauthorized transformation')
  chunks.extend((before[previous:start],c['replacement'])); previous=end
 return ''.join(chunks)+before[previous:]

def sha(s):return hashlib.sha256(s.encode()).hexdigest()
def filehash(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text())
delta=read(HERE/'hyphenation-delta-candidate.json');sample=read(HERE/'sample-sidecar.json');side=read(ROOT/'data/manifests/uncoded/sp-eief-structured-v4-items.json')
pdf_path=ROOT/'data/raw/SP/sp-curriculo-eief-isbn.pdf'
assert filehash(pdf_path)==delta['source_sha256'] and filehash(HERE/'sample-sidecar.json')==delta['sample_sidecar_sha256']
assert filehash(ROOT/'data/manifests/uncoded/sp-eief-structured-v4-items.json')==delta['input_sidecar_sha256']
source=delta['source_id']; originals={f'ca:{source}:section:{x["key"]}':x for x in side['items']}; actual_samples={x['item_id']:x for x in sample['samples']}

def validate(row, document):
 original=originals.get(row.get('item_id')); selected=actual_samples.get(row.get('item_id'))
 if not original or not selected or row.get('source_id')!=source or row.get('code')!=original.get('code') or row.get('code')!=selected.get('code'):
  raise ValueError('source, code or ID mismatch')
 if row.get('position_change') is not False or row.get('code_change') is not False:raise ValueError('non-text change')
 before=row.get('before_text'); after=row.get('proposed_text')
 if before!=original.get('text') or row.get('before_text_sha256')!=sha(before) or selected['text_sha256']!=sha(before) or row.get('proposed_text_sha256')!=sha(after):raise ValueError('text binding mismatch')
 if not row.get('changes') or reconstruct(before,row['changes'])!=after:raise ValueError('unlisted change')
 for change in row['changes']:
  expected=change['printed_flattened'].split('- ',1)
  if len(expected)!=2:raise ValueError('invalid boundary')
  if not change.get('primary_evidence'):raise ValueError('no primary evidence')
  valid=False
  for e in change['primary_evidence']:
   if e.get('source_id')!=source or not any(x.get('page')==e.get('page') and x.get('bbox')==e.get('bbox') and x.get('evidence_role')!='code_locator' for x in selected['evidence']):continue
   text=document[e['page']-1].get_text('text',clip=pymupdf.Rect(e['bbox']))
   import re
   if e.get('clip_text_sha256')==sha(text) and re.fullmatch(re.escape(expected[0])+r'-[ \t]*\n[ \t]*'+re.escape(expected[1]),e['literal_physical_boundary'],re.IGNORECASE) and e['literal_physical_boundary'] in text: valid=True
  if not valid:raise ValueError('original page/cell/boundary mismatch')

with pymupdf.open(pdf_path) as pdf:
 assert len(delta['items'])==19 and len({r['item_id'] for r in delta['items']})==19
 for item in delta['items']:validate(item,pdf)
 base=delta['items'][0]
 def reject(mutator):
  item=copy.deepcopy(base);mutator(item)
  try:validate(item,pdf)
  except (ValueError,KeyError,IndexError,TypeError):return True
  return False
 controls={
  'code_swap':reject(lambda r:r.update(code='EF00XX00')),
  'source_swap':reject(lambda r:r.update(source_id='different-source')),
  'before_hash':reject(lambda r:r.update(before_text_sha256='0'*64)),
  'after_hash':reject(lambda r:r.update(proposed_text_sha256='0'*64)),
  'unlisted_edit_with_rehashed_after':reject(lambda r:r.update(proposed_text=r['proposed_text']+'!',proposed_text_sha256=sha(r['proposed_text']+'!'))),
  'position_mutation':reject(lambda r:r.update(position_change=True)),
  'bad_page':reject(lambda r:r['changes'][0]['primary_evidence'][0].update(page=1)),
  'bad_box':reject(lambda r:r['changes'][0]['primary_evidence'][0].update(bbox=[0,0,1,1])),
  'unresolved_join':reject(lambda r:r['changes'][0].update(decision='unresolved')),
  'wrong_start':reject(lambda r:r['changes'][0].update(start=r['changes'][0]['start']+1)),
 }
 assert all(controls.values())
output={'candidate_sha256':filehash(HERE/'hyphenation-delta-candidate.json'),'pdf_sha256':filehash(pdf_path),'actor_type':'automated','passed':True,'items':len(delta['items']),'joins':sum(len(x['changes']) for x in delta['items']),'negative_controls':controls,'limits':['Checks code, old/new text and exact proposed span reconstruction against the bound sample and original PDF. Does not adjudicate linguistic decisions independently.','No candidate was applied; source evidence and sample require independent review.']}
p=HERE/'hyphenation-delta-verification.json'
if '--verify-only' not in sys.argv:
 with p.open('x') as f:json.dump(output,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'items':output['items'],'joins':output['joins'],'negative_controls_rejected':len(controls),'verified_existing_report': '--verify-only' in sys.argv and p.exists() and read(p)==output}))
