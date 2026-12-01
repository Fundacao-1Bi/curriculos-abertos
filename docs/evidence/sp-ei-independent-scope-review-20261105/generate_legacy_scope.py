import json,hashlib,fitz,sys
from pathlib import Path
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sys.path.insert(0,str(R/'pipeline'))
from progressive_literal_attestation import _phrase_in,_scope_review
sha=lambda b:hashlib.sha256(b).hexdigest();canonical=lambda o:json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
draft=(R/'docs/evidence/sp-ei-primary-review-20261105/legacy-ei-review-batch-v2.json').read_bytes();review=(H/'legacy-review.json').read_bytes();d=json.loads(draft);r=json.loads(review);assert sha(draft)==r['batch_sha256'];pdf=R/'data/raw/SP/sp-curriculo-eief-isbn.pdf';assert sha(pdf.read_bytes())==r['source_sha256'];doc=fitz.open(pdf);prior=json.loads((H/'review.json').read_bytes());notes={x['page']:x['observation'] for x in prior['pages']};terms={45:[('Campos de Experiências','structural_non_scope')],46:[('Traços, sons, cores e formas','structural_non_scope'),('Objetivos de aprendizagem','structural_non_scope')],47:[('O EU, O OUTRO E O NÓS','O eu, o outro e o nós')],48:[('CORPO, GESTOS E MOVIMENTOS','Corpo, gestos e movimentos')],49:[('TRAÇOS, SONS. CORES E FORMAS','Traços, sons, cores e formas')],50:[('ESCUTA, FALA, PENSAMENTO E IMAGINAÇÃO','Escuta, fala, pensamento e imaginação')],52:[('ESPAÇOS, TEMPOS, QUANTIDADES, RELAÇÕES E TRANSFORMAÇÕES','Espaços, tempos, quantidades, relações e transformações')]};page_data={}
for n in range(45,54):
 page=doc[n-1];pix=page.get_pixmap(matrix=fitz.Matrix(2,2),colorspace=fitz.csRGB,alpha=False,annots=False);render={'method':'pymupdf-rgb-144dpi-v1','width':pix.width,'height':pix.height,'samples_sha256':sha(pix.samples)};hs=[]
 for term,meaning in terms.get(n,[]):
  boxes=page.search_for(term);assert len(boxes)==1;box=list(boxes[0]);assert _phrase_in(term,page.get_text('text',clip=fitz.Rect(box)));hs.append((term,meaning,box))
 page_data[n]=(render,sha(page.get_text().encode()),hs,list(page.rect))
reviews={x['item_id']:x for x in r['items']};out=[]
for x in d['items']:
 original=x['item_preimage'];item=original.copy();item['text']=x['proposed_corrected_text'] or original['text'];item['positions']=x['proposed_positions'];
 if item['code']=='EI01EO01':continue
 j=reviews[item['id']];assert j['scope_verdict']=='field_and_age_column_match' and sha(item['text'].encode())==j['corrected_text_sha256'];assert sha(canonical(item['positions']))==j['positions_sha256'];pos=item['positions'][0];body=[e for e in item['evidence'] if e.get('evidence_role')!='code_locator'];assert len(body)==1;body=body[0];target=body['page'];component=pos['component'];ev=pos['position_evidence'];stage,area,field,age=ev[:4]
 if component=='Traços, sons, cores e formas':
  options=[e for e in ev if _phrase_in(component,e['excerpt'])];assert len(options)==1;field=options[0]
 code=next(e for e in item['evidence'] if e.get('evidence_role')=='code_locator');anchors={'stage':('EI',stage),'component':(component,field),'area':(pos['area'],area),'age_group':(pos['age_group'],age),'code':(item['code'],code)};entries=[]
 for role,(value,a) in anchors.items():
  n=a['page'];assert n<=target;e={'role':role,'page':target,'value':value,'anchor_bbox':a['bbox'],'item_bbox':body['bbox'],'rationale':j['scope_rationale'],'verdict':'anchor_applies_to_item_without_intervening_boundary'}
  if n==target:e.update(scope_bbox=page_data[target][3],scope_render=page_data[target][0])
  else:
   pages=[]
   for i in range(n,target+1):
    render,native,headings,_=page_data[i];hh=[]
    for text,meaning,box in headings:
     assessment='structural_non_scope' if meaning=='structural_non_scope' else ('same_scope' if meaning==component else 'other_scope_outside_item');hh.append({'excerpt':text,'bbox':box,'assessment':assessment,'rationale':f"{notes[i]} Este cabeçalho é {meaning}; {item['code']} pertence a {component} na página {target}."})
    pages.append({'page':i,'verdict':'reviewed_for_scope_continuity','rationale':notes[i],'column_rationale':j['scope_rationale'],'headings':hh,'native_text_sha256':native,'render':render})
   e['pages']=pages
  entries.append(e)
 scope={'schema':'curriculos/position-scope-review-v2','method':'independent-multipage-structure-scope-v1','actor_type':'automated','actor_id':'agent:sp-ei-independent-scope-review','reviewed_on':'2026-11-05','source_id':item['source_id'],'artifact_sha256':d['source_sha256'],'item_id':item['id'],'text_sha256':sha(item['text'].encode()),'positions_sha256':sha(canonical(item['positions'])),'stage':'EI','component':component,'entries':entries,'independent_legacy_review_sha256':sha(review)};path=H/'scope-v2-legacy'/(item['code']+'.json');data=json.dumps(scope,ensure_ascii=False,indent=2).encode()+b'\n'
 with path.open('xb') as f:f.write(data)
 pin={'path':str(path.relative_to(R)),'sha256':sha(data)};sample={'text_sha256':scope['text_sha256'],'stage':'EI','component':component};bodylist=[body];anchorobj={k:{**v,'value':val} for k,(val,v) in anchors.items()};assert _scope_review(R,doc,{'actor_id':'agent:sample-reviewer','scope_review':pin},{'id':item['source_id'],'sha256':d['source_sha256']},item,sample,pos,anchorobj,bodylist,set());out.append({'item_id':item['id'],**pin,'text_sha256':scope['text_sha256']})
assert len(out)==15
manifest={'schema':'sp-ei-legacy-scope-review-v2-set/1','source_sha256':d['source_sha256'],'batch_sha256':sha(draft),'independent_review_sha256':sha(review),'items':out,'limits':['Virtual corrected positions/texts only; no installation or full typographic proof.','Automated agent review, not human pedagogical review.']};path=H/'scope-v2-legacy-manifest.json';data=json.dumps(manifest,ensure_ascii=False,indent=2).encode()+b'\n'
with path.open('xb') as f:f.write(data)
print('validated',len(out),'manifest',sha(data))
