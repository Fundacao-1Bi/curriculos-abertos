import copy
import hashlib
import contextlib
import io
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location('verify_em_entry', Path(__file__).resolve().parents[1] / 'scripts/verify-em-long-run.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class EntryVerification(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.refs = {}
        self.pin('candidate', {'id': 'isolated-private-candidate'})
        self.pin('inventory_overlay', {})
        self.pin('delivery_scope', {'schema': 'curriculos/em-delivery-scope/2', 'publication': 'isolated-private-candidate', 'bundle_sha256': self.refs['candidate']['sha256']})
        ds = dict(self.refs['delivery_scope'], status='pending', source_partition_validated=True, inventory_mode='reviewed_source_scope_partition_mixed_retained', reviewed_ufs=sorted(module.UFS), issues=['fixture external gap'])
        self.gate = {'profile': 'progressive-em', 'publication': 'isolated-private-candidate', 'bundle_sha256': self.refs['candidate']['sha256'],
                     'inventory_overlay': self.refs['inventory_overlay'], 'delivery_scope': ds, 'required_scopes': 27, 'progressive_ready_scopes': 0,
                     'required_stages': ['EM'], 'deferred_stages': ['EI', 'EF'], 'integral_acceptance': False,
                     'ufs_required': 27, 'ufs_progressive_ready': 0, 'ufs_fgb_ready': 0, 'fgb_ready_scopes': 0,
                     'coverage': [{'uf': uf, 'progressive_ready': False, 'fgb_ready': False, 'integral_acceptance': False} for uf in sorted(module.UFS)],
                     'scope_readiness': [{'uf': uf, 'stage': 'EM', 'component': None, 'progressive_ready': False} for uf in sorted(module.UFS)],
                     'checks': [{'id': 'ING-04/OPS-02', 'status': 'passed'}, {'id': 'DAT-01/DAT-02/DAT-05', 'status': 'failed',
                                  'details': {'errors': [{'source_id': 'missing-artifact', 'issue': 'source_artifact_or_inventory_mismatch'}]}}]}
        self.pin('baseline', self.gate)
        self.pin('preservation', {'outside_target_bytes_equal': True, 'candidate_manifest_sha256': self.refs['candidate']['sha256']})
        receipt = self.pin('receipt', {'publication_kind': 'source_update_receipt', 'target_source_ids': ['se-curriculo-em'], 'national_release_ready': False})
        qa = self.pin('qa_record', {'status': 'passed', 'kind': 'se-source-receipt', 'resources': [
            {'kind': 'receipt-intent-output', 'path': str(self.root / receipt['path']), 'status': 'retained',
             'metadata': {'observed_sha256': receipt['sha256'], 'observed_exists': True, 'observed_type': 'file'}}]})
        self.pin('route_proof', {'status': 'verified_private_source_update', 'candidate_sha256': self.refs['candidate']['sha256'], 'new_acceptance_granted': False,
                                 'evidence': [qa, receipt], 'qa_record': qa, 'receipt': receipt})
        self.pin('historical_gate', {})
        self.code = self.pin('code', {'test': 'code identity'})
        del self.refs['code']
        self.cp = {'schema': 'curriculos/em-long-run-entry/1', 'profile': 'progressive-em', 'required_ufs': sorted(module.UFS),
                   'national_acceptance': False, 'default_promoted': False, 'inputs': self.refs, 'code_pins': [self.code],
                   'source_tree_sha256': module.source_tree_hash(self.root), 'known_identity_gaps': self.gate['checks'][1]['details']['errors'], 'external_documentary_gaps': ['AP', 'BA', 'MA']}
        self.path = self.root / 'entry.json'

    def tearDown(self):
        self.temp.cleanup()

    def pin(self, name, value):
        raw = json.dumps(value).encode()
        path = name + '.json'
        (self.root / path).write_bytes(raw)
        ref = {'path': path, 'sha256': hashlib.sha256(raw).hexdigest()}
        self.refs[name] = ref
        return ref

    def verify(self):
        self.path.write_text(json.dumps(self.cp))
        return module.verify(self.root, self.path)

    def test_partial_baseline_allows_work_without_national_acceptance(self):
        result = self.verify()
        self.assertTrue(result['ready_for_consolidation_work'])
        self.assertFalse(result['national_acceptance'])

    def test_changed_input_code_and_evidence_are_rejected(self):
        for path in ('candidate.json', 'baseline.json', 'code.json'):
            with self.subTest(path=path):
                original = (self.root / path).read_bytes()
                (self.root / path).write_bytes(original + b' ')
                with self.assertRaisesRegex(ValueError, 'Pin changed'):
                    self.verify()
                (self.root / path).write_bytes(original)

    def test_missing_uf_duplicate_scope_and_unproved_integrity_are_rejected(self):
        for change in ('missing', 'duplicate', 'integrity'):
            gate = copy.deepcopy(self.gate)
            if change == 'missing':
                gate['scope_readiness'].pop()
                gate['required_scopes'] = 26
            elif change == 'duplicate':
                gate['scope_readiness'][-1] = gate['scope_readiness'][0]
            else:
                gate['checks'][0]['status'] = 'failed'
            self.pin('baseline', gate)
            with self.assertRaises(ValueError):
                self.verify()

    def test_inconsistent_readiness_metadata_is_rejected(self):
        for key, value in [('required_scopes', True), ('ufs_fgb_ready', 1), ('fgb_ready_scopes', 2), ('required_stages', ['EF'])]:
            gate = copy.deepcopy(self.gate)
            gate[key] = value
            self.pin('baseline', gate)
            with self.assertRaises(ValueError):
                self.verify()
        for change in ('string_boolean', 'duplicate_check', 'duplicate_uf'):
            gate = copy.deepcopy(self.gate)
            if change == 'string_boolean':
                gate['scope_readiness'][0]['progressive_ready'] = 'false'
            elif change == 'duplicate_check':
                gate['checks'].append(copy.deepcopy(gate['checks'][0]))
            else:
                gate['coverage'][-1] = copy.deepcopy(gate['coverage'][0])
            self.pin('baseline', gate)
            with self.assertRaises(ValueError):
                self.verify()

    def test_failed_guarded_qa_cannot_be_declared_as_verified_route(self):
        qa = self.pin('qa_record', {'status': 'failed', 'kind': 'se-source-receipt'})
        proof = json.loads((self.root / 'route_proof.json').read_text())
        proof['qa_record'] = qa
        proof['evidence'][0] = qa
        self.pin('route_proof', proof)
        with self.assertRaisesRegex(ValueError, 'completed successfully'):
            self.verify()

    def test_unproved_route_or_acceptance_flag_is_rejected(self):
        self.cp['national_acceptance'] = True
        with self.assertRaises(ValueError):
            self.verify()

    def make_reconciled_v2(self):
        workspace = Path(module.__file__).resolve().parents[1]
        real_manifest = workspace / 'data/bundles/em-long-run-se-successor-20261116-r2/snapshot.manifest.json'
        candidate_path = self.root / 'candidate.manifest.json'
        candidate_path.write_bytes(real_manifest.read_bytes())
        candidate_doc = json.loads(candidate_path.read_bytes())
        candidate = {'path': candidate_path.name, 'sha256': hashlib.sha256(candidate_path.read_bytes()).hexdigest()}
        predecessor_source = workspace / 'data/bundles/em-long-run-se-proof-20261116-r1/snapshot.manifest.json'
        predecessor_path = self.root / 'data/bundles/em-long-run-se-proof-20261116-r1/snapshot.manifest.json'
        predecessor_path.parent.mkdir(parents=True, exist_ok=True)
        predecessor_path.write_bytes(predecessor_source.read_bytes())
        predecessor = {'path': 'data/bundles/em-long-run-se-proof-20261116-r1/snapshot.manifest.json',
                       'sha256': hashlib.sha256(predecessor_path.read_bytes()).hexdigest()}
        scope = self.pin('scope-v2', {'schema': 'curriculos/em-delivery-scope/2', 'publication': candidate_doc['id'], 'bundle_sha256': candidate['sha256'], 'sources': []})
        overlay = self.pin('overlay-v2', {})
        diagnostic = self.pin('diagnostic-v2', {'profile': 'progressive-em', 'publication': candidate_doc['id'], 'bundle_sha256': candidate['sha256'],
            'delivery_scope': {'path': scope['path'], 'sha256': scope['sha256'], 'status': 'pending'},
            'inventory_overlay': {'path': overlay['path'], 'sha256': overlay['sha256']}, 'required_scopes': 129,
            'ufs_required': 27, 'required_stages': ['EM'], 'integral_acceptance': False, 'passed': False})
        preservation = self.pin('preservation-v2', {'candidate_manifest_sha256': candidate['sha256'], 'base_manifest_sha256': predecessor['sha256'], 'outside_target_bytes_equal': True})
        lineage = self.pin('lineage-v2', {'schema': 'curriculos/em-long-run-entry-reconciliation/2',
            'historical_entry': {'sha256': 'historical-entry-hash'}, 'candidate_lineage': {'current_private_successor': {'publication': candidate_doc['id'], 'sha256': candidate['sha256']}}})
        historical_source = workspace / 'docs/evidence/em-delivery-20261116/long-run-entry.json'
        historical = json.loads(historical_source.read_bytes())
        historical_path = self.root / 'docs/evidence/em-delivery-20261116/long-run-entry.json'
        historical_path.parent.mkdir(parents=True, exist_ok=True)
        historical_path.write_bytes(historical_source.read_bytes())
        hist = {'path': 'docs/evidence/em-delivery-20261116/long-run-entry.json',
                'sha256': hashlib.sha256(historical_path.read_bytes()).hexdigest()}
        for ref in list(historical['inputs'].values()) + historical.get('preserved_pins', []):
            source = workspace / ref['path']
            destination = self.root / ref['path']
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source.read_bytes())
        predecessor = historical['inputs']['candidate']
        lineage_doc = json.loads((self.root / lineage['path']).read_text())
        lineage_doc['historical_entry'] = {'path': hist['path'], 'sha256': hist['sha256']}
        lineage = self.pin('lineage-v2', lineage_doc)
        refs = {'candidate': candidate, 'predecessor': predecessor, 'preservation': preservation, 'delivery_scope': scope,
            'inventory_overlay': overlay, 'historical_gate': self.pin('historical-gate-v2', {}), 'successor_diagnostic': diagnostic,
            'lineage_reconciliation': lineage}
        current_code_path = self.root / 'scripts/verify-em-long-run.py'
        current_code_path.parent.mkdir(parents=True, exist_ok=True)
        current_code_path.write_bytes(Path(module.__file__).read_bytes())
        current_code_pin = {'path': 'scripts/verify-em-long-run.py', 'sha256': hashlib.sha256(current_code_path.read_bytes()).hexdigest()}
        return {'schema': 'curriculos/em-long-run-entry/2', 'profile': 'progressive-em', 'required_ufs': sorted(module.UFS),
            'national_acceptance': False, 'default_promoted': False, 'baseline_policy_current': False,
            'historical_entry': hist, 'inputs': refs, 'source_tree_sha256': module.source_tree_hash(self.root), 'code_pins': [current_code_pin]}

    def test_v2_is_metadata_only_and_never_authorizes_work(self):
        cp = self.make_reconciled_v2()
        self.path.write_text(json.dumps(cp))
        result = module.verify(self.root, self.path)
        self.assertTrue(result['metadata_only_reconciliation'])
        self.assertFalse(result['ready_for_consolidation_work'])
        self.assertFalse(result['baseline_policy_current'])
        self.assertTrue(result['entry_verified'])
        self.assertFalse(result['artifact_verification_complete'])

    def test_v2_artifact_verification_missing_shard_fails_closed(self):
        self.cp = self.make_reconciled_v2()
        self.path.write_text(json.dumps(self.cp))
        result = module.verify(self.root, self.path, verify_artifacts=True)
        self.assertFalse(result['entry_verified'])
        self.assertEqual(result['verification_status'], 'artifact_verification_failed')
        self.assertFalse(result['artifact_verification_complete'])
        self.assertTrue(result['artifact_issues'])
        with mock.patch.object(module, 'ROOT', self.root), mock.patch('sys.argv', ['verify-em-long-run.py', '--checkpoint', 'entry.json', '--verify-artifacts']):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(module.main(), 1)

    def test_v2_artifact_verification_hash_mismatch_fails_closed(self):
        self.cp = self.make_reconciled_v2()
        self.path.write_text(json.dumps(self.cp))
        cp = json.loads(self.path.read_bytes())
        manifest = json.loads((self.root / cp['inputs']['candidate']['path']).read_bytes())
        relative, expected = manifest['parts'][0]['path'], manifest['parts'][0]['sha256']
        artifact = self.root / relative
        artifact.parent.mkdir(parents=True, exist_ok=True)
        artifact.write_bytes(b'wrong content')
        result = module.verify(self.root, self.path, verify_artifacts=True)
        self.assertFalse(result['entry_verified'])
        self.assertTrue(any(problem['path'] == relative and problem['expected_sha256'] == expected and 'hash differs' in problem['issue']
                            for problem in result['artifact_issues']))

    def test_v2_rejects_candidate_identity_and_acceptance_drift(self):
        cp = self.make_reconciled_v2()
        cp['inputs']['candidate']['sha256'] = '0' * 64
        self.path.write_text(json.dumps(cp))
        with self.assertRaisesRegex(ValueError, 'Pin changed'):
            module.verify(self.root, self.path)
        cp = self.make_reconciled_v2()
        cp['national_acceptance'] = True
        self.path.write_text(json.dumps(cp))
        with self.assertRaisesRegex(ValueError, 'acceptance'):
            module.verify(self.root, self.path)

    def test_v1_contract_remains_the_existing_verifier_path(self):
        result = self.verify()
        self.assertTrue(result['ready_for_consolidation_work'])
        self.assertFalse(result['national_acceptance'])
        self.cp['national_acceptance'] = False
        self.pin('route_proof', {'status': 'planned_only', 'new_acceptance_granted': False})
        with self.assertRaises(ValueError):
            self.verify()


class LedgerIntegrity(unittest.TestCase):
    def test_ledger_rejects_identity_symlink_and_changed_evidence(self):
        spec = importlib.util.spec_from_file_location('ops_em_entry', Path(__file__).resolve().parents[1] / 'scripts/ops-em-long-run.py')
        ops = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ops)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ops.ROOT = root
            (root / 'entry.json').write_text('{}')
            (root / 'proof.json').write_text('{"result":"useful"}')
            make_pin = lambda name: {'path': name, 'sha256': hashlib.sha256((root / name).read_bytes()).hexdigest()}
            doc = {'schema': 'curriculos/em-long-run-ledger/1', 'run_id': 'em-fixture', 'started_at': '2026-01-01T00:00:00+00:00',
                   'updated_at': '2026-01-01T00:00:00+00:00', 'entry': make_pin('entry.json'), 'last_evidence_at': '2026-01-01T00:00:00+00:00',
                   'events': [{'at': '2026-01-01T00:00:00+00:00', 'evidence': make_pin('proof.json')}]}
            path = root / 'retention.json'
            path.write_text(json.dumps(doc))
            self.assertEqual(ops.read_ledger(path, 'em-fixture')['run_id'], 'em-fixture')
            with self.assertRaisesRegex(ValueError, 'identity'):
                ops.read_ledger(path, 'em-wrong')
            alias = root / 'symlink.json'
            alias.symlink_to(path)
            with self.assertRaises(ValueError):
                ops.read_ledger(alias, 'em-fixture')
            (root / 'proof.json').write_text('changed')
            with self.assertRaisesRegex(ValueError, 'Pin changed'):
                ops.read_ledger(path, 'em-fixture')


if __name__ == '__main__':
    unittest.main()
