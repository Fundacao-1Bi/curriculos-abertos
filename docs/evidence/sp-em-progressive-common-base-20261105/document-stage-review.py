#!/usr/bin/env python3
"""Pin title and index evidence for document-level stage, without bypassing scope verification."""
import hashlib,json,fitz
from pathlib import Path
D=Path(__file__).parent;R=D.resolve().parents[2];P=R/'data/raw/SP/sp-curriculo-em-isbn.pdf';O=D/'document-stage-review.json';h=lambda b:hashlib.sha256(b).hexdigest();assert not O.exists() and h(P.read_bytes())=='e4c262968644a78181a308af6dea4f7d06260e4c232b61548479fe69b4d2da04';doc=fitz.open(P);assert len(doc)==301
expect={2:['CURRÍCULO PAULISTA','ETAPA ENSINO MÉDIO'],7:['SUMÁRIO','O CURRÍCULO PAULISTA ETAPA ENSINO MÉDIO','A ORGANIZAÇÃO CURRICULAR DO ENSINO MÉDIO','Formação Geral Básica'],8:['ITINERÁRIOS FORMATIVOS','ITINERÁRIOS FORMATIVOS INTEGRADOS'],9:['REFERÊNCIAS BIBLIOGRÁFICAS']}
rows=[]
for n,phrases in expect.items():
 text=doc[n-1].get_text(); norm=' '.join(text.split());assert all(' '.join(p.split()) in norm for p in phrases)
 img=D/f'visual-p{n}.png';rows.append({'page':n,'primary_text_sha256':h(text.encode()),'required_phrases':phrases,'raster_path':str(img.resolve().relative_to(R)),'raster_sha256':h(img.read_bytes()),'raster_method':'PyMuPDF RGB 1.25x full page'})
report={'schema':'sp-em-document-stage-evidence/1','source_id':'sp-curriculo-em-isbn','artifact_sha256':h(P.read_bytes()),'physical_pages':len(doc),'reviewer':'agent:sp-em-common-base-multipage-review-20261105','actor_type':'automated','evidence':rows,'interpretation':'The title page and source index identify the document as the Currículo Paulista for Ensino Médio and list FGB and itinerary sections within it. This supports the scope of the document as a whole; assignment of an individual item additionally requires evidence that it belongs to its organizer and column.','issue':'Index at p.7 states printed p.122 for Mathematics organizer, but the primary census reports actual PDF p.121 (printed 120); do not derive boundaries from index folios alone.','limits':['This is a candidate document-level scope proof, not a position attestation and not accepted by current same-page v1 gate.','Only cited title and index text and images checked in this report; not an exhaustive visual inspection of intervening pages.','No candidate metadata or sample changed; not a human pedagogical review.']}
O.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(h(O.read_bytes()))
