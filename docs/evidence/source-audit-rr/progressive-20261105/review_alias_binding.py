#!/usr/bin/env python3
"""Bind RR exact heading interpretations to inspected pages and the ECA draft."""
import hashlib,json
from pathlib import Path
import fitz
here=Path(__file__).resolve().parent;root=here.parents[3]
sha=lambda b:hashlib.sha256(b).hexdigest()
def require(ok,msg):
 if not ok: raise ValueError(msg)
files={'pdf':root/'data/raw/RR/rr-dcr-ei-ef.pdf','proposal':here/'rr-mapping-candidate.json','draft':here/'ei-census-and-samples-draft-v4.json','binding':here/'ei-eca-binding-v2-20261105.json'}
expected={'pdf':'e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112','proposal':'29ab96887163764470b058d5ad4e53415c8877e57c403a1add2b997cfc318e5c','draft':'d0638a3f34a9ebe451853ed7102fa92f9eafe1bf89c1c06898e5fc82aef88885','binding':'eea259704a5c841035df6710a90988b45bbda0c66e2a91cef962d52ec836907f'}
for k,p in files.items():require(sha(p.read_bytes())==expected[k],k+' hash changed')
proposal=json.loads(files['proposal'].read_bytes());draft=json.loads(files['draft'].read_bytes());binding=json.loads(files['binding'].read_bytes())
require(binding['unique_objectives_bound']==90 and binding['draft_sha256']==expected['draft'],'binding mismatch')
records=[]
with fitz.open(files['pdf']) as pdf:
 for row in proposal['rows']:
  name=row['source_component_label'];target=row['proposed_component'];units=[u for u in draft['units'] if u['source_field_label']==name]
  require({u['field_header_page'] for u in units}==set(row['physical_header_pages']),'heading-page mismatch '+name)
  ids=[item for unit in units for item in unit['item_ids']]
  require(len(ids)==len(set(ids))==row['objective_count'],'count mismatch '+name)
  for page in row['physical_header_pages']:
   text=' '.join(pdf[page-1].get_text().split());require('CAMPOS DE EXPERIÊNCIAS – '+name in text,'header absent '+name)
  ctx=' '.join(pdf[row['context_page']-1].get_text().split());require(row['context_text'] in ctx,'context absent '+name)
  records.append({'source_label':name,'proposed_component':target,'header_pages':row['physical_header_pages'],'context_page':row['context_page'],'context_text':row['context_text'],'item_ids':ids,'count':len(ids)})
require(sum(x['count'] for x in records)==34,'total mismatch')
out={'status':'independent_contextual_review_not_activated','actor':'automated independent agent /root/rr_bind','inputs_sha256':expected,'base_manifest_sha256':binding['manifest_sha256'],'review_method':'Direct visual inspection of rendered PDF heading crops and automated exact text plus page/organizer/ID comparison. No curricular code was used to infer field.','judgment':'The four source-scoped mappings are supported by physical organizer sequence and explanatory sections, as contextual interpretations; no explicit alias declaration was found.','mappings':records,'limitations':['Only the exact source labels, identified physical pages and specified IDs are reviewed; no general pluralization, punctuation or abbreviation rule.','A heading is assigned by field sequence and narrative context, not literal identity; preserve original labels and the two known printed-code anomalies.','No active gate alias, manifest or publication modified; no full census audit, pedagogical human review, source applicability or state/national acceptance.']}
payload=json.dumps(out,ensure_ascii=False,indent=2)+'\n';path=here/'rr-alias-eca-independent-review-20261105.json'
if path.exists():require(path.read_text()==payload,'immutable output differs')
else:
 with path.open('x') as f:f.write(payload)
print(path,sha(payload.encode()),sum(x['count'] for x in records))
