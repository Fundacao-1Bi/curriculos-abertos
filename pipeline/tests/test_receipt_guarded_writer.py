"""Isolated writer/claim contract tests; no runtime QA or real corpus."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import distribution
from receipt_guarded_writer import write_claimed_receipt
from receipt_resource_plan import plan_receipt_resources
from receipt_producer_fingerprint import guarded_producer_fingerprint
PROJECT=Path(__file__).resolve().parents[2]


class RecordingClaim:
    def __init__(self, plan, on_create=None):
        self.plan=plan; self.root=PROJECT; self.files={}; self.committed=False; self.on_create=on_create
    def create(self, path, data):
        if path in self.files: raise FileExistsError(path)
        self.files[path]=data
        if self.on_create: self.on_create(path)
    def commit_manifest(self):
        self.committed=True
        self.files[self.plan['manifest_path']]=self.files[self.plan['manifest_temporary_path']]


class ReceiptGuardedWriterTest(unittest.TestCase):
    def setUp(self):
        self.metadata={'publication_kind':'source_update_receipt', 'target_source_ids':['target'],
                       'created_at':'fixed', 'base_publication':'base', 'sources':[{'id':'target'}],
                       'schema_version':'1.1.0','schema_path':'data/schema/1.1.0.json',
                       'guarded_receipt_producer':guarded_producer_fingerprint(PROJECT/'data/schema/1.1.0.json')}
        self.items=[{'id':'a','source_id':'target','text':'á'}, {'id':'b','source_id':'br','text':'contexto'},
                    {'id':'c','source_id':'target','text':'fim'}]
        self.relations=[{'id':'keep','members':[{'item_id':'a'},{'item_id':'b'}]},
                        {'id':'discard','members':[{'item_id':'b'}]}]

    def test_artifacts_equal_existing_writer_serialization(self):
        with patch.object(distribution,'MAX_RECORDS',2):
            plan=plan_receipt_resources(self.metadata,self.items,self.relations)
            claim=RecordingClaim(plan)
            manifest,digest=write_claimed_receipt(claim,self.metadata,self.items,self.relations)
            self.assertTrue(claim.committed)
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory)
                scoped=distribution.scoped_receipt_relations(self.relations,self.items,{'target'})
                parts=distribution.write_parts(root,plan['publication'],'items',self.items)
                parts+=distribution.write_parts(root,plan['publication'],'relations',scoped)
                self.assertEqual(manifest['parts'],parts)
                for part in parts:
                    self.assertEqual(claim.files[part['path']],(root/part['path']).read_bytes())
                    self.assertEqual(claim.files[part['path']+'.sha256'],(root/(part['path']+'.sha256')).read_bytes())
            self.assertEqual(json.loads(claim.files[plan['manifest_path']]),manifest)
            self.assertIn(digest.encode(),claim.files[plan['manifest_checksum_path']])
            self.assertEqual(manifest['relation_count'],1)

    def test_mismatched_plan_or_changed_input_never_commits(self):
        plan=plan_receipt_resources(self.metadata,self.items,self.relations)
        changed=copy.deepcopy(self.items); changed[0]['text']='wrong'
        claim=RecordingClaim(plan)
        with self.assertRaises(ValueError):write_claimed_receipt(claim,self.metadata,changed,self.relations)
        self.assertFalse(claim.files)
        def mutate(_): self.items[0]['text']='ç'  # equal encoded length, different content
        claim=RecordingClaim(plan,mutate)
        with self.assertRaises(ValueError):write_claimed_receipt(claim,self.metadata,self.items,self.relations)
        self.assertFalse(claim.committed)
        self.assertNotIn(plan['manifest_path'],claim.files)

    def test_producer_fingerprint_is_required_and_pinned(self):
        bad=copy.deepcopy(self.metadata)
        bad['guarded_receipt_producer']['sha256']='0'*64
        claim=RecordingClaim(plan_receipt_resources(bad,self.items,self.relations))
        with self.assertRaisesRegex(ValueError,'fingerprint'):
            write_claimed_receipt(claim,bad,self.items,self.relations)
        self.assertFalse(claim.files)
        with patch('receipt_producer_fingerprint._code_hashes',return_value={'pipeline/changed.py':'0'*64}):
            with self.assertRaisesRegex(RuntimeError,'changed after loading'):
                guarded_producer_fingerprint(PROJECT/'data/schema/1.1.0.json')

    def test_write_failure_does_not_attempt_manifest_commit(self):
        plan=plan_receipt_resources(self.metadata,self.items,self.relations)
        def crash(_): raise OSError('synthetic interruption')
        claim=RecordingClaim(plan,crash)
        with self.assertRaises(OSError):write_claimed_receipt(claim,self.metadata,self.items,self.relations)
        self.assertFalse(claim.committed)


if __name__=='__main__':unittest.main()
