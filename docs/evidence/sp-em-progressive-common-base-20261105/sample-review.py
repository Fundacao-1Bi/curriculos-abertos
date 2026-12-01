#!/usr/bin/env python3
"""Bounded automated documentary review of legacy EM learning samples, not an attestation."""
import collections,gzip,hashlib,json,sys
from pathlib import Path
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'pipeline'))
import fitz
from progressive_delivery import _eligible_learning
from ingest import evidence_check
M=R/'data/bundles/common-base-20261105/snapshot.manifest.json'; C=R/'docs/evidence/source-audit-sp-whole/sp-em/sp-em-primary-census.json'; P=R/'data/raw/SP/sp-curriculo-em-isbn.pdf'; O=Path(__file__).with_name('sample-review.json')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
assert not O.exists() and sha(M)=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
assert sha(C)=='c4c806d87847c17f97b71badb6a3d2300e1fe07e527cdafb7653f451cc1001ae'
m=json.loads(M.read_text()); c=json.loads(C.read_text()); source=next(s for s in m['sources'] if s['id']=='sp-curriculo-em-isbn');assert sha(P)==source['sha256']==c['source_sha256']
samples=[s for s in m['verification']['samples'] if s.get('source_id')==source['id']];wanted={s['item_id'] for s in samples};items={}
for part in m['parts']:
 if part['kind']!='items':continue
 p=R/part['path'];assert sha(p)==part['sha256']
 with gzip.open(p,'rt',encoding='utf8') as f:
  for line in f:
   x=json.loads(line)
   if x.get('id') in wanted: assert x['id'] not in items;items[x['id']]=x
assert len(items)==len(wanted)
D=fitz.open(P); rows=[]
for s in samples:
 item=items[s['item_id']]
 if not _eligible_learning(item):continue
 ev=item['evidence']; pages=[{'page':p,'text':D[p-1].get_text('text',sort=True)} for p in sorted({x['page'] for x in ev})]
 literal=evidence_check(item,{'source_id':source['id'],'sha256':source['sha256'],'pages':pages},D)
 code=[e for e in ev if e.get('evidence_role')=='code_locator']; locator=code[0] if len(code)==1 else None
 census=[]
 if locator:
  for x in c['labels']:
   if x['code']==item['code'] and x['page']==locator['page']:
    a,b=x['bbox'],locator['bbox']; mid=((a[0]+a[2])/2,(a[1]+a[3])/2)
    if b[0]-1<=mid[0]<=b[2]+1 and b[1]-1<=mid[1]<=b[3]+1:census.append(x)
 org=[x for x in c['organizers'] if locator and x['pages'][0]<=locator['page']<=x['pages'][1]]
 o=org[0] if len(org)==1 else {}; header_page=(o.get('pages') or [None])[0]; header_text=D[header_page-1].get_text('text') if header_page else ''
 # The census' column index derives from original vector rules; caption is read independently in this report.
 col=census[0]['column'] if len(census)==1 else None; caption=o.get('column_captions',{}).get(str(col)); norm=lambda t:' '.join(t.split()).casefold()
 header_match=bool(caption and norm(caption) in norm(header_text))
 rows.append({'item_id':item['id'],'component':s['component'],'code':item.get('code'),'sample_page':s['page'],'text_sha256':hashlib.sha256(item['text'].encode()).hexdigest(),'literal_evidence_check':literal,'label_geometry_matches':len(census),'printed_label_page':locator['page'] if locator else None,'original_organizer':o.get('section'),'organizer_page_range':o.get('pages'),'heading_page':header_page,'source_column':col,'census_column_caption':caption,'column_caption_present_in_header_pdf':header_match,'position_status':'requires_scope_interpretation_and_independent_review'})
report={'source_id':source['id'],'candidate':m['id'],'manifest_sha256':sha(M),'census_sha256':sha(C),'pdf_sha256':sha(P),'eligible_legacy_sample_count':len(rows),'rows':rows,'limits':['Automated evidence check and census geometry are diagnostic only; no sample attestation is created or installed.','A heading, column and label need an independently reviewed interpretation of the declared full component/area; a code prefix alone is insufficient.','Literal evidence check is not a visual or pedagogical review.','Historical samples contain context records ignored by this report.']}
O.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'n':len(rows),'literal_passed':sum(x['literal_evidence_check'] is True for x in rows),'single_label':sum(x['label_geometry_matches']==1 for x in rows),'caption_present':sum(x['column_caption_present_in_header_pdf'] for x in rows)},ensure_ascii=False))
