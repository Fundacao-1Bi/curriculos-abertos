#!/usr/bin/env python3
"""Review 16 ancestor texts; emit a non-ingestible anchor proposal, not a census."""
import hashlib,json,re,sys
from pathlib import Path
import fitz
ROOT=Path(__file__).resolve().parents[4]
HERE=Path(__file__).resolve().parent
PDF=ROOT/'data/raw/PE/pe-curriculo-ei.pdf'
DRAFT=HERE/'missing-hierarchy-delta-draft-v2-20261105.json'
OUT=HERE/'ancestor-anchor-review-20261105.json'
PINS={PDF:'a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3',DRAFT:'e0c48ea9eb55e8881948e6f9d81ab6c10214c10ee609796c37bc6f6eb5d5d7f9'}
def sha(b): return hashlib.sha256(b).hexdigest()
def norm(s): return re.sub(r'\s+',' ',s).strip()
def require(ok,msg):
 if not ok: raise ValueError(msg)
for path,pin in PINS.items(): require(sha(path.read_bytes())==pin,'pin mismatch '+str(path))
doc=fitz.open(PDF);draft=json.loads(DRAFT.read_bytes()); rows=[]
for entry in draft['items']:
 if entry['role']!='required_ancestor':continue
 item=entry['postimage']; ev=item['evidence'][0];page=ev['page']; text=norm(item['text'])
 require(ev['artifact_sha256']==PINS[PDF] and ev['source_id']=='pe-curriculo-ei','source mismatch')
 if item['kind']=='organizador_curricular':
  p83=norm(doc[82].get_text()); p83=p83[p83.index('2.12 ORGANIZADOR CURRICULAR DA EDUCAÇÃO INFANTIL'):]
  p84=norm(doc[83].get_text()); require(p84.startswith('PÁGINA 82 '),'unexpected page header'); p84=p84[len('PÁGINA 82 '):]
  require(text==p83+' '+p84,'organizer text does not match both pages')
  require(page==83,'unexpected organizer page')
  rows.append({'item_id':item['id'],'kind':item['kind'],'existing_pages':[page],'required_pages':[83,84],'text_sha256':sha(text.encode()),'suggested_additional_anchor':{'source_id':'pe-curriculo-ei','page':84,'section':'Continuação de 2.12 ORGANIZADOR CURRICULAR DA EDUCAÇÃO INFANTIL','excerpt':p84,'bbox':list(doc[83].rect),'artifact_sha256':PINS[PDF]},'result':'two_page_text_match_existing_anchor_incomplete'})
 else:
  clip=doc[page-1].get_textbox(fitz.Rect(ev['bbox']))
  require(text in norm(clip),'ancestor canonical text mismatch '+item['id'])
  rows.append({'item_id':item['id'],'kind':item['kind'],'existing_pages':[page],'text_sha256':sha(text.encode()),'result':'full_text_matches_existing_page_clip'})
require(len(rows)==16 and len({x['item_id'] for x in rows})==16,'expected 16 unique ancestors')
for path,pin in PINS.items():require(sha(path.read_bytes())==pin,'pin changed during review')
result={'version':'pe-ei-ancestor-anchors-independent-v1','pins':{str(p.relative_to(ROOT)):h for p,h in PINS.items()},'script_sha256':sha(Path(__file__).read_bytes()),'method':'Whitespace-normalized native glyph text. Fifteen canonical texts are checked against existing evidence clips. Organizer is compared across physical pages 83 and 84, omitting the printed page label PÁGINA 82. Proposed p.84 evidence is not applied.','rows':rows,'limitations':['Not an independent census or proof of unextracted objectives.','Native PDF text check does not independently authenticate official distribution or verify every glyph visually.','Does not validate integrated hierarchy, relations, applicability, schema of a modified item, ingestion, sample gate, or publication.','The page-84 anchor is a proposal only; current draft remains unchanged and non-ingestible.']}
data=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
if '--verify' in sys.argv:require(OUT.read_bytes()==data,'report mismatch')
else:
 with OUT.open('xb') as f:f.write(data)
print(sha(data))
