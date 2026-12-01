#!/usr/bin/env python3
"""Bind an independent visual review to the source, candidate and rasters."""
import hashlib, json
from pathlib import Path
import fitz
from PIL import Image

root = Path(__file__).resolve().parents[3]
folder = root / 'docs/evidence/sp-em-progressive-common-base-20261105'
pdf = root / 'data/raw/SP/sp-curriculo-em-isbn.pdf'
manifest = root / 'data/bundles/common-base-20261105/snapshot.manifest.json'
inventory = root / 'docs/evidence/sp-ei-primary-review-20261105/legacy-sp-sample-inventory.json'
prior = folder / 'fgb-sample-visual-review.json'
out = Path(__file__).with_name('review.json')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(pdf) == 'e4c262968644a78181a308af6dea4f7d06260e4c232b61548479fe69b4d2da04'
assert sha(manifest) == '03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
inv = json.loads(inventory.read_text()); prev = json.loads(prior.read_text())
assert inv['manifest_sha256'] == sha(manifest) == prev['manifest_sha256']
pages = [68,72,73,80,81,89,104,111,121,133]
rasters=[]
with fitz.open(pdf) as doc:
 for page in pages:
  p = folder / f'visual-p{page}.png'
  scale = 1.25 if page in (68,72,73,121) else 1.5
  pix = doc[page-1].get_pixmap(matrix=fitz.Matrix(scale,scale), colorspace=fitz.csRGB, alpha=False, annots=False)
  with Image.open(p) as image:
   image = image.convert('RGB')
   assert image.size == (pix.width,pix.height) and image.tobytes() == pix.samples
  rasters.append({'physical_page':page,'png':str(p.relative_to(root)),'sha256':sha(p),'rgb_sha256':hashlib.sha256(pix.samples).hexdigest(),'width':pix.width,'height':pix.height})
observations={
 'EM13LP25':'p80 identifica o código na coluna de habilidades e Língua Portuguesa na mesma linha. O texto continua p81 até antes de EM13LP26A.',
 'EM13LP40':'p89 contém código e enunciado; Língua Portuguesa aparece na célula de objetos da mesma linha.',
 'EM13LP47':'p104 contém código e enunciado; Língua Portuguesa aparece na célula de objetos da mesma linha.',
 'EM13LP44C':'p111 contém código e enunciado com células adjacentes vazias. p72 explica que LP identifica habilidades específicas de Língua Portuguesa; a atribuição não vem da célula vazia.',
 'EM13MAT509':'p133 contém código e enunciado na coluna de habilidades, com Geometria e Medidas na coluna adjacente. A identificação da área vem do cabeçalho do organizador p121.',
}
items=[]
for code, obs in observations.items():
 matches=[s for s in inv['samples'] if s.get('code')==code and s.get('source_id')=='sp-curriculo-em-isbn']
 assert len(matches)==1
 s=matches[0]; record=inv['preimages'][s['item_id']]; item=record['item']
 assert item['code']==code and item['source_id']==s['source_id']
 items.append({'item_id':item['id'],'code':code,'sample_page':s['page'],'text_sha256':hashlib.sha256(item['text'].encode()).hexdigest(),'positions':item['positions'],'observation':obs})
report={'schema':'sp-em-fgb-independent-visual-review/1','actor_type':'automated','actor_id':'agent:sp-em-fgb-independent-review-20261105','reviewed_on':'2026-11-05','pdf_sha256':sha(pdf),'manifest_sha256':sha(manifest),'inventory_sha256':sha(inventory),'prior_review_sha256':sha(prior),'method':'independent visual inspection of listed full-page rasters; reproduction of exact RGB from pinned PDF','pages':rasters,'items':items,'limits':['Inspection is restricted to listed pages; continuity across all intervening pages was not inspected.','Observations are an automated-agent visual review, not a pedagogical human review or an accepted scope attestation.','Items and text hashes come from a previously produced preimage inventory; this review does not reread candidate shards or establish transactional binding.','No claim of full census, source applicability, accepted stratification, integration or progressive readiness.']}
with out.open('x',encoding='utf8') as f: json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print('reviewed',len(items),'items',len(pages),'pages')
