#!/usr/bin/env python3
"""Proposta documental NÃO ingerível: seis células da página 43 de MT EI."""
import hashlib
import json
import re
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parents[3]
PDF = ROOT / 'data/raw/MT/mt-drc-ei-primario-2018.pdf'
EXPECTED = '2e09792783f770cb97325ebf3acc92ad672988a168519de9d84bdd5ac20eb30c'
CELLS = [
 ('EI02TS01',[236,248,387,306],'Criar sons com materiais, objetos e instrumentos musicais, para acompanhar diversos ritmos de música.'),
 ('EI02TS02',[236,307,387,385],'Utilizar materiais variados com possibilidades de manipulação (argila, massa de modelar), explorando cores, texturas, superfícies, planos, formas e volumes ao criar objetos tridimensionais.'),
 ('EI02TS03',[236,386,387,441],'Utilizar diferentes fontes sonoras disponíveis no ambiente em brincadeiras cantadas, canções, músicas e melodias.'),
 ('EI03TS01',[387,248,539,306],'Utilizar sons produzidos por materiais, objetos e instrumentos musicais durante brincadeiras de faz de conta, encenações, criações musicais, festas.'),
 ('EI03TS02',[387,307,539,385],'Expressar-se livremente por meio de desenho, pintura, colagem, dobradura e escultura, criando produções bidimensionais e tridimensionais.'),
 ('EI03TS03',[387,386,539,441],'Reconhecer as qualidades do som (intensidade, duração, altura e timbre), utilizando-as em suas produções sonoras e ao ouvir músicas e sons.'),
]
def sha(b): return hashlib.sha256(b).hexdigest()
def main():
 if sha(PDF.read_bytes()) != EXPECTED: raise ValueError('PDF identity changed')
 page = fitz.open(PDF)[42]
 rows=[]
 for code,bbox,text in CELLS:
  extracted = ' '.join(page.get_textbox(fitz.Rect(bbox)).split())
  if extracted != f'({code}) {text}': raise ValueError(f'Cell text differs: {code}')
  rows.append({'code':code,'text':text,'text_sha256':sha(text.encode()),'page':43,
               'printed_page':41,'bbox':bbox,'age_group':'Crianças bem pequenas' if code.startswith('EI02') else 'Crianças pequenas',
               'component':'Traços, sons, cores e formas','evidence_excerpt':extracted})
 print(json.dumps({'schema':'mt-ei-six-objectives-proposal-not-ingestible/1','source_id':'mt-drc-ei-primario-2018',
   'pdf_sha256':EXPECTED,'candidate_manifest_sha256':'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',
   'status':'proposal_pending_independent_review_and_id_relation_binding','rows':rows,
   'limitations':['Não são registros completos ou recibo ingerível; IDs, hierarquia, relações e preservação fora do alvo exigem prova',
                  'Conferência visual por agente não substitui gate, censo integral ou revisão pedagógica']},ensure_ascii=False,indent=2))
if __name__=='__main__': main()
