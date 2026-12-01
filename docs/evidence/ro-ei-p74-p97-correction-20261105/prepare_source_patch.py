#!/usr/bin/env python3
"""Prepare a small ECA-bound RO EI source patch; does not apply or publish it."""
import copy,gzip,hashlib,json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'pipeline'))
from ro_ei_source_delta import prepare
import pymupdf
from ingest import evidence_check
FILES={
 'adapter':('data/manifests/uncoded/ro-ei-complete-primary.json','614d26c2a9ef233ad290d0b879a934954a7eaa9be0eca209c31177b539e9d8a7'),
 'pdf':('data/raw/RO/ro-rcro-ei.pdf','ab2d01a92bf251cd0f6177013a840543eb3ca837ede374f74b2c2d2f0abd355d'),
 'footer':('docs/evidence/ro-ei-p74-p97-correction-20261105/delta-proposal.json','50adf39f55efd34e2a3e221b32463047fc04ffc4941704c76f0bf494060478fd'),
 'missing':('docs/evidence/ro-ei-p74-p97-correction-20261105/delta-page65-proposal.json','6872a015cb7a1d84685ca08f7160b219a12a18ffb81da9983bbf9f7bd14c748a'),
 'footer_review':('docs/evidence/ro-ei-p74-p97-correction-20261105/independent-review.json','57886c48f8d77d7e5c9cec79ad06347778166a2a0ad022566d01f636e9d58df0'),
 'missing_review':('docs/evidence/ro-ei-p74-p97-correction-20261105/page65-independent-review.json','b586c9e3e24e96ce1f8f04de201f1bca5f5535321d9306199270f61baff80368'),
 'collision':('var/jobs/ro-ei-id-scan-20261105/report.json','db2a70d77632e48c7d02b25a1e941a00b6e1b9f573355cbaa71cfd4022b5d54e'),
 'shard':('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/items-00050.jsonl.gz','3af7a7e22a840e0c406e8224ed2c699afb94c3fcea8325badd636563ee9ebffe')}
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''): h.update(b)
 return h.hexdigest()
for path,sha in FILES.values():
 if digest(ROOT/path)!=sha:raise ValueError('input digest mismatch: '+path)
get=lambda key:json.loads((ROOT/FILES[key][0]).read_text())
adapter,footer,missing,scan=[get(x) for x in ('adapter','footer','missing','collision')]
if scan['manifest_sha256']!='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952':raise ValueError('base mismatch')
review,review65=get('footer_review'),get('missing_review')
if review['delta_sha256']!=FILES['footer'][1] or review65['proposal_sha256']!=FILES['missing'][1]: raise ValueError('review mismatch')
patch=prepare(adapter,footer,missing,scan)
ids={'ca:ro-rcro-ei:section:code-p74-17-1','ca:ro-rcro-ei:section:contexto-pagina-65','ca:ro-rcro-ei:section:code-p65-18-1','ca:ro-rcro-ei:section:campo-eo-idade-02'}
rows={}
with gzip.open(ROOT/FILES['shard'][0],'rt') as f:
 for line in f:
  item=json.loads(line)
  if item.get('id') in ids:
   if item['id'] in rows:raise ValueError('duplicate base ID in shard')
   rows[item['id']]=item
if set(rows)!=ids:raise ValueError('base bindings missing')
bykey={i['key']:i for i in adapter['items']}
for key in ('code-p74-17-1','contexto-pagina-65','code-p65-18-1'):
 a=bykey[key]; b=rows['ca:ro-rcro-ei:section:'+key]
 for field in ('text','code','positions','evidence'):
  expected=copy.deepcopy(a.get(field))
  if field=='evidence':expected[0]['locator']=a['locator']
  if expected!=b.get(field):raise ValueError('adapter/base mismatch '+key+' '+field)
 if b.get('parent_id')!=('ca:ro-rcro-ei:section:'+a['parent_key'] if a.get('parent_key') else None):raise ValueError('parent mismatch')
# Real native PDF page text exercises the same literal-check routine used by ingestion.
with pymupdf.open(ROOT/FILES['pdf'][0]) as pdf:
 extracted={'source_id':'ro-rcro-ei','sha256':FILES['pdf'][1],'pages':[{'page':p,'text':pdf[p-1].get_text()} for p in (65,74)]}
 for op in patch['operations']:
  if not evidence_check(op['after'],extracted,pdf):raise ValueError('ingest evidence check failed '+op['key'])
patch['binding']={'publication':scan['publication'],'manifest_sha256':scan['manifest_sha256'],'source_shard_sha256':FILES['shard'][1],
 'inputs':{key:{'path':v[0],'sha256':v[1]} for key,v in FILES.items()},'checked_source_records':sorted(ids),'evidence_check':'pipeline.ingest.evidence_check passed for both proposed operations against native PDF text'}
out=pathlib.Path(sys.argv[1]);out.parent.mkdir(parents=True,exist_ok=True)
with out.open('x') as f:json.dump(patch,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'output':str(out),'operations':len(patch['operations']),'source_id':patch['source_id'],'sha256':digest(out)}))
