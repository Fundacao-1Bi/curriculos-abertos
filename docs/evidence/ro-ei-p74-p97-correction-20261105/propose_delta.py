#!/usr/bin/env python3
"""Generate non-mutating, source-anchored RO-EI repair proposal."""
import copy,hashlib,json,re
from pathlib import Path
import pymupdf
ROOT=Path(__file__).resolve().parents[3]
adapter='data/manifests/uncoded/ro-ei-complete-primary.json'; pdf='data/raw/RO/ro-rcro-ei.pdf'
def digest(path):
 h=hashlib.sha256()
 with (ROOT/path).open('rb') as f:
  for c in iter(lambda:f.read(1048576),b''):h.update(c)
 return h.hexdigest()
def canonical(obj):return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
d=json.loads((ROOT/adapter).read_text());assert digest(pdf)==d['artifact_sha256']
items={i['key']:i for i in d['items']}; differences=[]
with pymupdf.open(ROOT/pdf) as doc:
 p74=doc[73]; words=p74.get_text('words');footer=next(w for w in words if w[4]=='77' and w[0]>500 and w[1]>720)
 first=next(w for w in words if w[4]=='Bater' and w[1]>700); last=next(w for w in words if w[4]=='mãos.' and w[1]>720)
 assert footer[0]>first[2] and footer[0]>485 and footer[4]=='77'
 item=items['code-p74-17-1']; assert item['code']=='RO.EI01CG02.d.06' and item['text'].endswith('\nmãos. \n77')
 corrected=copy.deepcopy(item);corrected['text']=item['text'][:-len(' \n77')]; e=corrected['evidence'][0];assert e['excerpt']==item['text'];e['excerpt']=corrected['text']
 # Bounds cover both lines while stopping before right-margin page number.
 e['bbox']=[65.66400146484375,707.8679809570312,485.2,735.8]
 assert not pymupdf.Rect(e['bbox']).intersects(pymupdf.Rect(footer[:4]))
 differences.append({'key':item['key'],'item_id':'ca:ro-rcro-ei:section:'+item['key'],'before_sha256':canonical(item),'after_sha256':canonical(corrected),'changed_fields':['text','evidence[0].excerpt','evidence[0].bbox'],'after':corrected,'source_proof':{'page':74,'footer_text':footer[4],'footer_bbox':list(footer[:4]),'body_bbox':e['bbox'],'reason':'printed page number is outside two-line curricular statement'}})
 t96=doc[95].get_text(); t97=doc[96].get_text(); t98=doc[97].get_text(); t95=doc[94].get_text()
 assert 'Crianças pequenas (4 anos a 5 anos e 11 meses)' in t96 and 'EI03TS02' in t97 and 'RO.EI02TS02.d.09' in t98 and 'RO.EI02TS02.d.09' in t95
 affected=[i for i in d['items'] if i.get('code','') and re.fullmatch(r'RO\.EI02TS02\.d\.(?:0[1-9]|1[0-3])',i['code']) and i['page'] in (97,98)]
 assert len(affected)==13
 for item in affected:
  assert item['parent_key']=='campo-ts-idade-02' and item['positions'][0]['age_group']=='Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)'
  assert item['code'] in (t97 if item['page']==97 else t98)
  corrected=copy.deepcopy(item);corrected['parent_key']='campo-ts-idade-03';corrected['positions'][0]['age_group']='Crianças pequenas (4 anos a 5 anos e 11 meses)'
  differences.append({'key':item['key'],'item_id':'ca:ro-rcro-ei:section:'+item['key'],'before_sha256':canonical(item),'after_sha256':canonical(corrected),'changed_fields':['parent_key','positions[0].age_group'],'after':corrected,'source_proof':{'age_header_page':96,'preceding_skill_header_page':97,'occurrence_page':item['page'],'reason':'occurrence follows printed children aged 4–5y11m heading; printed EI02 code is preserved verbatim'}})
 assert items['code-p95-6-1']['code']==items['code-p98-3-1']['code']
obj={'status':'proposal_not_installed','source_id':'ro-rcro-ei','source_sha256':digest(pdf),'adapter':adapter,'adapter_sha256':digest(adapter),
 'expected_changes':len(differences),'changes':differences,
 'risk_screen':{'all_516_objective_texts_scanned_for_isolated_numeric_lines':True,'isolated_number_line_hits':['code-p74-17-1'],'limits':'Heuristic scan only; does not exclude embedded footers, other classes or transcription errors. Group correction covers the explicit p97–98 run, not all possible group misassignments.'},
 'preservation':['Original PDF, active adapter, caches, receipts, bundle and publication unchanged.', 'IDs, printed codes, texts outside footer fix and every other field in these items preserved.', 'Repeated p95 and p98 occurrences remain separate.', 'An existing SourceWhole receipt is no longer valid for a corrected artifact until new review and binding.'],
 'remaining':['Independent review of geometry and all 13 age/parent changes.', 'Assess other headings, group continuity and source-wide classification errors; no extrapolation from codes.', 'Apply as a new source delta only after guards, revalidation, and preservation proof.']}
out=Path(__file__).with_name('delta-proposal.json')
if out.exists():raise SystemExit('refusing to overwrite evidence')
out.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'proposed_items':len(differences),'footer_corrections':1,'group_corrections':len(affected)}))
