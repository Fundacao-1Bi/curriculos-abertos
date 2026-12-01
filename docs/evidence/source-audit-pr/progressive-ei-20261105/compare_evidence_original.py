#!/usr/bin/env python3
"""Compare seven evidence values from original pinned JSON using exact Decimal."""
from pathlib import Path
import decimal,gzip,hashlib,json
ROOT=Path(__file__).resolve().parents[4]
def sha(b):return hashlib.sha256(b).hexdigest()
def load(b):return json.loads(b,parse_int=decimal.Decimal,parse_float=decimal.Decimal)
def equal(a,b):
 if isinstance(a,bool) or isinstance(b,bool):return type(a) is type(b) and a==b
 if isinstance(a,decimal.Decimal) and isinstance(b,decimal.Decimal):return a==b
 if type(a) is not type(b):return False
 if isinstance(a,dict):return a.keys()==b.keys() and all(equal(a[k],b[k]) for k in a)
 if isinstance(a,list):return len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))
 return a==b
base='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'; b=(ROOT/base).read_bytes();assert sha(b)=='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952';manifest=load(b)
p='docs/evidence/source-audit-pr/progressive-ei-20261105/binding-v2.json';b=(ROOT/p).read_bytes();assert sha(b)=='82214c00d26f116315dbcf3210ea41e3d60999639027c2c574d71208a1fcc3dc';prior=load(b); ids={x['id'] for x in prior['mismatched_fields']};assert len(ids)==7
p='data/manifests/uncoded/pr-items.json';b=(ROOT/p).read_bytes();assert sha(b)=='55ead34e8c38e912c5eba83549c7fd92765375cdfb5efe0566d0f94af4c1ae00';adapter={r['id']:r for r in load(b) if r['id'] in ids};assert len(adapter)==7
found={};parts=[]
for n in (39,40,41,42):
 part=next(x for x in manifest['parts'] if x['kind']=='items' and x['path'].endswith(f'items-{n:05}.jsonl.gz'));packed=(ROOT/part['path']).read_bytes();assert sha(packed)==part['sha256'] and len(packed)==part['bytes'];decoded=gzip.decompress(packed);lines=decoded.splitlines();assert sha(decoded)==part['decoded_sha256'] and len(decoded)==part['decoded_bytes'] and len(lines)==part['records']
 for line in lines:
  item=load(line)
  if item['id'] in ids:assert item['id'] not in found;found[item['id']]=item
 parts.append({'path':part['path'],'sha256':part['sha256']})
assert set(found)==ids and equal(decimal.Decimal('276'),decimal.Decimal('276.0')) and not equal(True,decimal.Decimal(1)) and not equal(decimal.Decimal('1.00000000000000001'),decimal.Decimal('1.00000000000000002'))
rows=[{'id':i,'evidence_equal_exact_decimal':equal(adapter[i]['evidence'],found[i]['evidence'])} for i in sorted(ids)]
out={'base_manifest_sha256':sha((ROOT/base).read_bytes()),'prior_binding_sha256':'82214c00d26f116315dbcf3210ea41e3d60999639027c2c574d71208a1fcc3dc','adapter_sha256':'55ead34e8c38e912c5eba83549c7fd92765375cdfb5efe0566d0f94af4c1ae00','method':'Compare original adapter JSON and original gzip JSONL, parsing integer and floating numbers as exact Decimal; booleans remain distinct.','parts':parts,'rows':rows,'all_equal':all(r['evidence_equal_exact_decimal'] for r in rows),'controls':['bool differs from 1','distinct high precision decimals differ'],'limitations':['Exact JSON number values and nested structure, not identical source bytes.','Limited to the seven evidence differences and four shards; no visual or global coverage proof.']}
p=ROOT/'docs/evidence/source-audit-pr/progressive-ei-20261105/evidence-original-decimal.json'
with p.open('x',encoding='utf-8') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'records':len(rows),'all_equal':out['all_equal']}))
