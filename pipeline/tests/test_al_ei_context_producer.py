import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import al_ei_context_producer as m


class AlContextProducerTests(unittest.TestCase):
    def setUp(self):
        self.source = {'id': m.SOURCE, 'uf': 'AL', 'sha256': 'a' * 64}
        self.national = {'id': 'br', 'uf': 'BR'}
        self.item = {'id': m.OBJECTIVES[0], 'source_id': m.SOURCE, 'uf': 'AL', 'code': 'EI01EO01',
                     'text': 'Texto', 'positions': [{'stage': 'EI', 'component': 'EO'}],
                     'evidence': [{'source_id': m.SOURCE, 'page': 83, 'excerpt': 'Texto'}]}
        self.manifest = {'id': m.PUBLICATION, 'sources': [self.source, self.national],
                         'coverage': [{'source_ids': [m.SOURCE], 'ready': True, 'reconciled': True}],
                         'source_reconciliation': [{'source_id': m.SOURCE}, {'source_id': 'br'}],
                         'schema_version': '1', 'schema_path': 'schema', 'schema_sha256': 'c' * 64,
                         'extraction_revision': '1', 'mapping_revision': '1', 'rights': {}}
        self.scope = {'base_manifest_sha256': m.BASE_SHA, 'target_source_ids': [m.SOURCE],
                      'context_source_ids': ['br'], 'sources': [self.source, self.national],
                      'items': [self.item], 'relations': []}

    def build(self, manifest=None, scope=None):
        return m.build_al_metadata(copy.deepcopy(manifest or self.manifest), copy.deepcopy(scope or self.scope),
            created_at='2026-11-05T00:00:00Z', guarded_fingerprint={'version': 1}, provenance={'base': m.BASE_SHA})

    def test_coverage_is_downgraded_and_samples_not_approved(self):
        metadata = self.build()
        self.assertFalse(metadata['coverage'][0]['ready'])
        self.assertFalse(metadata['source_reconciliation'][0]['whole_source_reconciled'])
        self.assertFalse(metadata['national_release_ready'])
        self.assertEqual(metadata['verification']['samples'], [])

    def test_missing_anchor_and_outside_dependency_fail_closed(self):
        bad = copy.deepcopy(self.scope); bad['items'][0]['evidence'] = []
        with self.assertRaisesRegex(ValueError, 'anchor missing'):
            self.build(scope=bad)
        manifest = copy.deepcopy(self.manifest)
        manifest['coverage'].append({'source_ids': ['outside'], 'expected_parts':
            [{'source_id': 'outside', 'related_source_id': m.SOURCE}]})
        with self.assertRaisesRegex(ValueError, 'related-source coverage'):
            self.build(manifest=manifest)

    def test_writer_requires_matching_claim_and_code(self):
        payload = {'plan': {'id': 'expected'}, 'items': [], 'relations': [],
                   'metadata': {'reviewed_delta_provenance': {'producer_code_sha256': copy.deepcopy(m._LOADED_CODE_HASHES)}}}
        with self.assertRaisesRegex(ValueError, 'binding mismatch'):
            m.write_reviewed_al_payload(SimpleNamespace(plan={'id': 'other'}), payload)
        with patch.object(m, 'write_claimed_receipt', return_value=('manifest', 'sha')) as writer:
            self.assertEqual(m.write_reviewed_al_payload(SimpleNamespace(plan=payload['plan']), payload), ('manifest', 'sha'))
            writer.assert_called_once()
        changed = copy.deepcopy(m._LOADED_CODE_HASHES); changed['pipeline/runtime.py'] = '0' * 64
        with patch.object(m, '_code_hashes', return_value=changed), patch.object(m, 'write_claimed_receipt') as writer:
            with self.assertRaisesRegex(ValueError, 'binding mismatch'):
                m.write_reviewed_al_payload(SimpleNamespace(plan=payload['plan']), payload)
            writer.assert_not_called()

    def test_pdf_changed_after_collection_is_rejected_before_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf, draft, schema = b'original', b'{}', b'{}'
            for name, data in [('pdf', pdf), ('draft', draft), ('schema', schema)]:
                (root / name).write_bytes(data)
            source = {'id': m.SOURCE, 'uf': 'AL', 'local_path': 'pdf', 'sha256': m._sha(pdf)}
            manifest = json.dumps({'sources': [source, {'id': 'br', 'uf': 'BR'}],
                'verification': {'samples': []}, 'schema_path': 'schema', 'schema_sha256': m._sha(schema)}).encode()
            (root / 'manifest').write_bytes(manifest)
            base = {'national_sources': ['br'], 'national': [], 'local': [], 'relations': [], 'all_item_ids': set()}
            def changed_pdf(*args):
                (root / 'pdf').write_bytes(b'tampered')
                return {'scope': {'samples': [], 'items': [], 'relations': []}}
            with patch.object(m, 'BASE_PATH', 'manifest'), patch.object(m, 'BASE_SHA', m._sha(manifest)), \
                 patch.object(m, 'PDF_PATH', 'pdf'), patch.object(m, 'PDF_SHA', m._sha(pdf)), \
                 patch.object(m, 'DRAFT_PATH', 'draft'), patch.object(m, 'DRAFT_SHA', m._sha(draft)), \
                 patch.object(m, 'collect_verified_base', return_value=base), \
                 patch.object(m, 'prepare_al_ei_context', side_effect=changed_pdf), \
                 patch.object(m, 'guarded_producer_fingerprint', return_value={}), \
                 patch.object(m, 'build_al_metadata', return_value={}), \
                 patch.object(m, 'plan_receipt_resources') as plan:
                with self.assertRaisesRegex(ValueError, 'checksum'):
                    m.prepare_reviewed_al_payload(root, created_at='2026-11-05T00:00:00Z')
                plan.assert_not_called()


if __name__ == '__main__':
    unittest.main()
