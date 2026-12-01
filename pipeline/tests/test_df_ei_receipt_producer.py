import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import df_ei_receipt_producer as m


class DfReceiptProducerTests(unittest.TestCase):
    def setUp(self):
        self.source = {'id': m.SOURCE, 'uf': 'DF', 'sha256': 'a' * 64}
        self.national = {'id': 'br', 'uf': 'BR'}
        self.item = {'id': m.OLD, 'source_id': m.SOURCE, 'uf': 'DF', 'code': None, 'text': 'Texto',
                     'positions': [{'stage': 'EI', 'component': 'EO'}],
                     'evidence': [{'source_id': m.SOURCE, 'page': 100, 'excerpt': 'Texto'}]}
        self.manifest = {'id': m._PUBLICATION, 'sources': [self.source, self.national],
                         'coverage': [{'source_ids': [m.SOURCE], 'ready': True, 'reconciled': True}],
                         'source_reconciliation': [{'source_id': m.SOURCE}, {'source_id': 'br'}],
                         'schema_version': '1', 'schema_path': 'schema', 'schema_sha256': 'c' * 64,
                         'extraction_revision': '1', 'mapping_revision': '1', 'rights': {}}
        self.scope = {'base_manifest_sha256': m.BASE_SHA, 'target_source_ids': [m.SOURCE],
                      'context_source_ids': ['br'], 'sources': [self.source, self.national],
                      'items': [self.item], 'relations': []}

    def build(self, manifest=None, scope=None):
        return m.build_df_metadata(copy.deepcopy(manifest or self.manifest), copy.deepcopy(scope or self.scope),
            created_at='2026-11-05T00:00:00Z', guarded_fingerprint={'version': 1}, provenance={'base': m.BASE_SHA})

    def test_coverage_pending_and_no_sample_approved(self):
        metadata = self.build()
        self.assertFalse(metadata['coverage'][0]['ready'])
        self.assertFalse(metadata['source_reconciliation'][0]['whole_source_reconciled'])
        self.assertFalse(metadata['national_release_ready'])
        self.assertEqual(metadata['verification']['samples'], [])

    def test_missing_anchor_and_external_dependency_rejected(self):
        bad = copy.deepcopy(self.scope); bad['items'][0]['evidence'] = []
        with self.assertRaisesRegex(ValueError, 'anchor missing'):
            self.build(scope=bad)
        bad_manifest = copy.deepcopy(self.manifest)
        bad_manifest['coverage'].append({'source_ids': ['outside'], 'expected_parts':
            [{'source_id': 'outside', 'related_source_id': m.SOURCE}]})
        with self.assertRaisesRegex(ValueError, 'related-source coverage'):
            self.build(manifest=bad_manifest)

    def test_writer_requires_exact_claim_and_unchanged_code(self):
        payload = {'plan': {'id': 'correct'}, 'items': [], 'relations': [],
                   'metadata': {'reviewed_delta_provenance': {'producer_code_sha256': copy.deepcopy(m._LOADED_CODE_HASHES)}}}
        with self.assertRaisesRegex(ValueError, 'binding mismatch'):
            m.write_reviewed_df_payload(SimpleNamespace(plan={'id': 'other'}), payload)
        with patch.object(m, 'write_claimed_receipt', return_value=('manifest', 'hash')) as writer:
            self.assertEqual(m.write_reviewed_df_payload(SimpleNamespace(plan=payload['plan']), payload), ('manifest', 'hash'))
            writer.assert_called_once()
        changed = {**m._LOADED_CODE_HASHES, 'pipeline/df_ei_split_scope.py': '0' * 64}
        with patch.object(m, '_code_hashes', return_value=changed), patch.object(m, 'write_claimed_receipt') as writer:
            with self.assertRaisesRegex(ValueError, 'binding mismatch'):
                m.write_reviewed_df_payload(SimpleNamespace(plan=payload['plan']), payload)
            writer.assert_not_called()

    def test_wrong_pdf_is_rejected_before_base_scan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf = b'changed'; (root / 'pdf').write_bytes(pdf)
            source = {'id': m.SOURCE, 'uf': 'DF', 'local_path': 'pdf', 'sha256': '0' * 64}
            manifest = json.dumps({'sources': [source]}).encode(); (root / 'manifest').write_bytes(manifest)
            with patch.object(m, '_PINS', {'base': ('manifest', m._sha(manifest)), 'pdf': ('pdf', '0' * 64)}), \
                    patch.object(m, '_PDF', 'pdf'), patch.object(m, 'PDF_SHA', '0' * 64), \
                    patch.object(m, 'collect_verified_base') as collect:
                with self.assertRaises(ValueError):
                    m.prepare_reviewed_df_payload(root, created_at='2026-11-05T00:00:00Z')
                collect.assert_not_called()

if __name__ == '__main__':
    unittest.main()
