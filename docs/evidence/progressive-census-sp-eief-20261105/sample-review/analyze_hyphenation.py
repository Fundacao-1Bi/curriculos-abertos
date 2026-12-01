#!/usr/bin/env python3
"""Diagnose printed line-wrap hyphens, without mutating or issuing a delta."""
import hashlib,json,re,sys
from pathlib import Path
import pymupdf
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
SID='sp-curriculo-eief-isbn'
SIDE=ROOT/'data/manifests/uncoded/sp-eief-structured-v4-items.json'
SAMPLE=HERE/'sample-sidecar.json'
PDF=ROOT/'data/raw/SP/sp-curriculo-eief-isbn.pdf'
OUT=HERE/'hyphenation-diagnostic.json'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
if OUT.exists():raise SystemExit('report exists; preserve evidence')
data=load(SIDE); samples=load(SAMPLE)
assert sha(SIDE)=='e959cb409a1cfdff60c28f25a8545ffdb71e96c0f231336ff1f0238056e0b9e7' and sha(SAMPLE)=='2496baed76fb397efd30a4faead391160a2f619801f81142db7f9d5afbbf7109'
assert sha(PDF)==samples['artifact_sha256']==data['artifact_sha256']
byid={f'ca:{SID}:section:{i["key"]}':i for i in data['items']}
pat=re.compile(r'(?i)\b([a-zà-ÿ]+)-\s+([a-zà-ÿ]+)')
rawpat=lambda a,b:re.compile(re.escape(a)+r'-[ \t]*\n[ \t]*'+re.escape(b),re.IGNORECASE)
scoped=[i for i in data['items'] if i.get('kind') in {'habilidade','objetivo_aprendizagem','competencia_geral','competencia_especifica'}]
counts={'eligible_sidecar_items':len(scoped),'items_with_flattened_hyphen_space':sum(bool(pat.search(i['text'])) for i in scoped),'occurrences_with_flattened_hyphen_space':sum(len(pat.findall(i['text'])) for i in scoped)}
rows=[]
with pymupdf.open(PDF) as pdf:
 for sample in samples['samples']:
  item=byid[sample['item_id']]; assert hashlib.sha256(item['text'].encode()).hexdigest()==sample['text_sha256']
  found=pat.findall(item['text'])
  if not found:continue
  cells=[e for e in item['evidence'] if e.get('evidence_role')!='code_locator' and e.get('bbox')]
  texts=[pdf[e['page']-1].get_text('text',clip=pymupdf.Rect(e['bbox'])) for e in cells]
  matches=[]
  for left,right in found:
   verified=[idx for idx,raw in enumerate(texts) if rawpat(left,right).search(raw)]
   matches.append({'flattened':left+'- '+right,'candidate_join':left+right,'physical_line_break_confirmed':bool(verified),'evidence_indices':verified})
  rows.append({'item_id':sample['item_id'],'code':sample['code'],'page':sample['page'],'text_sha256':sample['text_sha256'],'candidates':matches})
 # Demonstrate preservation requirements using physical excerpts, not dictionary inference.
 controls=[]
 for code,expected in [('EF03LP10',['im- incompleto','pré-conceito']),('EF08EF11',['bem-estar']),('EF03MA26',['situações-proble- \nma'])]:
  item=next(i for i in data['items'] if i.get('code')==code)
  ev=next(e for e in item['evidence'] if e.get('evidence_role')!='code_locator' and e.get('bbox'))
  raw=pdf[ev['page']-1].get_text('text',clip=pymupdf.Rect(ev['bbox']))
  observed={s:s in raw for s in expected}
  controls.append({'code':code,'page':ev['page'],'bbox':ev['bbox'],'raw_pdf_excerpt':raw,'expected_fragments_present':observed,'meaning':'A correction must retain lexical hyphens and same-line prefix notation; physical line breaks are only candidates, not enough to decide lexical status.'})
assert len(rows)==19 and sum(len(x['candidates']) for x in rows)==22
assert all(c['physical_line_break_confirmed'] for r in rows for c in r['candidates'])
assert all(all(c['expected_fragments_present'].values()) for c in controls)
result={'source_sha256':sha(PDF),'sidecar_sha256':sha(SIDE),'sample_sidecar_sha256':sha(SAMPLE),'actor_type':'automated','method':'Inspect the exact bounded PDF cell for each existing flattened text; identify letter-hyphen-space-letter patterns and confirm the original physical line boundary. No canonical text was changed.','source_sidecar_diagnostic':counts,'sample_items':rows,'negative_examples':controls,'limits':['A physical line break alone cannot distinguish a discretionary hyphen from a legitimate compound hyphen at line end. All proposed joins need adjudication or a provable secondary source; ambiguous cases must remain unresolved.','Counts cover the existing sidecar and are not a national or ECA-wide measurement.','This report diagnoses the selected examples; it does not issue new text, verification samples, source receipt, candidate, or publication.']}
with OUT.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'sample_items':len(rows),'occurrences':sum(len(r['candidates']) for r in rows),'controls':len(controls),'output_sha256':sha(OUT)}))
