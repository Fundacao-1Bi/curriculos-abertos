#!/usr/bin/env python3
"""Check proposed omitted objective and source geometry without mutation."""
import hashlib,json
from pathlib import Path
import fitz
root=Path(__file__).resolve().parents[3];here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
norm=lambda s:' '.join(s.split())
p=here/'delta-page65-proposal.json';d=json.loads(p.read_text());src=root/'data/raw/RO/ro-rcro-ei.pdf';side=root/'data/manifests/uncoded/ro-ei-complete-primary.json';data=json.loads(side.read_text());doc=fitz.open(src);i=d['proposed_item'];page=doc[64]
assert sha(src)==d['source_sha256'] and sha(side)==d['adapter_sha256']
assert i['code']=='RO.EI02O07.3' and i['text']=='Desenvolver a capacidade de trabalhar e conviver em grupo.' and i['page']==65
assert hashlib.sha256(i['text'].encode()).hexdigest()==d['expected_text_sha256']
assert i['parent_key']=='campo-eo-idade-02' and i['positions'][0]['age_group']=='Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)'
assert not any(x['key']==i['key'] for x in data['items'])
context=next(x for x in data['items'] if x['key']==d['context_retained']['key']);assert hashlib.sha256(context['text'].encode()).hexdigest()==d['context_retained']['text_sha256'] and i['code'] in context['text']
for e in i['evidence']:
 assert norm(page.get_text('text',clip=fitz.Rect(e['bbox'])))==norm(e['excerpt'])
head=next(x for x in page.get_text('blocks') if 'Crianças pequenas' in x[4]); assert all(e['bbox'][3]<head[1] for e in i['evidence'])
assert 'Crianças bem pequenas' in doc[62].get_text()
out=here/'page65-independent-review.json';assert not out.exists();out.write_text(json.dumps({'review':'independent_automated_and_visual_geometry','proposal_sha256':sha(p),'source_sha256':sha(src),'adapter_sha256':sha(side),'item_key':i['key'],'printed_code':i['code'],'body':i['text'],'code_and_body_clips_exact':True,'before_next_group_y':head[1],'context_retained':True,'limits':['No global target ID collision check or snapshot binding.','Code is preserved exactly as printed; no inferred correction.','No new primary census, receipt or publication.']},ensure_ascii=False,indent=2)+'\n');print(sha(out))
