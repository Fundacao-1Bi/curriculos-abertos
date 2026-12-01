"""Synthetic-only check for RS MAT render runner; never opens or renders a PDF."""
from pathlib import Path
import fcntl
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
RUNNER_PATH = ROOT / 'scripts/render-rs-mat-review-batch.py'
SPEC = importlib.util.spec_from_file_location('rs_mat_render_runner', RUNNER_PATH)
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class RenderBatchRunnerSyntheticTest(unittest.TestCase):
    def _completed_event_records(self):
        identity = {'dev': 1, 'ino': 2, 'uid': 3, 'gid': 4, 'mode': 0o600, 'nlink': 1}
        process = {'host': 'fixture', 'pid': 10, 'start': 't'}
        ref = {'path': 'fixture/pin.json', 'sha256': 'a' * 64}
        initial_ref = {'path': 'retention-initial.json', 'sha256': 'd' * 64}
        entry_ref = {'path': 'operation-entry.json', 'sha256': 'b' * 64}
        proof_identity = {'dev': 1, 'ino': 3, 'uid': 3, 'nlink': 1,
                          'bytes': 64, 'mtime_ns': 5}
        ledger_identity = {'dev': 1, 'ino': 4, 'uid': 3, 'nlink': 1,
                           'bytes': 64, 'mtime_ns': 5}
        payloads = [
            {'kind': 'retention-initialized', 'at': 't',
             'initial_retention_path': initial_ref['path'],
             'initial_retention_sha256': initial_ref['sha256']},
            {'kind': 'operation-entry-registered', 'at': 't',
             'operation_entry_path': entry_ref['path'], 'operation_entry_sha256': entry_ref['sha256']},
            {'kind': 'registration-registered', 'at': 't',
             'registration_path': 'registration.json', 'registration_sha256': 'a' * 64,
             'initial_retention': initial_ref, 'operation_entry': entry_ref},
            {'kind': 'lock-acquired', 'at': 't', 'lock_path': 'fixture.lock',
             'lock_identity': identity, 'process': process},
            {'kind': 'consumer-code-verified', 'at': 't', 'path': runner.CANONICAL,
             'sha256': 'c' * 64},
            {'kind': 'workcopy-evidence-verified', 'at': 't',
             'source_workcopy_proof': ref, 'workcopy_ledger': ref,
             'proof_identity': proof_identity, 'ledger_identity': ledger_identity},
            {'kind': 'inventory-before-recorded', 'at': 't', 'inventory': ref,
             'free_bytes': runner._budget()['minimum_free_bytes']},
            {'kind': 'workcopy-fd-opened', 'at': 't', 'path': runner.WORKCOPY,
             'dev': 1, 'ino': 2, 'uid': 3, 'nlink': 1, 'bytes': 64},
            {'kind': 'workcopy-fd-verified', 'at': 't', 'sha256': 'c' * 64,
             'bytes': 64, 'dev': 1, 'ino': 2, 'uid': 3, 'nlink': 1},
            {'kind': 'runtime-verified', 'at': 't', 'runtime': {
                'python_implementation': 'cpython', 'python_version': '3.11.15',
                'pymupdf_version': '1.26.7'}},
            {'kind': 'document-opened', 'at': 't', 'page_count': 287,
             'source_sha256': 'c' * 64},
        ]
        outputs = []
        for page in runner.PAGES:
            output = {'page': page, 'path': f'fixture/page-{page}.png',
                      'sha256': f'{page:064x}', 'bytes': 64,
                      'width': 10, 'height': 10, 'rotation': 0,
                      'page_rect_points': [0.0, 0.0, 4.0, 4.0],
                      'matrix': runner.MATRIX,
                      'pHYs': {'x_ppm': 7087, 'y_ppm': 7087, 'unit': 'meter'}}
            outputs.append(output)
            payloads.append({'kind': 'page-rendered', 'at': 't', **output})
        payloads.extend([
            {'kind': 'workcopy-fd-reverified', 'at': 't', 'sha256': 'c' * 64,
             'bytes': 64, 'dev': 1, 'ino': 2, 'mtime_ns': 5},
            {'kind': 'workcopy-evidence-reverified', 'at': 't',
             'source_workcopy_proof': ref, 'workcopy_ledger': ref,
             'proof_identity': proof_identity, 'ledger_identity': ledger_identity},
            {'kind': 'inventory-after-recorded', 'at': 't', 'inventory': ref,
             'free_bytes': runner._budget()['minimum_free_bytes']},
            {'kind': 'lock-released', 'at': 't', 'lock_path': 'fixture.lock',
             'lock_identity': identity, 'process': process},
            {'kind': 'completed', 'at': 't', 'outputs': outputs,
             'total_output_bytes': 320, 'workcopy_sha256_after': 'c' * 64,
             'retention_final_state': 'completed_retained'},
        ])
        records = []
        previous = None
        for payload in payloads:
            record = runner.event_envelope(len(records) + 1, previous, payload)
            records.append(record)
            previous = record['event_sha256']
        return records

    @staticmethod
    def _rechain_event_records(records):
        rebuilt = []
        previous = None
        for row in records:
            record = runner.event_envelope(len(rebuilt) + 1, previous, row['event'])
            rebuilt.append(record)
            previous = record['event_sha256']
        return rebuilt

    def test_fixture_contract_and_matrix(self):
        result = subprocess.run(
            [sys.executable, 'scripts/render-rs-mat-review-batch.py', '--self-check'],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        self.assertIn('synthetic self-check passed; no PDF opened/rendered', result.stdout)

    def test_real_render_cli_requires_exact_confirmation_before_dispatch(self):
        invalid_args = (
            ['--execute-render'],
            ['--execute-render', '--confirm-run-id', 'other-run'],
            ['--confirm-run-id', runner.RUN_ID],
            ['--self-check', '--confirm-run-id', runner.RUN_ID],
        )
        for args in invalid_args:
            with self.subTest(args=args):
                with patch.object(sys, 'argv', ['render-rs-mat-review-batch.py', *args]), \
                        patch.object(runner, 'execute_batch') as execute:
                    with self.assertRaises(SystemExit):
                        runner.main()
                    execute.assert_not_called()

    def test_real_render_cli_routes_only_exact_confirmed_run_to_executor(self):
        args = ['render-rs-mat-review-batch.py', '--execute-render',
                '--confirm-run-id', runner.RUN_ID]
        with patch.object(sys, 'argv', args), patch.object(runner, 'execute_batch') as execute:
            runner.main()
            execute.assert_called_once_with(_cli_confirmation=runner.RUN_ID)

    def test_executor_rejects_call_without_cli_confirmation(self):
        with patch.object(runner, '_check_inputs') as check_inputs:
            with self.assertRaisesRegex(RuntimeError, 'exact CLI run confirmation'):
                runner.execute_batch()
            check_inputs.assert_not_called()

    def test_directory_fd_walk_rejects_symlinked_parent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'real' / 'nested').mkdir(parents=True)
            (root / 'real' / 'nested' / 'input.json').write_text('{"ok":true}')
            (root / 'alias').symlink_to(root / 'real', target_is_directory=True)
            with patch.object(runner, 'ROOT', root):
                raw, _ = runner.read_project_file('real/nested/input.json')
                self.assertEqual(raw, b'{"ok":true}')
                with self.assertRaises(OSError):
                    runner.read_project_file('alias/nested/input.json')

    def test_workcopy_proof_and_ledger_must_bind_exactly(self):
        runtime = {'python_implementation': 'cpython', 'python_version': '3.11.15',
                   'pymupdf_version': '1.26.7',
                   'module_sha256': {name: 'a' * 64 for name in (
                       'pipeline/source_pdf_workspace.py', 'pipeline/progressive_em_workcopy.py',
                       'pipeline/progressive_em_canonical.py', 'pipeline/progressive_census.py',
                       'pipeline/progressive_delivery.py', 'pipeline/release_check.py')}}
        manifest = {'id': 'ca-05775771f45d98015cfe', 'sources': [{
            'id': 'rs-rcg-em', 'uf': 'RS', 'stages': ['EM'],
            'sha256': runner.SOURCE_SHA256, 'bytes': 2027651,
            'pages': 287, 'local_path': 'data/raw/RS/rs-rcg-em.pdf'}]}
        ledger = {'schema': 'curriculos/source-pdf-work/1',
                  'run_id': runner.WORKCOPY_JOB_ID, 'owner': os.getuid(),
                  'purpose': 'review', 'started_at': '2026-11-19T00:00:00+00:00',
                  'state': 'work_copy_ready', 'manifest': runner.MANIFEST,
                  'manifest_sha256': runner.MANIFEST_SHA256,
                  'source_id': 'rs-rcg-em', 'source_sha256': runner.SOURCE_SHA256,
                  'declared_pdf': 'data/raw/RS/rs-rcg-em.pdf',
                  'input_pdf': f'var/source-pdfs/{runner.SOURCE_SHA256}/source.pdf',
                  'protected_pdf': f'var/source-pdfs/{runner.SOURCE_SHA256}/source.pdf',
                  'work_pdf': runner.WORKCOPY, 'pdf_peak_additional_bytes': 2027651,
                  'finished_at': '2026-11-19T00:00:01+00:00',
                  'retention': 'preserve protected PDF; review work file at end of job'}
        ledger_sha = runner.sha256_bytes(runner.canonical_json(ledger))
        proof = {
            'schema': 'curriculos/source-pdf-workcopy-proof/1',
            'manifest': {'path': runner.MANIFEST, 'sha256': runner.MANIFEST_SHA256,
                         'publication': manifest['id']},
            'source': {'id': 'rs-rcg-em', 'uf': 'RS', 'stages': ['EM'],
                       'sha256': runner.SOURCE_SHA256, 'page_count': 287,
                       'bytes': 2027651, 'declared_local_path': 'data/raw/RS/rs-rcg-em.pdf'},
            'workcopy': {'path': runner.WORKCOPY, 'sha256': runner.SOURCE_SHA256,
                         'bytes': 2027651, 'dev': 1, 'ino': 2,
                         'uid': os.getuid(), 'nlink': 1},
            'workspace_ledger': {'path': runner.WORK_LEDGER,
                                 'run_id': runner.WORKCOPY_JOB_ID,
                                 'sha256': ledger_sha, 'uid': os.getuid()},
            'owner': {'owner_actor_id': '/root/ac_dep', 'owner_uid': os.getuid()},
            'runtime': runtime,
            'anchor_policy': {'physical_pages': list(runner.PAGES),
                              'normalizer': 'whitespace-slash-casefold-v1'},
        }
        proof_sha = runner.sha256_bytes(runner.canonical_json(proof))
        proof_ref = {'path': runner.WORKCOPY_PROOF, 'sha256': proof_sha}
        ledger_ref = {'path': runner.WORK_LEDGER, 'sha256': ledger_sha,
                      'run_id': runner.WORKCOPY_JOB_ID, 'uid': os.getuid()}
        runner.validate_workcopy_binding(proof, ledger, manifest, proof_ref=proof_ref,
                                         ledger_ref=ledger_ref, expected_runtime=runtime)
        bad = dict(ledger, work_pdf='elsewhere.pdf')
        with self.assertRaises(ValueError):
            runner.validate_workcopy_binding(proof, bad, manifest, proof_ref=proof_ref,
                                             ledger_ref=ledger_ref, expected_runtime=runtime)
        with self.assertRaises(ValueError):
            runner.validate_workcopy_binding(proof, ledger, manifest,
                proof_ref={'path': 'elsewhere/proof.json', 'sha256': proof_sha},
                ledger_ref=ledger_ref, expected_runtime=runtime)
        with self.assertRaises(ValueError):
            runner.validate_workcopy_binding(proof, ledger, manifest, proof_ref=proof_ref,
                ledger_ref=ledger_ref, expected_runtime={**runtime, 'python_version': '3.9.1'})

    def test_approved_profile_is_closed_and_matches_runner(self):
        profile = {'schema': runner.ADMISSION_SCHEMA, 'profile_id': runner.PROFILE_ID,
                   'executor_path': 'scripts/render-rs-mat-review-batch.py',
                   'executor_sha256': 'a' * 64,
                   'runtime': {'python_implementation': 'cpython',
                               'python_version': '3.11.15', 'pymupdf_version': '1.26.7'},
                   'dpi': 180, 'colorspace': 'RGB', 'alpha': False,
                   'pages': [191, 192, 193, 194, 195], 'matrix': [2.5, 0, 0, 2.5, 0, 0]}
        runner.validate_admission_profile(profile, 'a' * 64)
        with self.assertRaises(RuntimeError):
            runner.validate_admission_profile(dict(profile, executor_sha256='b' * 64), 'a' * 64)
        with self.assertRaises(RuntimeError):
            runner.validate_admission_profile(dict(profile, extra='not-allowed'), 'a' * 64)

    def test_executor_requires_consumer_v3_and_exact_profile_pin(self):
        accepted = ("MAT_VISUAL_RENDER_BATCH_SCHEMA_V3 = "
                    "'curriculos/rs-mat-page-render-batch/3'\n"
                    "MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256 = '" + 'a' * 64 + "'\n").encode()
        runner.validate_consumer_render_admission(accepted, {'path': runner.ADMISSION_PROFILE,
                                                              'sha256': 'a' * 64})
        stale_profile = accepted.replace(b'a' * 64, b'b' * 64)
        with self.assertRaises(RuntimeError):
            runner.validate_consumer_render_admission(stale_profile,
                {'path': runner.ADMISSION_PROFILE, 'sha256': 'a' * 64})
        wrong_schema = accepted.replace(b'page-render-batch/3', b'page-render-batch/2')
        with self.assertRaises(RuntimeError):
            runner.validate_consumer_render_admission(wrong_schema,
                {'path': runner.ADMISSION_PROFILE, 'sha256': 'a' * 64})

    def test_executor_rejects_nested_or_dead_render_pin_assignments(self):
        profile_sha = 'a' * 64
        stale = ("MAT_VISUAL_RENDER_BATCH_SCHEMA_V3 = "
                 "'curriculos/rs-mat-page-render-batch/2'\n"
                 "MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256 = '" + profile_sha + "'\n")
        nested_override = (stale + "def hidden():\n"
                           "    MAT_VISUAL_RENDER_BATCH_SCHEMA_V3 = "
                           "'curriculos/rs-mat-page-render-batch/3'\n")
        dead_override = (stale + "if False:\n"
                         "    MAT_VISUAL_RENDER_BATCH_SCHEMA_V3 = "
                         "'curriculos/rs-mat-page-render-batch/3'\n")
        for source in (nested_override, dead_override):
            with self.subTest(source=source), self.assertRaises(RuntimeError):
                runner.validate_consumer_render_admission(
                    source.encode(), {'path': runner.ADMISSION_PROFILE, 'sha256': profile_sha})

    def test_initial_retention_is_durable_before_run_directory_creation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'var' / 'jobs').mkdir(parents=True)
            with patch.object(runner, 'ROOT', root):
                initial = {'schema': runner.RETENTION_SCHEMA, 'run_id': runner.RUN_ID,
                           'state': 'admitting'}
                initial_ref, raw = runner._register_initial_retention(initial)
                self.assertEqual(initial_ref['path'], runner.INITIAL_RETENTION_PATH)
                self.assertEqual((root / runner.INITIAL_RETENTION_PATH).read_bytes(), raw)
                self.assertFalse((root / 'var' / 'jobs' / runner.RUN_ID).exists())
                real_mkdir = os.mkdir
                observed = []

                def guarded_mkdir(name, *args, **kwargs):
                    if name == runner.RUN_ID:
                        observed.append((root / runner.INITIAL_RETENTION_PATH).exists())
                    return real_mkdir(name, *args, **kwargs)

                with patch.object(runner.os, 'mkdir', side_effect=guarded_mkdir):
                    run_fd = runner._create_run_directory_after_initial_retention(initial_ref)
                os.close(run_fd)
                self.assertEqual(observed, [True])
                self.assertTrue((root / 'var' / 'jobs' / runner.RUN_ID).is_dir())

    def test_failed_run_directory_creation_retains_preregistration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'var' / 'jobs').mkdir(parents=True)
            with patch.object(runner, 'ROOT', root):
                initial = {'schema': runner.RETENTION_SCHEMA, 'run_id': runner.RUN_ID,
                           'state': 'admitting'}
                initial_ref, _ = runner._register_initial_retention(initial)
                with patch.object(runner.os, 'mkdir', side_effect=OSError('synthetic mkdir failure')):
                    with self.assertRaises(OSError):
                        runner._create_run_directory_after_initial_retention(initial_ref)
                self.assertTrue((root / runner.INITIAL_RETENTION_PATH).is_file())
                self.assertFalse((root / 'var' / 'jobs' / runner.RUN_ID).exists())
                with patch.object(runner.os, 'mkdir', wraps=os.mkdir):
                    runner._record_preflight_failure(initial_ref, OSError('synthetic mkdir failure'))
                failure = json.loads((root / runner.PREFLIGHT_FAILURE_PATH).read_text())
                self.assertEqual(failure['initial_retention'], initial_ref)
                self.assertEqual(failure['state'], 'failed_retained')
                self.assertEqual(failure['initial_retention_status'], 'verified_present')

    def test_r0_post_link_directory_fsync_failure_writes_verified_failure_sidecar(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'var' / 'jobs').mkdir(parents=True)
            with patch.object(runner, 'ROOT', root):
                initial = {'schema': runner.RETENTION_SCHEMA, 'run_id': runner.RUN_ID,
                           'state': 'admitting'}
                real_fsync = os.fsync
                calls = {'count': 0}

                def fail_second_fsync(fd):
                    calls['count'] += 1
                    if calls['count'] == 2:
                        raise OSError('synthetic directory fsync failure after R0 link')
                    return real_fsync(fd)

                with patch.object(runner.os, 'fsync', side_effect=fail_second_fsync):
                    with self.assertRaisesRegex(OSError, 'after R0 link'):
                        runner._register_initial_retention(initial)
                r0 = root / runner.INITIAL_RETENTION_PATH
                failure_path = root / runner.PREFLIGHT_FAILURE_PATH
                self.assertTrue(r0.is_file())
                self.assertTrue(failure_path.is_file())
                failure = json.loads(failure_path.read_text())
                self.assertEqual(failure['initial_retention_status'], 'verified_present')
                self.assertEqual(failure['initial_retention']['path'], runner.INITIAL_RETENTION_PATH)
                self.assertEqual(failure['initial_retention']['sha256'],
                                 runner.sha256_bytes(r0.read_bytes()))

    def test_registration_binds_exact_r0_and_entry_and_revalidates_under_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'var' / 'jobs' / runner.RUN_ID).mkdir(parents=True)
            with patch.object(runner, 'ROOT', root):
                initial = runner._retention_initial(
                    {'manifest': {'path': runner.MANIFEST, 'sha256': runner.MANIFEST_SHA256}},
                    {'path': 'scripts/render-rs-mat-review-batch.py', 'sha256': 'a' * 64})
                initial_bytes = runner.canonical_json(initial)
                initial_ref = {'path': runner.INITIAL_RETENTION_PATH,
                               'sha256': runner.sha256_bytes(initial_bytes)}
                entry = {
                    'schema': runner.OPERATION_ENTRY_SCHEMA, 'run_id': runner.RUN_ID,
                    'owner': initial['owner'], 'manifest': initial['inputs']['manifest'],
                    'source_workcopy_proof': {'path': runner.WORKCOPY_PROOF, 'sha256': 'b' * 64},
                    'workcopy_ledger': {'path': runner.WORK_LEDGER, 'sha256': 'c' * 64},
                    'canonical_code': {'path': runner.CANONICAL, 'sha256': 'd' * 64},
                    'source': {'source_id': 'rs-rcg-em'}, 'admission_profile': {},
                    'executor': {}, 'runtime': {}, 'pages': list(runner.PAGES),
                    'render_options': {}, 'resources': {
                        'initial_retention': runner.INITIAL_RETENTION_PATH},
                    'budget': runner._budget(), 'registered_at': runner.now(),
                }
                entry_bytes = runner.canonical_json(entry)
                entry_ref = {'path': f'var/jobs/{runner.RUN_ID}/operation-entry.json',
                             'sha256': runner.sha256_bytes(entry_bytes)}
                registration = {'schema': runner.REGISTRATION_SCHEMA,
                    'run_id': runner.RUN_ID, 'initial_retention': initial_ref,
                    'operation_entry': entry_ref, 'registered_at': runner.now()}
                registration_bytes = runner.canonical_json(registration)
                registration_ref = {'path': f'var/jobs/{runner.RUN_ID}/registration.json',
                                    'sha256': runner.sha256_bytes(registration_bytes)}
                for path, raw in ((initial_ref['path'], initial_bytes),
                                  (entry_ref['path'], entry_bytes),
                                  (registration_ref['path'], registration_bytes)):
                    dir_fd = runner.open_project_dir(str(Path(path).parent), create=True)
                    try:
                        runner.write_new_at(dir_fd, Path(path).name, raw)
                    finally:
                        os.close(dir_fd)
                runner.validate_registration_binding(initial_bytes, entry_bytes,
                    registration_bytes, initial_ref, entry_ref, registration_ref)
                runner._revalidate_registration_files(initial_ref, entry_ref, registration_ref)
                altered = dict(entry, pages=[191])
                entry_path = root / entry_ref['path']
                entry_path.unlink()
                entry_path.write_bytes(runner.canonical_json(altered))
                with self.assertRaises(RuntimeError):
                    runner._revalidate_registration_files(initial_ref, entry_ref, registration_ref)

    def test_write_new_at_fsyncs_file_and_containing_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            dir_fd = os.open(directory, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
            try:
                real_fsync = os.fsync
                with patch.object(runner.os, 'fsync', wraps=real_fsync) as fsync:
                    runner.write_new_at(dir_fd, 'pinned.json', b'{"ok":true}')
                self.assertGreaterEqual(fsync.call_count, 2)
                self.assertEqual(Path(directory, 'pinned.json').read_bytes(), b'{"ok":true}')
            finally:
                os.close(dir_fd)

    def test_atomic_replace_fsyncs_directory_after_rename(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'var' / 'jobs').mkdir(parents=True)
            target = root / 'var' / 'jobs' / 'retention.json'
            target.write_bytes(b'old')
            with patch.object(runner, 'ROOT', root):
                real_fsync = os.fsync
                with patch.object(runner.os, 'fsync', wraps=real_fsync) as fsync:
                    runner.atomic_replace(target, b'new')
                self.assertGreaterEqual(fsync.call_count, 2)
                self.assertEqual(target.read_bytes(), b'new')

    def test_registration_budget_reserves_peak_and_output_after_twenty_gib(self):
        expected = 20 * 1024**3 + runner.ESTIMATED_PEAK_ADDITIONAL_BYTES + runner.MAX_OUTPUT_BYTES
        self.assertEqual(runner._budget()['minimum_free_bytes'], expected)
        registration = runner._retention_initial(
            {'manifest': {'path': runner.MANIFEST, 'sha256': runner.MANIFEST_SHA256}},
            {'path': 'scripts/render-rs-mat-review-batch.py', 'sha256': 'a' * 64})
        self.assertEqual(registration['state'], 'admitting')
        self.assertNotIn('operation_entry', registration)
        self.assertEqual(registration['budget']['minimum_free_bytes'], expected)

    def test_png_density_chunk_is_unique_and_exact(self):
        def chunk(kind, payload):
            return (len(payload).to_bytes(4, 'big') + kind + payload +
                    (runner.zlib.crc32(kind + payload) & 0xffffffff).to_bytes(4, 'big'))
        ihdr = (2).to_bytes(4, 'big') + (3).to_bytes(4, 'big') + bytes([8, 2, 0, 0, 0])
        png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) +
               chunk(b'IDAT', b'') + chunk(b'IEND', b''))
        with_density, density = runner._png_with_phys(png, 180)
        self.assertEqual(density, {'x_ppm': 7087, 'y_ppm': 7087, 'unit': 'meter'})
        self.assertEqual(runner._png_metadata(with_density),
                         (2, 3, {'x_ppm': 7087, 'y_ppm': 7087, 'unit': 'meter'}))
        with self.assertRaises(ValueError):
            runner._png_with_phys(with_density, 180)

    def test_failure_journal_can_end_at_any_valid_prefix(self):
        first = {'kind': 'retention-initialized', 'at': 't',
                 'initial_retention_path': 'retention-initial.json',
                 'initial_retention_sha256': 'a' * 64}
        failed = {'kind': 'failed', 'at': 't', 'error_type': 'RuntimeError', 'error': 'fixture'}
        first_row = runner.event_envelope(1, None, first)
        fail_row = runner.event_envelope(2, first_row['event_sha256'], failed)
        self.assertEqual(len(runner.validate_event_sequence([first_row, fail_row])), 2)
        with self.assertRaises(ValueError):
            runner.validate_event_sequence([first_row, fail_row], require_completed=True)

    def test_failure_prefix_and_failed_payload_keysets_are_always_checked(self):
        first = {'kind': 'retention-initialized', 'at': 't',
                 'initial_retention_path': 'retention-initial.json',
                 'initial_retention_sha256': 'a' * 64}
        bad_first = dict(first, unexpected='field')
        bad_first_row = runner.event_envelope(1, None, bad_first)
        with self.assertRaises(ValueError):
            runner.validate_event_sequence([bad_first_row])
        first_row = runner.event_envelope(1, None, first)
        failed = {'kind': 'failed', 'at': 't', 'error_type': 'RuntimeError',
                  'error': 'fixture', 'unexpected': 'field'}
        failed_row = runner.event_envelope(2, first_row['event_sha256'], failed)
        with self.assertRaises(ValueError):
            runner.validate_event_sequence([first_row, failed_row])

    def test_failure_event_cannot_exist_without_registered_prefix(self):
        failed = {'kind': 'failed', 'at': 't', 'error_type': 'RuntimeError', 'error': 'fixture'}
        row = runner.event_envelope(1, None, failed)
        with self.assertRaises(ValueError):
            runner.validate_event_sequence([row])

    def test_completed_event_replay_requires_same_lock_identity_and_process(self):
        valid_records = self._completed_event_records()
        self.assertEqual(len(runner.validate_event_sequence(
            valid_records, require_completed=True)), len(valid_records))
        for field, value in (
                ('lock_identity', {'dev': 1, 'ino': 99, 'uid': 3, 'gid': 4,
                                   'mode': 0o600, 'nlink': 1}),
                ('process', {'host': 'other', 'pid': 10, 'start': 't'})):
            with self.subTest(field=field):
                changed = [dict(row, event=dict(row['event'])) for row in valid_records]
                release = next(row for row in changed
                               if row['event']['kind'] == 'lock-released')
                release['event'][field] = value
                rebuilt = self._rechain_event_records(changed)
                with self.assertRaisesRegex(ValueError, 'lock lifecycle event'):
                    runner.validate_event_sequence(rebuilt, require_completed=True)

    def test_registration_replay_requires_exact_initial_retention_and_entry_refs(self):
        records = self._completed_event_records()
        changed = [dict(row, event=dict(row['event'])) for row in records]
        registration = next(row for row in changed
                            if row['event']['kind'] == 'registration-registered')
        registration['event']['operation_entry'] = {
            'path': 'other/operation-entry.json', 'sha256': 'f' * 64}
        rebuilt = self._rechain_event_records(changed)
        with self.assertRaisesRegex(ValueError, 'immutable registration'):
            runner.validate_event_sequence(rebuilt, require_completed=True)

    def test_lock_release_closes_even_when_release_journal_write_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'var' / 'jobs').mkdir(parents=True)
            lock_path = root / 'var/jobs/test.lock'
            lock_path.write_text('')
            process = {'host': 'fixture', 'pid': 1, 'start': 't'}
            with patch.object(runner, 'ROOT', root), patch.object(runner, 'LOCK', lock_path):
                fd = os.open(lock_path, os.O_RDWR | os.O_APPEND)
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                st = os.fstat(fd)
                identity = {'dev': st.st_dev, 'ino': st.st_ino, 'uid': st.st_uid,
                            'gid': st.st_gid, 'mode': 0o644, 'nlink': 1}
                with patch.object(runner, '_append_lock', side_effect=OSError('synthetic write failure')):
                    result = runner._release_lock(fd, process, identity)
                self.assertIn('synthetic write failure', result)
                other = os.open(lock_path, os.O_RDWR)
                try:
                    fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(other, fcntl.LOCK_UN)
                finally:
                    os.close(other)

    def test_lock_release_closes_descriptor_when_unlock_raises(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'var' / 'jobs').mkdir(parents=True)
            lock_path = root / 'var/jobs/test.lock'
            lock_path.touch(mode=0o600)
            with patch.object(runner, 'ROOT', root), patch.object(runner, 'LOCK', lock_path):
                fd, process, identity = runner._acquire_lock()
                real_flock = fcntl.flock

                def fail_unlock(descriptor, operation):
                    if operation == fcntl.LOCK_UN:
                        raise OSError('synthetic LOCK_UN failure')
                    return real_flock(descriptor, operation)

                with patch.object(runner.fcntl, 'flock', side_effect=fail_unlock):
                    with self.assertRaisesRegex(OSError, 'synthetic LOCK_UN failure'):
                        runner._release_lock(fd, process, identity)
                with self.assertRaises(OSError):
                    os.fstat(fd)
                other = os.open(lock_path, os.O_RDWR)
                try:
                    fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(other, fcntl.LOCK_UN)
                finally:
                    os.close(other)

    def test_lock_journal_binds_same_descriptor_until_release(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'var' / 'jobs').mkdir(parents=True)
            lock_path = root / 'var/jobs/test.lock'
            lock_path.touch(mode=0o600)
            with patch.object(runner, 'ROOT', root), patch.object(runner, 'LOCK', lock_path):
                fd, process, identity = runner._acquire_lock()
                self.assertIsNone(runner._release_lock(fd, process, identity))
                events = [json.loads(line) for line in lock_path.read_text().splitlines()]
                self.assertEqual([event['state'] for event in events], ['held', 'released'])
                self.assertEqual(events[0]['process'], events[1]['process'])
                self.assertEqual(identity['ino'], os.stat(lock_path).st_ino)
                self.assertEqual(identity['dev'], os.stat(lock_path).st_dev)

    def test_canonical_lock_open_rejects_symlink_final_component(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'var' / 'jobs').mkdir(parents=True)
            target = root / 'outside.lock'
            target.write_text('')
            link = root / 'var/jobs/test.lock'
            link.symlink_to(target)
            with patch.object(runner, 'ROOT', root), patch.object(runner, 'LOCK', link):
                with self.assertRaises(OSError):
                    runner._acquire_lock()
            self.assertEqual(target.read_text(), '')

    def test_cleanup_attempts_all_fds_when_lock_logging_and_mapping_close_fail(self):
        class FailingMapping:
            def close(self):
                raise OSError('synthetic mapping close failure')

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'var' / 'jobs').mkdir(parents=True)
            lock_path = root / 'var/jobs/test.lock'
            lock_path.touch(mode=0o600)
            work_path = root / 'work.bin'
            work_path.write_bytes(b'x')
            run_fd = os.open(root, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
            parent_fd = os.open(root, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
            work_fd = os.open(work_path, os.O_RDONLY)
            with patch.object(runner, 'ROOT', root), patch.object(runner, 'LOCK', lock_path):
                lock_fd = os.open(lock_path, os.O_RDWR | os.O_APPEND)
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                st = os.fstat(lock_fd)
                identity = {'dev': st.st_dev, 'ino': st.st_ino, 'uid': st.st_uid,
                            'gid': st.st_gid, 'mode': 0o600, 'nlink': 1}
                process = {'host': 'fixture', 'pid': 1, 'start': 't'}
                with patch.object(runner, '_append_lock', side_effect=OSError('synthetic log failure')):
                    errors = runner._cleanup_resources(FailingMapping(), work_fd, parent_fd,
                                                       lock_fd, process, identity, run_fd)
                self.assertTrue(any('mmap close' in error for error in errors))
                self.assertTrue(any('workspace lock journal' in error for error in errors))
                for fd in (work_fd, parent_fd, lock_fd, run_fd):
                    with self.assertRaises(OSError):
                        os.fstat(fd)
                other = os.open(lock_path, os.O_RDWR)
                try:
                    fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(other, fcntl.LOCK_UN)
                finally:
                    os.close(other)


if __name__ == '__main__':
    unittest.main()
