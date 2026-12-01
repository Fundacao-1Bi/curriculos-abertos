#!/usr/bin/env python3
import hashlib,json,copy,fitz
from pathlib import Path
R=Path(__file__).resolve().parents[3];D=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest();canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
r=D.parent/'sp-ei-primary-review-20261105/legacy-sp-sample-inventory.json';raw=r.read_bytes();data=json.loads(raw);assert data['manifest_sha256']=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
p=fitz.open(R/'data/raw/SP/sp-curriculo-eief-isbn.pdf')
def render(n,b):
 z=p[n-1].get_pixmap(matrix=fitz.Matrix(2,2),clip=fitz.Rect(b),colorspace=fitz.csRGB,alpha=False,annots=False);return {'method':'pymupdf-rgb-144dpi-v1','width':z.width,'height':z.height,'samples_sha256':sha(z.samples)}
for component in ['Arte','Geografia','História','Língua Inglesa','Matemática']:
 s=next(s for s in data['samples'] if s.get('component')==component and s.get('code')); row=data['preimages'][s['item_id']]; x=copy.deepcopy(row['item']);before=copy.deepcopy(x['positions']);pos=x['positions'][0];n=s['page'];stage=n if n%2==0 else n-1;comp=n if n%2 else n-1;name={'Arte':'ef02ar13','Geografia':'ef05ge19','História':'ef04hi03','Língua Inglesa':'ef08li20','Matemática':'ef01ma11'}[component]
 anchors0=[(stage,[16,343,30,528],'Ensino Fundamental','stage'),(comp,[550,150,580,750],component,'component')]
 if pos.get('area') and pos['area']!=component:anchors0.append((comp,[550,150,580,750],'Área de '+pos['area'],'area'))
 for pg,bbox,excerpt,role in anchors0:pos['position_evidence'].append({'source_id':x['source_id'],'page':pg,'bbox':bbox,'excerpt':excerpt,'section':'Rótulo lateral vertical da página original','locator':f'pdf-page-{pg}-vertical-{role}','method':'proposed-independent-visual-vertical-heading-v1'})
 d={'schema':'sp-ef-position-evidence-proposal/1','status':'proposed_uninstalled','base_manifest_sha256':data['manifest_sha256'],'source_sha256':s['artifact_sha256'],'source_item_report_sha256':sha(raw),'item_id':x['id'],'preimage_item_sha256':sha(canon(row['item'])),'preimage_positions_sha256':sha(canon(before)),'postimage_positions_sha256':sha(canon(x['positions'])),'preimage_positions':before,'proposed_positions':x['positions'],'limits':['Proposed only; recheck preimage and independent documentary review before any integration.']}
 with (D/f'{name}-position-delta-proposed.json').open('x') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
 e=x['evidence'];year=pos['position_evidence'][0]; roles=[(role,{'stage':'EF','component':component,'area':pos['area']}[role],pg,bbox,excerpt) for pg,bbox,excerpt,role in anchors0]+[('years',pos['years'],n,year['bbox'],year['excerpt']),('year_label',pos['year_label'],n,year['bbox'],year['excerpt']),('code',x['code'],n,e[1]['bbox'],e[1]['excerpt'])]
 a={'schema':'curriculos/literal-visual-attestation-v1','method':'independent-primary-region-visual-v1','verdict':'position_scope_match','actor_type':'automated','actor_id':'agent:sp-ef-position-evidence-review','reviewed_on':'2026-11-05','source_id':x['source_id'],'artifact_sha256':s['artifact_sha256'],'item_id':x['id'],'uf':'SP','code':x['code'],'text_sha256':sha(x['text'].encode()),'page':n,'stage':'EF','component':component,'positions_sha256':sha(canon(x['positions'])),'evidence_sha256':sha(canon(e)),'bbox':e[0]['bbox'],'render':render(n,e[0]['bbox']),'anchors':[{'role':role,'value':v,'source_id':x['source_id'],'page':pg,'bbox':b,'excerpt':t,'render':render(pg,b)} for role,v,pg,b,t in roles]}
 pages=sorted(set(range(min(stage,comp),n+1))); rr=[]
 for pg in pages:
  pgobj=p[pg-1]; rr.append({'page':pg,'bbox':list(pgobj.rect),'native_text_sha256':sha(pgobj.get_text().encode()),'render':render(pg,list(pgobj.rect))});img=D/f'formal-page-{pg}.png'
  if not img.exists():pgobj.get_pixmap(matrix=fitz.Matrix(2,2),colorspace=fitz.csRGB,alpha=False,annots=False).save(str(img))
 with (D/f'{name}-attestation-draft.json').open('x') as f:json.dump({'status':'draft_uninstalled_missing_independent_reviews','attestation':a,'scope_page_rasters':rr},f,ensure_ascii=False,indent=2);f.write('\n')
 print(name,n,component)
