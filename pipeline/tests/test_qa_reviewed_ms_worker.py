import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import qa_reviewed_ms_worker as worker
from receipt_claim import ClaimError


class ReviewedMsWorkerTests(unittest.TestCase):
    def test_inventory_includes_documentary_proofs_and_manifest_parts(self):
        digest='a'*64
        binding={'inputs':{name:{'path':'docs/'+name,'sha256':digest} for name in ('bundle','pdf','adapter','census','tables','history','peer')},'script_sha256':digest}
        delta={'script_sha256':digest}
        base={'schema_path':'data/schema.json','schema_sha256':digest,'parts':[{'path':'data/part.json','sha256':digest}]}
        inventory=worker._expected_inventory(base,binding,delta,{'localmod.py'})
        self.assertIn('docs/pdf',inventory)
        self.assertIn(worker._DOC+'independent-receipt-scope-review.md',inventory)
        self.assertIn('data/part.json',inventory)
        del binding['inputs']['pdf']
        with self.assertRaises(ClaimError): worker._expected_inventory(base,binding,delta,{'localmod.py'})

    def test_inputs_bind_all_materialized_bytes_and_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            parent=Path(directory).resolve(); root=parent/'var/jobs/qa-tests-1/receipt-workspace'
            pipeline=root/'pipeline'; pipeline.mkdir(parents=True); (parent/'pipeline').mkdir()
            (parent/'pipeline/localmod.py').write_text('pass\n'); (pipeline/'localmod.py').write_text('pass\n')
            docs=root/'data'; docs.mkdir(); (docs/'item.json').write_text('{}')
            digest=hashlib.sha256(b'{}').hexdigest(); code=worker._pipeline_hash(pipeline)
            code_digest=hashlib.sha256(b'pass\n').hexdigest()
            plan=[{'path':'data/item.json','sha256':digest,'bytes':2},{'path':'pipeline/localmod.py','sha256':code_digest,'bytes':5}]
            planhash=hashlib.sha256(json.dumps(plan,separators=(',',':')).encode()).hexdigest()
            runtime={'purelib':'/tmp','platlib':'/tmp'}
            values={'reviewed_ms_request':'ms-ei-reviewed-v1','receipt_child_workspace':True,
                    'reviewed_ms_created_at':'2026-11-05T01:00:00.000Z','reviewed_ms_pipeline_sha256':code,
                    'reviewed_ms_runtime_identity':json.dumps(runtime,sort_keys=True,separators=(',',':')),
                    'reviewed_ms_materialization_plan_sha256':planhash,
                    'reviewed_ms_base_path':'data/item.json','reviewed_ms_base_sha256':digest,
                    'reviewed_ms_delta_path':'data/item.json','reviewed_ms_delta_sha256':digest,
                    'reviewed_ms_binding_path':'data/item.json','reviewed_ms_binding_sha256':digest}
            rows=[{'kind':'reviewed-input-file','path':str(docs/'item.json'),'owned':True,'disposition':'retain','status':'retained',
                   'metadata':{'source':'data/item.json','sha256':digest,'bytes':2}},
                  {'kind':'reviewed-input-file','path':str(pipeline/'localmod.py'),'owned':True,'disposition':'retain','status':'retained',
                   'metadata':{'source':'pipeline/localmod.py','sha256':code_digest,'bytes':5}}]
            record={'inputs':values,'resources':rows,'budget':{'reserve_bytes':20*1024**3,'required_free_bytes':24*1024**3}}
            with patch.object(worker,'_PINS',{k:('data/item.json',digest) for k in ('base','delta','binding')}),patch.object(worker,'_expected_inventory',return_value={'data/item.json':digest,'pipeline/localmod.py':None}),patch.object(worker,'runtime_identity',return_value=runtime),patch.object(sys,'path',[str(pipeline)]):
                self.assertEqual(worker._verify_inputs(root,parent,record),values['reviewed_ms_created_at'])
                (docs/'item.json').write_text('tampered')
                with self.assertRaises(ClaimError): worker._verify_inputs(root,parent,record)
                (docs/'item.json').write_text('{}')
                record['resources']=rows[:1]
                values['reviewed_ms_materialization_plan_sha256']=hashlib.sha256(json.dumps(plan[:1],separators=(',',':')).encode()).hexdigest()
                with self.assertRaisesRegex(ClaimError,'inventory incomplete'): worker._verify_inputs(root,parent,record)
                record['resources']=rows
                values['reviewed_ms_materialization_plan_sha256']='0'*64
                with self.assertRaises(ClaimError): worker._verify_inputs(root,parent,record)

    def test_requires_admission_and_capacity(self):
        with self.assertRaises(ClaimError): worker._verify_inputs(Path('/tmp'),Path('/'),{'inputs':{}})
        with self.assertRaises(ClaimError): worker._verify_inputs(Path('/tmp'),Path('/'),{'inputs':{'reviewed_ms_request':'ms-ei-reviewed-v1','receipt_child_workspace':True},'budget':{'reserve_bytes':1,'required_free_bytes':2}})
