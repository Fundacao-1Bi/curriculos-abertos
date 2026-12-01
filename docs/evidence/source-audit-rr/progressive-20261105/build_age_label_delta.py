#!/usr/bin/env python3
"""Prepare a bounded RR EI age-label correction from pinned ECA, without writing it."""
import copy,gzip,hashlib,json,sys,unicodedata
from pathlib import Path
import fitz
here=Path(__file__).resolve().parent;root=here.parents[3];sys.path.insert(0,str(root/'pipeline'))
from validate_artifact import validators
sha=lambda b:hashlib.sha256(b).hexdigest()
canonical=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def require(ok,msg):
 if not ok:raise ValueError(msg)
manifest=root/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
pdf_path=root/'data/raw/RR/rr-dcr-ei-ef.pdf';binding=here/'ei-eca-binding-v2-20261105.json'
expected={'manifest':'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952','pdf':'e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112','binding':'eea259704a5c841035df6710a90988b45bbda0c66e2a91cef962d52ec836907f'}
for key,path in [('manifest',manifest),('pdf',pdf_path),('binding',binding)]:require(sha(path.read_bytes())==expected[key],key+' changed')
m=json.loads(manifest.read_bytes()); parts=[p for p in m['parts'] if p['kind']=='items' and Path(p['path']).name in ('items-00050.jsonl.gz','items-00051.jsonl.gz')];require(len(parts)==2,'missing parts')
old='Crianç as bem pequen as (1 ano e 7 meses a 3 anos e 11 meses)';new='Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)';rows=[];seen=set();nsource=0
for part in parts:
 path=(root/part['path']).resolve();require(path.is_relative_to(root/'data/bundles'),'unsafe part')
 raw=path.read_bytes();require(sha(raw)==part['sha256'] and len(raw)==part['bytes'],'compressed mismatch')
 h=hashlib.sha256();n=size=0
 with gzip.open(path,'rb') as stream:
  for line in stream:
   h.update(line);n+=1;size+=len(line);item=json.loads(line)
   if item.get('source_id')!='rr-dcr-ei-ef':continue
   nsource+=1
   positions=item.get('positions',[])
   if any(p.get('age_label')==old for p in positions):
    require(item['id'] not in seen and len(positions)==1 and positions[0].get('age_group')=='Crianças bem pequenas' and positions[0].get('age_min_months')==19 and type(positions[0].get('age_min_months')) is int and positions[0].get('age_max_months')==47 and type(positions[0].get('age_max_months')) is int,'unexpected position')
    seen.add(item['id']);rows.append(item)
 require(h.hexdigest()==part['decoded_sha256'] and n==part['records'] and size==part['decoded_bytes'],'decoded mismatch')
require(nsource==2434 and len(rows)==32,'source cardinality changed')
require(sum(x['kind']=='objetivo_aprendizagem' for x in rows)==8,'objective cardinality changed')
validator=validators(root,m['schema_version'])['Learning'];changes=[]; pages=set()
with fitz.open(pdf_path) as pdf:
 for old_item in rows:
  p=old_item['positions'][0];e=p['position_evidence']['age'];require(e in p['age_evidence'] and e['source_id']=='rr-dcr-ei-ef' and type(e['page']) is int and 67<=e['page']<=72,'age evidence mismatch')
  r=fitz.Rect(e['bbox']);require(not r.is_empty and pdf[e['page']-1].rect.contains(r),'invalid crop')
  extracted=pdf[e['page']-1].get_text('text',clip=r+(-1,-1,1,1));norm=lambda s:' '.join(unicodedata.normalize('NFKC',s).split())
  require(norm(e['excerpt']) in norm(extracted),'age crop differs '+old_item['id']);pages.add(e['page'])
  require('Crianç\nas bem\npequen\nas' in e['excerpt'],'unexpected broken word')
  after=copy.deepcopy(old_item);after['positions'][0]['age_label']=new
  after.setdefault('review_events',[]).append({'actor_type':'automated','actor_id':'codex:rr-ei-age-label-20261105','at':'2026-11-05T06:04:10Z','method':'primary_pdf_bbox_native_text_and_visual_line_wrap_review','result':'age_label_line_wrap_spacing_corrected','evidence_source_sha256':expected['pdf']})
  validator.validate(after)
  changes.append({'item_id':old_item['id'],'kind':old_item['kind'],'before_sha256':sha(canonical(old_item)),'after_sha256':sha(canonical(after)),'before':old_item,'after':after})
require(pages==set(range(67,73)),'unexpected evidence pages')
out={'kind':'verified_source_delta_not_receipt','status':'prepared_not_integrated','actor':'automated','base_publication':m['id'],'base_manifest_sha256':expected['manifest'],'source_id':'rr-dcr-ei-ef','source_artifact_sha256':expected['pdf'],'binding_sha256':expected['binding'],'script_sha256':sha(Path(__file__).read_bytes()),'old_age_label':old,'new_age_label':new,'changed_records':len(changes),'objective_count':8,'evidence_pages':sorted(pages),'changes':changes,'limits':['Only age_label and one appended automated review event change; all literal age evidence, original positions, IDs and previous events remain intact.','Source-side delta is not a receipt or successor. No global uniqueness, relations, applicability, or state/national acceptance demonstrated.','The p.67 cell was visually reviewed; all referenced pages passed automated native bbox text extraction with 1pt margin.']}
payload=json.dumps(out,ensure_ascii=False,indent=2)+'\n';path=here/'rr-ei-age-label-source-delta-20261105.json'
if path.exists():require(path.read_text()==payload,'immutable output differs')
else:
 with path.open('x') as f:f.write(payload)
print(path,sha(payload.encode()),len(changes),sorted(pages))
