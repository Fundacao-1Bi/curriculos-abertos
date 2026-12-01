#!/usr/bin/env python3
import hashlib,json,re,unicodedata
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[3]; base=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
sp=R/'data/manifests/uncoded/sp-eief-structured-v4-items.json'; raw=sp.read_bytes();assert sha(raw)=='e959cb409a1cfdff60c28f25a8545ffdb71e96c0f231336ff1f0238056e0b9e7';side={x['key']:x for x in json.loads(raw)['items']}
vr=base/'current-sample-verification.json'; vraw=vr.read_bytes();assert sha(vraw)=='d85e6ce4c6253f6f3f2297d142372867b129ec08bc93d1e2eeb6966fab92d830'; vals={x['item_id']:x for x in json.loads(vraw)['items']}
draft=base/'stratified-draft-v4.json';data=draft.read_bytes();pdf=R/'data/raw/SP/sp-curriculo-eief-isbn.pdf';assert sha(pdf.read_bytes())=='f66612bba5f7a5e282a05bdcdfaad9761f34a2097b701f02b55321f1d9ffb500';doc=fitz.open(pdf)
norm=lambda s:re.sub(r'[^\w]','',unicodedata.normalize('NFKC',s).casefold())
rows=[]
for s in json.loads(data)['strata']:
 id='ca:sp-curriculo-eief-isbn:section:'+s['selected_key'];v=vals[id];ctx=s['source_context']; field=side[ctx['campo_heading_key']]['evidence'][0]; age=side[ctx['age_header_key']]['evidence'][0];cell=next(e for e in v['current_evidence'] if e.get('evidence_role')!='code_locator'); code=next(e for e in v['current_evidence'] if e.get('evidence_role')=='code_locator')
 checks=[]
 for role,e in [('field',field),('age',age),('code',code),('cell',cell)]:
  clip=doc[e['page']-1].get_textbox(fitz.Rect(e['bbox'])); expected=norm(e['excerpt']);actual=norm(clip)
  checks.append({'role':role,'page':e['page'],'bbox':e['bbox'],'excerpt':e['excerpt'],'normalized_excerpt_in_clip':bool(expected and expected in actual),'clip_sha256':sha(clip.encode())})
 ax0,_,ax1,_=age['bbox'];cx0,_,cx1,_=cell['bbox'];overlap=max(0,min(ax1,cx1)-max(ax0,cx0));ratio=overlap/(cx1-cx0)
 rows.append({'item_id':id,'code':v['code'],'current_positions':v['current_positions'],'positions_preimage_sha256':sha(json.dumps(v['current_positions'],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()),'proposed_position_evidence':[field,age],'source_context':ctx,'anchors_and_cell':checks,'column_x_overlap_ratio':ratio,'header_page':age['page'],'item_page':cell['page'],'continuation':age['page']!=cell['page'],'limitations':['Geometry overlap alone does not prove column continuation or field boundary; independent visual structure review required.','Proposed evidence is not installed and has no attestation.']})
report={'manifest_sha256':'03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55','source_sha256':sha(pdf.read_bytes()),'current_sample_report_sha256':sha(vraw),'draft_sha256':sha(data),'sidecar_sha256':sha(raw),'method':'historical header anchors checked against native PDF clips, column overlap measured; proposed positions only','items':rows,'status':'draft_uninstalled'}
with (base/'position-delta-draft.json').open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print('items',len(rows),'clips verified',sum(all(c['normalized_excerpt_in_clip'] for c in r['anchors_and_cell']) for r in rows),'columns >=.8',sum(r['column_x_overlap_ratio']>=.8 for r in rows),'continuations',sum(r['continuation'] for r in rows))
