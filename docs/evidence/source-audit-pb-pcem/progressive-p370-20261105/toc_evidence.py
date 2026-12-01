#!/usr/bin/env python3
"""Independently verify FGB scope headings on primary document contents pages."""
import hashlib,json,pathlib
import pymupdf
ROOT=pathlib.Path(__file__).resolve().parents[4]; pdf=ROOT/'data/raw/PB/pb-pcem.pdf'
SHA='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if digest(pdf)!=SHA:raise ValueError('source identity mismatch')
entries=[
(10,'2.1 A ÁREA DE LINGUAGENS E SUAS TECNOLOGIAS'),
(12,'2.2 ÁREA DE MATEMÁTICA E SUAS TECNOLOGIAS'),
(13,'2.3 ÁREA DE CIÊNCIAS DA NATUREZA E SUAS TECNOLOGIAS'),
(14,'2.4 ÁREA DE CIÊNCIAS HUMANAS E SOCIAIS APLICADAS'),
(10,'2.1.3 Conhecimentos de Língua Portuguesa'),(11,'2.1.4 Conhecimentos de Língua Inglesa'),
(11,'2.1.5 Conhecimentos de Língua Espanhola'),(11,'2.1.6 Conhecimentos em Arte'),
(12,'2.1.7 Conhecimentos de Educação Física'),(12,'2.2.6 Componente Curricular: Matemática'),
(13,'2.3.9.1 Biologia'),(13,'2.3.9.2 Física'),(13,'2.3.9.3 Química'),
(14,'2.4.6.1 História'),(14,'2.4.6.2 Geografia'),(14,'2.4.6.3 Filosofia'),(14,'2.4.6.4 Sociologia')]
rows=[]
with pymupdf.open(pdf) as d:
 for page,excerpt in entries:
  text=' '.join(d[page-1].get_text('text').split())
  if excerpt not in text:raise ValueError(f'missing TOC heading {page}: {excerpt}')
  rows.append({'physical_page':page,'excerpt':excerpt,'normalized_page_text_sha256':hashlib.sha256(text.encode()).hexdigest()})
report={'source_id':'pb-pcem','source_sha256':SHA,'method':'native PDF text from printed contents; human-style source-heading inventory, automated agent',
 'matches':rows,'limits':['Contents-page heading anchors only; no number of learning objectives, table ends or complete census is established.',
 'Report is independent of extracted items but not an independent second human review.']}
p=pathlib.Path(__file__).with_name('toc-evidence.json')
with p.open('x') as f:json.dump(report,f,indent=2,ensure_ascii=False);f.write('\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'sha256':digest(p),'count':len(rows)}))
