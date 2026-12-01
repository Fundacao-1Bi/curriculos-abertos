#!/usr/bin/env python3
"""Pin and verify the reviewed p.70 delta against the current adapter; no writes to active data."""
import copy, hashlib, json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'pipeline'))
import pymupdf
from ingest import make_item,evidence_check,finalize_items
from validate_artifact import validators

paths={
 'old_adapter':'var/jobs/ro-eletivas-mat10-skill-split-20261104/adapter-before.json',
 'reviewed_adapter':'var/jobs/ro-eletivas-mat10-skill-split-20261104/adapter-candidate-v2.json',
 'active_adapter':'data/manifests/uncoded/ro-eletivas-competency-fields-v3.json',
 'peer_review':'var/jobs/ro-eletivas-mat10-skill-split-20261104/peer-review-geometry.json',
 'render':'var/jobs/ro-eletivas-whole-readback-20261104/renders/page-070.png',
 'source':'data/raw/RO/ro-eletivas-2026.pdf',
 'cache':'data/extracted/709c00a8a8993683a3529f2cfb0d7674f2b79ced733ad45be2e8213f39217ddb-page-cell-v1.5.0.json',
 'manifest':'data/manifests/north.json',
}
pins={'old_adapter':'6feac57d112b6ee10ab26eb26533728c9d95b29cd95055b9f62a6da35d5e8a95','reviewed_adapter':'268a9b9c6e512f03bfb809cba09179d29a22acc01d7c1d80e7d819657e2fb3ae','active_adapter':'f3b473169381552f3b192ce957942493d918c1e185091ec1a9955d6f25af8b77','peer_review':'9166fceebca2e4796205133ceba094a2403d3400c18641289f2ab568f583a0a5','source':'709c00a8a8993683a3529f2cfb0d7674f2b79ced733ad45be2e8213f39217ddb','render':'62cde6475129e9af508a729e2d8268b696ab7ff4e8600c0ffe5a0312d70bcdd3','cache':'38a371d1124b29cb8ba9358791655279d1a295187c27e00ee8efbd04611338a1'}
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
 return h.hexdigest()
def data(key):return json.loads((ROOT/paths[key]).read_text())
for k,expected in pins.items():
 if digest(ROOT/paths[k])!=expected:raise ValueError(f'{k} hash mismatch')
a,b,c=[data(k) for k in ('old_adapter','reviewed_adapter','active_adapter')]
source=next(x for x in data('manifest') if x.get('id')=='ro-eletivas-2026')
if source.get('sha256')!=pins['source']:raise ValueError('source hash differs')
old,new,current=[{v['key']:v for v in z['items']} for z in (a,b,c)]
for arr,mapping in [(a['items'],old),(b['items'],new),(c['items'],current)]:
 if len(arr)!=len(mapping):raise ValueError('duplicate structural key')
replace='projeto-MAT10-p70-campo-56-codigo-3-CN11IF'
added='projeto-MAT10-p70-campo-56-codigo-4-CHSAIF10'
if set(new)-set(old)!={added} or set(old)-set(new) or {k for k in old if old[k]!=new[k]}!={replace}:raise ValueError('reviewed delta scope changed')
if current.get(replace)!=old[replace] or added in current:raise ValueError('current target no longer matches preimage')
if any(current.get(k)!=v for k,v in old.items()):raise ValueError('current predecessor records changed')
additional=sorted(set(current)-set(old))
if len(additional)!=36 or any(not key.startswith('projeto-MAT2-p56-') for key in additional):raise ValueError('current adapter drift not limited to p56 additions')
for key in (replace,added):
 rec=new[key]
 if rec['parent_key'] not in current or rec['page']!=70 or rec['source_id']!=source['id'] or rec['artifact_sha256']!=pins['source']:raise ValueError('target identity/parent mismatch')
cache=data('cache'); errors=[]; finalized=[]
with pymupdf.open(ROOT/paths['source']) as pdf:
 for key in (replace,added):
  rec=new[key]; item=make_item(source,rec.get('code'),rec['text'],rec['page'],'document-specific-uncoded-adapter',rec['locator'],quality='literal_text_and_explicit_context_checked')
  item.update(kind=rec['kind'],positions=rec['positions'],document_specific_adapter=True,structural_key=key,id=f'ca:{source["id"]}:section:{key}',parent_id=f'ca:{source["id"]}:section:{rec["parent_key"]}',evidence=copy.deepcopy(rec['evidence']),source_context=rec.get('source_context'),technical_validation_status=rec['technical_validation_status'],publication_status='source_attributed')
  item['evidence'][0]['locator']=rec['locator'];item.pop('position_unknown_reason',None)
  if not evidence_check(item,cache,pdf):errors.append(key)
  result=finalize_items([item],[source]);
  if len(result)!=1:raise ValueError('finalization discarded target')
  finalized.extend(result)
if errors:raise ValueError(f'literal failure: {errors}')
schema=validators(ROOT,'1.1.0');
for item in finalized:schema['Learning'].validate(item)
peer=data('peer_review')
if peer['artifacts']['candidate_sha256']!=pins['reviewed_adapter'] or peer['artifacts']['source_pdf_sha256']!=pins['source']:raise ValueError('peer binding mismatch')
report={'source_id':source['id'],'page':70,'base_adapter_sha256':pins['active_adapter'],'source_pdf_sha256':pins['source'],'cache_sha256':pins['cache'],'reviewed_candidate_sha256':pins['reviewed_adapter'],'peer_review_sha256':pins['peer_review'],'render_sha256':pins['render'],'schema_version':'1.1.0','schema_sha256':digest(ROOT/'data/schema/1.1.0.json'),'verifier_sha256':digest(pathlib.Path(__file__)),'manifest_sha256':digest(ROOT/paths['manifest']),'replacement':{'key':replace,'preimage':old[replace],'value':new[replace]},'addition':{'key':added,'value':new[added]},'preexisting_keys_verified':len(old),'current_additional_p56_keys_preserved':len(additional),'finalized_ids':[x['id'] for x in finalized],'checks':{'pin_and_delta_scope':True,'current_preimages':True,'all_old_records_preserved':True,'p56_additions_preserved':True,'source_literal_checks':True,'learning_schema':True,'parent_exists':True,'historical_peer_binding':True},'limits':['Source-level delta only; no active adapter, cache, receipt, bundle or publication changed.','PDF/page and two skills only; no full source reconciliation or progressive UF acceptance.','Future integration must recheck all pins and preserve p56 additions, then update cache and verify source-level and downstream bindings under resource policy.']}
print(json.dumps(report,ensure_ascii=False,indent=2))
