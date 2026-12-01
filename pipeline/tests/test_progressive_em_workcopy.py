import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from progressive_em_workcopy import (build_workcopy_proof, load_verified_workcopy,
    runtime_pin, validate_gate_workcopy_optin, _read_at, _workspace_run_binding)


class _Page:
    def get_text(self, _kind, sort=False):
        assert sort is False
        return 'SYNTHETIC MAT ANCHOR PAGE 191' if self.number == 191 else ''

    def __init__(self, number):
        self.number = number


class _Document:
    def __init__(self, data):
        self.data = data
        self.pages = [_Page(number) for number in range(1, 196)]
        self.closed = False

    def __len__(self): return len(self.pages)
    def __getitem__(self, index): return self.pages[index]
    def close(self): self.closed = True


class ProgressiveEmWorkcopyTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / 'pipeline').mkdir()
        for name in ('source_pdf_workspace.py', 'progressive_em_workcopy.py',
                     'progressive_em_canonical.py', 'progressive_census.py',
                     'progressive_delivery.py', 'release_check.py'):
            (self.root / 'pipeline' / name).write_text('fixture pin ' + name)
        self.pdf_bytes = b'%PDF-synthetic-only-never-parsed-as-a-real-PDF'
        self.source = {'id': 'rs-rcg-em', 'uf': 'RS', 'stages': ['EM'],
            'sha256': hashlib.sha256(self.pdf_bytes).hexdigest(), 'bytes': len(self.pdf_bytes),
            'pages': 195, 'local_path': 'data/raw/synthetic.pdf'}
        self.manifest = {'id': 'ca-synthetic-parent', 'sources': [self.source]}
        self.manifest_path = self.root / 'data/bundles/parent.json'
        self.manifest_path.parent.mkdir(parents=True)
        self.manifest_path.write_text(json.dumps(self.manifest))
        self.manifest_sha = hashlib.sha256(self.manifest_path.read_bytes()).hexdigest()
        local_path = self.root / 'data/raw/synthetic.pdf'; local_path.parent.mkdir(parents=True)
        local_path.write_bytes(self.pdf_bytes)
        protected_path = self.root / 'var/source-pdfs' / self.source['sha256'] / 'source.pdf'
        protected_path.parent.mkdir(parents=True); protected_path.write_bytes(self.pdf_bytes)
        self.job = self.root / 'var/jobs/workcopy-one'; self.job.mkdir(parents=True)
        self.work_path = self.job / 'source-work.pdf'; self.work_path.write_bytes(self.pdf_bytes)
        self.ledger_path = self.job / 'retention.json'
        ledger = {'schema':'curriculos/source-pdf-work/1','purpose':'review','state':'work_copy_ready',
            'manifest':'data/bundles/parent.json','manifest_sha256':self.manifest_sha,
            'source_id':'rs-rcg-em','source_sha256':self.source['sha256'],
            'work_pdf':'var/jobs/workcopy-one/source-work.pdf','run_id':'workcopy-one',
            'protected_pdf':f"var/source-pdfs/{self.source['sha256']}/source.pdf",
            'owner':os.getuid()}
        self.ledger_path.write_text(json.dumps(ledger))
        self.proof_path = 'var/jobs/workcopy-one/source-workcopy-proof.json'
        self.opener_calls = []
        self.opened_documents = []
        def open_synthetic(data):
            self.opener_calls.append(data)
            document = _Document(data)
            self.opened_documents.append(document)
            return document
        self.opener = open_synthetic
        self.runtime = runtime_pin(self.root)
        self.ref = build_workcopy_proof(self.root, manifest_path='data/bundles/parent.json',
            manifest_sha256=self.manifest_sha, source_id='rs-rcg-em',
            ledger_path='var/jobs/workcopy-one/retention.json',
            work_pdf_path='var/jobs/workcopy-one/source-work.pdf', proof_path=self.proof_path,
            owner_actor_id='synthetic:operator', runtime=self.runtime, opener=self.opener)

    def test_read_fd_rejects_symlink_and_non_single_link(self):
        path = self.root / 'var/jobs/workcopy-one/raw.bin'; path.write_bytes(b'synthetic')
        observed, _ = _read_at(self.root, 'var/jobs/workcopy-one/raw.bin',
                               expected_sha256=hashlib.sha256(b'synthetic').hexdigest())
        self.assertEqual(observed, b'synthetic')
        os.link(path, self.root / 'var/jobs/workcopy-one/raw-hardlink.bin')
        with self.assertRaisesRegex(ValueError, 'link/owner/identity'):
            _read_at(self.root, 'var/jobs/workcopy-one/raw.bin')
        (self.root / 'var/jobs/workcopy-one/raw-hardlink.bin').unlink()
        (self.root / 'var/jobs/workcopy-one/raw-symlink.bin').symlink_to(path)
        with self.assertRaises(ValueError):
            _read_at(self.root, 'var/jobs/workcopy-one/raw-symlink.bin')
        with self.assertRaisesRegex(ValueError, 'canonical'):
            _read_at(self.root, 'var/jobs/../jobs/workcopy-one/raw.bin')

    def test_proof_ledger_and_pdf_are_confined_to_one_canonical_jobs_run(self):
        self.assertEqual(_workspace_run_binding(self.proof_path,
            'var/jobs/workcopy-one/retention.json','var/jobs/workcopy-one/source-work.pdf'),
            'workcopy-one')
        bad = [
            ('external/proof.json','var/jobs/workcopy-one/retention.json','var/jobs/workcopy-one/source-work.pdf'),
            (self.proof_path,'external/retention.json','var/jobs/workcopy-one/source-work.pdf'),
            (self.proof_path,'var/jobs/workcopy-one/retention.json','var/jobs/other/source-work.pdf'),
            ('var/jobs/workcopy-one/other-proof.json','var/jobs/workcopy-one/retention.json','var/jobs/workcopy-one/source-work.pdf'),
            ('var/jobs/../workcopy-one/source-workcopy-proof.json','var/jobs/workcopy-one/retention.json','var/jobs/workcopy-one/source-work.pdf'),
        ]
        for paths in bad:
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                _workspace_run_binding(*paths)

    def test_manifest_pages_count_is_enforced(self):
        from progressive_em_workcopy import _declared_page_count
        self.assertEqual(_declared_page_count({'pages':287}), 287)
        self.assertEqual(_declared_page_count({'page_count':196}), 196)
        with self.assertRaisesRegex(ValueError, 'positive integer'):
            _declared_page_count({'pages':True})
        with self.assertRaisesRegex(ValueError, 'pages must be a positive integer'):
            _declared_page_count({'pages':None})

    def test_parser_document_closes_if_post_open_page_metadata_validation_fails(self):
        bad_current_source = {**self.source, 'pages':None}
        with self.assertRaisesRegex(ValueError, 'pages must be a positive integer'):
            load_verified_workcopy(self.root, self.ref,
                manifest_path='data/bundles/parent.json', manifest_sha256=self.manifest_sha,
                source=bad_current_source, expected_owner_uid=os.getuid(), expected_runtime=self.runtime,
                opener=self.opener)
        self.assertTrue(self.opened_documents[-1].closed)

    def test_workcopy_cannot_alias_existing_declared_or_protected_inode(self):
        from progressive_em_workcopy import _assert_workcopy_not_source_alias
        local_path = self.root / 'data/raw/synthetic.pdf'
        local_path.unlink()
        os.link(self.work_path, local_path)
        with self.assertRaisesRegex(ValueError, 'aliases existing declared local PDF'):
            _assert_workcopy_not_source_alias(self.root,
                'var/jobs/workcopy-one/source-work.pdf', self.work_path.stat(),
                self.source, f"var/source-pdfs/{self.source['sha256']}/source.pdf")
        calls = len(self.opener_calls)
        with self.assertRaisesRegex(ValueError, 'file type/link/owner/identity'):
            load_verified_workcopy(self.root, self.ref,
                manifest_path='data/bundles/parent.json', manifest_sha256=self.manifest_sha,
                source=self.source, expected_owner_uid=os.getuid(), expected_runtime=self.runtime,
                opener=self.opener)
        self.assertEqual(len(self.opener_calls), calls)
        local_path.unlink()
        protected_path = self.root / 'var/source-pdfs' / self.source['sha256'] / 'source.pdf'
        protected_path.unlink()
        os.link(self.work_path, protected_path)
        with self.assertRaisesRegex(ValueError, 'aliases existing protected PDF'):
            _assert_workcopy_not_source_alias(self.root,
                'var/jobs/workcopy-one/source-work.pdf', self.work_path.stat(),
                self.source, f"var/source-pdfs/{self.source['sha256']}/source.pdf")
        with self.assertRaisesRegex(ValueError, 'file type/link/owner/identity'):
            load_verified_workcopy(self.root, self.ref,
                manifest_path='data/bundles/parent.json', manifest_sha256=self.manifest_sha,
                source=self.source, expected_owner_uid=os.getuid(), expected_runtime=self.runtime,
                opener=self.opener)

    def test_builder_rejects_external_ledger_before_reading_source_inputs(self):
        with self.assertRaisesRegex(ValueError, 'confined to var/jobs'):
            build_workcopy_proof(self.root, manifest_path='missing-manifest.json',
                manifest_sha256='0'*64, source_id='rs-rcg-em',
                ledger_path='external/retention.json',
                work_pdf_path='var/jobs/workcopy-one/source-work.pdf',
                proof_path=self.proof_path, owner_actor_id='synthetic:operator',
                runtime=self.runtime, opener=self.opener)

    def _write_manifest_with_padding(self, padding_bytes):
        manifest = {**self.manifest, 'padding': 'x' * padding_bytes}
        raw = json.dumps(manifest, sort_keys=True).encode()
        self.manifest_path.write_bytes(raw)
        self.manifest_sha = hashlib.sha256(raw).hexdigest()
        ledger = json.loads(self.ledger_path.read_bytes())
        ledger['manifest_sha256'] = self.manifest_sha
        self.ledger_path.write_text(json.dumps(ledger))
        return len(raw)

    def test_builder_allows_pinned_manifest_above_default_under_32_mib(self):
        self.proof_path and (self.root / self.proof_path).unlink()
        size = self._write_manifest_with_padding(9 * 1024 * 1024)
        self.assertGreater(size, 8 * 1024 * 1024)
        self.assertLessEqual(size, 32 * 1024 * 1024)
        with self.assertRaisesRegex(ValueError, 'type/link/owner/identity invalid'):
            _read_at(self.root, 'data/bundles/parent.json')
        ref = build_workcopy_proof(self.root, manifest_path='data/bundles/parent.json',
            manifest_sha256=self.manifest_sha, source_id='rs-rcg-em',
            ledger_path='var/jobs/workcopy-one/retention.json',
            work_pdf_path='var/jobs/workcopy-one/source-work.pdf', proof_path=self.proof_path,
            owner_actor_id='synthetic:operator', runtime=self.runtime, opener=self.opener)
        self.assertEqual(ref['path'], self.proof_path)
        self.assertEqual(len(self.opener_calls), 2)

    def test_builder_rejects_manifest_above_32_mib_before_pdf_parser(self):
        opened = len(self.opener_calls)
        size = self._write_manifest_with_padding(33 * 1024 * 1024)
        self.assertGreater(size, 32 * 1024 * 1024)
        with self.assertRaisesRegex(ValueError, 'type/link/owner/identity invalid'):
            build_workcopy_proof(self.root, manifest_path='data/bundles/parent.json',
                manifest_sha256=self.manifest_sha, source_id='rs-rcg-em',
                ledger_path='var/jobs/workcopy-one/retention.json',
                work_pdf_path='var/jobs/workcopy-one/source-work.pdf', proof_path=self.proof_path,
                owner_actor_id='synthetic:operator', runtime=self.runtime, opener=self.opener)
        self.assertEqual(len(self.opener_calls), opened)

    def test_verified_snapshot_is_the_only_parser_input_and_anchor_source(self):
        verified = load_verified_workcopy(self.root, self.ref,
            manifest_path='data/bundles/parent.json', manifest_sha256=self.manifest_sha,
            source=self.source, expected_owner_uid=os.getuid(), expected_runtime=self.runtime,
            opener=self.opener)
        self.addCleanup(verified.close)
        self.assertEqual(self.opener_calls, [self.pdf_bytes, self.pdf_bytes])
        self.assertTrue(verified.anchor_matches(self.source, {'page_start':191,'page_end':195,
            'evidence_page':191,'excerpt':'SYNTHETIC MAT ANCHOR PAGE 191'}))
        self.assertFalse(verified.anchor_matches(self.source, {'page_start':191,'page_end':195,
            'evidence_page':190,'excerpt':'SYNTHETIC MAT ANCHOR PAGE 191'}))

    def test_changed_or_hardlinked_workcopy_fails_before_parser(self):
        original_calls = len(self.opener_calls)
        os.link(self.work_path, self.job / 'alias.pdf')
        with self.assertRaisesRegex(ValueError, 'link/owner/identity'):
            load_verified_workcopy(self.root, self.ref,
                manifest_path='data/bundles/parent.json', manifest_sha256=self.manifest_sha,
                source=self.source, expected_owner_uid=os.getuid(), expected_runtime=self.runtime,
                opener=self.opener)
        self.assertEqual(len(self.opener_calls), original_calls)
        (self.job / 'alias.pdf').unlink()
        self.work_path.write_bytes(b'%PDF-mutated-after-proof')
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            load_verified_workcopy(self.root, self.ref,
                manifest_path='data/bundles/parent.json', manifest_sha256=self.manifest_sha,
                source=self.source, expected_owner_uid=os.getuid(), expected_runtime=self.runtime,
                opener=self.opener)
        self.assertEqual(len(self.opener_calls), original_calls)

    def test_gate_optin_requires_exact_receipt_v2_and_ref(self):
        self.assertIsNone(validate_gate_workcopy_optin('progressive-em', None, None, None))
        receipt_ref = {'path':'evidence/receipt.json','sha256':'a'*64}
        v2 = {'schema':'curriculos/progressive-em-canonical-combined-census-successor/2',
              'source_pdf_workcopy':self.ref}
        with self.assertRaisesRegex(ValueError, 'requires explicit'):
            validate_gate_workcopy_optin('progressive-em', receipt_ref, None, v2)
        with self.assertRaisesRegex(ValueError, 'requires an explicit receipt'):
            validate_gate_workcopy_optin('progressive-em', None, self.ref, None)
        wrong = {'path':self.ref['path'],'sha256':'0'*64}
        with self.assertRaisesRegex(ValueError, 'differs'):
            validate_gate_workcopy_optin('progressive-em', receipt_ref, wrong, v2)
        with self.assertRaisesRegex(ValueError, 'combined receipt /2'):
            validate_gate_workcopy_optin('progressive-em', receipt_ref, self.ref,
                {'schema':'curriculos/progressive-em-canonical-metadata-successor/1'})
        with self.assertRaisesRegex(ValueError, 'requires progressive-em'):
            validate_gate_workcopy_optin('integral', receipt_ref, self.ref, v2)

    def test_evaluate_progressive_refuses_unbound_optin_before_gate_or_pdf_access(self):
        from progressive_delivery import evaluate_progressive
        bundle_path = self.root / 'not-opened.bundle.json'
        with self.assertRaisesRegex(ValueError, 'requires combined receipt /2'):
            evaluate_progressive({}, bundle_path, [], self.root, profile='progressive-em',
                source_workcopy_proof_path=self.ref['path'],
                source_workcopy_proof_sha256=self.ref['sha256'])
        receipt = {'schema':'curriculos/progressive-em-canonical-combined-census-successor/2',
                   'source_pdf_workcopy':self.ref}
        receipt_path = self.root / 'receipt.json'
        raw = json.dumps(receipt).encode(); receipt_path.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, 'requires explicit source-workcopy'):
            evaluate_progressive({}, bundle_path, [], self.root, profile='progressive-em',
                canonical_portability_receipt_path='receipt.json',
                canonical_portability_receipt_sha256=hashlib.sha256(raw).hexdigest())

    def test_default_gate_mode_keeps_legacy_optin_state_empty(self):
        import progressive_em_canonical as canonical
        from unittest.mock import patch
        from progressive_em_canonical import CanonicalBnccReviewer
        for profile in ('progressive-em', 'progressive', 'integral'):
            reviewer = CanonicalBnccReviewer(self.root, {'id':'synthetic','sources':[]},
                                             profile=profile)
            with self.subTest(profile=profile):
                self.assertIsNone(reviewer.portability_validation)
        v1_path = self.root / 'legacy-v1-receipt.json'
        raw = json.dumps({'schema':'curriculos/progressive-em-canonical-metadata-successor/1'}).encode()
        v1_path.write_bytes(raw)
        with patch.object(canonical, 'validate_metadata_successor_receipt',
                          return_value={'valid':True,'issues':[]}) as validate_v1:
            reviewer = CanonicalBnccReviewer(self.root, {'id':'synthetic','sources':[]},
                manifest_path='candidate.json', portability_receipt_path=str(v1_path.relative_to(self.root)),
                portability_receipt_sha256=hashlib.sha256(raw).hexdigest(), profile='progressive-em')
        self.assertTrue(reviewer.portability_validation['valid'])
        self.assertEqual(validate_v1.call_args.args,
            (self.root, {'id':'synthetic','sources':[]}, 'candidate.json',
             str(v1_path.relative_to(self.root)), hashlib.sha256(raw).hexdigest()))


if __name__ == '__main__':
    unittest.main()
