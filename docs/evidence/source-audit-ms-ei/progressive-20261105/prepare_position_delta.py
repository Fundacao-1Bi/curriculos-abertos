#!/usr/bin/env python3
"""Prepare source-level MS EI position patch; writes no publication or receipt."""
from pathlib import Path
from collections import defaultdict
import copy, gzip, hashlib, json, re, unicodedata
import fitz
from validate_artifact import validators
ROOT=Path(__file__).resolve().parents[4]
DIR=ROOT/'docs/evidence/source-audit-ms-ei/progressive-20261105'
PINS={
 'manifest':('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json','b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
 'pdf':('data/raw/MS/ms-cr-eief-v110.pdf','176d738032cba747e02e1ce2c73bb1a7e8d2d0e1d7f875340a2215e599e37271'),
 'adapter':('data/manifests/uncoded/ms-ei-table-items.json','cba49c66cbf07530b5083f7fa7cb039e5cec9fcfc6413de1aee33f44ad367af3'),
 'binding':('docs/evidence/source-audit-ms-ei/progressive-20261105/eca-census-sample-binding-v2.json','f017d4f7265582e40d1f6ea4dd1b4adcbb63c2559725afdc2cabd7283ec7dbc6')}
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def compact(s):return re.sub(r'\s+','',unicodedata.normalize('NFC',s or ''))
def parse_inputs():
 d={}
 for name,(path,h) in PINS.items():
  b=(ROOT/path).read_bytes()
  if sha(b)!=h:raise ValueError('hash mismatch '+name)
  d[name]=b
 return d

def make_delta():
 b=parse_inputs();m=json.loads(b['manifest']);adapter=json.loads(b['adapter']);binding=json.loads(b['binding']);parts=[p for p in m['parts'] if p['path'].endswith('/items-00029.jsonl.gz') and p['kind']=='items']
 if len(parts)!=1:raise ValueError('part binding')
 p=parts[0];z=(ROOT/p['path']).read_bytes();raw=gzip.decompress(z)
 if sha(z)!=p['sha256'] or sha(raw)!=p['decoded_sha256'] or len(z)!=p['bytes'] or len(raw)!=p['decoded_bytes']:raise ValueError('shard hash mismatch')
 items=[json.loads(x) for x in raw.splitlines()];
 if len(items)!=p['records']:raise ValueError('count mismatch')
 ids={x['id']:x for x in items};index=defaultdict(list)
 for x in adapter['items']:
  if x.get('kind')=='objetivo_aprendizagem':index[(compact(x.get('code')),x.get('text'))].append(x)
 doc=fitz.open(stream=b['pdf'],filetype='pdf'); schema=validators(ROOT,m['schema_version'])['Learning'];patch=[]
 event={'actor_type':'automated','actor_id':'agent:ms-ei-position-binding-20261105','method':'explicit_source_age_and_field_headers','at':'2026-11-05T06:12:59Z','result':'pending_documentary_review'}
 for row in binding['all_bindings']:
  old=ids[row['item_id']]; candidates=index[(compact(row['printed_code']),old['text'])]
  if len(candidates)!=1 or old['source_id']!='ms-cr-eief-v110':raise ValueError('adapter item ambiguity')
  target=candidates[0];poss=target.get('positions',[])
  if len(poss)!=1 or len(old['positions'])!=1 or old['positions'][0].get('age_group') is not None:raise ValueError('old/new position mismatch')
  pos=poss[0];ev=pos['position_evidence']; heading=ev['component_heading_evidence'];page=ev['page'];box=fitz.Rect(ev['bbox']);text=doc[page-1].get_text('text',clip=box)
  if (page!=row['page'] or compact(ev['excerpt']) not in compact(text) or pos['age_group']!=row['age_header'] or pos['component'] not in row['component_in_eca'] or compact(heading['excerpt']) not in compact(doc[heading['page']-1].get_text('text'))):raise ValueError('position evidence mismatch')
  new=copy.deepcopy(old);new['positions']=copy.deepcopy(poss);new['review_events']=copy.deepcopy(old['review_events'])+[event];schema.validate(new)
  patch.append({'item_id':old['id'],'preimage_sha256':sha(canonical(old)),'postimage_sha256':sha(canonical(new)),'before_positions':old['positions'],'after_positions':new['positions'],'review_event':event,'text_sha256':sha(old['text'].encode()),'printed_code':row['printed_code'],'evidence_page':page})
 if len(patch)!=162 or len({v['item_id'] for v in patch})!=162:raise ValueError('expected 162 unique')
 return {'kind':'source-level-position-delta-not-receipt','source_id':'ms-cr-eief-v110','publication':m['id'],'manifest_sha256':PINS['manifest'][1],'binding_sha256':PINS['binding'][1],'script_sha256':sha(Path(__file__).read_bytes()),'adapter_sha256':PINS['adapter'][1],'pdf_sha256':PINS['pdf'][1],'shard_sha256':p['sha256'],'count':len(patch),'patch':patch,'limitations':['Virtual proposal only; no artifact, receipt, publication or default changed.','15 strata rely on prior automated documentary review, not new human review.','42 existing partial-code items and all relations remain unmodified and require separate reconciliation.','Retains code, text, all prior review events, all fields except positions and appended review event; no global preservation proof.','Schema test verifies each post-image only; does not prove source-wide completeness or pedagogical correctness.']}
if __name__=='__main__':
 report=make_delta();out=DIR/'position-delta-proposal.json'
 if out.exists():raise FileExistsError(out)
 out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'path':str(out.relative_to(ROOT)),'sha256':sha(out.read_bytes()),'count':report['count']}))
