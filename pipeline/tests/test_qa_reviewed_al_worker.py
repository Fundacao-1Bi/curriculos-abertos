import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import qa_reviewed_al_worker as worker
from receipt_claim import ClaimError


class ReviewedAlWorkerTests(unittest.TestCase):
    def test_hash_rejects_fifo_symlink_and_concurrent_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); path=root/'input'; path.write_bytes(b'original')
            fifo=root/'fifo'; os.mkfifo(fifo)
            with self.assertRaises(ClaimError): worker._sha(fifo)
            link=root/'link'; link.symlink_to(path)
            with self.assertRaises(OSError): worker._sha(link)
            real_read=os.read; replaced=False
            def replace_after_read(fd, count):
                nonlocal replaced
                data=real_read(fd,count)
                if data and not replaced:
                    replacement=root/'replacement'; replacement.write_bytes(b'changed!'); os.replace(replacement,path); replaced=True
                return data
            with patch.object(worker.os,'read',side_effect=replace_after_read):
                with self.assertRaisesRegex(ClaimError,'changed during read'): worker._sha(path)
            self.assertEqual(path.read_bytes(),b'changed!')

    def test_manifest_parser_uses_verified_bytes_without_reopening_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve(); path=root/'manifest.json'; path.write_text('{"version":"reviewed"}')
            original=path.read_bytes(); digest=hashlib.sha256(original).hexdigest()
            real=worker._read_verified
            def replace_after_verified(*args):
                result=real(*args); path.write_text('{"version":"changed"}'); return result
            with patch.object(worker,'_read_verified',side_effect=replace_after_verified):
                self.assertEqual(worker._authenticated_manifest(root,'manifest.json',digest),{'version':'reviewed'})
            with self.assertRaises(ClaimError): worker._authenticated_manifest(root,'manifest.json',digest)

    def test_inventory_requires_fixed_source_and_every_manifest_part(self):
        digest='a'*64
        base={'schema_path':'data/schema.json','schema_sha256':digest,'parts':[{'path':'data/part.json','sha256':digest}]}
        inventory=worker._expected_inventory(base,{'localmod.py'})
        for name,expected in worker._PINS.values(): self.assertEqual(inventory[name],expected)
        self.assertEqual(inventory['data/part.json'],digest)
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'parts':[{'path':'../escape','sha256':digest}]},{'localmod.py'})
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'parts':[{'path':worker._PINS['pdf'][0],'sha256':digest}]},{'localmod.py'})
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'parts':[{'path':'pipeline/localmod.py','sha256':digest}]},{'localmod.py'})
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'schema_path':'pipeline/localmod.py'},{'localmod.py'})
        # A matching digest must not make two logically distinct controls the
        # same file: doing so would silently shrink the authenticated set.
        pdf_name,pdf_digest=worker._PINS['pdf']
        with self.assertRaisesRegex(ClaimError,'schema collides'):
            worker._expected_inventory({**base,'schema_path':pdf_name,'schema_sha256':pdf_digest},{'localmod.py'})
        with patch.object(worker,'_PINS',{'base':('data/same',digest),'pdf':('data/same',digest)}):
            with self.assertRaisesRegex(ClaimError,'duplicate authenticated control'):
                worker._expected_inventory(base,{'localmod.py'})
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'parts':[base['parts'][0],base['parts'][0]]},{'localmod.py'})
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'parts':[{'path':'data/schema.json','sha256':digest}]},{'localmod.py'})
        with self.assertRaises(ClaimError): worker._expected_inventory({**base,'parts':[{'path':'data\\part.json','sha256':digest}]},{'localmod.py'})
        for invalid in ('../localmod.py','sub/localmod.py','sub\\localmod.py','localmod.txt'):
            with self.subTest(name=invalid),self.assertRaises(ClaimError): worker._expected_inventory(base,{invalid})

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
            values={'reviewed_al_request':'al-ei-reviewed-v1','receipt_child_workspace':True,
                    'reviewed_al_created_at':'2026-11-05T01:00:00.000Z','reviewed_al_pipeline_sha256':code,
                    'reviewed_al_runtime_identity':json.dumps(runtime,sort_keys=True,separators=(',',':')),
                    'reviewed_al_materialization_plan_sha256':planhash,
                    'reviewed_al_base_path':'data/item.json','reviewed_al_base_sha256':digest,
                    'reviewed_al_delta_path':'data/item.json','reviewed_al_delta_sha256':digest,
                    'reviewed_al_pdf_path':'data/item.json','reviewed_al_pdf_sha256':digest}
            rows=[{'kind':'reviewed-input-file','path':str(docs/'item.json'),'owned':True,'disposition':'retain','status':'retained',
                   'metadata':{'source':'data/item.json','sha256':digest,'bytes':2}},
                  {'kind':'reviewed-input-file','path':str(pipeline/'localmod.py'),'owned':True,'disposition':'retain','status':'retained',
                   'metadata':{'source':'pipeline/localmod.py','sha256':code_digest,'bytes':5}}]
            record={'kind':'reviewed-al','inputs':values,'resources':rows,'budget':{'reserve_bytes':20*1024**3,'required_free_bytes':24*1024**3}}
            with patch.object(worker,'_PINS',{k:('data/item.json',digest) for k in ('base','delta','pdf')}),patch.object(worker,'_expected_inventory',return_value={'data/item.json':digest,'pipeline/localmod.py':None}),patch.object(worker,'runtime_identity',return_value=runtime),patch.object(sys,'path',[str(pipeline)]):
                self.assertEqual(worker._verify_inputs(root,parent,record),values['reviewed_al_created_at'])
                (docs/'item.json').write_text('tampered')
                with self.assertRaises(ClaimError): worker._verify_inputs(root,parent,record)
                (docs/'item.json').write_text('{}')
                record['resources']=rows[:1]
                values['reviewed_al_materialization_plan_sha256']=hashlib.sha256(json.dumps(plan[:1],separators=(',',':')).encode()).hexdigest()
                with self.assertRaisesRegex(ClaimError,'inventory incomplete'): worker._verify_inputs(root,parent,record)
                record['resources']=rows
                values['reviewed_al_materialization_plan_sha256']='0'*64
                with self.assertRaises(ClaimError): worker._verify_inputs(root,parent,record)

    def test_requires_admission_and_capacity(self):
        with self.assertRaises(ClaimError): worker._verify_inputs(Path('/tmp'),Path('/'),{'inputs':{}})
        with self.assertRaises(ClaimError): worker._verify_inputs(Path('/tmp'),Path('/'),{'kind':'reviewed-al','inputs':{'reviewed_al_request':'al-ei-reviewed-v1','receipt_child_workspace':True},'budget':{'reserve_bytes':1,'required_free_bytes':2}})

    def test_exact_inventory_refuses_omitted_pdf_even_when_plan_hash_is_rewritten(self):
        with tempfile.TemporaryDirectory() as directory:
            parent=Path(directory).resolve(); root=parent/'child'; root.mkdir()
            pipeline=root/'pipeline'; pipeline.mkdir(); (parent/'pipeline').mkdir()
            (pipeline/'localmod.py').write_text('pass\n'); (parent/'pipeline/localmod.py').write_text('pass\n')
            code_hash=worker._pipeline_hash(pipeline); code_bytes=(pipeline/'localmod.py').read_bytes()
            schema=b'{}'; part=b'part'; pdf=b'pdf'
            names={'schema':('data/schema.json',schema),'part':('data/part.gz',part),'pdf':('data/source.pdf',pdf),
                   'draft':('data/draft.json',b'draft')}
            digest=lambda data:hashlib.sha256(data).hexdigest()
            base={'schema_path':names['schema'][0],'schema_sha256':digest(schema),
                  'parts':[{'path':names['part'][0],'sha256':digest(part)}]}
            base_bytes=json.dumps(base,separators=(',',':')).encode(); names['base']=('data/base.json',base_bytes)
            for path,data in names.values():
                file=root/path;file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(data)
            pins={key:(names[key][0],digest(names[key][1])) for key in ('base','pdf','draft')}
            entries=[{'path':path,'sha256':digest(data),'bytes':len(data)} for path,data in names.values()]
            entries.append({'path':'pipeline/localmod.py','sha256':digest(code_bytes),'bytes':len(code_bytes)})
            entries.sort(key=lambda x:x['path'])
            rows=[{'kind':'reviewed-input-file','path':str(root/entry['path']),'owned':True,'disposition':'retain','status':'retained',
                   'metadata':{'source':entry['path'],'sha256':entry['sha256'],'bytes':entry['bytes']}} for entry in entries]
            planhash=lambda entries:digest(json.dumps(entries,separators=(',',':')).encode())
            runtime={'purelib':'/tmp','platlib':'/tmp'}
            values={'reviewed_al_request':'al-ei-reviewed-v1','receipt_child_workspace':True,
                    'reviewed_al_created_at':'2026-11-05T01:00:00.000Z','reviewed_al_pipeline_sha256':code_hash,
                    'reviewed_al_runtime_identity':json.dumps(runtime,sort_keys=True,separators=(',',':')),
                    'reviewed_al_materialization_plan_sha256':planhash(entries)}
            for key,(name,sha) in pins.items(): values.update({f'reviewed_al_{key}_path':name,f'reviewed_al_{key}_sha256':sha})
            record={'kind':'reviewed-al','inputs':values,'resources':rows,'budget':{'reserve_bytes':20*1024**3,'required_free_bytes':24*1024**3}}
            with patch.object(worker,'_PINS',pins),patch.object(worker,'runtime_identity',return_value=runtime),patch.object(sys,'path',[str(pipeline)]):
                self.assertEqual(worker._verify_inputs(root,parent,record),values['reviewed_al_created_at'])
                for omitted in ('pdf','draft'):
                    with self.subTest(omitted=omitted):
                        remaining=[entry for entry in entries if entry['path']!=names[omitted][0]]
                        record['resources']=[row for row in rows if row['metadata']['source']!=names[omitted][0]]
                        # A matching rewritten plan is insufficient: the source
                        # controls must all remain in the actual inventory.
                        values['reviewed_al_materialization_plan_sha256']=planhash(remaining)
                        with self.assertRaisesRegex(ClaimError,'inventory incomplete'): worker._verify_inputs(root,parent,record)
