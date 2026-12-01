#!/usr/bin/env python3
"""Build pinned image metadata and an uninstalled attestation draft."""
import hashlib,json,fitz
from pathlib import Path
R=Path(__file__).resolve().parents[3]; D=Path(__file__).parent
canon=lambda x:json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
sha=lambda b:hashlib.sha256(b).hexdigest()
d=json.loads((D/'ef12lp19-position-delta-proposed.json').read_text()); x=json.loads((R/'docs/evidence/sp-ei-primary-review-20261105/current-sample-verification.json').read_text())['ef_requested_item']; x['positions']=d['proposed_positions']; p=fitz.open(R/'data/raw/SP/sp-curriculo-eief-isbn.pdf')
def render(page,bbox):
 pix=p[page-1].get_pixmap(matrix=fitz.Matrix(2,2),clip=fitz.Rect(bbox),colorspace=fitz.csRGB,alpha=False,annots=False)
 return {'method':'pymupdf-rgb-144dpi-v1','width':pix.width,'height':pix.height,'samples_sha256':sha(pix.samples)}
roles=[('stage','EF',88,[16,343,30,528],'Ensino Fundamental'),('component','Língua Portuguesa',87,[560,224,574,644],'Língua Portuguesa'),('area','Linguagens',87,[560,224,574,644],'Área de Linguagens'),('years',[1,2],88,[235.85,710.5,253.85,772.096],'1º E 2º'),('year_label','1º E 2º',88,[235.85,710.5,253.85,772.096],'1º E 2º'),('code','EF12LP19',88,[262.838,714.549,309.435,726.858],'EF12LP19')]
anchors=[{'role':role,'value':value,'source_id':x['source_id'],'page':page,'bbox':box,'excerpt':excerpt,'render':render(page,box)} for role,value,page,box,excerpt in roles]
box=[253.85,710.5,458.38,772.096]
a={'schema':'curriculos/literal-visual-attestation-v1','method':'independent-primary-region-visual-v1','verdict':'position_scope_match','actor_type':'automated','actor_id':'agent:sp-ef-position-evidence-review','reviewed_on':'2026-11-05','source_id':x['source_id'],'artifact_sha256':d['source_sha256'],'item_id':x['id'],'uf':'SP','code':x['code'],'text_sha256':sha(x['text'].encode()),'page':88,'stage':'EF','component':'Língua Portuguesa','positions_sha256':sha(canon(x['positions'])),'evidence_sha256':sha(canon(x['evidence'])),'bbox':box,'render':render(88,box),'anchors':anchors}
pages=[]
for page in (87,88):
 pg=p[page-1]; rect=list(pg.rect); pix=pg.get_pixmap(matrix=fitz.Matrix(2,2),colorspace=fitz.csRGB,alpha=False,annots=False); pix.save(str(D/f'formal-page-{page}.png'))
 pages.append({'page':page,'bbox':rect,'native_text_sha256':sha(pg.get_text().encode()),'render':render(page,rect)})
out={'status':'draft_uninstalled_missing_independent_scope_and_vertical_anchor_reviews','proposed_item_sha256':sha(canon(x)),'attestation':a,'scope_page_rasters':pages}
with (D/'ef12lp19-attestation-draft.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
