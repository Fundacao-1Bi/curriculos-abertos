#!/usr/bin/env python3
"""Check PB RAW plus proposed delta locally; produces a diagnostic, not a receipt."""
import gzip, hashlib, json, os, sys
from decimal import Decimal
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'pipeline'))
from pb_virtual_binding import bind_drafts, inspect_hierarchy, virtual_target

PINS = {
 'raw': ('data/bundles/ca-ce95aa72db0a5084067e.manifest.json','229be16dd485dcc7a673af08b0c16eac8a26578be9a8dbf55227fc79f75dc833'),
 'delta': ('var/jobs/pb-biology-source-delta-20261105/source-delta.json','35d4b3f5c1c8c494315e9dccff5cbb2deb62332eda3f121eb445d52c4284de98'),
 'portability': ('var/jobs/pb-biology-eca-portability-v2-20261105/report.json','0d916c1c2805336d283121272d701dc4019ea31138605b1a558eb5a853f5ad92'),
 'review': ('var/jobs/pb-biology-binding-peer-20261105/review.json','d49e1a9248b89003124812c15ec4045fe9ce630e18e2d4ef243ee7306d144f22'),
}
SOURCE_SHA='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8'
BASE_SHA='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
NEW_ID='ca:pb-pcem:section:pb-pcem-fgbx-biologia-linha-025-obj-04'
OUTPUT=ROOT/'docs/evidence/source-audit-pb-pcem/progressive-biologia-20261105/pb-virtual-binding-report-v5.json'
def sha(data): return hashlib.sha256(data).hexdigest()
def readpin(name):
 path, digest = PINS[name]; data = (ROOT/path).read_bytes()
 if sha(data) != digest: raise ValueError(name+' pin mismatch')
 return json.loads(data,parse_float=Decimal)
raw, delta, portability, review = (readpin(k) for k in ('raw','delta','portability','review'))
if (raw['id']!='ca-ce95aa72db0a5084067e' or raw['target_source_ids']!=['pb-pcem']
 or delta['source_sha256']!=SOURCE_SHA or delta['historical_receipt_sha256']!=PINS['raw'][1]
 or portability['status']!='passed_read_only_not_receipt' or portability['base']['sha256']!=BASE_SHA
 or portability['source_delta_sha256']!=PINS['delta'][1] or review['status']!='pass_with_limits'
 or review['input_sha256']['delta']!=PINS['delta'][1]):
 raise ValueError('Input identity mismatch')
items=[]; relation_count=0; hashes={kind:hashlib.sha256() for kind in ('items','relations')}
for part in raw['parts']:
 path=(ROOT/part['path']).resolve()
 if not path.is_relative_to((ROOT/'data/bundles').resolve()) or not path.is_file(): raise ValueError('Invalid shard path')
 compressed=path.read_bytes()
 if len(compressed)!=part['bytes'] or sha(compressed)!=part['sha256']: raise ValueError('Shard mismatch')
 data=gzip.decompress(compressed); lines=data.splitlines(keepends=True)
 if len(lines)!=part['records'] or len(data)!=part['decoded_bytes'] or sha(data)!=part['decoded_sha256']:
  raise ValueError('Decoded shard mismatch')
 kind=part['kind']; hashes[kind].update(data)
 if kind=='items': items.extend(json.loads(line,parse_float=Decimal) for line in lines)
 elif kind=='relations': relation_count += len(lines)
 else: raise ValueError('Invalid shard kind')
if any(h.hexdigest()!=raw['content_identity'][kind+'_jsonl_sha256'] for kind,h in hashes.items()):
 raise ValueError('Collection digest mismatch')
if len(items)!=raw['item_count'] or relation_count!=raw['relation_count']:raise ValueError('Collection count mismatch')
if len(delta['records']) != 4: raise ValueError('Unexpected delta record count')
virtual=virtual_target(items,delta['records'],NEW_ID)
missing=inspect_hierarchy(virtual)
bindings=bind_drafts(virtual,delta['sample_drafts'],SOURCE_SHA)
if sum(row.get('source_id')=='pb-pcem' for row in virtual.values())!=7071 or len(bindings)!=9:
 raise ValueError('Unexpected virtual counts')
report={'status':'virtual_only_not_receipt','actor_type':'automated','actor_id':'codex:integrate_pb',
 'raw_sha256':PINS['raw'][1], 'base_sha256_from_prior_portability':BASE_SHA,
 'delta_sha256':PINS['delta'][1], 'portability_sha256':PINS['portability'][1], 'review_sha256':PINS['review'][1],
 'code_sha256': {str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in (Path(__file__).resolve(), ROOT/'pipeline/pb_virtual_binding.py', ROOT/'pipeline/json_exact_values.py')},
 'source_id':'pb-pcem','source_sha256':SOURCE_SHA,'raw_items':len(items),'virtual_items':len(virtual),
 'virtual_target_items':7071,'parent_cycles_in_loaded_graph':0,'external_parent_edges':len(missing),
 'external_parent_edge_list':[{'item_id':i,'parent_id':p} for i,p in missing],
 'draft_bindings':bindings,'limits':['Local virtual graph consists only of the historical RAW target and its included context; no successor or database is created.',
 'Unresolved external parent edges and their transitive paths are not checked by this local graph.',
 'Sample bindings compare payloads; they do not rewrite drafts, pin a successor, independently reread the PDF or establish coverage.',
 'The prior portability result is historical and does not by itself prove an atomic ECA update, complete preservation or national integrity.']}
encoded=json.dumps(report,ensure_ascii=False,indent=2).encode()+b'\n'
fd=os.open(OUTPUT,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
with os.fdopen(fd,'wb') as f:f.write(encoded);f.flush();os.fsync(f.fileno())
print(json.dumps({'report':str(OUTPUT.relative_to(ROOT)),'sha256':sha(encoded),'virtual_items':len(virtual),'missing_parent_edges':len(missing),'drafts':len(bindings)}))
