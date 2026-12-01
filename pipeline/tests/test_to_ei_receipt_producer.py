import copy, gzip, hashlib, json, shutil, tempfile, unittest
from pathlib import Path
from to_ei_receipt_producer import build_metadata, write_reviewed_payload, _LOADED_CODE_HASHES
from receipt_resource_plan import plan_receipt_resources
from receipt_producer_fingerprint import guarded_producer_fingerprint
from test_receipt_guarded_writer import RecordingClaim
from receipt_fixture_data import SOURCE, ITEM, SCHEMA
from validate_artifact import validate_artifact

ROOT=Path(__file__).resolve().parents[2]


def fixture():
    source={'id':'to','uf':'TO','sha256':'a'*64}
    br={'id':'br','uf':'BR','sha256':'b'*64}
    position={'stage':'EI','component':'Campo'}
    evidence={'source_id':'to','page':1,'excerpt':'Um objetivo'}
    item={'id':'to-item','source_id':'to','uf':'TO','code':'EI01','text':'Um objetivo',
          'positions':[position],'evidence':[evidence]}
    sample={'item_id':'to-item','source_id':'to','uf':'TO','stage':'EI','component':'Campo',
            'code':'EI01','page':1,'artifact_sha256':'a'*64,'literal_text_in_page':True,
            'text_sha256':hashlib.sha256(item['text'].encode()).hexdigest(),
            'positions':[position],'evidence':[evidence],'position_attestation':{'version':'proof'}}
    manifest={'id':'base','schema_version':'1.1.0','schema_path':'data/schema/1.1.0.json',
              'schema_sha256':'c'*64,'extraction_revision':'x','mapping_revision':'y','rights':{},
              'coverage':[{'source_ids':['to'],'ready':True,'reconciled':True,'pending':[],
                           'reconciled_parts':[{'source_id':'to','part':'full'}],'reconciled_parts_count':1,
                           'partial_parts':[{'source_id':'to','part':'old'}], 'partial_parts_count':1,
                           'reconciliation_issues':[{'source_id':'to','issues':[],'unaccounted_item_count':0}],
                           'whole_sources_reconciled':['to']},
                          {'source_ids':['br'],'ready':True,'reconciled':True}],
              'source_reconciliation':[{'source_id':'to','own_source_reconciled':True,'whole_source_reconciled':True,
                                        'accounted_item_count':1,'unaccounted_item_count':0,'issues':[]},
                                       {'source_id':'br','whole_source_reconciled':True}]}
    scope={'sources':[source,br],'target_source_ids':['to'],'context_source_ids':['br'],
           'items':[item,{'id':'br-item','source_id':'br'}], 'relations':[], 'base_manifest_sha256':'d'*64}
    return manifest,scope,[sample]


def build(m,s,samples):
    return build_metadata(m,s,samples,base_sha='d'*64,base_path='base.json',target_source='to',
                          created_at='2026-11-05T00:00:00Z',
                          guarded_fingerprint={'sha256':'e'*64},provenance={'proof':'reviewed'})

class ProducerTest(unittest.TestCase):
    def test_payload_downgrades_changed_scope_and_preserves_base(self):
        m,s,samples=fixture(); before=copy.deepcopy((m,s,samples)); out=build(m,s,samples)
        target=out['coverage'][0]; report=out['source_reconciliation'][0]
        self.assertFalse(target['ready']);self.assertFalse(target['reconciled'])
        self.assertFalse(report['whole_source_reconciled']);self.assertEqual(report['unaccounted_item_count'],1)
        self.assertEqual(target['partial_parts'],[]);self.assertEqual(target['partial_parts_count'],0)
        self.assertEqual(target['reconciliation_issues'],[{'source_id':'to','issues':['reviewed_delta_requires_reconciliation'],'unaccounted_item_count':1}])
        self.assertTrue(out['coverage'][1]['ready']);self.assertFalse(out['national_release_ready'])
        self.assertEqual(out['verification']['samples'],samples);self.assertEqual((m,s,samples),before)
        self.assertEqual(out['guarded_receipt_producer'],{'sha256':'e'*64})
        plan=plan_receipt_resources(out,s['items'],s['relations'])
        self.assertEqual(plan['item_count'],2);self.assertEqual(plan['target_source_ids'],['to'])
    def test_rejects_sample_drift_and_untrusted_scope(self):
        m,s,samples=fixture()
        for mutate in (lambda x:x.update(page=True),lambda x:x.update(code='other'),
                       lambda x:x.update(text_sha256='0'*64),lambda x:x['positions'][0].update(component='Other'),
                       lambda x:x['evidence'][0].update(page=2)):
            mutated=copy.deepcopy(samples);mutate(mutated[0])
            with self.assertRaises(ValueError):build(m,s,mutated)
        with self.assertRaises(ValueError):build(m,s,samples*2)
        s['base_manifest_sha256']='bad'
        with self.assertRaises(ValueError):build(m,s,samples)
    def test_rejects_missing_reconciliation_or_cross_source_coverage(self):
        m,s,samples=fixture();m['source_reconciliation'].pop()
        with self.assertRaisesRegex(ValueError,'reconciliation inventory'):build(m,s,samples)
        m,s,samples=fixture();m['coverage'][0]['source_ids'].append('other')
        with self.assertRaisesRegex(ValueError,'unselected'):build(m,s,samples)
        m,s,samples=fixture();m['coverage'][0]['source_ids'].append('br')
        m['coverage'][0]['reconciled_parts'].append({'source_id':'br','part':'related',
            'required_related_document_pending':True,'related_source_id':'to'})
        with self.assertRaisesRegex(ValueError,'related-source'):build(m,s,samples)
        m,s,samples=fixture();m['coverage'][1]['reconciled_parts']=[{
            'source_id':'br','part':'related','related_source_id':'to'}]
        with self.assertRaisesRegex(ValueError,'related-source'):build(m,s,samples)
        m,s,samples=fixture();m['source_reconciliation'][1]['required_related_documents']=[{'related_source_id':'to'}]
        with self.assertRaisesRegex(ValueError,'related-source reconciliation'):build(m,s,samples)
    def test_guarded_writer_keeps_target_relations_and_samples(self):
        m,s,samples=fixture()
        s['relations']=[{'id':'r','members':[{'item_id':'to-item'},{'item_id':'br-item'}],'evidence':[]}]
        metadata=build(m,s,samples)
        metadata['guarded_receipt_producer']=guarded_producer_fingerprint(ROOT/'data/schema/1.1.0.json')
        metadata['reviewed_delta_provenance']['producer_code_sha256']=_LOADED_CODE_HASHES
        plan=plan_receipt_resources(metadata,s['items'],s['relations'])
        claim=RecordingClaim(plan)
        payload={'metadata':metadata,'items':s['items'],'relations':s['relations'],'plan':plan}
        manifest,_=write_reviewed_payload(claim,payload)
        self.assertTrue(claim.committed)
        self.assertEqual(manifest['relation_count'],1)
        self.assertEqual(manifest['verification']['samples'],samples)
        self.assertFalse(manifest['national_release_ready'])
        tampered=copy.deepcopy(payload);tampered['items'][0]['text']='alterado'
        new_claim=RecordingClaim(plan)
        with self.assertRaises(ValueError):write_reviewed_payload(new_claim,tampered)
        self.assertFalse(new_claim.committed)
    def test_complete_fixture_validates_schema_and_preserves_relation(self):
        source=copy.deepcopy(SOURCE);br=copy.deepcopy(SOURCE);br.update(id='br',uf='BR')
        item=copy.deepcopy(ITEM);other=copy.deepcopy(ITEM);other.update(id='br-item',source_id='br',curriculum_id='br',uf='BR')
        other['evidence']=[{'source_id':'br','page':1,'section':'Core','excerpt':'Texto sintético'}]
        relation={'id':'r','members':[{'item_id':'a','role':'source','scope':'fixture'},{'item_id':'br-item','role':'target','scope':'fixture'}],
                  'relation_type':'referencia_nacional','origin':'declaracao_fonte',
                  'technical_validation_status':'verified','pedagogical_review_status':'not_reviewed',
                  'publication_status':'candidate','method':'synthetic fixture','evidence':[]}
        sample={'item_id':'a','source_id':'s','uf':'SP','stage':'EF','component':'Ciências','code':item['code'],
                'page':1,'artifact_sha256':source['sha256'],'literal_text_in_page':True,
                'text_sha256':hashlib.sha256(item['text'].encode()).hexdigest(),
                'positions':item['positions'],'evidence':item['evidence'],'position_attestation':{'version':'synthetic'}}
        m,scope,_=fixture();m.update(schema_sha256=hashlib.sha256(SCHEMA.read_bytes()).hexdigest(),
            coverage=[{'source_ids':['s'],'ready':False,'reconciled':False,'pending':[]}],
            source_reconciliation=[{'source_id':'s','issues':[]},{'source_id':'br','issues':[]}])
        scope.update(sources=[source,br],items=[other,item],relations=[relation],target_source_ids=['s'])
        metadata=build_metadata(m,scope,[sample],base_sha='d'*64,base_path='base.json',target_source='s',
            created_at='2026-11-05T00:00:00Z',guarded_fingerprint=guarded_producer_fingerprint(SCHEMA),provenance={'producer_code_sha256':_LOADED_CODE_HASHES})
        plan=plan_receipt_resources(metadata,scope['items'],scope['relations']);claim=RecordingClaim(plan)
        manifest,_=write_reviewed_payload(claim,{'metadata':metadata,'items':scope['items'],'relations':scope['relations'],'plan':plan})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data/schema').mkdir(parents=True);shutil.copyfile(SCHEMA,root/'data/schema/1.1.0.json')
            for name,data in claim.files.items():
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
            result=validate_artifact(root,root/plan['manifest_path'])
            self.assertEqual(result['status'],'verified_integrity')
            part=next(p for p in manifest['parts'] if p['kind']=='relations')
            rows=[json.loads(line) for line in gzip.decompress((root/part['path']).read_bytes()).splitlines()]
            self.assertEqual(rows,[relation])

if __name__=='__main__':unittest.main()
