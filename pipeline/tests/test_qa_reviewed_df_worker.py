import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import qa_reviewed_df_worker as worker
from receipt_claim import ClaimError


class ReviewedDfWorkerTests(unittest.TestCase):
    def test_hash_rejects_fifo_symlink_and_over_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); plain = root / 'file'; plain.write_bytes(b'1234')
            self.assertEqual(worker._sha(plain, limit=4), hashlib.sha256(b'1234').hexdigest())
            with self.assertRaises(ClaimError): worker._sha(plain, limit=3)
            fifo = root / 'fifo'; os.mkfifo(fifo)
            with self.assertRaises(ClaimError): worker._sha(fifo)
            link = root / 'link'; link.symlink_to(plain)
            with self.assertRaises(OSError): worker._sha(link)

    def test_authenticated_manifest_parses_the_verified_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve();path=root/'base.json';original=b'{"parts": []}'
            path.write_bytes(original);digest=hashlib.sha256(original).hexdigest()
            real=worker._read_verified
            def read_then_replace(*args):
                data=real(*args);path.write_bytes(b'{"parts": ["tampered"]}');return data
            with patch.object(worker,'_read_verified',side_effect=read_then_replace):
                self.assertEqual(worker._authenticated_manifest(root,'base.json',digest),{'parts':[]})
            with self.assertRaises(ClaimError): worker._authenticated_manifest(root,'base.json',digest)

    def test_inventory_requires_fixed_source_and_every_manifest_part(self):
        digest='a'*64
        base={'schema_path':'data/schema.json','schema_sha256':digest,'parts':[{'path':'data/part.json','sha256':digest}]}
        inventory=worker._expected_inventory(base,{'localmod.py'})
        for name,expected in worker._PINS.values(): self.assertEqual(inventory[name],expected)
        self.assertEqual(inventory['data/part.json'],digest)
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'parts':[{'path':'../escape','sha256':digest}]},{'localmod.py'})
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'parts':[{'path':worker._PINS['pdf'][0],'sha256':digest}]},{'localmod.py'})
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'parts':[{'path':'pipeline/localmod.py','sha256':digest}]},{'localmod.py'})
        with self.assertRaises(ClaimError): worker._expected_inventory(base,{'../localmod.py'})
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'parts':[{'path':'data/part.json','sha256':digest},{'path':'data/part.json','sha256':digest}]},{'localmod.py'})
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'parts':[{'path':'data/schema.json','sha256':digest}]},{'localmod.py'})
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'parts':[{'path':'data\\part.json','sha256':digest}]},{'localmod.py'})
        with self.assertRaises(ClaimError):
            worker._expected_inventory({**base,'schema_path':worker._PINS['pdf'][0],'schema_sha256':worker._PINS['pdf'][1]},{'localmod.py'})
        with patch.object(worker,'_PINS',{'one':('data/pin.json',digest),'two':('data/pin.json',digest)}):
            with self.assertRaises(ClaimError): worker._expected_inventory(base,{'localmod.py'})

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
            values={'reviewed_df_request':'df-ei-reviewed-v1','receipt_child_workspace':True,
                    'reviewed_df_created_at':'2026-11-05T01:00:00.000Z','reviewed_df_pipeline_sha256':code,
                    'reviewed_df_runtime_identity':json.dumps(runtime,sort_keys=True,separators=(',',':')),
                    'reviewed_df_materialization_plan_sha256':planhash,
                    'reviewed_df_base_path':'data/item.json','reviewed_df_base_sha256':digest,
                    'reviewed_df_delta_path':'data/item.json','reviewed_df_delta_sha256':digest,
                    'reviewed_df_pdf_path':'data/item.json','reviewed_df_pdf_sha256':digest}
            rows=[{'kind':'reviewed-input-file','path':str(docs/'item.json'),'owned':True,'disposition':'retain','status':'retained',
                   'metadata':{'source':'data/item.json','sha256':digest,'bytes':2}},
                  {'kind':'reviewed-input-file','path':str(pipeline/'localmod.py'),'owned':True,'disposition':'retain','status':'retained',
                   'metadata':{'source':'pipeline/localmod.py','sha256':code_digest,'bytes':5}}]
            record={'kind':'reviewed-df','inputs':values,'resources':rows,'budget':{'reserve_bytes':20*1024**3,'required_free_bytes':24*1024**3}}
            with patch.object(worker,'_PINS',{k:('data/item.json',digest) for k in ('base','delta','pdf')}),patch.object(worker,'_expected_inventory',return_value={'data/item.json':digest,'pipeline/localmod.py':None}),patch.object(worker,'runtime_identity',return_value=runtime),patch.object(sys,'path',[str(pipeline)]):
                self.assertEqual(worker._verify_inputs(root,parent,record),values['reviewed_df_created_at'])
                (docs/'item.json').write_text('tampered')
                with self.assertRaises(ClaimError): worker._verify_inputs(root,parent,record)
                (docs/'item.json').write_text('{}')
                record['resources']=rows[:1]
                values['reviewed_df_materialization_plan_sha256']=hashlib.sha256(json.dumps(plan[:1],separators=(',',':')).encode()).hexdigest()
                with self.assertRaisesRegex(ClaimError,'inventory incomplete'): worker._verify_inputs(root,parent,record)
                record['resources']=rows
                values['reviewed_df_materialization_plan_sha256']='0'*64
                with self.assertRaises(ClaimError): worker._verify_inputs(root,parent,record)

    def test_requires_admission_and_capacity(self):
        with self.assertRaises(ClaimError): worker._verify_inputs(Path('/tmp'),Path('/'),{'inputs':{}})
        with self.assertRaises(ClaimError): worker._verify_inputs(Path('/tmp'),Path('/'),{'kind':'reviewed-df','inputs':{'reviewed_df_request':'df-ei-reviewed-v1','receipt_child_workspace':True},'budget':{'reserve_bytes':1,'required_free_bytes':2}})

    def test_exact_inventory_refuses_omitted_pdf_even_when_plan_hash_is_rewritten(self):
        with tempfile.TemporaryDirectory() as directory:
            parent=Path(directory).resolve(); root=parent/'child'; root.mkdir()
            pipeline=root/'pipeline'; pipeline.mkdir(); (parent/'pipeline').mkdir()
            (pipeline/'localmod.py').write_text('pass\n'); (parent/'pipeline/localmod.py').write_text('pass\n')
            code_hash=worker._pipeline_hash(pipeline); code_bytes=(pipeline/'localmod.py').read_bytes()
            schema=b'{}'; part=b'part'; pdf=b'pdf'
            names={'schema':('data/schema.json',schema),'part':('data/part.gz',part),'pdf':('data/source.pdf',pdf),
                   'adapter':('data/adapter.json',b'adapter'),'patch':('data/patch.json',b'patch'),
                   'collision':('data/collision.json',b'collision'),'review':('data/review.json',b'review'),
                   'proposal':('data/proposal.json',b'proposal')}
            digest=lambda data:hashlib.sha256(data).hexdigest()
            base={'schema_path':names['schema'][0],'schema_sha256':digest(schema),
                  'parts':[{'path':names['part'][0],'sha256':digest(part)}]}
            base_bytes=json.dumps(base,separators=(',',':')).encode(); names['base']=('data/base.json',base_bytes)
            for path,data in names.values():
                file=root/path;file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(data)
            pins={key:(names[key][0],digest(names[key][1])) for key in ('base','pdf','adapter','patch','collision','review','proposal')}
            entries=[{'path':path,'sha256':digest(data),'bytes':len(data)} for path,data in names.values()]
            entries.append({'path':'pipeline/localmod.py','sha256':digest(code_bytes),'bytes':len(code_bytes)})
            entries.sort(key=lambda x:x['path'])
            rows=[{'kind':'reviewed-input-file','path':str(root/entry['path']),'owned':True,'disposition':'retain','status':'retained',
                   'metadata':{'source':entry['path'],'sha256':entry['sha256'],'bytes':entry['bytes']}} for entry in entries]
            planhash=lambda entries:digest(json.dumps(entries,separators=(',',':')).encode())
            runtime={'purelib':'/tmp','platlib':'/tmp'}
            values={'reviewed_df_request':'df-ei-reviewed-v1','receipt_child_workspace':True,
                    'reviewed_df_created_at':'2026-11-05T01:00:00.000Z','reviewed_df_pipeline_sha256':code_hash,
                    'reviewed_df_runtime_identity':json.dumps(runtime,sort_keys=True,separators=(',',':')),
                    'reviewed_df_materialization_plan_sha256':planhash(entries)}
            for key,(name,sha) in pins.items(): values.update({f'reviewed_df_{key}_path':name,f'reviewed_df_{key}_sha256':sha})
            record={'kind':'reviewed-df','inputs':values,'resources':rows,'budget':{'reserve_bytes':20*1024**3,'required_free_bytes':24*1024**3}}
            with patch.object(worker,'_PINS',pins),patch.object(worker,'runtime_identity',return_value=runtime),patch.object(sys,'path',[str(pipeline)]):
                self.assertEqual(worker._verify_inputs(root,parent,record),values['reviewed_df_created_at'])
                for omitted in ('pdf','adapter','patch','collision','review','proposal'):
                    with self.subTest(omitted=omitted):
                        remaining=[entry for entry in entries if entry['path']!=names[omitted][0]]
                        record['resources']=[row for row in rows if row['metadata']['source']!=names[omitted][0]]
                        # A matching rewritten plan is insufficient: the source
                        # controls must all remain in the actual inventory.
                        values['reviewed_df_materialization_plan_sha256']=planhash(remaining)
                        with self.assertRaisesRegex(ClaimError,'inventory incomplete'): worker._verify_inputs(root,parent,record)
