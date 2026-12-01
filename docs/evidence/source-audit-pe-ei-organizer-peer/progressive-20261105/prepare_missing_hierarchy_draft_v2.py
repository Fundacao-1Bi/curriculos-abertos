"""Prepare a bounded, non-ingestible PE EI proposal; no bundle is mutated."""
import copy, hashlib, json, pathlib, re, unicodedata
from importlib.metadata import version

ROOT=pathlib.Path(__file__).resolve().parents[4]
HERE=pathlib.Path(__file__).resolve().parent
FILES={
 'manifest':('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json','b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
 'sidecar':('data/manifests/uncoded/pe-ei-objectives-items.json','3325af8e84729ac9791208a5953cb9cbc2aee9dbe343f5221dd6863ef7e2ddd5'),
 'pdf':('data/raw/PE/pe-curriculo-ei.pdf','a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3'),
 'inventory':('docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/global-target-inventory-20261105.json','f59c14d0dfb13cf6077d1687fde325e77738f37991fdf29aa37ea79f4bf42fb1'),
 'proposal':('docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/missing-objective-clip-proposal-20261105.json','45f4405aeccf1fc23ac119f19888d6dc904a59bc2870356ca56ded6ceef76028'),
 'ingest':('pipeline/ingest.py','2f66450327bbb3f37d815e02574ca3e656d39d82374661b7bec08796a4281543'),
 'runtime':('pipeline/runtime.py','2c0af19c250a4abaa47a32fe343d0716a747840a78848733e8c17652bd615bce'),
 'validator':('pipeline/validate_artifact.py','d63da9ed037c5765815e14fa31f302c08e024b2a3a698d7fbba68e3b3eb97824'),
 'schema':('data/schema/1.1.0.json','cfe3c8cf165f34faa7aa29fda55245df4ce1bfa47d3b4c8bde15eec6f588d5df'),
}
OUT=HERE/'missing-hierarchy-delta-draft-v2-20261105.json'
def sha(b):return hashlib.sha256(b).hexdigest()
def norm(x):return re.sub(r'\s+',' ',unicodedata.normalize('NFC',x)).strip()
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def build():
 data={k:(ROOT/p).read_bytes() for k,(p,_) in FILES.items()}
 if any(sha(data[k])!=pin for k,(_,pin) in FILES.items()):raise ValueError('input pin mismatch')
 # Hash verification improves reproducibility, not a security boundary: Python
 # and dependencies are already executing, and files can change between reads.
 import fitz
 from ingest import make_item
 from validate_artifact import validators
 m=json.loads(data['manifest']); inv=json.loads(data['inventory']); proposal=json.loads(data['proposal']); rows=json.loads(data['sidecar'])
 if m['schema_version']!='1.1.0' or m['schema_path']!=FILES['schema'][0] or m['schema_sha256']!=FILES['schema'][1]:raise ValueError('schema binding mismatch')
 source=next(x for x in m['sources'] if x['id']=='pe-curriculo-ei')
 if source['sha256']!=FILES['pdf'][1] or inv['hits'] or len(inv['parts'])!=75:raise ValueError('source or global inventory mismatch')
 selected=set(inv['wanted_ids']); by_id={x['expected_final_id']:x for x in rows}; targets={x['proposed_id'] for x in proposal['objectives']}
 if len(selected)!=60 or len(targets)!=44 or not targets.issubset(selected):raise ValueError('unexpected scope')
 schema=validators(ROOT,m['schema_version'])['Learning']; doc=fitz.open(stream=data['pdf'],filetype='pdf'); result=[]
 for item_id in sorted(selected):
  r=by_id[item_id]; parent=('ca:pe-curriculo-ei:section:'+r['parent_key']) if r.get('parent_key') else None
  if parent and parent not in selected:raise ValueError('unresolved parent')
  if r['source_id']!=source['id'] or r['artifact_sha256']!=source['sha256'] or not r.get('evidence'):raise ValueError('source mismatch')
  for ev in r['evidence']:
   page=doc[ev['page']-1]; observed=page.get_textbox(fitz.Rect(ev['bbox'])) if ev.get('bbox') else page.get_text()
   if ev.get('source_id')!=source['id'] or norm(ev['excerpt']) not in norm(observed):raise ValueError('evidence clip mismatch')
  item=make_item(source,r.get('code'),r['text'],r['page'],'document-specific-uncoded-adapter',r['locator'],quality='pending_documentary_review')
  item.update(id=item_id,kind=r['kind'],positions=copy.deepcopy(r.get('positions',[])),parent_id=parent,document_specific_adapter=True,structural_key=r['key'],evidence=copy.deepcopy(r['evidence']),source_context=copy.deepcopy(r.get('source_context')),technical_validation_status='pending_documentary_review',publication_status='source_attributed')
  for key in ('source_number','title','source_dataset','primary_typographic_equivalence','source_right_label','source_order','code_original','code_formatting_equivalence','official_code_present_in_source'):
   if key in r:item[key]=copy.deepcopy(r[key])
  item['evidence'][0]['locator']=r['locator']
  if item['positions']:item.pop('position_unknown_reason',None)
  item['review_events']=[{'actor_type':'automated','actor_id':'agent:pe-ei-delta-draft-20261105','method':'sidecar_pdf_clip_global_id_inventory','at':None,'result':'pending_documentary_review'}]
  schema.validate(item); result.append({'item_id':item_id,'role':'missing_objective' if item_id in targets else 'required_ancestor','postimage_sha256':sha(canonical(item)),'postimage':item})
 sample=proposal['missing_stratum_draft']; assert sample in targets
 if any(sha((ROOT/p).read_bytes())!=pin for p,pin in FILES.values()):raise ValueError('input changed during build')
 return {'status':'draft_not_ingestible','publication':m['id'],'source_id':source['id'],'pins':{k:v[1] for k,v in FILES.items()},'script_sha256':sha(pathlib.Path(__file__).read_bytes()),'library_versions':{'PyMuPDF':version('PyMuPDF'),'jsonschema':version('jsonschema')},'items':result,'sample_15th_stratum_item_id':sample,'limitations':['PDF excerpt comparison uses prior bboxes and whitespace normalization, not a complete independent visual census.','Exact-string inventory is restricted to item/relation records of this immutable candidate, not databases, other bundles or exports.','No new mapping relations have been inferred or added.','Official distribution chain, applicability, hierarchy integration, verification samples and receipt gates remain pending.','Pins document reproducibility, not a secure execution boundary against malicious imports or concurrent changes.','This draft is not an ingestible receipt and does not modify any bundle.']}
if __name__=='__main__':
 out=build()
 with OUT.open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
 print(json.dumps({'sha256':sha(OUT.read_bytes()),'items':len(out['items']),'sample':out['sample_15th_stratum_item_id']}))
