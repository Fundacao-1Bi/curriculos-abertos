import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import progressive_em_census_diagnostic as diagnostic
from progressive_em_workcopy import build_workcopy_proof, runtime_pin


class _Page:
    def __init__(self, number): self.number = number
    def get_text(self, _kind, sort=False):
        assert sort is False
        return ('Habilidades da BNCC para a Área de Matemática e suas Tecnologias.'
                if self.number == 191 else '')


class _Document:
    def __init__(self, _data):
        self.pages = [_Page(n) for n in range(1, 196)]
        self.closed = False
    def __len__(self): return len(self.pages)
    def __getitem__(self, index): return self.pages[index]
    def close(self): self.closed = True


class ProgressiveEmCensusDiagnosticTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / 'pipeline').mkdir()
        for name in ('source_pdf_workspace.py', 'progressive_em_workcopy.py',
                     'progressive_em_canonical.py', 'progressive_census.py',
                     'progressive_delivery.py', 'release_check.py'):
            (self.root / 'pipeline' / name).write_text('synthetic pin ' + name)
        self.pdf = b'%PDF-synthetic-diagnostic-fixture'
        self.source = {'id':'rs-rcg-em', 'uf':'RS', 'stages':['EM'],
            'sha256':hashlib.sha256(self.pdf).hexdigest(), 'bytes':len(self.pdf),
            'pages':195, 'local_path':'data/raw/synthetic.pdf'}
        self.manifest = {'id':'ca-synthetic-parent', 'sources':[self.source]}
        self.manifest_path = self.root / 'data/bundles/parent.json'
        self.manifest_path.parent.mkdir(parents=True)
        self.manifest_path.write_text(json.dumps(self.manifest))
        self.manifest_sha = hashlib.sha256(self.manifest_path.read_bytes()).hexdigest()
        data = self.root / 'data/raw/synthetic.pdf'; data.parent.mkdir(parents=True); data.write_bytes(self.pdf)
        protected = self.root / 'var/source-pdfs' / self.source['sha256'] / 'source.pdf'
        protected.parent.mkdir(parents=True); protected.write_bytes(self.pdf)
        job = self.root / 'var/jobs/diagnostic-synthetic'; job.mkdir(parents=True)
        work = job / 'source-work.pdf'; work.write_bytes(self.pdf)
        ledger_path = job / 'retention.json'
        ledger_path.write_text(json.dumps({'schema':'curriculos/source-pdf-work/1',
            'purpose':'review','state':'work_copy_ready','manifest':'data/bundles/parent.json',
            'manifest_sha256':self.manifest_sha,'source_id':'rs-rcg-em',
            'source_sha256':self.source['sha256'],'work_pdf':'var/jobs/diagnostic-synthetic/source-work.pdf',
            'run_id':'diagnostic-synthetic','protected_pdf':f"var/source-pdfs/{self.source['sha256']}/source.pdf",
            'owner':os.getuid()}))
        self.proof_path = 'var/jobs/diagnostic-synthetic/source-workcopy-proof.json'
        ref = build_workcopy_proof(self.root, manifest_path='data/bundles/parent.json',
            manifest_sha256=self.manifest_sha, source_id='rs-rcg-em',
            ledger_path='var/jobs/diagnostic-synthetic/retention.json',
            work_pdf_path='var/jobs/diagnostic-synthetic/source-work.pdf',
            proof_path=self.proof_path, owner_actor_id='synthetic:test-runner',
            runtime=runtime_pin(self.root), opener=lambda _data: _Document(_data))
        self.proof_sha = ref['sha256']
        self.unit = {'label':'Quadro 5','page_start':191,'page_end':195,
            'evidence_page':191,
            'excerpt':'Habilidades da BNCC para a Área de Matemática e suas Tecnologias.',
            'item_ids':['synthetic-item']}
        self.proposal = {'source_id':'rs-rcg-em','source_sha256':self.source['sha256'],
            'census':{'artifact_sha256':self.source['sha256'],'units':[self.unit]}}
        self.proposal_path = self.root / 'var/jobs/proposal.json'
        self.proposal_path.parent.mkdir(parents=True, exist_ok=True)
        self.proposal_path.write_text(json.dumps(self.proposal))
        self.proposal_sha = hashlib.sha256(self.proposal_path.read_bytes()).hexdigest()
        self.opener_calls = []
        def opener(data):
            self.opener_calls.append(data)
            return _Document(data)
        self.opener = opener
        self.patch_root = patch.object(diagnostic, 'ROOT', self.root)
        self.patch_root.start(); self.addCleanup(self.patch_root.stop)

    def run_diagnostic(self, **overrides):
        args = {'manifest_path':'data/bundles/parent.json',
            'manifest_sha256':self.manifest_sha,
            'proposal_path':'var/jobs/proposal.json',
            'proposal_sha256':self.proposal_sha,
            'workcopy_proof_path':self.proof_path,
            'workcopy_proof_sha256':self.proof_sha,
            'opener':self.opener}
        args.update(overrides)
        return diagnostic.diagnose_one_unit(**args)

    def test_calls_verified_workcopy_anchor_and_reports_observation_only(self):
        result = self.run_diagnostic()
        self.assertTrue(result['result']['anchor_matches'])
        self.assertEqual(result['method'], 'VerifiedWorkcopy.anchor_matches')
        self.assertEqual(result['status'], 'observed')
        self.assertIs(result['acceptance'], False)
        self.assertIs(result['receipt'], False)
        self.assertEqual(result['unit']['evidence_page'], 191)
        self.assertEqual(len(self.opener_calls), 1)

    def test_absent_excerpt_is_false_observation_not_acceptance(self):
        self.unit['excerpt'] = 'EXCERPT NOT PRESENT ON SOURCE PAGE'
        self.proposal_path.write_text(json.dumps(self.proposal))
        self.proposal_sha = hashlib.sha256(self.proposal_path.read_bytes()).hexdigest()
        result = self.run_diagnostic()
        self.assertIs(result['result']['anchor_matches'], False)
        self.assertIs(result['acceptance'], False)
        self.assertIs(result['receipt'], False)

    def test_rejects_changed_pin_before_opening_pdf(self):
        with self.assertRaisesRegex(ValueError, 'SHA mismatch'):
            self.run_diagnostic(proposal_sha256='0' * 64)
        self.assertEqual(self.opener_calls, [])

    def test_rejects_non_rs_or_wrong_anchor_scope_before_opening_pdf(self):
        self.unit['evidence_page'] = 190
        self.proposal_path.write_text(json.dumps(self.proposal))
        self.proposal_sha = hashlib.sha256(self.proposal_path.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, 'bounded p191'):
            self.run_diagnostic()
        self.assertEqual(self.opener_calls, [])

    def test_output_is_exclusive_and_explicitly_non_receipt(self):
        output = 'var/jobs/diagnostic-result.json'
        result = self.run_diagnostic()
        digest = diagnostic._write_exclusive(output, result)
        saved = json.loads((self.root / output).read_text())
        self.assertEqual(hashlib.sha256((self.root / output).read_bytes()).hexdigest(), digest)
        self.assertIs(saved['acceptance'], False)
        self.assertIs(saved['receipt'], False)
        with self.assertRaises(FileExistsError):
            diagnostic._write_exclusive(output, result)


if __name__ == '__main__':
    unittest.main()
