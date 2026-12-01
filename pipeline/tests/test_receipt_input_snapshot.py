import json
import tempfile
import unittest
from pathlib import Path

from receipt_input_snapshot import capture, verify


class ReceiptInputSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        def put(name, value):
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(value if isinstance(value, str) else json.dumps(value))
        self.put = put
        put('data/manifests/sources.json', {'sources': [{'id': 'to', 'uncoded_items_path': 'data/manifests/adapter.json'}]})
        put('data/manifests/adapter.json', {'items': []})
        put('data/schema/1.json', '{}')
        put('data/bundles/part.gz', 'part')
        put('data/bundles/base.json', {'schema_version': '1', 'sources': [{'id': 'br', 'uf': 'BR'}], 'parts': [{'path': 'data/bundles/part.gz'}]})
        put('data/bundles/base.json.sha256', 'checksum')
        self.runtime = {'python': 'test'}

    def tearDown(self): self.tmp.cleanup()

    def snap(self):
        return capture(self.root, 'to', 'data/bundles/base.json', 'data/schema/1.json', self.runtime)

    def test_pins_dependencies_and_absent_reconciliation(self):
        snapshot = self.snap()
        self.assertIsNone(snapshot['files']['data/manifests/reconciliation/to.json'])
        verify(self.root, snapshot, self.runtime)
        self.put('data/manifests/reconciliation/to.json', '{}')
        with self.assertRaises(ValueError): verify(self.root, snapshot, self.runtime)

    def test_rejects_changed_part_or_runtime(self):
        snapshot = self.snap()
        with self.assertRaises(ValueError): verify(self.root, snapshot, {'python': 'other'})
        self.put('data/bundles/part.gz', 'changed')
        with self.assertRaises(ValueError): verify(self.root, snapshot, self.runtime)

    def test_rejects_changed_base_checksum_or_historical_schema(self):
        snapshot = self.snap()
        self.put('data/bundles/base.json.sha256', 'changed')
        with self.assertRaises(ValueError): verify(self.root, snapshot, self.runtime)
        self.put('data/bundles/base.json.sha256', 'checksum')
        self.put('data/schema/1.json', '{\"changed\": true}')
        with self.assertRaises(ValueError): verify(self.root, snapshot, self.runtime)

    def test_base_schema_is_pinned_when_distinct_from_output_schema(self):
        self.put('data/schema/current.json', '{}')
        snapshot = capture(self.root, 'to', 'data/bundles/base.json', 'data/schema/current.json', self.runtime)
        self.assertIn('data/schema/1.json', snapshot['files'])
        self.assertIn('data/schema/current.json', snapshot['files'])
        self.put('data/schema/1.json', '{\"changed\": true}')
        with self.assertRaises(ValueError): verify(self.root, snapshot, self.runtime)

    def test_position_review_and_ocr_sidecars_are_bound(self):
        self.put('data/manifests/sources.json', {'sources': [{'id': 'to',
                 'uncoded_items_path': 'data/manifests/adapter.json',
                 'position_review_path': 'data/review.json',
                 'stage_component_inventory_evidence': [{'evidence_source': 'data/census.json'}]}]})
        self.put('data/review.json', {'review': 'original'})
        self.put('data/census.json', {'census': 'original'})
        self.put('data/manifests/adapter.json', {'items': [{'evidence': [
            {'ocr_reference_path': 'data/adapter-proof.json'}]}]})
        self.put('data/adapter-proof.json', {'text': 'adapter'})
        self.put('data/cache.json', {'items': [{'evidence': [
            {'ocr_reference_path': 'data/missing-proof.json'}]}]})
        snapshot = capture(self.root, 'to', 'data/bundles/base.json',
                           'data/schema/1.json', self.runtime, 'data/cache.json')
        self.assertIsNone(snapshot['files']['data/missing-proof.json'])
        verify(self.root, snapshot, self.runtime)
        self.put('data/review.json', {'review': 'changed'})
        with self.assertRaises(ValueError): verify(self.root, snapshot, self.runtime)
        self.put('data/review.json', {'review': 'original'})
        self.put('data/census.json', {'census': 'changed'})
        with self.assertRaises(ValueError): verify(self.root, snapshot, self.runtime)
        self.put('data/census.json', {'census': 'original'})
        self.put('data/adapter-proof.json', {'text': 'changed'})
        with self.assertRaises(ValueError): verify(self.root, snapshot, self.runtime)
        self.put('data/adapter-proof.json', {'text': 'adapter'})
        self.put('data/missing-proof.json', {'text': 'new'})
        with self.assertRaises(ValueError): verify(self.root, snapshot, self.runtime)

    def test_rejects_added_manifest_and_unsafe_paths(self):
        snapshot = self.snap()
        self.put('data/manifests/new.json', {'sources': []})
        with self.assertRaises(ValueError): verify(self.root, snapshot, self.runtime)
        with self.assertRaises(ValueError): capture(self.root, '../to', 'data/bundles/base.json', 'data/schema/1.json', self.runtime)


if __name__ == '__main__': unittest.main()
