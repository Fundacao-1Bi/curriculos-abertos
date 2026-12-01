#!/usr/bin/env python3
"""Independent read-only validation of the 14-item source-level delta proposal."""
import copy,hashlib,json,unicodedata
from pathlib import Path
import fitz
root=Path(__file__).resolve().parents[3];here=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
canonical=lambda o:hashlib.sha256(json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
norm=lambda t:' '.join(unicodedata.normalize('NFC',t).split())
dpath=here/'delta-proposal.json'; d=read(dpath); source=root/'data/raw/RO/ro-rcro-ei.pdf'; adapter=root/d['adapter']; side=read(adapter);items={i['key']:i for i in side['items']};doc=fitz.open(source)
assert sha(source)==d['source_sha256'] and sha(adapter)==d['adapter_sha256'] and len(d['changes'])==14
assert items['campo-ts-idade-03']['parent_key']=='campo-ts' and items['campo-ts-idade-03']['kind']=='grupo_etario'
assert items['campo-ts-idade-03']['positions'][0]['age_group']=='Crianças pequenas (4 anos a 5 anos e 11 meses)'
text96=norm(doc[95].get_text());text97=norm(doc[96].get_text());text98=norm(doc[97].get_text())
assert 'Crianças pequenas (4 anos a 5 anos e 11 meses)' in text96
assert text97.index('EI03TS02')<text97.index('RO.EI02TS02.d.01')
assert 'Crianças bem pequenas' not in text97 and 'Crianças bem pequenas' not in text98 and 'Crianças pequenas' not in text97 and 'Crianças pequenas' not in text98
assert text98.index('RO.EI02TS02.d.13')<text98.index('EI03TS03')
rows=[]
for c in d['changes']:
 before=items[c['key']];after=c['after'];assert canonical(before)==c['before_sha256'] and canonical(after)==c['after_sha256']
 expected=copy.deepcopy(before)
 if c['key']=='code-p74-17-1':
  assert before['text'].endswith(' \n77');expected['text']=before['text'][:-len(' \n77')];expected['evidence'][0]['excerpt']=expected['text'];expected['evidence'][0]['bbox']=after['evidence'][0]['bbox']
  rect=fitz.Rect(after['evidence'][0]['bbox']);words=doc[73].get_text('words');footer=next(w for w in words if w[4]=='77' and w[0]>500 and w[1]>720);assert not rect.intersects(fitz.Rect(footer[:4]))
  clip=norm(doc[73].get_text('text',clip=rect));assert norm(after['text']) in clip and before['code'] in clip
  bodywords=[w for w in words if 707<w[1]<736 and w[0]<500];assert all(rect.contains(fitz.Rect(w[:4])) for w in bodywords)
  kind='footer_removed_geometry_verified'
 else:
  expected['parent_key']='campo-ts-idade-03';expected['positions'][0]['age_group']='Crianças pequenas (4 anos a 5 anos e 11 meses)'
  assert before['parent_key']=='campo-ts-idade-02' and before['positions'][0]['age_group']=='Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)'
  assert before['code'] in norm(doc[before['page']-1].get_text()) and norm(before['text']) in norm(doc[before['page']-1].get_text())
  kind='document_position_proposal_preserves_printed_code'
 assert expected==after
 rows.append({'key':c['key'],'code':before['code'],'page':before['page'],'result':kind})
assert len({x['code'] for x in rows if x['result'].startswith('document_position')})==13
out=here/'independent-review.json';assert not out.exists();out.write_text(json.dumps({'review':'independent_automated_source_and_geometry_check','delta_sha256':sha(dpath),'source_sha256':sha(source),'adapter_sha256':sha(adapter),'items':rows,'limitations':['Printed EI02 conflicts with physical 03 age context; age assignment is an interpretation and may reflect source editorial error.','No original code, text, other fields, or repeated occurrence removed.','No new source receipt, candidate, snapshot or publication is produced.']},ensure_ascii=False,indent=2)+'\n');print(sha(out))
