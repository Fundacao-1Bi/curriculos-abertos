#!/usr/bin/env python3
"""Bind RR EI draft to the pinned ECA item shards; no candidate mutation."""
import collections, gzip, hashlib, json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
DIR=Path(__file__).parent
MANIFEST=ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
DRAFT=DIR/'ei-census-and-samples-draft-v4.json'
OUTPUT=DIR/'ei-eca-binding-v2-20261105.json'
MANIFEST_SHA='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
DRAFT_SHA='d0638a3f34a9ebe451853ed7102fa92f9eafe1bf89c1c06898e5fc82aef88885'
PART_NAMES=('items-00050.jsonl.gz','items-00051.jsonl.gz')
def sha(b): return hashlib.sha256(b).hexdigest()
def require(ok,msg):
 if not ok: raise ValueError(msg)
def canonical(value): return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))
manifest_bytes=MANIFEST.read_bytes();draft_bytes=DRAFT.read_bytes()
require(sha(manifest_bytes)==MANIFEST_SHA and sha(draft_bytes)==DRAFT_SHA,'manifest or draft changed')
m=json.loads(manifest_bytes);d=json.loads(draft_bytes)
require(m['id']==d['base_publication'] and d['base_manifest_sha256']==MANIFEST_SHA,'base mismatch')
parts=[p for p in m['parts'] if p['kind']=='items' and Path(p['path']).name in PART_NAMES]
require(len(parts)==2 and {Path(p['path']).name for p in parts}==set(PART_NAMES),'parts mismatch')
ids=[i for u in d['units'] for i in u['item_ids']]
require(len(ids)==90 and len(set(ids))==90 and len(d['units'])==15 and len(d['sample_drafts'])==17,'draft cardinality mismatch')
needed=set(ids);found={};source_count=0;part_report=[]
for p in parts:
 path=(ROOT/p['path']).resolve();require(path.is_relative_to(ROOT/'data/bundles'),'unsafe shard path')
 raw=path.read_bytes();require(len(raw)==p['bytes'] and sha(raw)==p['sha256'],'compressed shard mismatch')
 h=hashlib.sha256(); n=decoded_bytes=0
 with gzip.open(path,'rb') as f:
  for line in f:
   h.update(line);n+=1;decoded_bytes+=len(line);item=json.loads(line)
   if item.get('source_id')==d['source_id']:source_count+=1
   if item.get('id') in needed:
    require(item['id'] not in found and item.get('source_id')==d['source_id'],'collision or wrong source')
    found[item['id']]=item
 require(n==p['records'] and decoded_bytes==p['decoded_bytes'] and h.hexdigest()==p['decoded_sha256'],'decoded shard mismatch')
 part_report.append({'path':p['path'],'sha256':p['sha256'],'decoded_sha256':p['decoded_sha256'],'records':n})
require(set(found)==needed,'missing draft IDs')
# Reconstruct the same pinned source sidecar and compare all 90 records,
# preserving type distinctions by comparing canonical JSON encodings.
sys.path.insert(0,str(ROOT/'pipeline'))
import ingest
source=next(x for x in ingest.load_sources() if x['id']==d['source_id'])
sidecar=ROOT/source['uncoded_items_path']
cache=ROOT/'data/extracted'/f"{d['artifact_sha256']}-page-cell-v1.5.0.json"
require(sha(sidecar.read_bytes())==d['input_sha256']['sidecar'] and sha(cache.read_bytes())==d['input_sha256']['cache'],'sidecar/cache mismatch')
failures=[]
source_items=ingest.finalize_items(ingest.source_uncoded_items([source],{source['id']:json.loads(cache.read_text())},failures),[source])
source_by_id={x['id']:x for x in source_items}
require(not failures and len(source_by_id)==len(source_items)==346,'source extraction/duplicate failure')
fields90=('id','source_id','uf','kind','code','text','positions','evidence','parent_id')
for item_id in ids:
 expected=source_by_id.get(item_id);require(expected is not None,'source item missing')
 for key in fields90:
  require(key in found[item_id] and key in expected and canonical(found[item_id][key])==canonical(expected[key]),'90-item field mismatch: '+item_id+' '+key)

for u in d['units']:
 require(len(u['item_ids'])==u['expected_learning_count'],'count mismatch')
 for item_id in u['item_ids']:
  i=found[item_id];require(i.get('uf')=='RR' and i.get('kind')=='objetivo_aprendizagem','not RR objective')
  matches=[p for p in i.get('positions',[]) if p.get('stage')=='EI' and p.get('component')==u['source_field_label'] and p.get('age_group')==u['age_group'] and type(p.get('age_min_months')) is int and p['age_min_months']==u['age_min_months'] and type(p.get('age_max_months')) is int and p['age_max_months']==u['age_max_months'] and p.get('position_evidence',{}).get('field',{}).get('page')==u['field_header_page']]
  require(len(matches)==1,'scope/position mismatch: '+item_id)
for sample in d['sample_drafts']:
 item=found.get(sample['item_id']);require(item is not None,'sample outside census')
 require(item.get('code')==sample['code'] and sha(item['text'].encode())==sample['text_sha256'] and canonical(item['positions'])==canonical(sample['positions']) and canonical(item['evidence'])==canonical(sample['evidence']),'sample fields differ: '+sample['item_id'])
out={'status':'bounded_binding_not_acceptance','source_id':d['source_id'],'base_publication':m['id'],'manifest_sha256':MANIFEST_SHA,'draft_sha256':DRAFT_SHA,'script_sha256':sha(Path(__file__).read_bytes()),'parts':part_report,'source_records_in_checked_parts':source_count,'unique_objectives_bound':len(found),'census_units_bound':len(d['units']),'sample_drafts_bound':len(d['sample_drafts']),'fields_checked_all_90':list(fields90),'additional_fields_checked_17_samples':['text_sha256','code','positions','evidence'],'scope_checks_all_90':['age_bounds','field_header_page'],'limits':['Only two named shards were reread; no current global duplicate or collection hash proof.','Current point-in-time binding does not verify documentary positions or activate contextual aliases.','The draft census geometry was revised after comparison with the candidate; do not call it fully blind.','No receipt, successor, whole-source reconciliation, human review or national acceptance.']}
payload=json.dumps(out,ensure_ascii=False,indent=2)+'\n'
if OUTPUT.exists(): require(OUTPUT.read_text()==payload,'existing output differs; preserve immutable result')
else:
 with OUTPUT.open('x') as f:f.write(payload)
print(OUTPUT,sha(payload.encode()),out['unique_objectives_bound'],out['sample_drafts_bound'])
