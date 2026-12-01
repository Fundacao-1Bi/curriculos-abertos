#!/usr/bin/env python3
"""Prepare independent-risk sample proposals; do not mutate bundle or source."""
import collections, hashlib, json, sys
from pathlib import Path
import pymupdf
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'pipeline'))
from ingest import evidence_check
SRC='ro-rcro-ei'
sidepath='data/manifests/uncoded/ro-ei-complete-primary.json'
invpath='docs/evidence/source-audit-ro/ei-whole-primary-inventory.json'
mfpath='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
def digest(p):
 h=hashlib.sha256()
 with (ROOT/p).open('rb') as f:
  for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
 return h.hexdigest()
def read(p):return json.loads((ROOT/p).read_text())
source=next(s for s in read('data/manifests/north.json') if s['id']==SRC)
side,inv,manifest=map(read,(sidepath,invpath,mfpath)); snapshot=next(s for s in manifest['sources'] if s['id']==SRC)
assert digest(source['local_path'])==source['sha256']==side['artifact_sha256']==inv['source_sha256']==snapshot['sha256']
assert digest(sidepath)==inv['adapter_sha256']
primary={x['key'] for x in inv['primary_code_occurrences']}
synthesis={x['key'] for x in inv['synthesis']}
assert len(primary)==498 and len(synthesis)==19
samples=collections.defaultdict(list)
for item in side['items']:
 if item['kind']!='objetivo_aprendizagem' or len(item['positions'])!=1:continue
 pos=item['positions'][0];component=pos.get('component'); age=pos.get('age_group')
 if not component: continue
 if item['key'] in synthesis: risk='sintese'
 elif item['key'] in primary and age:risk=age
 else:continue
 samples[(component,risk)].append(item)
assert len(samples)==20 and len({k[0] for k in samples})==5
historic={s['item_id'] for s in manifest['verification']['samples'] if s.get('source_id')==SRC}
output=[]
with pymupdf.open(ROOT/source['local_path']) as doc:
 for (component,risk),items in sorted(samples.items()):
  # Choose a deterministic first that passes the same literal evidence checker.
  items=sorted(items,key=lambda x:hashlib.sha256(x['key'].encode()).hexdigest())
  chosen=None
  for item in items:
   pages=sorted({e['page'] for e in item['evidence']})
   extracted={'source_id':SRC,'sha256':source['sha256'],'pages':[{'page':p,'text':doc[p-1].get_text('text',sort=not bool(source.get('glyph_replacements')))} for p in pages], 'source_text_decoding':source.get('glyph_replacements',[]),'source_native_text_order':source.get('native_text_order'),'source_native_text_order_pages':source.get('native_text_order_pages')}
   if evidence_check(item,extracted,doc):chosen=item;break
  if not chosen:
   output.append({'component':component,'stratum':risk,'error':'no_candidate_passed'});continue
  key=chosen['key'];item_id='ca:ro-rcro-ei:section:'+key
  output.append({'uf':'RO','stage':'EI','component':component,'stratum':risk,'source_id':SRC,
                 'item_id':item_id,'code':chosen['code'],'page':chosen['page'],
                 'artifact_sha256':source['sha256'],'text_sha256':hashlib.sha256(chosen['text'].encode()).hexdigest(),
                 'literal_check_passed':True,'already_in_snapshot_historical_samples':item_id in historic,
                 'expected_count_in_stratum':len(items),'selection':'stable key hash, first passing primary evidence check',
                 'snapshot_item_binding_verified':False})
result={'source_id':SRC,'artifact_sha256':source['sha256'],'sidecar_sha256':digest(sidepath),
 'independent_inventory_sha256':digest(invpath),'snapshot_manifest_sha256':digest(mfpath),
 'result':'sample_proposals_only','samples':output,
 'limitations':['The independent inventory supplies code occurrences and synthesis IDs; position assignments and exact text come from the existing adapter and need independent review.', 'PDF literal checks use the existing automated evidence checker; these are not human pedagogical reviews.', 'These are not admitted into a publication: candidate IDs, text, code, position, page and source must be bound to the same immutable snapshot and reviewed.', 'Counts are preliminary risk strata, not complete scope census; general competencies and other eligible records require separate assessment.']}
out=Path(__file__).with_name('proposals.json')
if out.exists():raise SystemExit('refusing to overwrite evidence')
out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'proposals':len(output),'passed':sum(x.get('literal_check_passed',False) for x in output),'unbound':len(output),'already_in_historical_samples':sum(x.get('already_in_snapshot_historical_samples',False) for x in output)},ensure_ascii=False))
