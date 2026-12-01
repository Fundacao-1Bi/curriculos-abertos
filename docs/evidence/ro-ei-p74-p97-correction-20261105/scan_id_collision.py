#!/usr/bin/env python3
"""Read every ECA item shard, binding a proposed item ID to the immutable snapshot.

No item data are exported. This is an ID collision check, not a corpus-wide
uniqueness, hierarchy, semantic, receipt or successor validation.
"""
import gzip, hashlib, json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[3]
MANIFEST=ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
MANIFEST_SHA='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
TARGET='ca:ro-rcro-ei:section:manual-p65-ei02o07-3'
CODE='RO.EI02O07.3'
def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()
def main(output):
 out=pathlib.Path(output)
 if out.exists(): raise ValueError('output exists')
 if sha(MANIFEST)!=MANIFEST_SHA: raise ValueError('manifest mismatch')
 data=json.loads(MANIFEST.read_text()); hits=[]; codes=[]; parts=[]; count=0
 for part in data['parts']:
  if part['kind']!='items': continue
  p=(ROOT/part['path']).resolve()
  if not p.is_relative_to(ROOT.resolve()): raise ValueError('unsafe path')
  if p.stat().st_size!=part['bytes'] or sha(p)!=part['sha256']: raise ValueError('compressed part mismatch '+str(p))
  decoded=hashlib.sha256(); n=0; size=0
  with gzip.open(p,'rb') as f:
   for line in f:
    decoded.update(line);size+=len(line);n+=1; x=json.loads(line)
    if x.get('id')==TARGET: hits.append({'id':x.get('id'),'source_id':x.get('source_id'),'part':part['path']})
    if x.get('source_id')=='ro-rcro-ei' and x.get('code')==CODE: codes.append({'id':x.get('id'),'part':part['path']})
  if (decoded.hexdigest()!=part['decoded_sha256'] or size!=part['decoded_bytes'] or n!=part['records']): raise ValueError('decoded part mismatch '+str(p))
  count+=n;parts.append({'path':part['path'],'sha256':part['sha256'],'records':n})
 if count!=data['item_count']: raise ValueError('manifest count mismatch')
 result={'manifest_sha256':MANIFEST_SHA,'publication':data['id'],'proposed_id':TARGET,'printed_code':CODE,'item_parts_checked':len(parts),'items_checked':count,'id_collisions':hits,'same_source_exact_code_matches':codes,'parts':parts,'status':'clear' if not hits and not codes else 'collision_found','limitations':['Point-in-time read against this manifest; no receipt, successor, global duplicate audit, schema or hierarchy validation.','Code check is exact and source-scoped; it does not resolve malformed printed code semantics.']}
 with out.open('x') as f: json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
 print(json.dumps({k:result[k] for k in ('publication','item_parts_checked','items_checked','id_collisions','same_source_exact_code_matches','status')}))
if __name__=='__main__': main(sys.argv[1])
