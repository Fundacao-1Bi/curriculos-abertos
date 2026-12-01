import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import ro_ei_receipt_producer as m


class RoReceiptProducerTests(unittest.TestCase):
    def setUp(self):
        self.source = {'id': m.SOURCE, 'uf': 'RO', 'sha256': 'a' * 64}
        self.national = {'id': 'br', 'uf': 'BR'}
        self.item = {'id': f'ca:{m.SOURCE}:section:manual-p65-ei02o07-3', 'source_id': m.SOURCE,
                     'uf': 'RO', 'code': 'RO.EI02O07.3', 'text': 'Texto',
                     'positions': [{'stage': 'EI', 'component': 'EO'}],
                     'evidence': [{'source_id': m.SOURCE, 'page': 65, 'excerpt': 'Texto'}]}
        self.manifest = {'id': m._PUBLICATION, 'sources': [self.source, self.national],
                         'coverage': [{'source_ids': [m.SOURCE], 'ready': True, 'reconciled': True}],
                         'source_reconciliation': [{'source_id': m.SOURCE}, {'source_id': 'br'}],
                         'schema_version': '1', 'schema_path': 'schema', 'schema_sha256': 'c' * 64,
                         'extraction_revision': '1', 'mapping_revision': '1', 'rights': {}}
        self.scope = {'base_manifest_sha256': m.BASE, 'target_source_ids': [m.SOURCE],
                      'context_source_ids': ['br'], 'sources': [self.source, self.national],
                      'items': [self.item], 'relations': []}

    def build(self, manifest=None, scope=None):
        return m.build_ro_metadata(copy.deepcopy(manifest or self.manifest), copy.deepcopy(scope or self.scope),
            created_at='2026-11-05T00:00:00Z', guarded_fingerprint={'version': 1}, provenance={'base': m.BASE})

    def test_coverage_pending_and_samples_not_approved(self):
        metadata = self.build()
        self.assertFalse(metadata['coverage'][0]['ready'])
        self.assertFalse(metadata['source_reconciliation'][0]['whole_source_reconciled'])
        self.assertFalse(metadata['national_release_ready'])
        self.assertEqual(metadata['verification']['samples'], [])

    def test_anchor_and_outside_dependency_fail_closed(self):
        bad = copy.deepcopy(self.scope)
        bad['items'][0]['evidence'] = []
        with self.assertRaisesRegex(ValueError, 'anchor missing'):
            self.build(scope=bad)
        bad_manifest = copy.deepcopy(self.manifest)
        bad_manifest['coverage'].append({'source_ids': ['outside'], 'expected_parts':
            [{'source_id': 'outside', 'related_source_id': m.SOURCE}]})
        with self.assertRaisesRegex(ValueError, 'related-source coverage'):
            self.build(manifest=bad_manifest)

    def test_writer_requires_exact_claim_and_provenance(self):
        payload = {'plan': {'id': 'correct'}, 'items': [], 'relations': [],
                   'metadata': {'reviewed_delta_provenance': {'producer_code_sha256': copy.deepcopy(m._LOADED_CODE_HASHES)}}}
        with self.assertRaisesRegex(ValueError, 'binding mismatch'):
            m.write_reviewed_ro_payload(SimpleNamespace(plan={'id': 'other'}), payload)
        bad = copy.deepcopy(payload); bad['metadata']['reviewed_delta_provenance']['producer_code_sha256'] = {}
        with self.assertRaisesRegex(ValueError, 'binding mismatch'):
            m.write_reviewed_ro_payload(SimpleNamespace(plan=payload['plan']), bad)
        with patch.object(m, 'write_claimed_receipt', return_value=('manifest', 'hash')) as writer:
            self.assertEqual(m.write_reviewed_ro_payload(SimpleNamespace(plan=payload['plan']), payload), ('manifest', 'hash'))
            writer.assert_called_once()

    def test_ingest_or_runtime_change_after_import_is_rejected(self):
        payload = {'plan': {'id': 'correct'}, 'items': [], 'relations': [],
                   'metadata': {'reviewed_delta_provenance': {'producer_code_sha256': copy.deepcopy(m._LOADED_CODE_HASHES)}}}
        claim = SimpleNamespace(plan=payload['plan'])
        with patch.object(m, 'write_claimed_receipt', return_value=('manifest', 'hash')) as writer:
            self.assertEqual(m.write_reviewed_ro_payload(claim, payload), ('manifest', 'hash'))
            writer.assert_called_once()
        for path in ('pipeline/ingest.py', 'pipeline/runtime.py'):
            changed = copy.deepcopy(m._LOADED_CODE_HASHES)
            self.assertIn(path, changed)
            changed[path] = '0' * 64
            with self.subTest(path=path), patch.object(m, '_code_hashes', return_value=changed), \
                    patch.object(m, 'write_claimed_receipt') as writer:
                with self.assertRaisesRegex(ValueError, 'binding mismatch'):
                    m.write_reviewed_ro_payload(claim, payload)
                writer.assert_not_called()

    def test_wrong_pdf_fails_before_collecting_shards(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = json.dumps({'sources': [{'id': m.SOURCE, 'uf': 'RO',
                'local_path': 'pdf', 'sha256': '0' * 64}]}).encode()
            (root / 'manifest').write_bytes(manifest); (root / 'pdf').write_bytes(b'changed')
            with patch.dict(m.PINS, {'base': ('manifest', m._sha(manifest))}, clear=True), \
                 patch.object(m, '_PDF_PATH', 'pdf'), patch.object(m, 'PDF_SHA', '0' * 64), \
                 patch.object(m, 'collect_verified_base') as collect:
                with self.assertRaises(ValueError):
                    m.prepare_reviewed_ro_payload(root, created_at='2026-11-05T00:00:00Z')
                collect.assert_not_called()

    def test_pdf_modified_during_preparation_fails_before_planning(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf, adapter, proposal, schema = b'original', b'{}', b'{}', b'{}'
            for name, data in [('pdf', pdf), ('adapter', adapter), ('proposal', proposal), ('schema', schema)]:
                (root / name).write_bytes(data)
            source = {'id': m.SOURCE, 'uf': 'RO', 'local_path': 'pdf', 'sha256': m._sha(pdf)}
            manifest = json.dumps({'sources': [source, {'id': 'br', 'uf': 'BR'}], 'verification': {'samples': []},
                'schema_path': 'schema', 'schema_sha256': m._sha(schema)}).encode()
            (root / 'manifest').write_bytes(manifest)
            base = {'national_sources': ['br'], 'national': [], 'local': [], 'relations': [], 'all_item_ids': set()}
            def changed_pdf(*args):
                (root / 'pdf').write_bytes(b'tampered')
                return {'scope': {'samples': [], 'items': [], 'relations': []}, 'invalidated_samples': []}
            with patch.dict(m.PINS, {'base': ('manifest', m._sha(manifest)),
                                      'adapter': ('adapter', m._sha(adapter))}, clear=True), \
                 patch.object(m, '_PDF_PATH', 'pdf'), patch.object(m, 'PDF_SHA', m._sha(pdf)), \
                 patch.object(m, '_PROPOSAL_PATH', 'proposal'), patch.object(m, 'RESULT_SHA', m._sha(proposal)), \
                 patch.object(m, 'collect_verified_base', return_value=base), \
                 patch.object(m, 'apply_reviewed', return_value={}), \
                 patch.object(m, 'prepare_ro_ei', side_effect=changed_pdf), \
                 patch.object(m, 'guarded_producer_fingerprint', return_value={}), \
                 patch.object(m, 'build_ro_metadata', return_value={}), \
                 patch.object(m, 'plan_receipt_resources') as plan:
                with self.assertRaisesRegex(ValueError, 'checksum'):
                    m.prepare_reviewed_ro_payload(root, created_at='2026-11-05T00:00:00Z')
                plan.assert_not_called()


if __name__ == '__main__':
    unittest.main()
