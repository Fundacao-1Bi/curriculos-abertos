"""Synthetic unit checks for the scoped progressive-em execution fence.

These tests use tiny temporary JSON evidence only. They never call Composer
preflight/execute, create a bundle candidate, or invoke a gate.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / 'progressive_em_operation_admission.py'
spec = importlib.util.spec_from_file_location('operation_admission', MODULE_PATH)
admission = importlib.util.module_from_spec(spec)
spec.loader.exec_module(admission)

COMPOSER_PATH = Path(__file__).resolve().parents[2] / 'scripts/compose-common-base.py'
composer_spec = importlib.util.spec_from_file_location('common_base_composer_for_admission', COMPOSER_PATH)
composer = importlib.util.module_from_spec(composer_spec)
composer_spec.loader.exec_module(composer)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class ProgressiveEmOperationAdmissionTests(unittest.TestCase):
    def test_go_v2_cli_import_path_and_duplicate_key_guards(self):
        project_root = Path(__file__).resolve().parents[2]
        code = f"""
import importlib.util, sys
from pathlib import Path
root = Path({str(project_root)!r})
pipeline = (root / 'pipeline').resolve()
sys.path = [str(root / 'scripts')] + [entry for entry in sys.path
    if entry and Path(entry).resolve() not in (root.resolve(), pipeline)]
spec = importlib.util.spec_from_file_location('go_cli_admission', root / 'pipeline/progressive_em_operation_admission.py')
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
module._ensure_pipeline_import_path(root)
import progressive_em_canonical, distribution
assert Path(progressive_em_canonical.__file__).resolve() == (root / 'pipeline/progressive_em_canonical.py').resolve()
assert Path(distribution.__file__).resolve() == (root / 'pipeline/distribution.py').resolve()
"""
        import os
        env = dict(os.environ); env.pop('PYTHONPATH', None)
        result = subprocess.run([sys.executable, '-c', code], cwd=project_root,
                                env=env, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        for raw in (b'{"state":"registered","state":"accepted"}',
                    b'{"available_bytes":1,"available_bytes":999999999999}'):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, 'Duplicate JSON object key'):
                admission._strict_entry_json(raw, 'adversarial v2 evidence')

    def test_total_dispatch_blocks_rs_only_go_only_and_mixed_deltas(self):
        def plan(metadata=(), samples=()):
            return {'source_metadata': list(metadata), 'sample_replacements': list(samples)}
        before = [
            {'item_id': admission.TARGETS.keys().__iter__().__next__(), 'source_id': 'se-curriculo-em',
             'canonical_bncc_reuse': {'review': 'old'}},
            {'item_id': 'go-item', 'source_id': 'go-dcgoem-portal-atual',
             'canonical_bncc_reuse': {'review': 'old'}},
            {'item_id': 'ca:go-dcgoem-portal-atual:06c4e5c15498253e4d6d',
             'source_id': 'go-dcgoem-portal-atual', 'canonical_bncc_reuse': {'review': 'old'}},
        ]
        after = json.loads(json.dumps(before))
        after[1]['canonical_bncc_reuse'] = {'review': 'new'}
        after[2]['canonical_bncc_reuse'] = {'review': 'new'}
        combined = plan([{'source_id': 'rs-rcg-em'}], [{'source_id': 'go-dcgoem-portal-atual'}])
        self.assertEqual(composer.classify_progressive_em_operation(combined, before, after), 'go_combined_v3')
        self.assertEqual(composer.classify_progressive_em_operation(
            plan([{'source_id': 'rs-rcg-em'}]), before, before), 'unknown')
        self.assertEqual(composer.classify_progressive_em_operation(
            plan(samples=[{'source_id': 'go-dcgoem-portal-atual'}]), before, after), 'unknown')
        se_after = json.loads(json.dumps(after))
        se_after[0]['canonical_bncc_reuse'] = {'review': 'new'}
        mixed = plan([{'source_id': 'rs-rcg-em'}], [
            {'source_id': 'se-curriculo-em'}, {'source_id': 'go-dcgoem-portal-atual'}])
        self.assertEqual(composer.classify_progressive_em_operation(mixed, before, se_after), 'mixed')

    def test_unknown_and_mixed_execution_refuse_before_preflight(self):
        for kind in ('unknown', 'mixed'):
            instance = composer.Composer.__new__(composer.Composer)
            instance.operation_kind = kind
            instance.requires_se_cn_operation_entry = False
            with self.subTest(kind=kind), patch.object(instance, 'preflight',
                    side_effect=AssertionError('preflight ran')):
                with self.assertRaisesRegex(ValueError, 'Unsupported or mixed'):
                    instance.execute()
        instance = composer.Composer.__new__(composer.Composer)
        instance.operation_kind = 'go_combined_v3'
        instance.requires_se_cn_operation_entry = False
        with patch.object(instance, 'preflight', side_effect=AssertionError('preflight ran')):
            with self.assertRaisesRegex(ValueError, 'requires an external pinned operation entry'):
                instance.execute()

    def samples(self):
        rows = []
        for i in range(16):
            sample_id = sorted(admission.TARGETS)[i] if i < 2 else f'other-{i}'
            rows.append({'item_id': sample_id, 'source_id': 'se-curriculo-em',
                         'page': i + 1, 'code': f'CODE{i}', 'text_sha256': f'{i:064x}'})
        for sample_id, target in admission.TARGETS.items():
            row = next(x for x in rows if x['item_id'] == sample_id)
            row.update(code=target['code'], page=target['page'])
        return rows

    def test_exact_target_metadata_delta_passes(self):
        before = self.samples()
        after = json.loads(json.dumps(before))
        for sample_id in admission.TARGETS:
            next(x for x in after if x['item_id'] == sample_id)['canonical_bncc_reuse'] = {'reviewed': 'pinned'}
        old, new = admission.verify_sample_delta(before, after, set(admission.TARGETS))
        self.assertEqual(set(old), set(new))
        self.assertEqual(len(old), 16)

    def test_target_text_or_page_mutation_fails(self):
        before = self.samples()
        for change in ('text_sha256', 'page'):
            after = json.loads(json.dumps(before))
            row = next(x for x in after if x['item_id'] == sorted(admission.TARGETS)[0])
            row['canonical_bncc_reuse'] = {'reviewed': 'pinned'}
            row[change] = 'mutated' if change == 'text_sha256' else 999
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'outside its one allowed'):
                admission.verify_sample_delta(before, after, set(admission.TARGETS))

    def test_non_target_change_missing_target_and_membership_change_fail(self):
        before = self.samples()
        after = json.loads(json.dumps(before))
        for sample_id in admission.TARGETS:
            next(x for x in after if x['item_id'] == sample_id)['canonical_bncc_reuse'] = {'reviewed': 'pinned'}
        after[-1]['text_sha256'] = 'f' * 64
        with self.assertRaisesRegex(ValueError, 'Non-target sample changed'):
            admission.verify_sample_delta(before, after, set(admission.TARGETS))
        with self.assertRaisesRegex(ValueError, 'Sample membership changed'):
            admission.verify_sample_delta(before, after[:-1], set(admission.TARGETS))
        changed = json.loads(json.dumps(after))
        changed[0]['item_id'] = 'unrelated'
        with self.assertRaises(ValueError):
            admission.verify_sample_delta(before, changed, set(admission.TARGETS))

    def test_gate_fence_recomputes_am_mismatch_and_fgb_failure(self):
        with tempfile.TemporaryDirectory(prefix='operation-admission-gate-') as temp:
            root = Path(temp)
            base = {'id': 'ca-b9550082c1d748039110'}
            gate_dir = root / 'var/jobs/em-national-20261117-r3'
            gate_dir.mkdir(parents=True)
            input_path = root / 'current-input.json'
            input_raw = b'{"code":"pinned"}\n'
            input_path.write_bytes(input_raw)
            gate = {'profile': 'progressive-em', 'passed': False,
                    'publication': base['id'], 'bundle_sha256': admission.BASE_MANIFEST_SHA256,
                    'checks': [
                        {'id': 'DAT-01/DAT-02/DAT-05', 'status': 'failed',
                         'details': {'errors': [{'source_id': 'am-rca-em', 'issue': 'primary_artifact_hash_mismatch'}]}},
                        {'id': 'EM-SCOPE/ESC-02', 'status': 'failed'}]}
            gate_raw = json.dumps(gate, sort_keys=True, separators=(',', ':')).encode()
            gate_path = gate_dir / 'gate-v1.json'
            gate_path.write_bytes(gate_raw)
            retention = {'resources': {'heavy_resources': [{
                'id': 'current-code-gate-test', 'state': 'completed_retained_gate_failed',
                'observed_outputs': [{'path': 'var/jobs/em-national-20261117-r3/gate-v1.json', 'sha256': sha(gate_raw)}],
                'inputs': [{'path': 'current-input.json', 'sha256': sha(input_raw)}]}]}}
            retention_raw = json.dumps(retention, sort_keys=True, separators=(',', ':')).encode()
            retention_path = gate_dir / 'retention.json'
            retention_path.write_bytes(retention_raw)
            entry = {
                'current_code_gate': {'path': 'var/jobs/em-national-20261117-r3/gate-v1.json', 'sha256': sha(gate_raw)},
                'parent_retention': {'path': 'var/jobs/em-national-20261117-r3/retention.json', 'sha256': sha(retention_raw)}}
            _, result, _ = admission._verify_gate(root.resolve(), entry, base, composer.canonical)
            self.assertFalse(result['passed'])
            gate['checks'][0]['details']['errors'] = []
            gate_raw = json.dumps(gate, sort_keys=True, separators=(',', ':')).encode()
            gate_path.write_bytes(gate_raw)
            entry['current_code_gate']['sha256'] = sha(gate_raw)
            retention['resources']['heavy_resources'][0]['observed_outputs'][0]['sha256'] = sha(gate_raw)
            retention_raw = json.dumps(retention, sort_keys=True, separators=(',', ':')).encode()
            retention_path.write_bytes(retention_raw)
            entry['parent_retention']['sha256'] = sha(retention_raw)
            with self.assertRaisesRegex(ValueError, 'AM primary-artifact mismatch'):
                admission._verify_gate(root.resolve(), entry, base, composer.canonical)

    def test_composer_requires_pinned_opt_in_before_other_execution_work(self):
        instance = composer.Composer.__new__(composer.Composer)
        instance.requires_se_cn_operation_entry = True
        instance.operation_kind = 'se_cn_v1'
        with self.assertRaisesRegex(ValueError, 'requires an external pinned operation entry'):
            instance.execute()

    def test_invalid_entry_header_fails_before_preflight(self):
        with tempfile.TemporaryDirectory(prefix='operation-entry-header-') as temp:
            root = Path(temp)
            (root / 'pipeline').mkdir()
            (root / 'pipeline/progressive_em_operation_admission.py').write_bytes(MODULE_PATH.read_bytes())
            plan_path = root / 'plan.json'
            plan_raw = b'{}'
            plan_path.write_bytes(plan_raw)
            entry_path = root / 'entry.json'
            entry_raw = b'{"schema":"wrong","operation":"wrong"}'
            entry_path.write_bytes(entry_raw)
            instance = composer.Composer.__new__(composer.Composer)
            instance.requires_se_cn_operation_entry = True
            instance.operation_kind = 'se_cn_v1'
            instance.root = root
            instance.plan_path = plan_path
            instance.plan = {}
            instance.plan_sha = sha(plan_raw)
            with patch.object(instance, 'preflight', side_effect=AssertionError('preflight ran')):
                with self.assertRaisesRegex(ValueError, 'Unsupported operation entry schema'):
                    instance.execute({'path': 'entry.json', 'sha256': sha(entry_raw)})

    def test_trigger_is_profile_independent_and_uses_multiset_semantics(self):
        before = self.samples()
        after = json.loads(json.dumps(before))
        self.assertFalse(composer.se_canonical_sample_delta_requires_entry(before, after))
        permuted = list(reversed(after))
        self.assertFalse(composer.se_canonical_sample_delta_requires_entry(before, permuted))
        # A sensitive canonical declaration edit is detected without trusting
        # the plan's profile label; ordinary legacy text edits stay unaffected.
        canonical_after = json.loads(json.dumps(before))
        target = next(x for x in canonical_after if x['item_id'] == sorted(admission.TARGETS)[0])
        target['canonical_bncc_reuse'] = {'review': 'pinned'}
        for legacy_profile in ('progressive', 'integral'):
            with self.subTest(profile=legacy_profile):
                self.assertTrue(composer.se_canonical_sample_delta_requires_entry(before, canonical_after))
        legacy_after = json.loads(json.dumps(before))
        legacy_after[-1]['text_sha256'] = 'e' * 64
        self.assertFalse(composer.se_canonical_sample_delta_requires_entry(before, legacy_after))
        for field, value in (('item_id', 'rebound-item'), ('source_id', 'other-source')):
            legacy_rebound = json.loads(json.dumps(before))
            legacy_rebound[0][field] = value
            with self.subTest(field=field):
                self.assertFalse(composer.se_canonical_sample_delta_requires_entry(before, legacy_rebound))

    def test_canonical_marker_removal_or_identity_rebind_is_sensitive(self):
        before = self.samples()
        marked = json.loads(json.dumps(before))
        target = next(x for x in marked if x['item_id'] == sorted(admission.TARGETS)[0])
        target['canonical_bncc_reuse'] = {'reviewed': 'pinned'}
        for field, value in (('item_id', 'rebound-item'), ('source_id', 'other-source')):
            rebound = json.loads(json.dumps(marked))
            next(x for x in rebound if x.get('canonical_bncc_reuse'))[field] = value
            with self.subTest(field=field):
                self.assertTrue(composer.se_canonical_sample_delta_requires_entry(marked, rebound))
        removed = json.loads(json.dumps(marked))
        removed_target = next(x for x in removed if x.get('canonical_bncc_reuse'))
        del removed_target['canonical_bncc_reuse']
        self.assertTrue(composer.se_canonical_sample_delta_requires_entry(marked, removed))

    def test_unchanged_legacy_duplicates_do_not_change_existing_profiles(self):
        before = self.samples()
        target = next(x for x in before if x['item_id'] == sorted(admission.TARGETS)[0])
        se_non_target = next(x for x in before if x.get('source_id') == 'se-curriculo-em'
                             and x['item_id'] not in admission.TARGETS)
        for duplicate in (target, se_non_target):
            duplicated = before + [json.loads(json.dumps(duplicate))]
            for rows in (duplicated, list(reversed(duplicated)),
                         [duplicated[1], duplicated[0], *duplicated[2:]]):
                for profile in ('progressive-em', 'progressive', 'integral'):
                    with self.subTest(item_id=duplicate['item_id'], profile=profile):
                        self.assertFalse(composer.se_canonical_sample_delta_requires_entry(rows, rows))

    def test_canonical_delta_with_duplicate_ids_fails_in_any_order_and_profile(self):
        before = self.samples()
        target = next(x for x in before if x['item_id'] == sorted(admission.TARGETS)[0])
        duplicate = json.loads(json.dumps(target))
        changed = json.loads(json.dumps(target))
        changed['canonical_bncc_reuse'] = {'review': 'pinned'}
        proposed = [*before, duplicate, changed]
        for rows in (proposed, list(reversed(proposed)),
                     [changed, *before, duplicate]):
            for profile in ('progressive-em', 'progressive', 'integral'):
                with self.subTest(profile=profile):
                    with self.assertRaisesRegex(ValueError, 'Duplicate relevant SE sample'):
                        composer.se_canonical_sample_delta_requires_entry(before, rows)
        duplicate_base = [*before, duplicate]
        with self.assertRaisesRegex(ValueError, 'Duplicate relevant SE sample'):
            composer.se_canonical_sample_delta_requires_entry(duplicate_base, [*before, changed])
        # Removing either copy cannot turn an ambiguous base preimage into an
        # admissible canonical change.
        for index in (0, len(duplicate_base) - 1):
            reduced = duplicate_base[:index] + duplicate_base[index + 1:]
            with self.assertRaisesRegex(ValueError, 'Duplicate relevant SE sample'):
                composer.se_canonical_sample_delta_requires_entry(duplicate_base, [*reduced, changed])

    def test_operation_entry_rejects_boolean_grant_or_unrecognized_fields(self):
        with tempfile.TemporaryDirectory(prefix='operation-entry-shape-') as temp:
            root = Path(temp)
            entry = {'schema': admission.SCHEMA, 'operation': admission.OPERATION,
                     'permission': True}
            raw = json.dumps(entry, sort_keys=True, separators=(',', ':')).encode()
            path = root / 'entry.json'
            path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, 'missing or unrecognized fields'):
                admission.validate_operation_entry(root, root / 'plan.json', {}, sha(b'plan'), {}, {},
                    {'path': 'entry.json', 'sha256': sha(raw)}, composer.canonical)


if __name__ == '__main__':
    unittest.main()
