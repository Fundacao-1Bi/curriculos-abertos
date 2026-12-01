import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pe_ei_receipt_producer as pe


class PeReceiptProducerTests(unittest.TestCase):
    def setUp(self):
        self.source = {'id': pe.SOURCE, 'uf': 'PE', 'sha256': pe.PDF_SHA}
        self.br = {'id': 'br-bncc', 'uf': 'BR'}
        self.items, drafts = [], []
        for n in range(15):
            item = {'id': f'pe-{n}', 'source_id': pe.SOURCE, 'uf': 'PE', 'code': f'code-{n}',
                    'text': f'text-{n}', 'positions': [{'stage': 'EI', 'component': f'component-{n}'}],
                    'evidence': [{'source_id': pe.SOURCE, 'page': n + 1, 'excerpt': f'text-{n}'}]}
            self.items.append(item)
            drafts.append({'item_id': item['id'], 'source_id': pe.SOURCE, 'uf': 'PE', 'stage': 'EI',
                           'component': f'component-{n}', 'code': item['code'], 'page': n + 1,
                           'artifact_sha256': pe.PDF_SHA, 'text_sha256': hashlib.sha256(item['text'].encode()).hexdigest(),
                           'positions': copy.deepcopy(item['positions']), 'evidence': copy.deepcopy(item['evidence']),
                           'status': 'draft_unaccepted_requires_documentary_gate'})
        self.scope = {'base_manifest_sha256': pe.BASE_SHA, 'target_source_ids': [pe.SOURCE],
                      'context_source_ids': [self.br['id']], 'sources': [self.source, self.br],
                      'items': self.items, 'relations': [], 'sample_drafts': drafts}
        self.manifest = {'id': pe.BASE, 'coverage': [{'source_ids': [pe.SOURCE], 'ready': True,
                          'reconciled': True}], 'source_reconciliation': [{'source_id': pe.SOURCE},
                          {'source_id': self.br['id']}], 'schema_version': '1.0.0',
                         'schema_path': 'data/schema/1.0.0.json', 'schema_sha256': 'c' * 64,
                         'extraction_revision': '1', 'mapping_revision': '1', 'rights': {}}

    def build(self, scope=None, manifest=None):
        return pe.build_pe_metadata(copy.deepcopy(manifest or self.manifest), copy.deepcopy(scope or self.scope),
                                    created_at='2026-11-05T00:00:00Z', guarded_fingerprint={'version': 1},
                                    provenance={'base_manifest_sha256': pe.BASE_SHA})

    def test_pending_metadata_never_approves_any_of_the_fifteen(self):
        result = self.build()
        self.assertEqual(result['verification']['samples'], [])
        self.assertFalse(result['national_release_ready'])
        self.assertFalse(result['coverage'][0]['ready'])
        self.assertFalse(result['source_reconciliation'][0]['whole_source_reconciled'])
        self.assertEqual(result['target_source_ids'], [pe.SOURCE])

    def test_rejects_unbound_or_accepted_draft_even_after_first(self):
        for field, value in [('status', 'accepted'), ('page', 999), ('text_sha256', '0' * 64)]:
            bad = copy.deepcopy(self.scope)
            bad['sample_drafts'][14][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.build(scope=bad)

    def test_rejects_missing_drafts_or_foreign_coverage_dependency(self):
        bad = copy.deepcopy(self.scope)
        bad['sample_drafts'].pop()
        with self.assertRaisesRegex(ValueError, 'fifteen'):
            self.build(scope=bad)
        manifest = copy.deepcopy(self.manifest)
        manifest['coverage'].append({'source_ids': ['outside'], 'expected_parts': [
            {'source_id': 'outside', 'related_source_id': pe.SOURCE}]})
        with self.assertRaisesRegex(ValueError, 'related-source coverage'):
            self.build(manifest=manifest)

    def test_writer_rejects_changed_claim_or_provenance(self):
        payload = {'plan': {'id': 'expected'}, 'items': [], 'relations': [],
                   'metadata': {'reviewed_delta_provenance': {'producer_code_sha256': copy.deepcopy(pe._LOADED_CODE_HASHES)}}}
        with self.assertRaisesRegex(ValueError, 'binding mismatch'):
            pe.write_reviewed_pe_payload(SimpleNamespace(plan={'id': 'other'}), payload)
        tampered = copy.deepcopy(payload)
        tampered['metadata']['reviewed_delta_provenance']['producer_code_sha256'] = {}
        with self.assertRaisesRegex(ValueError, 'binding mismatch'):
            pe.write_reviewed_pe_payload(SimpleNamespace(plan=payload['plan']), tampered)
        with patch.object(pe, 'write_claimed_receipt', return_value=('manifest', 'hash')) as writer:
            self.assertEqual(pe.write_reviewed_pe_payload(SimpleNamespace(plan=payload['plan']), payload), ('manifest', 'hash'))
            writer.assert_called_once()

    def test_changed_transitive_code_rejected_before_preparation_or_write(self):
        for name in ('pipeline/mt_ei_receipt_parts.py', 'pipeline/to_ei_delta_apply.py'):
            changed = dict(pe._LOADED_CODE_HASHES, **{name: '0' * 64})
            with self.subTest(name=name), patch.object(pe, '_code_hashes', return_value=changed):
                with self.assertRaisesRegex(ValueError, 'producer code changed'):
                    pe.prepare_reviewed_pe_payload(Path.cwd(), created_at='2026-11-05T00:00:00Z')
                with self.assertRaisesRegex(ValueError, 'producer code changed'):
                    pe.write_reviewed_pe_payload(SimpleNamespace(plan={}), {})

    def test_wrong_pdf_pin_fails_before_scope_collection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = json.dumps({'sources': []}).encode()
            (root / 'manifest').write_bytes(manifest)
            (root / 'pdf').write_bytes(b'wrong')
            with patch.multiple(pe, BASE_PATH='manifest', BASE_SHA=hashlib.sha256(manifest).hexdigest(),
                                _PDF_PATH='pdf', PDF_SHA='0' * 64), patch.object(pe, 'prepare_pinned_pe_parts') as collect:
                with self.assertRaises(ValueError):
                    pe.prepare_reviewed_pe_payload(root, created_at='2026-11-05T00:00:00Z')
                collect.assert_not_called()

    def test_historic_impact_records_changed_items_without_approving_unchanged(self):
        old = [{'id': f'old-{n}', 'source_id': pe.SOURCE, 'text': f'text-{n}'} for n in range(24)]
        new = copy.deepcopy(old)
        for item in new[:23]:
            item['positions'] = [{'stage': 'EI'}]
        manifest = {'sources': [self.source], 'verification': {'samples': [
            {'source_id': pe.SOURCE, 'item_id': item['id']} for item in old]}}
        scope = {'base_target_items': old, 'items': new, 'sources': [self.source]}
        result = pe.historic_sample_impact(manifest, scope)
        self.assertEqual(result['expected_invalidated_count'], 23)
        self.assertEqual(result['unchanged_item_count_pending_anchor_revalidation'], 1)
        self.assertIn('compositor', result['scope'])
        new[23]['text'] = 'changed'
        with self.assertRaisesRegex(ValueError, 'unexpected PE historical sample impact'):
            pe.historic_sample_impact(manifest, scope)


if __name__ == '__main__':
    unittest.main()
