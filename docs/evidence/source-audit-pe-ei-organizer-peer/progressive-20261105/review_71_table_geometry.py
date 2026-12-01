#!/usr/bin/env python3
"""Bounded geometry review of the 71 existing PE EI position proposals.

Not a census: uses earlier cells and three visually reviewed section headers.
Checks original PDF vector cell bands and glyph boxes, independently of the
sidecar position metadata. Writes no corpus or publication.
"""
from pathlib import Path
import hashlib, json, re, sys
import fitz

ROOT=Path(__file__).resolve().parents[4]
DIR=Path(__file__).resolve().parent
PDF=ROOT/'data/raw/PE/pe-curriculo-ei.pdf'
CENSUS=DIR.parent/'primary-census.json'
DELTA=DIR/'position-delta-proposal.json'
OUTPUT=DIR/'table-geometry-review-71-20261105.json'
PINS={PDF:'a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3', CENSUS:'f7dd4d6d796172f36f808b717304a5064fea203b7f9aac9b350630739808ff00', DELTA:'0a396be9182dca679c6582b84b9de39b7568e2ae2a6f3dd1798014a758496ec6'}
BANDS=[(158.3,283.2),(283.9,418.0),(418.7,524.1),(524.8,651.7),(652.4,786.6)]
FIELDS=['O eu, o outro e o nós','Corpo, gestos e movimentos','Traços, sons, cores e formas','Escuta, fala, pensamento e imaginação','Espaços, tempos, quantidades, relações e transformações']
AGES=['Bebês (zero a um ano e seis meses)','Crianças bem pequenas (um ano e sete meses a três anos e onze meses)','Crianças pequenas (quatro anos a cinco anos e onze meses)']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def clean(s):return re.sub(r'\s+','',s).strip('()')
def main():
 for p,h in PINS.items():
  if sha(p)!=h:raise ValueError('input pin mismatch: '+p.name)
 census=json.loads(CENSUS.read_bytes()); delta=json.loads(DELTA.read_bytes()); pdf=fitz.open(PDF)
 rows=[];seen=set()
 for patch in delta['patch']:
  matches=[c for c in census['cells'] if c['page']==patch['page'] and c['code']==patch['code']]
  if len(matches)!=1:raise ValueError('non-unique census binding')
  c=matches[0];page=pdf[c['page']-1];col=c['physical_column'];age=1 if 87<=c['page']<=95 else 2 if 96<=c['page']<=106 else 3 if 107<=c['page']<=117 else 0
  if not 1<=col<=5 or not age or c['age_group_from_table_heading']!=age:raise ValueError('section mismatch')
  pos=patch['after_positions'];
  if len(pos)!=1 or pos[0]['component']!=FIELDS[col-1] or pos[0]['age_group']!=AGES[age-1]:raise ValueError('position mismatch')
  lo,hi=BANDS[col-1]; drawings=page.get_drawings()
  boxes=[d['rect'] for d in drawings if d['type']=='f' and abs(d['rect'].x0-lo)<1.5 and abs(d['rect'].x1-hi)<1.5 and d['rect'].height>30]
  if not boxes:raise ValueError('missing physical table band: '+patch['code'])
  fragments=[c['identifier']]+c['body_lines']
  for fragment in fragments:
   r=fitz.Rect(fragment['bbox'])
   if r.x0<lo-1 or r.x1>hi+1 or r.y0<0 or r.y1>page.rect.height:raise ValueError('glyph outside column: '+patch['code'])
   if clean(fragment['text']) not in clean(page.get_textbox(r+(-1,-1,1,1))):raise ValueError('glyph mismatch: '+patch['code'])
  if clean(c['identifier']['text'])!=patch['code']:raise ValueError('code mismatch')
  key=(patch['page'],patch['code']);
  if key in seen:raise ValueError('duplicate code/page')
  seen.add(key); rows.append({'item_id':patch['item_id'],'code':patch['code'],'page':patch['page'],'column':col,'age_section':age,'band':[lo,hi],'identifier_bbox':c['identifier']['bbox'],'body_fragments':len(c['body_lines'])})
 if len(rows)!=71:raise ValueError('expected 71 proposals')
 result={'version':'pe-ei-table-geometry-v1','pins':{p.name:h for p,h in PINS.items()},'method':'PDF vector cell bands and original glyph boxes; age section by visually inspected headings on physical pages 87, 96, 107','count':len(rows),'rows':rows,'limitations':['Section ranges and cells inherit prior census; no proof of missing source content, national coverage or full census.','Visual inspection of three section headings and page thumbnails is not full visual review of all glyphs.','Position proposals and samples remain draft; no publication, relation or successor was changed.']}
 data=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
 if '--verify' in sys.argv:
  if OUTPUT.read_bytes()!=data:raise ValueError('report changed')
 else:
  with OUTPUT.open('xb') as f:f.write(data)
 print(hashlib.sha256(data).hexdigest())
if __name__=='__main__':main()
