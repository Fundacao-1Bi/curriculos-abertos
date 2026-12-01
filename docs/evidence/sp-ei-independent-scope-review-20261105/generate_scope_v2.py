#!/usr/bin/env python3
"""Bind an independent visual scope judgment to the reviewed primary pages.
This records an agent's review; hashes cannot decide documentary continuity.
"""
import json,hashlib,fitz,sys
from pathlib import Path
R=Path(__file__).resolve().parents[3]; H=Path(__file__).parent
sys.path.insert(0,str(R/'pipeline'))
from progressive_literal_attestation import _phrase_in
sha=lambda b:hashlib.sha256(b).hexdigest()
canonical=lambda o:json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
draft=(R/'docs/evidence/sp-ei-primary-review-20261105/position-delta-draft-v4.json').read_bytes(); review=(H/'review.json').read_bytes();d=json.loads(draft);r=json.loads(review)
assert sha(draft)==r['position_draft_sha256'];pdf=R/'data/raw/SP/sp-curriculo-eief-isbn.pdf';assert sha(pdf.read_bytes())==r['source_sha256'];doc=fitz.open(pdf)
terms={45:[('Campos de Experiências','structural_non_scope')],46:[('Traços, sons, cores e formas','structural_non_scope'),('Objetivos de aprendizagem','structural_non_scope')],47:[('O EU, O OUTRO E O NÓS','O eu, o outro e o nós')],48:[('CORPO, GESTOS E MOVIMENTOS','Corpo, gestos e movimentos')],49:[('TRAÇOS, SONS. CORES E FORMAS','Traços, sons, cores e formas')],50:[('ESCUTA, FALA, PENSAMENTO E IMAGINAÇÃO','Escuta, fala, pensamento e imaginação')],52:[('ESPAÇOS, TEMPOS, QUANTIDADES, RELAÇÕES E TRANSFORMAÇÕES','Espaços, tempos, quantidades, relações e transformações')]}
page_notes={x['page']:x['observation'] for x in r['pages']};assert set(page_notes)==set(range(45,54))
page_data={}
for n in range(45,54):
 p=doc[n-1]; pix=p.get_pixmap(matrix=fitz.Matrix(2,2),colorspace=fitz.csRGB,alpha=False,annots=False); rr={'method':'pymupdf-rgb-144dpi-v1','width':pix.width,'height':pix.height,'samples_sha256':sha(pix.samples)}
 hs=[]
 for term,meaning in terms.get(n,[]):
  boxes=p.search_for(term);assert len(boxes)==1,(n,term,len(boxes));box=list(boxes[0]);assert _phrase_in(term,p.get_text('text',clip=fitz.Rect(box)));hs.append((term,meaning,box))
 page_data[n]=(rr,sha(p.get_text().encode()),hs,list(p.rect))
items_reviewed={x['item_id']:x for x in r['items']};results=[]
for x in d['items']:
 check=items_reviewed[x['item_id']];assert check['scope_verdict']=='observed_field_and_age_column_match';item=x['preimage']['item']; pos=x['proposed_positions'][0];body=[e for e in item['evidence'] if e.get('evidence_role')!='code_locator'];assert len(body)==1
 body=body[0]; target=body['page']; component=pos['component'];ev=pos['position_evidence'];stage,area,field,age=ev[:4]
 if component=='Traços, sons, cores e formas':field=ev[4]
 code=next(e for e in item['evidence'] if e.get('evidence_role')=='code_locator')
 anchors={'stage':('EI',stage),'component':(component,field),'area':(pos['area'],area),'age_group':(pos['age_group'],age),'code':(item['code'],code)}
 entries=[]
 for role,(value,a) in anchors.items():
  n=a['page'];assert n<=target
  e={'role':role,'page':target,'value':value,'anchor_bbox':a['bbox'],'item_bbox':body['bbox'],'rationale':f"{check['scope_rationale']} Papel {role}: a organização de EI e dos campos é apresentada nas páginas 45–46, e a continuidade e fronteiras constam das observações por página.",'verdict':'anchor_applies_to_item_without_intervening_boundary'}
  if n==target:
   e.update(scope_bbox=page_data[target][3],scope_render=page_data[target][0])
  else:
   pages=[]
   for i in range(n,target+1):
    render,native,headings,_=page_data[i]; hh=[]
    for text,meaning,box in headings:
     assessment='structural_non_scope' if meaning=='structural_non_scope' else ('same_scope' if meaning==component else 'other_scope_outside_item')
     hh.append({'excerpt':text,'bbox':box,'assessment':assessment,'rationale':f"{page_notes[i]} Este cabeçalho é {meaning}; o item {item['code']} está em {component}, página {target}."})
    pages.append({'page':i,'verdict':'reviewed_for_scope_continuity','rationale':page_notes[i], 'column_rationale':f"{page_notes[i]} Para {item['code']}, a coluna {x['source_context']['column_ordinal']} corresponde à faixa {pos['age_group']}; cabeçalhos de outros campos ficam fora da célula examinada.",'headings':hh,'native_text_sha256':native,'render':render})
   e['pages']=pages
  entries.append(e)
 scope={'schema':'curriculos/position-scope-review-v2','method':'independent-multipage-structure-scope-v1','actor_type':'automated','actor_id':'agent:sp-ei-independent-scope-review','reviewed_on':'2026-11-05','source_id':item['source_id'],'artifact_sha256':d['source_sha256'],'item_id':item['id'],'text_sha256':sha(item['text'].encode()),'positions_sha256':sha(canonical(x['proposed_positions'])),'stage':'EI','component':component,'entries':entries}
 out=H/'scope-v2'/(item['code']+'.json')
 with out.open('x') as f:json.dump(scope,f,ensure_ascii=False,indent=2);f.write('\n')
 results.append({'item_id':item['id'],'path':str(out.relative_to(R)),'sha256':sha(out.read_bytes()),'positions_sha256':scope['positions_sha256']})
manifest={'schema':'sp-ei-scope-review-v2-set/1','source_sha256':d['source_sha256'],'draft_sha256':sha(draft),'independent_review_sha256':sha(review),'items':results,'limits':['Automated agent judgment, not human pedagogical review.','Text is not independently certified by this scope review.','No sample or candidate installed.']}
out=H/'scope-v2-manifest.json'
with out.open('x') as f:json.dump(manifest,f,ensure_ascii=False,indent=2);f.write('\n')
print(len(results),sha(out.read_bytes()))
