#!/usr/bin/env python3
"""Read-only, pin-bound proposal for two RO EM records; never writes a bundle."""
import collections, copy, gzip, hashlib, json, pathlib, re, sys, unicodedata
import fitz
import jsonschema
ROOT = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT/'pipeline'))
from ingest import normalize
BASE = ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
CACHE = ROOT/'data/extracted/4e6ca6ac353d4ce8feb422048981198ef88300948483c504fd8fb9e3c4bb8f79-page-cell-v1.5.0.json'
PDF = ROOT/'data/raw/RO/ro-rcem-2022.pdf'
SCHEMA = ROOT/'data/schema/1.1.0.json'
PINS = {BASE:'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952', CACHE:'6f0adf92db26e84feb392c043882cfe254840f54dc36cbd84132bc0eb8061517', PDF:'4e6ca6ac353d4ce8feb422048981198ef88300948483c504fd8fb9e3c4bb8f79', SCHEMA:'cfe3c8cf165f34faa7aa29fda55245df4ce1bfa47d3b4c8bde15eec6f588d5df'}
TARGETS={'EM13CNT101':'ca:ro-rcem-2022:7122c6d5d68e42fb36b6','EM13CNT102':'ca:ro-rcem-2022:c8e49e03125f27e79651'}
CONTEXT='ca:ro-rcem-2022:6e6ae6268cb8d4f97926'
def sha(b): return hashlib.sha256(b).hexdigest()
def compact(v): return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def norm(v): return ' '.join(unicodedata.normalize('NFC',v).split())
def require(v,msg):
 if not v: raise ValueError(msg)
def build():
 for p,h in PINS.items():require(sha(p.read_bytes())==h,'input changed: '+str(p))
 m=json.loads(BASE.read_bytes());part=[p for p in m['parts'] if p['kind']=='items' and p['path'].endswith('/items-00049.jsonl.gz')];require(len(part)==1,'missing part')
 part=part[0];raw=(ROOT/part['path']).read_bytes();require(len(raw)==part['bytes'] and sha(raw)==part['sha256'],'shard changed');decoded=gzip.decompress(raw);require(len(decoded)==part['decoded_bytes'] and sha(decoded)==part['decoded_sha256'],'decoded shard changed')
 lines=decoded.splitlines();require(len(lines)==part['records'],'shard records changed');items=[json.loads(l) for l in lines];local=[x for x in items if x.get('source_id')=='ro-rcem-2022'];require(len({x['id'] for x in local})==len(local),'duplicate ids')
 cache=json.loads(CACHE.read_bytes())['items'];defkey=lambda x:(x.get('kind'),x.get('code'),(x.get('evidence') or [{}])[0].get('page'))
 bykey=collections.defaultdict(list)
 for x in cache:bykey[defkey(x)].append(x)
 changes=[];diffs=[];page=fitz.open(PDF)[474];page_text=norm(page.get_text(sort=True));context=[x for x in local if x['id']==CONTEXT];require(len(context)==1 and norm(context[0]['text']) in page_text,'context not bound to PDF')
 require(all(context[0]['text'].count(x)==2 for x in ['A Biologia contribui','A Física contribui','A Química contribui']),'disciplinary context incomplete')
 schema=json.loads(SCHEMA.read_bytes());validator=jsonschema.Draft202012Validator({**schema,'$ref':'#/$defs/Learning'})
 for x in local:
  matches=bykey[defkey(x)]
  if len(matches)==1 and norm(x.get('text',''))!=norm(matches[0].get('text','')):
   diffs.append({'id':x['id'],'code':x.get('code'),'page':defkey(x)[2],'kind':x['kind'],'base_text_sha256':sha(x['text'].encode()),'cache_text_sha256':sha(matches[0]['text'].encode())})
 for code,id_ in TARGETS.items():
  xs=[x for x in local if x['id']==id_];ys=[x for x in cache if defkey(x)==('habilidade',code,475)];require(len(xs)==len(ys)==1,'target ambiguous');before=xs[0];new=ys[0];ev=new['evidence'][0];require(new['normalized_text']==normalize(new['text']),'normalization mismatch');require(ev['source_id']=='ro-rcem-2022' and ev['excerpt']==new['text'],'source or excerpt mismatch');clip=norm(page.get_text(clip=fitz.Rect(ev['bbox']),sort=True));require(code in clip and norm(new['text']) in clip,'PDF clip mismatch')
  after=copy.deepcopy(before);after['text']=new['text'];after['normalized_text']=new['normalized_text'];after['evidence']=copy.deepcopy(new['evidence']);validator.validate(after)
  require({k:v for k,v in before.items() if k not in ('text','normalized_text','evidence')}=={k:v for k,v in after.items() if k not in ('text','normalized_text','evidence')},'unexpected changes')
  changes.append({'id':id_,'code':code,'preimage_sha256':sha(compact(before)),'postimage_sha256':sha(compact(after)),'preimage':before,'postimage':after})
 return {'schema':'curriculos/ro-em-p475-proposal-v1','base_sha256':PINS[BASE],'pdf_sha256':PINS[PDF],'cache_sha256':PINS[CACHE],'schema_sha256':PINS[SCHEMA],'shard_sha256':part['sha256'],'shard_decoded_sha256':part['decoded_sha256'],'context_id':CONTEXT,'context_sha256':sha(compact(context[0])),'source_items_in_part':len(local),'cache_items':len(cache),'unique_matches':sum(len(bykey[defkey(x)])==1 for x in local),'normalized_text_differences':diffs,'changes':changes,'limitations':['A source-level proposal, not a receipt or candidate; cross-shard uniqueness, relations, samples and eventual successor are unverified.','Cache contains four shorter texts on other pages: do not replace the entire source without separate reconciliation.','The existing page section retains the disciplinary commentary; its structure and final successor require independent verification.','Comparison is restricted to this shard and unique kind/code/page matches, not a whole-source census.']}
if __name__=='__main__': print(json.dumps(build(),ensure_ascii=False,indent=2))
