#!/usr/bin/env python3
"""Locate previous two-shard misses only in immediately adjacent ECA shards."""
from pathlib import Path
from collections import Counter
import hashlib,json,gzip
ROOT=Path(__file__).resolve().parents[4]
def sha(b):return hashlib.sha256(b).hexdigest()
base='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
prior='docs/evidence/source-audit-pr/progressive-ei-20261105/binding.json'
assert sha((ROOT/base).read_bytes())=='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
assert sha((ROOT/prior).read_bytes())=='6116d72a0c76f0d8d3b5f8c5f3fe4b047c5591f2929eb99add6dfbcce5c691fc'
manifest=json.loads((ROOT/base).read_bytes());data=json.loads((ROOT/prior).read_bytes());needed=set(data['missing_ids']);found={};parts=[]
for number in (39,42):
 part=next(x for x in manifest['parts'] if x['kind']=='items' and x['path'].endswith(f'items-{number:05}.jsonl.gz'))
 raw=(ROOT/part['path']).read_bytes();assert sha(raw)==part['sha256'] and len(raw)==part['bytes'];decoded=gzip.decompress(raw);lines=decoded.splitlines();assert sha(decoded)==part['decoded_sha256'] and len(decoded)==part['decoded_bytes'] and len(lines)==part['records']
 for line in lines:
  row=json.loads(line)
  if row.get('id') in needed:
   assert row['id'] not in found and row.get('source_id')==data['source_id'];found[row['id']]=row
 parts.append({'path':part['path'],'sha256':part['sha256'],'records':len(lines)})
adapter_bytes=(ROOT/'data/manifests/uncoded/pr-items.json').read_bytes();assert sha(adapter_bytes)=='55ead34e8c38e912c5eba83549c7fd92765375cdfb5efe0566d0f94af4c1ae00';adapter=json.loads(adapter_bytes);lookup={x['id']:x for x in adapter};canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
fields=('id','source_id','code','kind','text','positions','evidence');mismatch=[]
for id,row in found.items():
 a=lookup[id];bad=[f for f in fields if canon(a.get(f))!=canon(row.get(f))]
 if bad:mismatch.append({'id':id,'fields':bad})
report={'prior_sha256':sha((ROOT/prior).read_bytes()),'base_manifest_sha256':sha((ROOT/base).read_bytes()),'source_id':data['source_id'],'parts':parts,'prior_misses':len(needed),'found_in_adjacent_shards':len(found),'still_not_found_in_four_shards':sorted(needed-set(found)),'matched_ids':sorted(found),'field_mismatches':mismatch,'limitations':['Only shards 39–42 have been examined across the two reports; not global absence or duplicate proof.','Matching is source-level and does not certify source completeness, visual positions or acceptance.']}
out=ROOT/'docs/evidence/source-audit-pr/progressive-ei-20261105/adjacent-binding.json'
with out.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'previous_missing':len(needed),'found_adjacent':len(found),'remaining':len(needed-set(found)),'mismatches':len(mismatch)}))
