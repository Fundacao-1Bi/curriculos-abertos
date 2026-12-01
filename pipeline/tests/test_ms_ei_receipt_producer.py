import copy
import gzip
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from ms_ei_receipt_producer import (build_ms_metadata, write_reviewed_ms_payload,
                                    preserve_unchanged_samples, _LOADED_CODE_HASHES)
from ms_ei_receipt_scope import bind_sample_drafts
from receipt_fixture_data import SOURCE, ITEM, SCHEMA
from receipt_producer_fingerprint import guarded_producer_fingerprint
from receipt_resource_plan import plan_receipt_resources
from test_ms_ei_receipt_scope import fixture as sample_fixture
from test_receipt_guarded_writer import RecordingClaim
from test_to_ei_receipt_producer import fixture as metadata_fixture
from validate_artifact import validate_artifact


def inputs():
    binding, items, source = sample_fixture()
    drafts = bind_sample_drafts(binding, items, source, expected_source='ms',
                                expected_base='base', expected_base_sha='b'*64)
    manifest, scope, _ = metadata_fixture()
    br = scope['sources'][1]
    manifest['coverage'][0]['source_ids'] = ['ms']
    manifest['coverage'][0]['reconciled_parts'][0]['source_id'] = 'ms'
    manifest['coverage'][0]['partial_parts'][0]['source_id'] = 'ms'
    manifest['coverage'][0]['reconciliation_issues'][0]['source_id'] = 'ms'
    manifest['coverage'][0]['whole_sources_reconciled'] = ['ms']
    manifest['source_reconciliation'][0]['source_id'] = 'ms'
    manifest['verification'] = {'samples': []}
    scope.update(sources=[source,br], items=[*items,{'id':'br-item','source_id':'br'}],
                 target_source_ids=['ms'], sample_drafts=drafts, base_target_items=copy.deepcopy(items))
    return manifest, scope


def build(m,s):
    return build_ms_metadata(m,s,base_sha='d'*64,base_path='base.json',target_source='ms',
        created_at='2026-11-05T00:00:00Z', guarded_fingerprint={'sha256':'e'*64},
        provenance={'producer_code_sha256':_LOADED_CODE_HASHES})


class MsProducerTest(unittest.TestCase):
    def test_drafts_never_become_accepted_samples_and_inputs_preserved(self):
        m,s=inputs(); before=copy.deepcopy((m,s)); out=build(m,s)
        self.assertEqual(out['verification']['samples'],[])
        self.assertEqual(len(out['verification']['pending_sample_drafts']),15)
        self.assertFalse(out['national_release_ready'])
        self.assertFalse(out['coverage'][0]['ready'])
        self.assertFalse(out['source_reconciliation'][0]['whole_source_reconciled'])
        self.assertEqual((m,s),before)
        out['verification']['pending_sample_drafts'][0]['positions'].clear()
        self.assertTrue(s['sample_drafts'][0]['positions'])

    def test_draft_drift_and_cross_source_dependency_fail_closed(self):
        for field,value in [('page',True),('code','bad'),('text_sha256','0'*64),('status','approved')]:
            m,s=inputs();s['sample_drafts'][0][field]=value
            with self.subTest(field=field), self.assertRaises(ValueError): build(m,s)
        m,s=inputs();m['coverage'][1]['reconciled_parts']=[{'source_id':'br','related_source_id':'ms'}]
        with self.assertRaisesRegex(ValueError,'related-source'):build(m,s)
        m,s=inputs();m['source_reconciliation'][1]['required_related_documents']=[{'related_source_id':'ms'}]
        with self.assertRaisesRegex(ValueError,'related-source'):build(m,s)

    def test_only_unchanged_bound_base_samples_survive(self):
        m,s=inputs(); first=s['items'][0]; second=s['items'][1]; source=s['sources'][0]
        for n in (0, 1):
            s['items'][n]['evidence'][0]['excerpt'] = s['items'][n]['text']
            s['base_target_items'][n]['evidence'][0]['excerpt'] = s['items'][n]['text']
            s['sample_drafts'][n]['evidence'][0]['excerpt'] = s['items'][n]['text']
        def sample(item):
            p=item['positions'][0]; e=item['evidence'][0]
            return {'item_id':item['id'],'source_id':'ms','uf':item['uf'],
                'stage':p['stage'],'component':p['component'],'code':item['code'],
                'page':e['page'],'artifact_sha256':source['sha256'],
                'literal_text_in_page':True}
        m['verification']['samples']=[sample(first),sample(second)]
        # The second sample points to a changed complete item and must not be
        # carried forward merely because the text and page happen to agree.
        s['base_target_items'][1]['positions'][0]['age_group']='older'
        before=copy.deepcopy((m,s)); out=build(m,s)
        self.assertEqual(out['verification']['samples'],[m['verification']['samples'][0]])
        self.assertEqual(out['verification']['sample_preservation']['preserved_count'],1)
        self.assertEqual(out['verification']['sample_preservation']['changed_item_samples'],
                         [{'item_id':second['id'],'reason':'item_changed_requires_revalidation'}])
        self.assertEqual((m,s),before)
        for mutation in (lambda x:x.update(page=True),lambda x:x.update(code='wrong'),
                         lambda x:x.update(artifact_sha256='0'*64)):
            broken=copy.deepcopy(m);mutation(broken['verification']['samples'][0])
            with self.assertRaises(ValueError):build(broken,s)
        broken=copy.deepcopy(m);broken['verification']['samples'].append(copy.deepcopy(broken['verification']['samples'][0]))
        with self.assertRaisesRegex(ValueError,'duplicate'):build(broken,s)
        broken=copy.deepcopy(s);broken['base_target_items'].pop()
        with self.assertRaisesRegex(ValueError,'sets differ'):preserve_unchanged_samples(m,broken,'ms')

    def test_writer_schema_and_exact_relation_with_unapproved_draft(self):
        source=copy.deepcopy(SOURCE);br=copy.deepcopy(SOURCE);br.update(id='br',uf='BR')
        item=copy.deepcopy(ITEM);other=copy.deepcopy(ITEM);other.update(id='br-item',source_id='br',curriculum_id='br',uf='BR')
        other['evidence']=[{'source_id':'br','page':1,'section':'Core','excerpt':'Texto sintético'}]
        relation={'id':'r','members':[{'item_id':'a','role':'source','scope':'fixture'},{'item_id':'br-item','role':'target','scope':'fixture'}],
                  'relation_type':'referencia_nacional','origin':'declaracao_fonte',
                  'technical_validation_status':'verified','pedagogical_review_status':'not_reviewed',
                  'publication_status':'candidate','method':'synthetic fixture','evidence':[]}
        draft={'item_id':'a','source_id':'s','uf':'SP','stage':'EF','component':'Ciências',
            'code':item['code'],'page':1,'artifact_sha256':source['sha256'],
            'text_sha256':hashlib.sha256(item['text'].encode()).hexdigest(),
            'positions':item['positions'],'evidence':item['evidence'],
            'status':'draft_unaccepted_requires_documentary_gate'}
        m,scope,_=metadata_fixture();m.update(schema_sha256=hashlib.sha256(SCHEMA.read_bytes()).hexdigest(),
            verification={'samples':[]},
            coverage=[{'source_ids':['s'],'ready':False,'reconciled':False,'pending':[]}],
            source_reconciliation=[{'source_id':'s','issues':[]},{'source_id':'br','issues':[]}])
        scope.update(sources=[source,br],items=[other,item],relations=[relation],target_source_ids=['s'],sample_drafts=[draft],base_target_items=[copy.deepcopy(item)])
        historical={'item_id':'a','source_id':'s','uf':'SP','stage':'EF','component':'Ciências',
                    'code':item['code'],'page':1,'artifact_sha256':source['sha256'],
                    'literal_text_in_page':True}
        m['verification']['samples']=[historical]
        metadata=build_ms_metadata(m,scope,base_sha='d'*64,base_path='base.json',target_source='s',
            created_at='2026-11-05T00:00:00Z',guarded_fingerprint=guarded_producer_fingerprint(SCHEMA),
            provenance={'producer_code_sha256':_LOADED_CODE_HASHES})
        plan=plan_receipt_resources(metadata,scope['items'],scope['relations']);claim=RecordingClaim(plan)
        manifest,_=write_reviewed_ms_payload(claim,{'metadata':metadata,'items':scope['items'],'relations':scope['relations'],'plan':plan})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data/schema').mkdir(parents=True);shutil.copyfile(SCHEMA,root/'data/schema/1.1.0.json')
            for name,data in claim.files.items():
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
            self.assertEqual(validate_artifact(root,root/plan['manifest_path'])['status'],'verified_integrity')
            part=next(p for p in manifest['parts'] if p['kind']=='relations')
            self.assertEqual([json.loads(line) for line in gzip.decompress((root/part['path']).read_bytes()).splitlines()],[relation])
            self.assertEqual(manifest['verification']['samples'],[historical])
            self.assertEqual(manifest['verification']['pending_sample_drafts'],[draft])

if __name__=='__main__':unittest.main()
