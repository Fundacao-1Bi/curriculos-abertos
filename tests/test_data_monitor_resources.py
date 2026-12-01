"""Process-monitor regression tests; no database, Docker or extraction."""
import importlib.util
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/data-monitor-resources.py'
SPEC = importlib.util.spec_from_file_location('data_monitor_resources', SCRIPT)
MONITOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MONITOR)


def proc(pid, parent, command, start='Thu Nov 5 01:00:00 2026'):
    return {'pid': pid, 'parent_pid': parent, 'rss_bytes': 1024, 'started_at_ps': start, '_command': command}


class MonitorSelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='curriculos-monitor-fixture-')
        self.root = Path(self.tmp.name)
        (self.root / 'pipeline').mkdir()
        (self.root / 'pipeline/ingest.py').write_text('import time; time.sleep(10)\n')
        (self.root / 'pipeline/batch.py').write_text('')

    def tearDown(self):
        self.tmp.cleanup()

    def select(self, table, names=None, cwd=None):
        names = names or {pid: 'python3' for pid in table}
        return MONITOR.matching_roots(table, 'task-1', self.root,
                                      executable=lambda pid: names.get(pid, ''),
                                      cwd=lambda pid: self.root if cwd is None else cwd)

    def test_exact_script_subcommand_and_job_id_only(self):
        valid = [
            'python3 pipeline/ingest.py extract --source x --job-id task-1',
            'python3 -u pipeline/batch.py --job-id=task-1 --workers 1',
            f'python3 {self.root}/pipeline/ingest.py extract --job-id task-1',
        ]
        for command in valid:
            with self.subTest(command=command):
                self.assertEqual(self.select({10: proc(10, 1, command)}), [10])
        invalid = [
            'python3 pipeline/ingest.py ingest --job-id task-1',
            'python3 pipeline/ingest.py extract --job-id task-10',
            'python3 pipeline/ingest.py extract --job-id task-1 --job-id other',
            'python3 -c "pipeline/ingest.py extract --job-id task-1"',
            'python3 scripts/data-monitor-resources.py --job-id task-1',
            'python3 pipeline/ingest.py extract --source task-1',
            'python3 pipeline/ingest.py extract --job-id "task-1',
        ]
        for command in invalid:
            with self.subTest(command=command):
                self.assertEqual(self.select({10: proc(10, 1, command)}), [])

    def test_shell_supervisor_and_monitor_never_match(self):
        table = {
            10: proc(10, 1, 'zsh -c "python3 pipeline/ingest.py extract --job-id task-1"'),
            11: proc(11, 10, 'python3 pipeline/ingest.py extract --job-id task-1'),
            12: proc(12, 10, 'python3 scripts/data-monitor-resources.py --job-id task-1'),
            13: proc(13, 11, 'python3 multiprocessing worker'),
        }
        roots = self.select(table, {10: 'zsh', 11: 'Python', 12: 'Python', 13: 'Python'})
        self.assertEqual(roots, [11])
        self.assertEqual(MONITOR.descendants(table, roots), {11, 13})
        self.assertNotIn('_command', MONITOR.public_process(table[11]))

    def test_foreign_workspace_and_unreadable_cwd_fail_closed(self):
        table = {10: proc(10, 1, 'python3 pipeline/ingest.py extract --job-id task-1')}
        with tempfile.TemporaryDirectory(prefix='foreign-monitor-') as other:
            foreign = Path(other)
            (foreign / 'pipeline').mkdir()
            (foreign / 'pipeline/ingest.py').write_text('')
            self.assertEqual(self.select(table, cwd=foreign), [])
        with self.assertRaisesRegex(RuntimeError, 'script path'):
            self.select(table, cwd=Path('/'))
        with self.assertRaisesRegex(RuntimeError, 'working directory'):
            MONITOR.matching_roots(table, 'task-1', self.root,
                executable=lambda _: 'Python', cwd=lambda _: None)
        with self.assertRaisesRegex(RuntimeError, 'executable'):
            MONITOR.matching_roots(table, 'task-1', self.root,
                executable=lambda _: '', cwd=lambda _: self.root)
        self.assertEqual(self.select(table, names={10: 'zsh'}), [])

    def test_parse_lstart_and_skip_bad_processes(self):
        result = MONITOR.parse_process_table(' 12 1 12 Thu Nov  5 01:59:33 2026 python3 pipeline/batch.py --job-id task-1\nnot a process\n')
        self.assertEqual(result[12]['started_at_ps'], 'Thu Nov 5 01:59:33 2026')
        self.assertEqual(result[12]['rss_bytes'], 12 * 1024)

    def test_suspension_targets_only_verified_tree(self):
        table = {10: proc(10, 1, 'root'), 11: proc(11, 10, 'worker'),
                 12: proc(12, 11, 'grandchild'), 13: proc(13, 1, 'unrelated')}
        calls = []
        stopped, error = MONITOR.suspend_verified(table, table, 10, self_pid=99,
            send=lambda pid, sig: calls.append((pid, sig)))
        self.assertIsNone(error)
        self.assertEqual(calls, [(10, signal.SIGSTOP), (11, signal.SIGSTOP), (12, signal.SIGSTOP)])
        self.assertEqual([p['pid'] for p in stopped], [10, 11, 12])

    def test_reused_pid_new_descendant_or_monitor_in_tree_never_signalled(self):
        original = {10: proc(10, 1, 'root'), 11: proc(11, 10, 'worker')}
        cases = [
            {10: proc(10, 1, 'root', 'Fri Nov 6 01:00:00 2026'), 11: original[11]},
            {**original, 12: proc(12, 10, 'new worker')},
            {10: original[10], 11: proc(11, 3, 'reparented')},
        ]
        for changed in cases:
            calls = []
            with self.assertRaises(RuntimeError):
                MONITOR.suspend_verified(original, changed, 10, self_pid=99,
                                         send=lambda *args: calls.append(args))
            self.assertEqual(calls, [])
        with self.assertRaises(RuntimeError):
            MONITOR.suspend_verified(original, original, 10, self_pid=11,
                                     send=lambda *_: self.fail('monitor must not be suspended'))

    def test_unseen_job_fails_and_seen_job_exits_only_when_gone(self):
        (self.root / 'var/jobs').mkdir(parents=True)
        process = proc(10, 1, 'python3 pipeline/ingest.py extract --job-id task-1')
        args = ['monitor', '--job-id', 'task-1', '--minimum-free-gib', '0']
        with patch.object(MONITOR, 'ROOT', self.root), patch.object(sys, 'argv', args), \
             patch.object(MONITOR, 'read_process_table', return_value={}), \
             patch.object(MONITOR, 'matching_roots', return_value=[]):
            self.assertEqual(MONITOR.main(), 2)
        import json
        self.assertEqual(json.loads((self.root / 'var/jobs/task-1-resources.json').read_text())['status'], 'target_not_observed')
        with patch.object(MONITOR, 'ROOT', self.root), patch.object(sys, 'argv', args), \
             patch.object(MONITOR, 'read_process_table', side_effect=[{10: process}, {}]), \
             patch.object(MONITOR, 'matching_roots', side_effect=[[10], []]), \
             patch.object(MONITOR.time, 'sleep'):
            self.assertEqual(MONITOR.main(), 0)
        self.assertEqual(json.loads((self.root / 'var/jobs/task-1-resources.json').read_text())['status'], 'tree_no_longer_observed')

    def test_monitor_exits_after_real_synthetic_job_not_shell_or_self(self):
        (self.root / 'scripts').mkdir()
        (self.root / 'var/jobs').mkdir(parents=True)
        script = self.root / 'scripts/data-monitor-resources.py'
        script.write_bytes(SCRIPT.read_bytes())
        child_script = self.root / 'pipeline/ingest.py'
        child_script.write_text('import time; time.sleep(1)\n')
        supervisor = subprocess.Popen(['/bin/sh', '-c', '"$@" & wait', 'fixture', sys.executable,
                                       str(child_script), 'extract', '--job-id', 'task-1'], cwd=self.root)
        try:
            # The shell stays alive; only its Python child is the target.
            target = None
            for _ in range(100):
                table = MONITOR.read_process_table()
                matches = MONITOR.matching_roots(table, 'task-1', self.root)
                if matches:
                    self.assertEqual(len(matches), 1)
                    target = matches[0]
                    break
                time.sleep(0.02)
            self.assertIsNotNone(target)
            self.assertNotEqual(target, supervisor.pid)
            result = subprocess.run([sys.executable, str(script), '--job-id', 'task-1',
                                     '--interval', '5', '--minimum-free-gib', '0'],
                                    cwd=self.root, capture_output=True, text=True, timeout=9)
            self.assertEqual(result.returncode, 0, result.stderr)
            import json
            samples = [json.loads(line) for line in (self.root / 'var/jobs/task-1-resources.jsonl').read_text().splitlines()]
            self.assertGreaterEqual(len(samples), 2)
            self.assertEqual([p['pid'] for p in samples[0]['processes']], [target])
            self.assertNotIn(supervisor.pid, [p['pid'] for sample in samples for p in sample['processes']])
            self.assertEqual(samples[-1]['processes'], [])
        finally:
            if supervisor.poll() is None:
                supervisor.terminate()
            supervisor.wait(timeout=5)

    def test_pause_receipt_does_not_claim_quiescence(self):
        (self.root / 'var/jobs').mkdir(parents=True)
        root = proc(10, 1, 'root')
        args = ['monitor', '--job-id', 'task-1', '--minimum-free-gib', '20']
        usage = __import__('collections').namedtuple('Usage', 'total used free')(100, 99, 1)
        with patch.object(MONITOR, 'ROOT', self.root), patch.object(sys, 'argv', args), \
             patch.object(MONITOR, 'read_process_table', side_effect=[{10: root}, {10: root}]), \
             patch.object(MONITOR, 'matching_roots', return_value=[10]), \
             patch.object(MONITOR.shutil, 'disk_usage', return_value=usage), \
             patch.object(MONITOR, 'suspend_verified', return_value=([MONITOR.public_process(root)], None)):
            self.assertEqual(MONITOR.main(), 75)
        import json
        report = json.loads((self.root / 'var/jobs/task-1-resource-pause.json').read_text())
        self.assertIs(report['quiescence_verified'], False)
        self.assertIn('descendant may spawn', report['containment_limit'])
        self.assertEqual(report['suspended_pids'], [10])

    def test_transient_observation_failure_is_not_treated_as_completion(self):
        (self.root / 'var/jobs').mkdir(parents=True)
        process = proc(10, 1, 'root')
        args = ['monitor', '--job-id', 'task-1', '--minimum-free-gib', '0']
        with patch.object(MONITOR, 'ROOT', self.root), patch.object(sys, 'argv', args), \
             patch.object(MONITOR, 'read_process_table', side_effect=[{10: process}, {10: process}]), \
             patch.object(MONITOR, 'matching_roots', side_effect=[[10], RuntimeError('unreadable')]), \
             patch.object(MONITOR.time, 'sleep'):
            self.assertEqual(MONITOR.main(), 2)
        import json
        report = json.loads((self.root / 'var/jobs/task-1-resources.json').read_text())
        self.assertEqual(report['status'], 'observation_error')
        self.assertFalse(report['signals_sent'])

    def test_root_exit_with_reparented_observed_child_is_not_success(self):
        (self.root / 'var/jobs').mkdir(parents=True)
        root = proc(10, 1, 'root')
        child = proc(11, 10, 'worker')
        reparented = proc(11, 1, 'worker')
        args = ['monitor', '--job-id', 'task-1', '--minimum-free-gib', '0']
        with patch.object(MONITOR, 'ROOT', self.root), patch.object(sys, 'argv', args), \
             patch.object(MONITOR, 'read_process_table', side_effect=[{10: root, 11: child}, {11: reparented}]), \
             patch.object(MONITOR, 'matching_roots', side_effect=[[10], []]), \
             patch.object(MONITOR.time, 'sleep'):
            self.assertEqual(MONITOR.main(), 2)
        import json
        report = json.loads((self.root / 'var/jobs/task-1-resources.json').read_text())
        self.assertEqual(report['status'], 'observed_processes_still_alive')
        self.assertEqual(report['surviving_processes'][0]['pid'], 11)

    def test_live_root_with_detached_child_fails_instead_of_ignoring_it(self):
        (self.root / 'var/jobs').mkdir(parents=True)
        root, child = proc(10, 1, 'root'), proc(11, 10, 'worker')
        detached = proc(11, 1, 'worker')
        args = ['monitor', '--job-id', 'task-1', '--minimum-free-gib', '0']
        with patch.object(MONITOR, 'ROOT', self.root), patch.object(sys, 'argv', args), \
             patch.object(MONITOR, 'read_process_table', side_effect=[{10: root, 11: child}, {10: root, 11: detached}]), \
             patch.object(MONITOR, 'matching_roots', side_effect=[[10], [10]]), \
             patch.object(MONITOR.time, 'sleep'):
            self.assertEqual(MONITOR.main(), 2)
        import json
        report = json.loads((self.root / 'var/jobs/task-1-resources.json').read_text())
        self.assertEqual(report['status'], 'observed_processes_outside_tree')
        self.assertEqual(report['surviving_processes'][0]['pid'], 11)

    def test_disappeared_process_during_suspend_reports_incomplete(self):
        table = {10: proc(10, 1, 'root'), 11: proc(11, 10, 'worker')}
        calls = []
        def send(pid, sig):
            calls.append(pid)
            if pid == 11:
                raise ProcessLookupError()
        stopped, error = MONITOR.suspend_verified(table, table, 10, self_pid=99, send=send)
        self.assertEqual(calls, [10, 11])
        self.assertEqual([p['pid'] for p in stopped], [10])
        self.assertIn('incomplete', error)

    def test_real_python_process_matching_without_interrupting_unrelated(self):
        child = subprocess.Popen([sys.executable, 'pipeline/ingest.py',
                                  'extract', '--job-id', 'task-1'], cwd=self.root)
        unrelated = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(10)',
                                     'pipeline/ingest.py', 'extract', '--job-id', 'task-1'], cwd=self.root)
        try:
            for _ in range(30):
                table = MONITOR.read_process_table()
                if child.pid in table and unrelated.pid in table:
                    break
                time.sleep(0.02)
            roots = MONITOR.matching_roots(table, 'task-1', self.root)
            self.assertIn(child.pid, roots)
            self.assertNotIn(unrelated.pid, roots)
        finally:
            for process in (child, unrelated):
                process.terminate()
                process.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
