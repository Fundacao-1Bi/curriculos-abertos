import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import qa_reviewed_to_worker as worker
from receipt_claim import ClaimError


class ReviewedToBindings(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.parent=Path(self.tmp.name).resolve()
        self.root=self.parent/'var/jobs/qa-test/receipt-workspace'
        (self.parent/'pipeline').mkdir(parents=True)
        (self.parent/'pipeline/isolated_fixture.py').write_text('value=1\n')
        (self.root/'pipeline').mkdir(parents=True)
        (self.root/'pipeline/isolated_fixture.py').write_text('value=1\n')
        (self.root/'source.pdf').write_bytes(b'pdf')
        (self.root/'review.json').write_bytes(b'review')
        pdf=hashlib.sha256(b'pdf').hexdigest();review=hashlib.sha256(b'review').hexdigest()
        data={'base':{'sources':[{'id':'to-dct-ei','local_path':'source.pdf','sha256':pdf}]},
              'drafts':{'samples':[{'position_attestation':{'review':{'path':'review.json','sha256':review}}}]},
              'delta':'delta','evidence':'evidence'}
        self.pins={}
        for key,value in data.items():
            path=self.root/(key+'.json');path.write_text(json.dumps(value))
            self.pins[key]=(path.name,hashlib.sha256(path.read_bytes()).hexdigest())
        self.values={'reviewed_to_request':'to-ei-reviewed-v1','receipt_child_workspace':True,
                     'reviewed_to_created_at':'2026-11-05T00:00:00.000Z',
                     'reviewed_to_pipeline_sha256':worker._pipeline_hash(self.root/'pipeline'),
                     'reviewed_to_proof_pins':json.dumps([['review.json',review],['source.pdf',pdf]],separators=(',',':'))}
        for key,(name,digest) in self.pins.items():
            self.values['reviewed_to_'+key+'_path']=name
            self.values['reviewed_to_'+key+'_sha256']=digest
        self.record={'inputs':self.values,'budget':{'reserve_bytes':20*1024**3,'required_free_bytes':24*1024**3}}
        site=self.parent/'var/venv-pipeline/lib/site-packages';site.mkdir(parents=True)
        self.runtime={'purelib':str(site),'platlib':str(site),'python':'fixture'}
        self.values['reviewed_to_runtime_identity']=json.dumps(self.runtime,sort_keys=True,separators=(',',':'))
        self.pin_patch=patch.object(worker,'_PINS',self.pins);self.pin_patch.start()
        self.path_patch=patch.object(sys,'path',[str(self.root/'pipeline'),*sys.path]);self.path_patch.start()
        self.runtime_patch=patch.object(worker,'runtime_identity',return_value=self.runtime);self.runtime_patch.start()
    def tearDown(self):
        self.runtime_patch.stop();self.path_patch.stop();self.pin_patch.stop();self.tmp.cleanup()
    def test_bound_request_passes_and_input_mutation_fails(self):
        self.assertEqual(worker._verify_inputs(self.root,self.parent,self.record),'2026-11-05T00:00:00.000Z')
        (self.root/'delta.json').write_text('altered')
        with self.assertRaisesRegex(ClaimError,'input changed'):
            worker._verify_inputs(self.root,self.parent,self.record)
    def test_code_mutation_and_ledger_mismatch_fail(self):
        (self.root/'pipeline/isolated_fixture.py').write_text('value=2\n')
        with self.assertRaisesRegex(ClaimError,'pipeline changed'):
            worker._verify_inputs(self.root,self.parent,self.record)
        (self.root/'pipeline/isolated_fixture.py').write_text('value=1\n')
        self.values['reviewed_to_base_sha256']='0'*64
        with self.assertRaisesRegex(ClaimError,'ledger binding mismatch'):
            worker._verify_inputs(self.root,self.parent,self.record)
    def test_budget_and_missing_module_fail(self):
        self.record['budget']['reserve_bytes']=19*1024**3
        with self.assertRaisesRegex(ClaimError,'capacity'):
            worker._verify_inputs(self.root,self.parent,self.record)
        self.record['budget']['reserve_bytes']=20*1024**3
        (self.root/'pipeline/isolated_fixture.py').unlink()
        (self.root/'pipeline/other.py').write_text('x=1\n')
        self.values['reviewed_to_pipeline_sha256']=worker._pipeline_hash(self.root/'pipeline')
        with self.assertRaisesRegex(ClaimError,'incomplete'):
            worker._verify_inputs(self.root,self.parent,self.record)
    def test_parent_import_path_rejected(self):
        with patch.object(sys,'path',[str(self.root/'pipeline'),str(self.parent/'pipeline')]):
            with self.assertRaisesRegex(ClaimError,'parent workspace'):
                worker._verify_inputs(self.root,self.parent,self.record)
    def test_only_pinned_venv_package_directory_is_allowed_in_parent(self):
        site=Path(self.runtime['purelib'])
        with patch.object(sys,'path',[str(self.root/'pipeline'),str(site)]):
            worker._verify_inputs(self.root,self.parent,self.record)
        extra=site/'other';extra.mkdir()
        with patch.object(sys,'path',[str(self.root/'pipeline'),str(extra)]):
            with self.assertRaisesRegex(ClaimError,'parent workspace'):
                worker._verify_inputs(self.root,self.parent,self.record)
        self.values['reviewed_to_runtime_identity']='{}'
        with self.assertRaisesRegex(ClaimError,'runtime differs'):
            worker._verify_inputs(self.root,self.parent,self.record)
    def test_documentary_proof_and_ledger_inventory_are_bound(self):
        (self.root/'review.json').write_text('changed')
        with self.assertRaisesRegex(ClaimError,'documentary proof changed'):
            worker._verify_inputs(self.root,self.parent,self.record)
        (self.root/'review.json').write_bytes(b'review')
        self.values['reviewed_to_proof_pins']='[]'
        with self.assertRaisesRegex(ClaimError,'documentary inventory differs'):
            worker._verify_inputs(self.root,self.parent,self.record)


class ReviewedToOrchestration(unittest.TestCase):
    def test_admission_precedes_preparation_and_claim_and_validation(self):
        from types import ModuleType
        events=[]
        producer=ModuleType('to_ei_receipt_producer')
        payload={'plan':{'manifest_path':'data/bundles/example.manifest.json'},'preservation':{'count':1}}
        producer.prepare_reviewed_payload=lambda root,created_at: (events.append(('prepare',root,created_at)) or payload)
        producer.write_reviewed_payload=lambda claim,value: (events.append(('write',value)) or ({'id':'receipt'},'abc'))
        class Workspace:
            root=Path('/tmp/isolated-child')
            def __init__(self,*args):events.append(('workspace',))
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def verify(self):events.append(('workspace-check',))
        class Claim:
            @staticmethod
            def verify_admission(*args):events.append(('admission',))
            def __init__(self,*args,**kwargs):
                events.append(('claim',args[4],kwargs['child_workspace']))
            def __enter__(self):return self
            def __exit__(self,*args):return False
        env={'QA_EXECUTOR_ROOT':'/tmp','QA_EXECUTOR_RUN_ID':'qa-example','QA_EXECUTOR_TOKEN':'token'}
        def verify(root,parent,record):events.append(('input-check',));return 'instant'
        def validate(root,path):events.append(('validate',root,path));return {'artifact_sha256':'abc'}
        with patch.dict(os.environ,env),patch.dict(sys.modules,{'to_ei_receipt_producer':producer}), \
             patch.object(worker,'ReceiptClaim',Claim),patch.object(worker,'ReceiptWorkspace',Workspace), \
             patch.object(worker,'_read_private',return_value={}),patch.object(worker,'_verify_inputs',side_effect=verify), \
             patch.object(worker,'validate_artifact',side_effect=validate):
            result=worker.run_reviewed_to()
        self.assertEqual(result['publication'],'receipt')
        names=[event[0] for event in events]
        self.assertLess(names.index('admission'),names.index('prepare'))
        self.assertLess(names.index('prepare'),names.index('claim'))
        self.assertLess(names.index('claim'),names.index('write'))
        self.assertLess(names.index('write'),names.index('validate'))
        self.assertEqual(names.count('input-check'),3)
        self.assertEqual(next(e for e in events if e[0]=='claim')[2],True)

    def test_failed_admission_never_prepares_payload(self):
        class Claim:
            @staticmethod
            def verify_admission(*args):raise ClaimError('lease invalid')
        env={'QA_EXECUTOR_ROOT':'/tmp','QA_EXECUTOR_RUN_ID':'qa-example','QA_EXECUTOR_TOKEN':'token'}
        with patch.dict(os.environ,env),patch.object(worker,'ReceiptClaim',Claim), \
             patch.object(worker,'_read_private') as record:
            with self.assertRaisesRegex(ClaimError,'lease invalid'):worker.run_reviewed_to()
            record.assert_not_called()


if __name__=='__main__':unittest.main()
