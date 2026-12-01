#!/usr/bin/env python3
"""Verify MT authority, landing and bounded current download; no mutations."""
import hashlib, html, json, pathlib, sys
import pymupdf
ROOT=pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'pipeline'))
from progressive_official_attestation import _page_cites_url,verify_official_url_attestation
P=ROOT/'var/jobs/mt-official-attestation-20261105'
MANIFEST=ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
EXPECTED_MANIFEST='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
AUTH_SHA='6d117d87b264c43922a4120dec532cf1e81387964a5a1c2c47a26a77063a88f3'
LANDING_SHA='e641bb93ea72aa44edd2a4b22a187a393c0248c53be80062ec74162df63a2556'
FILES={'mt-drc-concepcoes-2018':'remote-concepcoes.pdf','mt-drc-ei-primario-2018':'remote-ei.pdf','mt-drc-ef-ai-primario-2018':'remote-ef-ai.pdf','mt-drc-ef-af-2018':'remote-ef-af.pdf'}
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
if digest(MANIFEST)!=EXPECTED_MANIFEST or digest(P/'authority.pdf')!=AUTH_SHA or digest(P/'landing.html')!=LANDING_SHA:raise ValueError('Pinned input mismatch')
manifest=json.loads(MANIFEST.read_text());sources=[s for s in manifest['sources'] if s.get('id') in FILES]
if len(sources)!=4:raise ValueError('source inventory mismatch')
landing=html.unescape((P/'landing.html').read_text()); doc=pymupdf.open(P/'authority.pdf'); page=doc[70].get_text(); rows=[]
for s in sources:
 file_id=s['artifact_url'].split('id=')[-1]
 view='https://drive.google.com/file/d/'+file_id+'/view?usp=sharing'
 remote=P/FILES[s['id']]
 att={'source_id':s['id'],'source_sha256':s['sha256'],'official_url':s['official_url'],'artifact_url':s['artifact_url'],'method':'Captured from cited public authority and landing; current download verified by bytes; automated only', 'reviewer':'codex:mt_attest','reviewed_on':'2026-11-05','authority':{'url':'https://iomat.mt.gov.br/portal/edicoes/download/18436','local_path':str((P/'authority.pdf').relative_to(ROOT)),'sha256':AUTH_SHA,'page':71},'landing_capture':{'url':s['official_url'],'local_path':str((P/'landing.html').relative_to(ROOT)),'sha256':LANDING_SHA}}
 valid=verify_official_url_attestation(s,{**s,'official_url_attestation':att},ROOT)
 rows.append({'source_id':s['id'],'source_sha256':s['sha256'],'official_url':s['official_url'],'landing_view_url':view,'artifact_url':s['artifact_url'],'file_id':file_id,'remote_path':str(remote.relative_to(ROOT)),'remote_bytes':remote.stat().st_size,'remote_sha256':digest(remote),'local_path':s['local_path'],'local_sha256':digest(ROOT/s['local_path']),'current_download_matches_snapshot':digest(remote)==s['sha256']==digest(ROOT/s['local_path']),'authority_page_cites_official_url':_page_cites_url(page,s['official_url']),'landing_cites_view_url':view in landing,'landing_cites_artifact_url_exactly':_page_cites_url(landing,s['artifact_url']),'current_gate_accepts':valid})
result={'actor_type':'automated','base_manifest_sha256':EXPECTED_MANIFEST,'authority_path':str((P/'authority.pdf').relative_to(ROOT)),'authority_sha256':AUTH_SHA,'authority_page':71,'landing_path':str((P/'landing.html').relative_to(ROOT)),'landing_sha256':LANDING_SHA,'checks':rows,'limits':['The four landing links use file/d/ID/view while the fixed artifact URLs use uc?export=download&id=ID; same identifier and matching current downloads do not meet the existing exact URL contract.','No independent provenance review; no inventory, cache, candidate or publication modified.','A successful current download does not certify current applicability, complete curriculum or future remote bytes.']}
if not all(r['current_download_matches_snapshot'] and r['authority_page_cites_official_url'] and r['landing_cites_view_url'] and not r['landing_cites_artifact_url_exactly'] and not r['current_gate_accepts'] for r in rows):raise ValueError('Unexpected result: review rather than assume')
print(json.dumps(result,ensure_ascii=False,indent=2))
