#!/usr/bin/env python3
"""Propose one missing learning without mutating existing editorial context."""
import hashlib,json
from pathlib import Path
import pymupdf
ROOT=Path(__file__).resolve().parents[3];pdf='data/raw/RO/ro-rcro-ei.pdf';adapter='data/manifests/uncoded/ro-ei-complete-primary.json'
def digest(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
d=json.loads((ROOT/adapter).read_text());assert digest(pdf)==d['artifact_sha256'];items=d['items'];key='manual-p65-ei02o07-3';assert not any(i['key']==key for i in items)
existing=next(i for i in items if i['key']=='contexto-pagina-65');assert 'RO.EI02O07.3 Desenvolver a capacidade de trabalhar e conviver em grupo.' in existing['text']
neighbor=next(i for i in items if i['key']=='code-p65-18-1');assert neighbor['parent_key']=='campo-eo-idade-02'
with pymupdf.open(ROOT/pdf) as doc:
 p=doc[64];words=p.get_text('words');line=[w for w in words if 164<w[1]<180];assert ' '.join(w[4] for w in line)=='RO.EI02O07.3 Desenvolver a capacidade de trabalhar e conviver em grupo.'
 heading=next(w for w in words if w[4]=='Crianças' and w[1]>200);assert heading[1]>max(w[3] for w in line)
 code=line[0];text=' '.join(w[4] for w in line[1:]);body=pymupdf.Rect(line[1][:4]);
 for w in line[2:]:body|=pymupdf.Rect(w[:4])
 codebox=list(code[:4]);bodybox=list(body)
item={'key':key,'kind':'objetivo_aprendizagem','source_id':'ro-rcro-ei','code':'RO.EI02O07.3','text':text,'page':65,'parent_key':neighbor['parent_key'],'positions':neighbor['positions'],'artifact_sha256':d['artifact_sha256'],
 'evidence':[{'source_id':'ro-rcro-ei','page':65,'printed_page':'68','bbox':bodybox,'excerpt':text,'locator':'ro-ei:manual-p65-ei02o07-3:body','method':'primary-pdf-glyph-geometry-proposal-v1'},
 {'source_id':'ro-rcro-ei','page':65,'printed_page':'68','bbox':codebox,'excerpt':'RO.EI02O07.3','evidence_role':'code_locator','locator':'ro-ei:manual-p65-ei02o07-3:code','method':'primary-pdf-glyph-geometry-proposal-v1'}],
 'source_context':{'printed_code_verbatim':'RO.EI02O07.3','code_format_warning':'Possibly malformed printed code; preserve exact spelling and do not infer equivalence.', 'group_basis':'Physical preceding age heading p63, line preceding next heading p65; automated reading pending independent review.'}}
assert not any(i.get('code')==item['code'] for i in items)
obj={'status':'proposal_not_installed','source_id':'ro-rcro-ei','source_sha256':digest(pdf),'adapter_sha256':digest(adapter),'proposed_item':item,
 'proposed_item_id':'ca:ro-rcro-ei:section:'+key,'expected_text_sha256':hashlib.sha256(text.encode()).hexdigest(),
 'context_retained':{'key':existing['key'],'text_sha256':hashlib.sha256(existing['text'].encode()).hexdigest(),'action':'retain existing context verbatim; this creates intentional overlap, not a second learning'},
 'geometry':{'code_bbox':codebox,'text_bbox':bodybox,'next_age_heading_y':heading[1]},
 'limitations':['New ID is proposed and collision must be checked against the full target artifact before any integration.', 'Primary inventory and SourceWhole receipt omit the structured objective and must be independently amended and rebound.', 'Manual geometry and grouping need independent visual and semantic review; code spelling and edition must not be inferred or silently corrected.', 'Intentionally overlapping context is not a second learning; downstream counts and deduplication must preserve both roles.']}
out=Path(__file__).with_name('delta-page65-proposal.json')
if out.exists():raise SystemExit('refusing to overwrite evidence')
out.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'proposed':1,'code':item['code'],'page':65,'original_context_preserved':True}))
