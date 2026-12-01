"""Exercise the TO worker protocol with synthetic payloads, not ECA data."""
import hashlib,json,os,sys
from pathlib import Path
pipeline=Path(__file__).resolve().parent
sys.path[:]=[str(pipeline),*[p for p in sys.path if p and Path(p).resolve()!=pipeline]]
import qa_reviewed_to_worker as worker
import to_ei_receipt_producer as producer
from receipt_resource_plan import plan_receipt_resources
from receipt_producer_fingerprint import guarded_producer_fingerprint

# Fixture inputs intentionally replace the worker's immutable production pins;
# this test exercises admission/claim/writer, not the reviewed TO producer.
root=pipeline.parent
with (root/'fixture-pins.json').open() as stream:worker._PINS=json.load(stream)
source={'id':'s','uf':'SP','title':'Synthetic fixture','issuer':'Fixture','official_url':'https://example.gov.br',
        'artifact_url':None,'stages':['EF'],'components':['Ciências'],'document_type':'referencial_curricular',
        'normative_parts':['Core'],'redistribution':'fixture','status':'extracted','sha256':'a'*64,'local_path':'fixture.pdf'}
br=dict(source,id='br',uf='BR')
item={'id':'a','curriculum_id':'s','source_id':'s','uf':'SP','code':'EF01CI01','text':'Texto sintético',
      'normalized_text':'texto sintético','editorial_note':None,'kind':'habilidade','parent_id':None,
      'positions':[{'stage':'EF','component':'Ciências'}],
      'evidence':[{'source_id':'s','page':1,'section':'Core','excerpt':'Texto sintético'}],
      'extraction_revision':'page-cell-v1.5.0'}
other=dict(item,id='br-item',source_id='br',curriculum_id='br',uf='BR',
           evidence=[{'source_id':'br','page':1,'section':'Core','excerpt':'Texto sintético'}])
relation={'id':'r','members':[{'item_id':'a','role':'source','scope':'fixture'},{'item_id':'br-item','role':'target','scope':'fixture'}],
          'relation_type':'referencia_nacional','origin':'declaracao_fonte','technical_validation_status':'verified',
          'pedagogical_review_status':'not_reviewed','publication_status':'candidate','method':'synthetic fixture','evidence':[]}
sample={'item_id':'a','source_id':'s','uf':'SP','stage':'EF','component':'Ciências','code':item['code'],
        'page':1,'artifact_sha256':source['sha256'],'literal_text_in_page':True,
        'text_sha256':hashlib.sha256(item['text'].encode()).hexdigest(),
        'positions':item['positions'],'evidence':item['evidence'],'position_attestation':{'version':'synthetic'}}
manifest={'id':'base','schema_version':'1.1.0','schema_path':'data/schema/1.1.0.json',
          'schema_sha256':hashlib.sha256((root/'data/schema/1.1.0.json').read_bytes()).hexdigest(),
          'extraction_revision':'x','mapping_revision':'y','rights':{},
          'coverage':[{'source_ids':['s'],'ready':False,'reconciled':False,'pending':[]}],
          'source_reconciliation':[{'source_id':'s','issues':[]},{'source_id':'br','issues':[]}]}
scoped={'sources':[source,br],'items':[other,item],'relations':[relation],'target_source_ids':['s'],
        'context_source_ids':['br'],'base_manifest_sha256':'d'*64}
def prepare(_root,*,created_at):
    metadata=producer.build_metadata(manifest,scoped,[sample],base_sha='d'*64,base_path='base.json',target_source='s',
        created_at=created_at,guarded_fingerprint=guarded_producer_fingerprint(root/'data/schema/1.1.0.json'),
        provenance={'producer_code_sha256':producer._LOADED_CODE_HASHES})
    return {'metadata':metadata,'items':scoped['items'],'relations':scoped['relations'],
            'plan':plan_receipt_resources(metadata,scoped['items'],scoped['relations']),
            'preservation':{'fixture':True}}
producer.prepare_reviewed_payload=prepare
result=worker.run_reviewed_to()
assert result['validation']['status']=='verified_integrity'
print(json.dumps({'publication':result['publication'],'fixture':True}))
