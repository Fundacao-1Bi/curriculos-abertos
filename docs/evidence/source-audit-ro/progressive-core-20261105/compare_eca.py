#!/usr/bin/env python3
"""Compare two reviewed RO source pages to ECA, streaming immutable shards."""
import collections, gzip, hashlib, json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'pipeline'))
from ingest import load_sources, extraction_config_hash, parser_fingerprint, runtime_identity
MANIFEST=ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
EXPECTED='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
SID={'ro-rcem-2022': {'pages':[475], 'sha':'4e6ca6ac353d4ce8feb422048981198ef88300948483c504fd8fb9e3c4bb8f79','cache_sha':'6f0adf92db26e84feb392c043882cfe254840f54dc36cbd84132bc0eb8061517'},'ro-educacao-digital-2026':{'pages':[109,120],'sha':'204eeeca5ba1c84319ea503e1025f09872d78a322e812650270ef99627c3df8e','cache_sha':'4ad567fd3a67ed4160d032e308d925b471c100ddafc4144ca9d927afe3d86ed5'}}
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for x in iter(lambda:f.read(1048576),b''):h.update(x)
 return h.hexdigest()
def row(x):
 return {'id':x.get('id'),'kind':x.get('kind'),'code':x.get('code'),'page':x.get('evidence',[{}])[0].get('page'),'text_sha256':hashlib.sha256(x.get('text','').encode()).hexdigest(),'text':x.get('text',''),'positions':x.get('positions',[])}
if sha(MANIFEST)!=EXPECTED or MANIFEST.with_suffix('.json.sha256').read_text().split()[0]!=EXPECTED:raise ValueError('ECA manifest checksum mismatch')
manifest=json.loads(MANIFEST.read_text()); sources={x['id']:x for x in manifest['sources']}; inventory={x['id']:x for x in load_sources()}; found={sid:[] for sid in SID}; parts=0
for sid,cfg in SID.items():
 if sid not in sources or sources[sid].get('sha256')!=cfg['sha'] or inventory[sid].get('sha256')!=cfg['sha']:raise ValueError(f'{sid} source identity mismatch')
for part in manifest['parts']:
 if part['kind']!='items':continue
 path=(ROOT/part['path']).resolve()
 if not path.is_relative_to(ROOT/'data/bundles') or path.stat().st_size!=part['bytes'] or sha(path)!=part['sha256']:raise ValueError('shard integrity')
 decoded=hashlib.sha256();n=0;size=0
 with gzip.open(path,'rb') as f:
  for line in f:
   decoded.update(line);size+=len(line);n+=1
   x=json.loads(line);sid=x.get('source_id')
   if sid in SID and any(e.get('page') in SID[sid]['pages'] for e in x.get('evidence',[]) if isinstance(e,dict)):
    found[sid].append(row(x))
 if decoded.hexdigest()!=part['decoded_sha256'] or n!=part['records'] or size!=part['decoded_bytes']:raise ValueError('decoded shard mismatch')
 parts+=1
result={}
for sid,cfg in SID.items():
 src=inventory[sid]; path=ROOT/'data/extracted'/f"{cfg['sha']}-page-cell-v1.5.0.json"
 if sha(path)!=cfg['cache_sha'] or sha(ROOT/src['local_path'])!=cfg['sha']:raise ValueError(f'{sid} cache or PDF pin mismatch')
 cache=json.loads(path.read_text()); curr=[row(x) for x in cache['items'] if x.get('evidence') and x['evidence'][0].get('page') in cfg['pages']]
 result[sid]={'source_sha256':cfg['sha'],'cache_sha256':cfg['cache_sha'],'cache_config_matches':cache.get('extraction_config_sha256')==extraction_config_hash(src),'cache_parser_matches':cache.get('parser_fingerprint')==parser_fingerprint(src),'cache_runtime_matches':cache.get('runtime')==runtime_identity(),'pages':cfg['pages'],'eca_page_records':found[sid],'current_cache_page_records':curr}
 if not all(result[sid][k] for k in ('cache_config_matches','cache_parser_matches','cache_runtime_matches')):raise ValueError(f'{sid} cache fingerprint mismatch')
print(json.dumps({'publication':manifest['id'],'manifest_sha256':EXPECTED,'item_shards_checked':parts,'sources':result,'limitations':['Read-only per-page comparison; current cache records have not been finalized against national context.','No source receipt, candidate, publication, cache or manifest was created or modified.','Not proof of whole-source, UF or beta readiness.']},ensure_ascii=False,indent=2))
