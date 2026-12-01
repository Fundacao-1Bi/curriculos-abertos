#!/usr/bin/env python3
"""Create bounded immutable raster hashes and exact preimages for future independent review."""
import hashlib,json,fitz
from pathlib import Path
D=Path(__file__).parent;R=D.resolve().parents[2];I=R/'docs/evidence/sp-ei-primary-review-20261105/legacy-sp-sample-inventory.json';S=D/'sample-review.json';P=R/'data/raw/SP/sp-curriculo-em-isbn.pdf';O=D/'position-evidence-pack.json';h=lambda b:hashlib.sha256(b).hexdigest();canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf8');assert not O.exists() and h(P.read_bytes())=='e4c262968644a78181a308af6dea4f7d06260e4c232b61548479fe69b4d2da04';inv=json.loads(I.read_text());s=json.loads(S.read_text());assert inv['manifest_sha256']==s['manifest_sha256'];doc=fitz.open(P)
anchors={2:'ETAPA ENSINO MÉDIO',68:'O componente curricular LÍNGUA PORTUGUESA',72:'Junto às habilidades da área',73:'Organizador curricular da área de Linguagens e suas Tecnologias',121:'Organizador curricular da área de Matemática e suas Tecnologias',264:'Organizador curricular do itinerário formativo integrado',279:'Organizador curricular do itinerário formativo Integrado',287:'Organizador curricular do itinerário formativo integrado'}
# Full page image hash (not an approval) avoids crop selection losing intervening structure.
def raster(page):
 pix=doc[page-1].get_pixmap(matrix=fitz.Matrix(2,2),colorspace=fitz.csRGB,alpha=False,annots=False)
 return {'method':'pymupdf-rgb-144dpi-v1','width':pix.width,'height':pix.height,'samples_sha256':h(pix.samples)}
anchor_entries=[]
for page,phrase in anchors.items():
 text=' '.join(doc[page-1].get_text().split());assert phrase in text
 anchor_entries.append({'page':page,'phrase':phrase,'page_text_sha256':h(doc[page-1].get_text().encode()),'full_page_render':raster(page)})
entries=[]
for row in s['rows']:
 item=inv['preimages'][row['item_id']]['item'];e=item.get('evidence',[]); pages=sorted({x['page'] for x in e});samples=[x for x in inv['samples'] if x['item_id']==item['id']];assert len(samples)==1
 entries.append({'item_id':item['id'],'sample_preimage_sha256':h(canon(samples[0])),'item_preimage_sha256':h(canon(item)),'positions_sha256':h(canon(item['positions'])),'evidence_sha256':h(canon(e)),'text_sha256':h(item['text'].encode()),'sample_page':row['sample_page'],'component':row['component'],'code':item['code'],'item_positions':item['positions'],'item_evidence':e,'fragment_pages':[{'page':p,'full_page_render':raster(p)} for p in pages],'literal_check_result':row['literal_evidence_check'],'position_verdict':'pending_independent_review'})
r={'schema':'sp-em-position-evidence-pack/1','status':'proposed_uninstalled_no_verdict','source_id':'sp-curriculo-em-isbn','artifact_sha256':h(P.read_bytes()),'candidate':'ca-ded979edfd000badc9ec','manifest_sha256':s['manifest_sha256'],'source_sample_inventory_sha256':h(I.read_bytes()),'legacy_literal_review_sha256':h(S.read_bytes()),'anchors':anchor_entries,'entries':entries,'limits':['Rasters authenticate document bytes but cannot decide scope or establish that a heading reaches an item.','The 11 item positions lack the position_evidence anchors required by current v1 verifier. Do not add a position_attestation referencing this file.','The page 2 title establishes documentary stage; pages 68/72 describe LP scope; headings at 73,121,264,279,287 do not by themselves prove all page-to-page continuity.','An independent actor must review each scope claim, boundary and body and any new verifier must be audited with negative controls.','No items, source, samples, publication, or progressive acceptance changed.']};O.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'entries':len(entries),'anchors':len(anchor_entries),'sha256':h(O.read_bytes())}))
