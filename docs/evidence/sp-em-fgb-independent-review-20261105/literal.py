#!/usr/bin/env python3
"""Compare current-inventory texts to their exact native PDF clips."""
import hashlib,json,re
from pathlib import Path
import fitz
root=Path(__file__).resolve().parents[3]
pdf=root/'data/raw/SP/sp-curriculo-em-isbn.pdf'
inv=root/'docs/evidence/sp-ei-primary-review-20261105/legacy-sp-sample-inventory.json'
out=Path(__file__).with_name('literal.json')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(pdf)=='e4c262968644a78181a308af6dea4f7d06260e4c232b61548479fe69b4d2da04'
x=json.loads(inv.read_text());assert x['manifest_sha256']=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
norm=lambda v:re.sub(r'\s+','',v)
rows=[]
with fitz.open(pdf) as doc:
 for code in ['EM13LP25','EM13LP40','EM13LP47','EM13LP44C','EM13MAT509']:
  samples=[s for s in x['samples'] if s.get('code')==code and s.get('source_id')=='sp-curriculo-em-isbn'];assert len(samples)==1
  item=x['preimages'][samples[0]['item_id']]['item']; parts=[]; fragments=[]
  for e in item['evidence']:
   if e.get('evidence_role')=='code_locator':continue
   page=e['page'];box=e['bbox'];assert doc[page-1].rect.contains(fitz.Rect(box))
   text=doc[page-1].get_text(clip=fitz.Rect(box));parts.append(text)
   fragments.append({'page':page,'bbox':box,'native_sha256':hashlib.sha256(text.encode()).hexdigest()})
  assert norm(item['text'])==norm(''.join(parts))
  rows.append({'code':code,'item_id':item['id'],'text_sha256':hashlib.sha256(item['text'].encode()).hexdigest(),'fragments':fragments,'matched':True})
report={'method':'native-text-clips-exact-except-whitespace','pdf_sha256':sha(pdf),'inventory_sha256':sha(inv),'rows':rows,'limits':['Whitespace is ignored; native PDF text comparison does not alone prove typography, position, independent visual semantics or pedagogical correctness.','Inventory input was produced by an earlier authenticated shard read; this routine does not reread shards or install samples.']}
with out.open('x',encoding='utf8') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print('matched',len(rows))
