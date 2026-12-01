import gzip
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mt_ei_authenticated_base as reader
from mt_ei_authenticated_base import collect_verified_base, prepare_pinned_parts
from mt_ei_receipt_parts import SOURCE
from pipeline.tests import test_mt_ei_receipt_parts as parts_fixture


def sha(b): return hashlib.sha256(b).hexdigest()


class VerifiedBaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.items = [
            {'id': 'mt1', 'source_id': SOURCE, 'uf': 'MT'},
            {'id': 'br1', 'source_id': 'br-bncc-2018', 'uf': 'BR'},
            {'id': 'other', 'source_id': 'another', 'uf': 'SP'},
        ]
        self.relations = [
            {'id': 'r1', 'members': [{'item_id': 'mt1'}, {'item_id': 'br1'}], 'evidence': []},
            {'id': 'r2', 'members': [{'item_id': 'other'}], 'evidence': [{'source_id': SOURCE}]},
            {'id': 'r3', 'members': [{'item_id': 'other'}], 'evidence': []},
        ]
        self.write_bundle()

    def tearDown(self): self.tmp.cleanup()

    def write_bundle(self):
        parts = []
        for kind, rows in [('items', self.items), ('relations', self.relations)]:
            decoded = b''.join(json.dumps(row).encode() + b'\n' for row in rows)
            compressed = gzip.compress(decoded, mtime=0)
            path = self.root / (kind + '.gz')
            path.write_bytes(compressed)
            parts.append({'kind': kind, 'path': path.name, 'sha256': sha(compressed), 'bytes': len(compressed),
                          'decoded_sha256': sha(decoded), 'decoded_bytes': len(decoded), 'records': len(rows)})
        self.manifest = {'format': 'curriculos-abertos/sharded-v1', 'id': 'candidate',
                         'sources': [{'id': SOURCE, 'uf': 'MT'}, {'id': 'br-bncc-2018', 'uf': 'BR'}],
                         'item_count': len(self.items), 'relation_count': len(self.relations), 'parts': parts}
        self.write_manifest()

    def write_manifest(self):
        raw = json.dumps(self.manifest).encode()
        (self.root / 'manifest.json').write_bytes(raw)
        self.pin = sha(raw)

    def collect(self): return collect_verified_base(self.root, 'manifest.json', self.pin, 'candidate')

    def test_collects_entire_national_context_and_target_evidence_relations(self):
        result = self.collect()
        self.assertEqual([x['id'] for x in result['local']], ['mt1'])
        self.assertEqual([x['id'] for x in result['national']], ['br1'])
        self.assertEqual([x['id'] for x in result['relations']], ['r1', 'r2'])
        self.assertEqual(result['national_sources'], ['br-bncc-2018'])

    def test_generalized_target_collects_pe_and_complete_global_identity_set(self):
        self.items[0] = {'id': 'pe1', 'source_id': 'pe-curriculo-ei', 'uf': 'PE'}
        self.relations[0]['members'][0]['item_id'] = 'pe1'
        self.relations[1]['evidence'][0]['source_id'] = 'pe-curriculo-ei'
        self.write_bundle()
        self.manifest['sources'][0] = {'id': 'pe-curriculo-ei', 'uf': 'PE'}
        self.write_manifest()
        result = collect_verified_base(self.root, 'manifest.json', self.pin, 'candidate',
                                       target_source='pe-curriculo-ei', target_uf='PE')
        self.assertEqual([i['id'] for i in result['local']], ['pe1'])
        self.assertEqual([r['id'] for r in result['relations']], ['r1', 'r2'])
        self.assertEqual(result['all_item_ids'], {'pe1', 'br1', 'other'})
        with self.assertRaisesRegex(ValueError, 'target or national'):
            collect_verified_base(self.root, 'manifest.json', self.pin, 'candidate',
                                  target_source='pe-curriculo-ei', target_uf='MT')

    def test_manifest_and_compressed_or_decoded_changes_rejected(self):
        (self.root / 'items.gz').write_bytes(b'changed')
        with self.assertRaises(ValueError): self.collect()
        self.write_bundle()
        self.manifest['parts'][0]['decoded_sha256'] = '0' * 64
        self.write_manifest()
        with self.assertRaises(ValueError): self.collect()
        self.write_bundle()
        self.pin = '0' * 64
        with self.assertRaises(ValueError): self.collect()

    def test_duplicate_ids_and_missing_national_context_rejected(self):
        self.items.append(dict(self.items[0]))
        self.write_bundle()
        with self.assertRaises(ValueError): self.collect()
        self.items = [self.items[0]]
        self.write_bundle()
        with self.assertRaises(ValueError): self.collect()

    def test_decoded_length_and_duplicate_part_are_rejected(self):
        self.manifest['parts'][0]['decoded_bytes'] -= 1
        self.write_manifest()
        with self.assertRaises(ValueError): self.collect()
        self.write_bundle()
        self.manifest['parts'].append(dict(self.manifest['parts'][0]))
        self.write_manifest()
        with self.assertRaises(ValueError): self.collect()

    def test_aggregate_budgets_are_enforced_before_shards(self):
        self.manifest['item_count'] = 300001
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'record budget'): self.collect()
        self.write_bundle()
        self.manifest['parts'][0]['decoded_bytes'] = 2 * 1024**3 + 1
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'decoded budget'): self.collect()
        self.write_bundle()
        self.manifest['item_count'] = 1
        self.write_manifest()
        with self.assertRaises(ValueError): self.collect()

    def test_selected_bytes_and_identity_length_are_bounded(self):
        with patch.object(reader, '_MAX_SELECTED_BYTES', 1):
            with self.assertRaisesRegex(ValueError, 'selected bytes'): self.collect()
        self.items[0]['id'] = 'x' * 513
        self.write_bundle()
        with self.assertRaisesRegex(ValueError, 'invalid record'): self.collect()

    def test_path_escape_symlink_and_counts_rejected(self):
        self.manifest['parts'][0]['path'] = '../escape'
        self.write_manifest()
        with self.assertRaises(ValueError): self.collect()
        self.write_bundle()
        (self.root / 'alias.gz').symlink_to(self.root / 'items.gz')
        self.manifest['parts'][0]['path'] = 'alias.gz'
        self.write_manifest()
        with self.assertRaises(ValueError): self.collect()
        self.write_bundle()
        self.manifest['item_count'] += 1
        self.write_manifest()
        with self.assertRaises(ValueError): self.collect()

    @unittest.skipUnless(hasattr(os, 'mkfifo'), 'requires FIFO support')
    def test_fifo_is_rejected_without_waiting_for_writer(self):
        os.mkfifo(self.root / 'pipe')
        self.manifest['parts'][0]['path'] = 'pipe'
        self.write_manifest()
        with self.assertRaises(ValueError): self.collect()

    def test_pinned_collection_connects_to_full_preservation_core(self):
        fixture = parts_fixture.ReceiptPartsTests()
        fixture.setUp()
        self.items = fixture.local + fixture.national
        self.relations = fixture.old
        self.write_bundle()
        self.manifest['sources'].append({'id': 'br-extra', 'uf': 'BR'})
        self.write_manifest()
        base_pin = self.pin
        delta = {'base_manifest_sha256': base_pin, 'additions': fixture.new, 'national_references': fixture.added}
        raw = json.dumps(delta).encode()
        (self.root / 'delta.json').write_bytes(raw)
        with patch.multiple(reader, _BASE_PATH='manifest.json', _BASE_SHA=base_pin,
                            _PUBLICATION='candidate', _DELTA_PATH='delta.json', _DELTA_SHA=sha(raw)):
            result = prepare_pinned_parts(self.root)
        self.assertEqual(result['items'], fixture.local + fixture.new + fixture.national)
        self.assertEqual(result['relations'], fixture.old + fixture.added)

    def test_proposed_ids_colliding_with_unrelated_base_are_rejected(self):
        fixture = parts_fixture.ReceiptPartsTests()
        fixture.setUp()
        for kind in ('item', 'relation'):
            self.items = fixture.local + fixture.national
            self.relations = fixture.old[:]
            if kind == 'item':
                self.items = self.items + [{'id': fixture.new[0]['id'], 'source_id': 'outside', 'uf': 'SP'}]
            else:
                self.relations = self.relations + [{'id': fixture.added[0]['id'], 'members': [], 'evidence': []}]
            self.write_bundle()
            self.manifest['sources'].append({'id': 'br-extra', 'uf': 'BR'})
            self.write_manifest()
            base_pin = self.pin
            delta = {'base_manifest_sha256': base_pin, 'additions': fixture.new, 'national_references': fixture.added}
            raw = json.dumps(delta).encode()
            (self.root / 'delta.json').write_bytes(raw)
            with patch.multiple(reader, _BASE_PATH='manifest.json', _BASE_SHA=base_pin,
                                _PUBLICATION='candidate', _DELTA_PATH='delta.json', _DELTA_SHA=sha(raw)):
                with self.assertRaisesRegex(ValueError, 'collides with base'):
                    prepare_pinned_parts(self.root)
