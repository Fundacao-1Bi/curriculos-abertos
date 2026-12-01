#!/usr/bin/env python3
"""Inventory FGB heading anchors from the primary PB PDF; not a learning census."""
import hashlib, json, pathlib
import pymupdf
ROOT=pathlib.Path(__file__).resolve().parents[4]
PDF=ROOT/'data/raw/PB/pb-pcem.pdf'
SHA='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8'
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
if digest(PDF)!=SHA:raise ValueError('source PDF hash mismatch')
# Units are the printed FGB component or area, not the number of extracted records.
# Artes Visuais, Dança, Música and Teatro remain separately located as subunits
# within Arte; no skill-to-area equivalence is inferred.
entries=[
 ('Linguagens e suas Tecnologias','area',[(44,'2.1 A ÁREA DE LINGUAGENS E SUAS TECNOLOGIAS')]),
 ('Matemática e suas Tecnologias','area',[(256,'2.2 ÁREA DE MATEMÁTICA E SUAS TECNOLOGIAS')]),
 ('Ciências da Natureza e suas Tecnologias','area',[(294,'2.3 ÁREA DE CIÊNCIAS DA NATUREZA E SUAS TECNOLOGIAS')]),
 ('Ciências Humanas e Sociais Aplicadas','area',[(381,'2.4 ÁREA DE CIÊNCIAS HUMANAS E SOCIAIS APLICADAS')]),
 ('Língua Portuguesa','componente',[(94,'Organização Curricular de Língua Portuguesa')]),
 ('Língua Inglesa','componente',[(111,'Organização Curricular de Língua Inglesa')]),
 ('Língua Espanhola','componente',[(126,'Organização Curricular de Língua Espanhola')]),
 ('Arte','componente',[(140,'Organização Curricular de Artes Visuais'),(164,'Organização Curricular de Dança'),(190,'Organização Curricular de Música'),(226,'Organização Curricular de Teatro')]),
 ('Educação Física','componente',[(239,'Organização Curricular de Educação Física')]),
 ('Matemática','componente',[(274,'Organização Curricular de Matemática')]),
 ('Biologia','componente',[(316,'Organização dos Objetivos de Aprendizagem em Biologia')]),
 ('Física','componente',[(332,'1ª SÉRIE – FÍSICA')]),
 ('Química','componente',[(351,'1ª SÉRIE – QUÍMICA')]),
 ('História','componente',[(400,'Organização Curricular de História')]),
 ('Geografia','componente',[(411,'Organização Curricular de Geografia')]),
 ('Filosofia','componente',[(420,'Organização Curricular de Filosofia')]),
 ('Sociologia','componente',[(425,'Organização Curricular de Sociologia')]),
]
rows=[]
with pymupdf.open(PDF) as document:
 if len(document)!=867:raise ValueError('unexpected page count')
 for label,kind,anchors in entries:
  evidence=[]
  for page,excerpt in anchors:
   text=' '.join(document[page-1].get_text('text').split())
   if excerpt not in text:raise ValueError(f'anchor not found: {page} {excerpt}')
   evidence.append({'source_id':'pb-pcem','artifact_sha256':SHA,'physical_page':page,'printed_page':str(page),
      'excerpt':excerpt,'normalized_page_text_sha256':hashlib.sha256(text.encode()).hexdigest(),
      'method':'independent_native_pdf_heading_lookup'})
  rows.append({'uf':'PB','stage':'EM','component_or_area':label,'organization':kind,'evidence':evidence})
result={'status':'preliminary_documentary_scope_inventory_not_census','actor_type':'automated','actor_id':'codex:pb_progress',
 'source_id':'pb-pcem','source_sha256':SHA,'page_count':867,'scope':'Formação Geral Básica; Itinerários e Projeto de Vida não são cobertos por este inventário.',
 'method':'Conferência de títulos do sumário (pp.10–14) e âncoras de títulos/cabeçalhos na fonte; não usa códigos ou registros extraídos como denominador.',
 'unit_rule':'Cada componente FGB e área explícita; quatro linguagens de Arte são subunidades de Arte. Objetivo/habilidade mantém redação completa como unidade própria.',
 'source_inventory':rows,'areas':4,'components':13,'heading_anchors':sum(len(r['evidence']) for r in rows),
 'limits':['Inventário de recortes, não censo de aprendizagens ou número de itens esperado.',
 'Limites finais das tabelas, continuidades e eventuais seções indispensáveis ainda precisam de conferência independente.',
 'O campo stage_component_inventory da fonte ativa e metadados da publicação não foram alterados.',
 'A inclusão de áreas e componentes deve ser validada contra o modelo de posições sem duplicar obrigações ou inferir relações.',
 'Sem aprovação progressiva, SourceWhole, revisão humana, vigência ou comprovante de integração ao ECA.']}
out=pathlib.Path(__file__).with_name('inventory-fgb.json')
with out.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'path':str(out.relative_to(ROOT)),'sha256':digest(out),'scopes':len(rows),'anchors':result['heading_anchors']},ensure_ascii=False))
