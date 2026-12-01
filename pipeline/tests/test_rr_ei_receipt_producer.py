import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import rr_ei_receipt_producer as m


class RrReceiptProducerTests(unittest.TestCase):
    def setUp(self):
        self.source = {'id': m.SOURCE, 'uf': 'RR', 'sha256': 'a' * 64}
        self.national = {'id': 'br', 'uf': 'BR'}
        self.item = {'id': 'rr-1', 'source_id': m.SOURCE, 'uf': 'RR', 'code': 'EI02EO01',
                     'text': 'Texto', 'positions': [{'stage': 'EI', 'component': 'EO'}],
                     'evidence': [{'source_id': m.SOURCE, 'page': 67, 'excerpt': 'Texto'}]}
        self.manifest = {'id': m.BASE, 'sources': [self.source, self.national],
                         'coverage': [{'source_ids': [m.SOURCE], 'ready': True, 'reconciled': True}],
                         'source_reconciliation': [{'source_id': m.SOURCE}, {'source_id': 'br'}],
                         'schema_version': '1', 'schema_path': 'schema', 'schema_sha256': 'c' * 64,
                         'extraction_revision': '1', 'mapping_revision': '1', 'rights': {}}
        self.scope = {'base_publication': m.BASE, 'base_manifest_sha256': m.BASE_SHA,
                      'target_source_ids': [m.SOURCE], 'context_source_ids': ['br'],
                      'sources': [self.source, self.national], 'items': [self.item], 'relations': []}

    def build(self, manifest=None, scope=None):
        return m.build_rr_metadata(copy.deepcopy(manifest or self.manifest), copy.deepcopy(scope or self.scope),
                                   created_at='2026-11-05T00:00:00Z', guarded_fingerprint={'version': 1},
                                   provenance={'base': m.BASE_SHA})

    def test_metadata_never_approves_anchor_and_resets_coverage(self):
        metadata = self.build()
        self.assertEqual(metadata['verification']['samples'], [])
        self.assertFalse(metadata['coverage'][0]['ready'])
        self.assertFalse(metadata['coverage'][0]['reconciled'])
        self.assertFalse(metadata['source_reconciliation'][0]['whole_source_reconciled'])
        self.assertFalse(metadata['national_release_ready'])

    def test_missing_anchor_and_outside_dependency_fail_closed(self):
        bad = copy.deepcopy(self.scope)
        bad['items'][0]['evidence'] = []
        with self.assertRaisesRegex(ValueError, 'anchor missing'):
            self.build(scope=bad)
        bad_manifest = copy.deepcopy(self.manifest)
        bad_manifest['coverage'].append({'source_ids': ['outside'], 'expected_parts':
            [{'source_id': 'outside', 'related_source_id': m.SOURCE}]})
        with self.assertRaisesRegex(ValueError, 'related-source coverage'):
            self.build(manifest=bad_manifest)

    def test_writer_rejects_changed_claim_provenance_and_code(self):
        payload = {'plan': {'id': 'correct'}, 'items': [], 'relations': [],
                   'metadata': {'reviewed_delta_provenance': {'producer_code_sha256': copy.deepcopy(m._LOADED_CODE_HASHES)}}}
        claim = SimpleNamespace(plan=payload['plan'])
        with patch.object(m, 'write_claimed_receipt') as writer:
            with self.assertRaisesRegex(ValueError, 'binding mismatch'):
                m.write_reviewed_rr_payload(SimpleNamespace(plan={'id': 'other'}), payload)
            bad = copy.deepcopy(payload)
            bad['metadata']['reviewed_delta_provenance']['producer_code_sha256'] = {}
            with self.assertRaisesRegex(ValueError, 'binding mismatch'):
                m.write_reviewed_rr_payload(claim, bad)
            with patch.object(m, '_code_hashes', return_value={}):
                with self.assertRaisesRegex(ValueError, 'binding mismatch'):
                    m.write_reviewed_rr_payload(claim, payload)
            writer.assert_not_called()
        with patch.object(m, 'write_claimed_receipt', return_value=('manifest', 'hash')) as writer:
            self.assertEqual(m.write_reviewed_rr_payload(claim, payload), ('manifest', 'hash'))
            writer.assert_called_once_with(claim, payload['metadata'], payload['items'], payload['relations'])

    def prepare_fixture(self, root, *, tamper=False, relation_count=1):
        pdf, delta, schema = b'original', b'{}', b'{}'
        for name, data in [('pdf', pdf), ('delta', delta), ('schema', schema)]:
            (root / name).write_bytes(data)
        source = {**self.source, 'local_path': 'pdf', 'sha256': m._sha(pdf)}
        manifest = {**self.manifest, 'sources': [source, self.national],
                    'verification': {'samples': [{'source_id': m.SOURCE}]},
                    'schema_sha256': m._sha(schema)}
        raw = json.dumps(manifest).encode()
        (root / 'manifest').write_bytes(raw)
        relation = {'source': 'rr-1', 'target': 'br-1'}
        base = {'national_sources': ['br'], 'national': [], 'local': [self.item], 'relations': [relation]}
        def apply(*args):
            if tamper:
                (root / 'pdf').write_bytes(b'tampered')
            return [self.item]
        patches = [patch.object(m, '_BASE_PATH', 'manifest'), patch.object(m, 'BASE_SHA', m._sha(raw)),
                   patch.object(m, '_PDF_PATH', 'pdf'), patch.object(m, 'PDF_SHA', m._sha(pdf)),
                   patch.object(m, '_DELTA_PATH', 'delta'), patch.object(m, 'DELTA_SHA', m._sha(delta)),
                   patch.object(m, 'collect_verified_base', return_value=base), patch.object(m, 'apply_source', side_effect=apply),
                   patch.object(m, 'guarded_producer_fingerprint', return_value={}),
                   patch.object(m, 'plan_receipt_resources', return_value={'relation_count': relation_count})]
        return patches, relation

    def test_preparation_preserves_relations_and_rejects_loss(self):
        from contextlib import ExitStack
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            patches, relation = self.prepare_fixture(root)
            with ExitStack() as stack:
                for p in patches: stack.enter_context(p)
                payload = m.prepare_reviewed_rr_payload(root, created_at='2026-11-05T00:00:00Z')
                self.assertEqual(payload['relations'], [relation])
                self.assertEqual(payload['metadata']['verification']['samples'], [])
                self.assertFalse(payload['metadata']['coverage'][0]['ready'])
            patches, _ = self.prepare_fixture(root, relation_count=0)
            with ExitStack() as stack:
                for p in patches: stack.enter_context(p)
                with self.assertRaisesRegex(ValueError, 'drop an affected relation'):
                    m.prepare_reviewed_rr_payload(root, created_at='2026-11-05T00:00:00Z')

    def test_pin_tampering_before_and_during_preparation_fails(self):
        from contextlib import ExitStack
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            patches, _ = self.prepare_fixture(root)
            (root / 'delta').write_bytes(b'tampered')
            with ExitStack() as stack:
                for p in patches: stack.enter_context(p)
                with self.assertRaisesRegex(ValueError, 'checksum'):
                    m.prepare_reviewed_rr_payload(root, created_at='2026-11-05T00:00:00Z')
            patches, _ = self.prepare_fixture(root, tamper=True)
            with ExitStack() as stack:
                for p in patches: stack.enter_context(p)
                with self.assertRaisesRegex(ValueError, 'checksum'):
                    m.prepare_reviewed_rr_payload(root, created_at='2026-11-05T00:00:00Z')

    def test_real_planner_preserves_target_relation_and_refuses_unsupported_scope(self):
        # Collection and the source transform remain synthetic here; unlike the
        # isolated forwarding test above, the actual planner and scoping logic run.
        from contextlib import ExitStack
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            patches, _ = self.prepare_fixture(root)
            national = [{'id': 'br-1', 'source_id': 'br', 'uf': 'BR'},
                        {'id': 'br-2', 'source_id': 'br', 'uf': 'BR'}]
            relation = {'id': 'rel-1', 'members': [{'item_id': 'rr-1', 'role': 'source'},
                                                  {'item_id': 'br-1', 'role': 'target'}],
                        'evidence': [{'source_id': m.SOURCE}]}
            base = {'national_sources': ['br'], 'national': national, 'local': [self.item],
                    'relations': [relation]}
            with ExitStack() as stack:
                # The last fixture patch replaces the real planner: omit it.
                for p in patches[:-1]: stack.enter_context(p)
                collector = stack.enter_context(patch.object(m, 'collect_verified_base', return_value=base))
                payload = m.prepare_reviewed_rr_payload(root, created_at='2026-11-05T00:00:00Z')
                self.assertEqual(payload['relations'], [relation])
                self.assertEqual(payload['plan']['relation_count'], 1)
                bad = copy.deepcopy(base)
                bad['relations'][0]['members'][1]['item_id'] = 'outside-scope'
                collector.return_value = bad
                with self.assertRaisesRegex(ValueError, 'item references'):
                    m.prepare_reviewed_rr_payload(root, created_at='2026-11-05T00:00:00Z')
                bad = copy.deepcopy(base)
                bad['relations'][0]['members'] = [{'item_id': 'br-1', 'role': 'source'},
                                                   {'item_id': 'br-2', 'role': 'target'}]
                collector.return_value = bad
                with self.assertRaisesRegex(ValueError, 'drop an affected relation'):
                    m.prepare_reviewed_rr_payload(root, created_at='2026-11-05T00:00:00Z')


if __name__ == '__main__':
    unittest.main()
