#!/usr/bin/env python3
"""Prepare a *draft* six-item MT delta; no bundle, receipt or DB is written.

The source's existing coded items have no parent_id. New items preserve that
shape and leave hierarchy verification pending. BR references are proposals,
not generated relations; this is not an ingestion or readiness receipt.
"""
import gzip
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
BASE = 'ca-update-eca79f490623fc39addc954989d5e83f'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
PROPOSAL_SHA = '41ea1bbbeffed6c9a150c1a8bd88146a2e4e90ab0652e8e02f4596e85c59b5c2'
SOURCE = 'mt-drc-ei-primario-2018'
PDF_SHA = '2e09792783f770cb97325ebf3acc92ad672988a168519de9d84bdd5ac20eb30c'
CODES = ('EI02TS01','EI02TS02','EI02TS03','EI03TS01','EI03TS02','EI03TS03')
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'

def sha(data): return hashlib.sha256(data).hexdigest()
def canonical(value): return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def normalize(text):
    return ' '.join(unicodedata.normalize('NFKD',re.sub(r'\u00ad\s*','',re.sub(r'(?<=[a-zà-ÿ])-\s+(?=[a-zà-ÿ])','',text))).encode('ascii','ignore').decode().casefold().split())

def read_part(part):
    path=(ROOT / part['path']).resolve(strict=True)
    if not path.is_relative_to((ROOT/'data/bundles').resolve()): raise ValueError('part outside bundle')
    raw=path.read_bytes()
    if sha(raw)!=part['sha256'] or len(raw)!=part['bytes']: raise ValueError('compressed part mismatch')
    decoded=gzip.decompress(raw)
    lines=decoded.splitlines(keepends=True)
    if sha(decoded)!=part['decoded_sha256'] or len(decoded)!=part['decoded_bytes'] or len(lines)!=part['records']: raise ValueError('decoded part mismatch')
    return [json.loads(line) for line in lines]

def prepare(manifest_bytes, proposal_bytes, mt_rows, national_rows):
    if sha(manifest_bytes)!=BASE_SHA or sha(proposal_bytes)!=PROPOSAL_SHA: raise ValueError('input pin mismatch')
    manifest=json.loads(manifest_bytes); proposal=json.loads(proposal_bytes)
    sources=[s for s in manifest['sources'] if s.get('id')==SOURCE]
    if len(sources)!=1 or sources[0].get('sha256')!=PDF_SHA or proposal.get('source_id')!=SOURCE or proposal.get('pdf_sha256')!=PDF_SHA or proposal.get('candidate_manifest_sha256')!=BASE_SHA: raise ValueError('source binding mismatch')
    rows=proposal.get('rows');
    if not isinstance(rows,list) or tuple(r.get('code') for r in rows)!=CODES: raise ValueError('scope mismatch')
    mt=[i for i in mt_rows if i.get('source_id')==SOURCE]
    if len(mt)!=163 or any(i.get('code') in CODES for i in mt): raise ValueError('target inventory mismatch')
    nationals={}
    for i in national_rows:
        if i.get('source_id')=='br-bncc-2018' and i.get('code') in CODES: nationals.setdefault(i['code'],[]).append(i)
    additions=[]; links=[]
    for row in rows:
        code=row['code']; text=row['text']; col=1 if code.startswith('EI02') else 2; index=int(code[-2:])+3
        if sha(text.encode())!=row['text_sha256'] or row['page']!=43 or row['printed_page']!=41 or row['component']!='Traços, sons, cores e formas' or row['age_group']!=('Crianças bem pequenas' if col==1 else 'Crianças pequenas'): raise ValueError('documentary row mismatch')
        if len(nationals.get(code,[]))!=1 or nationals[code][0].get('text')!=text or nationals[code][0].get('id')!=f'ca:br-bncc-2018:{code}': raise ValueError('national binding mismatch')
        locator=f'table:0/row:{index}/cell:{col}'
        item_id='ca:'+SOURCE+':'+sha(f'{SOURCE}|43|{locator}|{code}'.encode())[:20]
        if any(i.get('id')==item_id for i in mt_rows): raise ValueError('target id collision')
        position={'stage':'EI','area':'Campos de experiências','component':row['component'],'age_group':None,'period':None,'year_label':None,'years':None,'position_origin':'code_context_local_grade_unverified','position_note':'Etapa/componente identificados pelo código; faixa etária local requer verificação no sucessor.'}
        evidence={'source_id':SOURCE,'page':43,'printed_page':'41','section':'Tabela 1, linha '+str(index+1),'excerpt':row['evidence_excerpt'],'locator':locator,'method':'reviewed-pdf-cell-bbox','bbox':row['bbox']}
        item={'id':item_id,'curriculum_id':'mt:'+SOURCE,'source_id':SOURCE,'uf':'MT','code':code,'code_search_form':code,'text':text,'normalized_text':normalize(text),'editorial_note':None,'kind':'objetivo_aprendizagem','parent_id':None,'positions':[position],'evidence':[evidence],'extraction_revision':'reviewed-mt-ei-page43-draft/1','extraction_status':'pending_documentary_review','technical_validation_status':'source_locator_available_documentary_validation_pending','pedagogical_review_status':'not_reviewed','publication_status':'extracted_candidate','canonical_text_policy':'PDF line wraps normalized; spelling/punctuation unaltered','review_events':[{'actor_type':'automated','actor_id':'curriculos-abertos:mt-ei-page43-draft','method':'reviewed-mt-ei-page43-draft/1','result':'pending_documentary_review','at':None}]}
        additions.append(item)
        links.append({'source_item_id':item_id,'target_item_id':nationals[code][0]['id'],'code':code,'relation_type':'referencia_nacional','status':'proposed_not_generated','reason':'Código literal e atribuição à BNCC no PDF; verificar relações existentes e recalcular sem afirmar equivalência.'})
    return {'schema':'mt-ei-page43-additions-draft/1','base_publication':BASE,'base_manifest_sha256':BASE_SHA,'source_id':SOURCE,'proposal_sha256':PROPOSAL_SHA,'additions':additions,'proposed_national_references':links,'status':'draft_not_ingestible','limitations':['Colisão global de IDs, hierarquia e relações dependem de verificação do candidato completo e do ambiente de integração.','Não altera registros existentes nem comprova preservação fora do alvo, SourceWhole ou aceite progressivo.']}

def main():
    mb=MANIFEST.read_bytes(); m=json.loads(mb)
    parts={Path(p['path']).name:p for p in m['parts'] if p['kind']=='items'}
    mt=read_part(parts['items-00031.jsonl.gz'])
    national=read_part(parts['items-00008.jsonl.gz'])+read_part(parts['items-00009.jsonl.gz'])
    out=prepare(mb,(HERE/'page43-six-proposal.json').read_bytes(),mt,national)
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
