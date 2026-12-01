#!/usr/bin/env python3
"""Independently check six proposed changes against physical page geometry."""
import copy,hashlib,json
from pathlib import Path
import fitz
root=Path(__file__).resolve().parents[3];here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
canonical=lambda x:hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
p=here/'delta-page64-proposal.json';d=json.loads(p.read_text());src=root/'data/raw/RO/ro-rcro-ei.pdf'; adapter=root/'data/manifests/uncoded/ro-ei-complete-primary.json';side=json.loads(adapter.read_text());items={i['key']:i for i in side['items']};doc=fitz.open(src)
assert sha(src)==d['source_sha256'] and sha(adapter)==d['adapter_sha256']
assert len(d['changes'])==6
assert items['campo-eo-idade-02']['parent_key']=='campo-eo'
blocks63=doc[62].get_text('blocks'); blocks64=doc[63].get_text('blocks');blocks65=doc[64].get_text('blocks')
head02=next(b for b in blocks63 if 'Crianças bem pequenas' in b[4]);head03=next(b for b in blocks65 if 'Crianças pequenas' in b[4]); assert 160<head02[1]<head02[3]<220 and 210<head03[1]<head03[3]<280
# Physical next-page box is above next heading, despite native extraction order.
early65=next(b for b in blocks65 if 'RO.EI02O07.3' in b[4]);assert early65[3] < head03[1]
codes={'EI01EO06'}|{f'RO.EI01EO06.d.0{i}' for i in range(1,6)}; results=[]
for c in d['changes']:
 original=items[c['key']];after=c['after'];assert canonical(original)==c['before_sha256'] and canonical(after)==c['after_sha256'];assert original['page']==64 and original['code'] in codes
 matched=[b for b in blocks64 if b[4].lstrip().startswith(original['code']+' ')];assert len(matched)==1 and matched[0][1]>350
 expected=copy.deepcopy(original);assert expected['parent_key']=='campo-eo-idade-01';expected['parent_key']='campo-eo-idade-02';expected['positions'][0]['age_group']='Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)';assert expected==after
 results.append({'key':c['key'],'printed_code':original['code'],'bbox':list(matched[0][:4])})
assert {r['printed_code'] for r in results}==codes
out=here/'page64-independent-review.json';assert not out.exists();out.write_text(json.dumps({'review':'independent_automated_and_visual_geometry','source_sha256':sha(src),'adapter_sha256':sha(adapter),'proposal_sha256':sha(p),'age02_header_page63_bbox':list(head02[:4]),'age03_header_page65_bbox':list(head03[:4]),'items':results,'limitations':['Physical group placement conflicts with the literal EI01 codes, which are preserved. Assignment is an interpretation and does not prove source editorial intent.','Page 65 native text order is not physical order; geometry and rendering control.','No publication, adapter or snapshot changed.']},ensure_ascii=False,indent=2)+'\n');print(sha(out))
