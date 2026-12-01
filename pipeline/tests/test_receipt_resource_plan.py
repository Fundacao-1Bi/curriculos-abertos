"""Tests for pure allocation planning; these do not prove lease or writer safety."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import distribution
from receipt_resource_plan import plan_receipt_resources


class ReceiptResourcePlanTests(unittest.TestCase):
    def setUp(self):
        self.metadata = {'publication_kind': 'source_update_receipt', 'target_source_ids': ['target'],
                         'created_at': 'initial', 'base_publication': 'base'}
        self.items = [{'id': 'i1', 'source_id': 'target', 'text': 'á'},
                      {'id': 'i2', 'source_id': 'br', 'text': 'nacional'},
                      {'id': 'i3', 'source_id': 'target', 'text': 'fim'}]
        self.relations = [{'id': 'kept', 'members': [{'item_id': 'i1'}, {'item_id': 'i2'}]},
                          {'id': 'discarded', 'members': [{'item_id': 'i2'}]}]

    def test_identity_paths_and_chunks_match_current_writer(self):
        with patch.object(distribution, 'MAX_RECORDS', 2), patch.object(distribution, 'MAX_DECODED', 10**7):
            plan = plan_receipt_resources(self.metadata, self.items, self.relations)
            scoped = distribution.scoped_receipt_relations(self.relations, self.items, {'target'})
            expected, _ = distribution.identity({k:v for k,v in self.metadata.items() if k not in ('id','created_at')}, self.items, scoped)
            self.assertEqual(plan['publication'], expected)
            self.assertEqual(plan['relation_count'], 1)
            self.assertEqual([x['records'] for x in plan['shards']], [2, 1, 1])
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                parts = distribution.write_parts(root, expected, 'items', self.items)
                parts += distribution.write_parts(root, expected, 'relations', scoped)
                self.assertEqual([p['path'] for p in parts], [p['path'] for p in plan['shards']])
                self.assertEqual([p['decoded_bytes'] for p in parts], [p['decoded_bytes'] for p in plan['shards']])
                for part in plan['shards']:
                    self.assertTrue((root / part['path']).is_file())
                    self.assertTrue((root / part['checksum_path']).is_file())
                    self.assertFalse((root / part['temporary_path']).exists())

    def test_identity_uses_content_and_ignores_only_created_at_and_old_id(self):
        initial = plan_receipt_resources(self.metadata, self.items, self.relations)
        copy_metadata = {**self.metadata, 'created_at': 'later'}
        updated = plan_receipt_resources(copy_metadata, self.items, self.relations)
        self.assertEqual(initial['publication'], updated['publication'])
        self.assertNotEqual(initial['metadata_sha256'], updated['metadata_sha256'])
        with self.assertRaises(ValueError):
            plan_receipt_resources({**self.metadata, 'id':'ignored'}, self.items, self.relations)
        changed = copy.deepcopy(self.items); changed[0]['text'] = 'mudou'
        self.assertNotEqual(initial['publication'], plan_receipt_resources(self.metadata, changed, self.relations)['publication'])
        self.assertNotEqual(initial['publication'], plan_receipt_resources({**self.metadata, 'base_publication':'other'}, self.items, self.relations)['publication'])

    def test_invalid_scope_and_unstable_iterators_are_rejected(self):
        for targets in ([], ['target', 'target'], [None], 'target'):
            with self.assertRaises(ValueError):
                plan_receipt_resources({**self.metadata, 'target_source_ids':targets}, self.items, self.relations)
        with self.assertRaises(ValueError):
            plan_receipt_resources({**self.metadata, 'publication_kind':'global'}, self.items, self.relations)
        with self.assertRaises(TypeError):
            plan_receipt_resources(self.metadata, iter(self.items), self.relations)

    def test_missing_relation_members_and_duplicate_id_rejected_before_scoping(self):
        bad=copy.deepcopy(self.relations)
        bad.append({'id':'unknown','members':[{'item_id':'missing'}]})
        with self.assertRaises(ValueError):plan_receipt_resources(self.metadata,self.items,bad)
        with self.assertRaises(ValueError):plan_receipt_resources(self.metadata,self.items+[self.items[0]],self.relations)
        with self.assertRaises(ValueError):plan_receipt_resources(self.metadata,self.items,self.relations+[self.relations[0]])

    def test_decoded_size_boundary_and_oversized_record(self):
        size = len(distribution.canonical(self.items[0])) + 1
        with patch.object(distribution, 'MAX_DECODED', size + 1):
            plan = plan_receipt_resources(self.metadata, self.items, [])
            self.assertEqual(len(plan['shards']), 3)
        with self.assertRaises(ValueError):
            plan_receipt_resources(self.metadata, [{'id':'x', 'source_id':'target', 'text':'x'*(8*1024*1024)}], [])


if __name__ == '__main__':
    unittest.main()
