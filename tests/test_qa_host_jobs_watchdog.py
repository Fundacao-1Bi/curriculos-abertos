"""Synthetic watchdog tests; no Docker or database is modified."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('host_jobs_watchdog', Path(__file__).resolve().parents[1] / 'scripts/qa-command-watchdog.py')
WD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WD)


class HostJobsWatchdogTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='qa-host-jobs-watchdog-')).resolve()
        self.run_dir = self.root / 'var/jobs/qa-host-jobs-test'
        self.run_dir.mkdir(parents=True, mode=0o700)
        (self.root / 'fixture-retention.json').write_text(json.dumps({'owner':'qa-host-jobs-test','purpose':'synthetic watchdog jobs','decision':'retain for review'}))
        self.dbs = [{'project':'curriculos-abertos-clean-one','container_id':'a'*64},
                    {'project':'curriculos-abertos-clean-two','container_id':'b'*64}]
        self.control = {'root':str(self.root),'run_id':'qa-host-jobs-test','parent':WD.identity(os.getpid()),
                        'required_free_bytes':1024*1024,'reserve_bytes':65536,'baseline_host_bytes':10*1024*1024,
                        'timeout_ms':3000,'ready_path':str(self.run_dir/'ready.json'),'event_path':str(self.run_dir/'event.json'),
                        'host_receipt_qa_databases':self.dbs}

    def run_supervisor(self, code, check):
        return WD.supervise(self.control, [sys.executable,'-c',code], host_free=lambda:10*1024*1024,
                            check_host_jobs=check, poll_seconds=0.02)

    def event(self):
        return json.loads((self.run_dir/'event.json').read_text())

    def test_active_before_start_prevents_launch(self):
        def active(_): raise WD.WatchdogError('host_receipt_active_jobs')
        self.assertEqual(self.run_supervisor('raise SystemExit(0)',active),124)
        self.assertEqual(self.event()['reason'],'host_receipt_active_jobs')
        self.assertIsNone(self.event()['child_pid'])

    def test_job_started_during_child_stops_only_owned_process(self):
        calls=[]
        unrelated=subprocess.Popen([sys.executable,'-c','import time;time.sleep(10)'])
        def check(_):
            calls.append(1)
            if len(calls)>1: raise WD.WatchdogError('host_receipt_active_jobs')
            return True
        try:
            self.assertEqual(self.run_supervisor('import time;time.sleep(10)',check),124)
            self.assertEqual(self.event()['reason'],'host_receipt_active_jobs')
            self.assertIsNone(WD.identity(self.event()['child_pid']))
            self.assertIsNone(unrelated.poll())
        finally:
            unrelated.terminate();unrelated.wait(timeout=3)

    def test_fixture_child_and_its_acquirer_are_contained_when_qa_job_starts(self):
        # Mirrors the fixture's supervised process tree: a child owns its
        # process group and starts an acquiring grandchild in the same group.
        # The QA probe is synthetic; no Docker or PostgreSQL is touched.
        marker=self.run_dir/'acquirer-pid'
        code=('import pathlib,subprocess,sys,time; '
              'p=subprocess.Popen([sys.executable,"-c","import time;time.sleep(30)"]); '
              f'pathlib.Path({str(marker)!r}).write_text(str(p.pid)); '
              'time.sleep(30)')
        def check(_):
            if marker.exists(): raise WD.WatchdogError('host_receipt_active_jobs')
            return True
        self.assertEqual(self.run_supervisor(code,check),124)
        self.assertEqual(self.event()['reason'],'host_receipt_active_jobs')
        self.assertTrue(marker.exists())
        self.assertIsNone(WD.identity(self.event()['child_pid']))
        # Reaping a grandchild is the platform init's responsibility; a zombie
        # cannot run, but may still appear briefly in the process table.
        grandchild=int(marker.read_text()); deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            result=subprocess.run(['ps','-p',str(grandchild),'-o','stat='],capture_output=True,text=True,check=False)
            if not result.stdout.strip() or result.stdout.strip().startswith('Z'): break
            time.sleep(.02)
        else: self.fail('Fixture acquirer remained running after watchdog containment')

    def test_idle_job_monitor_allows_success_and_checks_after_exit(self):
        calls=[]
        self.assertEqual(self.run_supervisor('raise SystemExit(0)',lambda _: calls.append(1) or True),0)
        self.assertGreaterEqual(len(calls),2)
        self.assertEqual(self.event()['reason'],'command_completed')

    def test_inflight_busy_result_is_not_discarded_when_child_exits(self):
        calls=[]
        def check(_):
            calls.append(1)
            if len(calls)>1:
                time.sleep(.35)
                raise WD.WatchdogError('host_receipt_active_jobs')
            return True
        self.assertEqual(self.run_supervisor('import time;time.sleep(.12)',check),124)
        self.assertEqual(self.event()['reason'],'host_receipt_active_jobs')

    def test_unverifiable_jobs_refuses_start(self):
        self.assertEqual(self.run_supervisor('raise SystemExit(0)',lambda _: False),124)
        self.assertEqual(self.event()['reason'],'host_receipt_db_inspection_failed')
        self.assertIsNone(self.event()['child_pid'])

    def test_real_probe_checks_identity_and_never_mutates(self):
        details=[{'Id':row['container_id'],'Config':{'Labels':{'com.docker.compose.project':row['project'],'com.docker.compose.service':'db'}},'State':{'Running':True}} for row in self.dbs]
        responses=[subprocess.CompletedProcess([],0,json.dumps(details),''),subprocess.CompletedProcess([],0,'0\n',''),subprocess.CompletedProcess([],0,'0\n','')]
        with patch.object(WD.subprocess,'run',side_effect=responses) as run:
            self.assertTrue(WD.host_receipt_jobs_idle(self.dbs))
        self.assertEqual(run.call_args_list[0].args[0][:2],['docker','inspect'])
        for call in run.call_args_list[1:]:
            self.assertEqual(call.args[0][:2],['docker','exec'])
            self.assertIn("SELECT count(*) FROM jobs WHERE status IN ('queued','running')",call.args[0])


if __name__ == '__main__':
    unittest.main()
