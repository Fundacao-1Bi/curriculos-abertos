import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from progressive_em_workcopy import build_workcopy_proof, runtime_pin
from progressive_em_workcopy_set import (SET_SCHEMA, VerifiedWorkcopyRegistry,
    GATE_RUNTIME_MODULES, gate_runtime_pin, render_workcopy_set)


class _Page:
    def __init__(self, number): self.number = number
    def get_text(self, _kind, sort=False):
        assert sort is False
        return 'EM13MAT101 synthetic body' if self.number == 191 else f'PAGE {self.number}'


class _Document:
    def __init__(self, data): self.data, self.closed = data, False
    def __len__(self): return 195
    def __getitem__(self, index): return _Page(index + 1)
    def close(self): self.closed = True


class ProgressiveEmWorkcopySetTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / 'pipeline').mkdir()
        source_dir = Path(__file__).resolve().parents[1]
        for name in set(Path(path).name for path in GATE_RUNTIME_MODULES) | {
                'source_pdf_workspace.py', 'progressive_em_workcopy.py',
                'progressive_em_workcopy_set.py', 'progressive_em_canonical.py',
                'progressive_census.py', 'progressive_delivery.py', 'release_check.py'}:
            shutil.copyfile(source_dir / name, self.root / 'pipeline' / name)
        self.data = b'%PDF-synthetic-workcopy-set-test'
        self.source = {'id':'rs-test','uf':'RS','stages':['EM'],
                       'sha256':hashlib.sha256(self.data).hexdigest(), 'bytes':len(self.data),
                       'pages':195,'local_path':'data/raw/rs.pdf'}
        self.manifest = {'id':'ca-parent','sources':[self.source]}
        manifest_path=self.root/'data/bundles/parent.json'; manifest_path.parent.mkdir(parents=True)
        manifest_path.write_text(json.dumps(self.manifest))
        self.manifest_path='data/bundles/parent.json'
        self.manifest_sha=hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        local=self.root/'data/raw/rs.pdf'; local.parent.mkdir(parents=True); local.write_bytes(self.data)
        protected=self.root/'var/source-pdfs'/self.source['sha256']/'source.pdf'
        protected.parent.mkdir(parents=True); protected.write_bytes(self.data)
        job=self.root/'var/jobs/workcopy-rs'; job.mkdir(parents=True)
        work=job/'source-work.pdf'; work.write_bytes(self.data)
        ledger={'schema':'curriculos/source-pdf-work/1','purpose':'review','state':'work_copy_ready',
                'manifest':self.manifest_path,'manifest_sha256':self.manifest_sha,
                'source_id':'rs-test','source_sha256':self.source['sha256'],
                'work_pdf':'var/jobs/workcopy-rs/source-work.pdf','run_id':'workcopy-rs',
                'protected_pdf':f"var/source-pdfs/{self.source['sha256']}/source.pdf",'owner':os.getuid()}
        (job/'retention.json').write_text(json.dumps(ledger))
        self.proof_path='var/jobs/workcopy-rs/source-workcopy-proof.json'
        runtime=runtime_pin(self.root)
        self.ref=build_workcopy_proof(self.root,manifest_path=self.manifest_path,
            manifest_sha256=self.manifest_sha,source_id='rs-test',
            ledger_path='var/jobs/workcopy-rs/retention.json',
            work_pdf_path='var/jobs/workcopy-rs/source-work.pdf',proof_path=self.proof_path,
            owner_actor_id='synthetic:operator',runtime=runtime,
            opener=lambda data:_Document(data))
        gate_runtime=gate_runtime_pin(self.root)
        raw=render_workcopy_set(self.root,manifest_path=self.manifest_path,
            manifest_sha256=self.manifest_sha,publication='ca-parent',gate_runtime=gate_runtime,
            proof_refs={'rs-test':self.ref})
        self.set_value=json.loads(raw)
        set_path=self.root/'var/jobs/workcopy-set-run/source-workcopy-set.json'; set_path.parent.mkdir(parents=True,exist_ok=True)
        set_path.write_bytes(raw)
        self.set_ref={'path':'var/jobs/workcopy-set-run/source-workcopy-set.json','sha256':hashlib.sha256(raw).hexdigest()}
        self.opener_calls=[]

    def _registry(self, set_value=None):
        if set_value is not None:
            raw=json.dumps(set_value,sort_keys=True,separators=(',',':')).encode()
            (self.root/'var/jobs/workcopy-set-run/source-workcopy-set.json').write_bytes(raw)
            ref={'path':'var/jobs/workcopy-set-run/source-workcopy-set.json','sha256':hashlib.sha256(raw).hexdigest()}
        else: ref=self.set_ref
        return VerifiedWorkcopyRegistry(self.root,ref,manifest_path=self.manifest_path,
            manifest_sha256=self.manifest_sha,publication='ca-parent',sources=[self.source],
            required_source_ids=['rs-test'],expected_gate_runtime=gate_runtime_pin(self.root),
            opener=lambda data:self._open(data))

    def _open(self,data):
        self.opener_calls.append(data); return _Document(data)

    def test_registry_only_reads_pinned_copy_and_cleanup_closes_document(self):
        from contextlib import ExitStack
        registry=self._registry()
        with ExitStack() as stack:
            registry.bind_cleanup(stack.callback)
            work=registry.workcopy_for(self.source)
            self.assertEqual(registry.document_for(self.source),work.document)
            self.assertEqual(registry.bytes_for(self.source),self.data)
            self.assertEqual(self.opener_calls,[self.data])
            self.assertFalse(work.document.closed)
        self.assertTrue(work.document.closed)

    def test_missing_extra_duplicate_or_unsorted_sources_fail_closed(self):
        for rows in ([], self.set_value['sources']+[self.set_value['sources'][0]],
                     [{'source_id':'unknown','proof':self.ref}]):
            value=dict(self.set_value,sources=rows)
            with self.subTest(rows=rows), self.assertRaises(ValueError): self._registry(value)

    def test_manifest_runtime_and_registry_pin_mismatches_fail_closed(self):
        for change in ('manifest','gate_runtime','registry_sha256'):
            value=dict(self.set_value)
            value[change]=dict(value[change]) if isinstance(value[change],dict) else value[change]
            if change=='manifest': value[change]['sha256']='0'*64
            elif change=='gate_runtime': value[change]['python_version']='0'
            else: value[change]='0'*64
            with self.subTest(change=change), self.assertRaises(ValueError): self._registry(value)

    def test_gate_runtime_pins_pdf_callback_dependencies(self):
        modules=gate_runtime_pin(self.root)['module_sha256']
        for name in ('pipeline/progressive_ocr.py','pipeline/progressive_literal_text.py',
                     'pipeline/progressive_official_attestation.py',
                     'pipeline/progressive_typographic_equivalence.py',
                     'pipeline/progressive_em_scope.py','pipeline/distribution.py'):
            self.assertIn(name,modules)

    def test_derived_ocr_parses_exact_registry_bytes_not_a_reopened_path(self):
        from progressive_ocr import verify_derived_ocr
        source_hash=hashlib.sha256(self.data).hexdigest()
        proof={'method':'derived-ocr-region-word-order-v1','artifact_sha256':source_hash,
               'page':1,'source_ocr_path':'proof/raw.json','source_ocr_sha256':'a'*64,
               'layout_bbox':[0,0,10,10],'original_pdf_bbox':[0,0,10,10]}
        raw={'artifact_sha256':source_hash,'page':1,'layout_rect':[0,0,10,10],
             'layout_to_original':[1,0,0,1,0,0],'page_rect':[0,0,100,100],'layout_words':[]}
        evidence={'source_id':'rs-test','artifact_sha256':source_hash,'page':1,
            'bbox':[0,0,10,10],'ocr_reference_path':'proof/ref.json','ocr_reference_sha256':'b'*64}
        item={'source_id':'rs-test','text':'synthetic text','key':'key-1'}
        class _Rect:
            x0,y0,x1,y1=0,0,100,100
        class _Page:
            rect=_Rect()
        class _Pdf:
            def __len__(self): return 1
            def __getitem__(self,_index): return _Page()
            def __enter__(self): return self
            def __exit__(self,*_args): return False
        with patch('progressive_ocr._read_pinned',side_effect=[proof,raw]), \
             patch('progressive_ocr._file_hash',side_effect=AssertionError('path must not be reopened')), \
             patch('pymupdf.open',return_value=_Pdf()) as open_pdf:
            self.assertFalse(verify_derived_ocr(self.root,item,self.source,evidence,
                artifact_path='protected/original.pdf',artifact_bytes=self.data))
        self.assertEqual(open_pdf.call_args.kwargs,{'stream':self.data,'filetype':'pdf'})

    def test_unlisted_source_cannot_fall_back_to_manifest_path(self):
        registry=self._registry()
        with self.assertRaisesRegex(ValueError,'fallback is disabled'):
            registry.workcopy_for(dict(self.source,id='other-source'))

    def test_set_reference_must_be_new_run_owned_path(self):
        with self.assertRaisesRegex(ValueError,'var/jobs/<run-id>'):
            VerifiedWorkcopyRegistry(self.root,{'path':'data/set.json','sha256':'0'*64},
                manifest_path=self.manifest_path,manifest_sha256=self.manifest_sha,
                publication='ca-parent',sources=[self.source],required_source_ids=['rs-test'])

    def test_canonical_reviewer_consumes_registry_document_without_manifest_path(self):
        from contextlib import ExitStack
        from progressive_em_canonical import CanonicalBnccReviewer
        registry=self._registry()
        bundle={'id':'ca-parent','sources':[self.source],'items':[]}
        reviewer=CanonicalBnccReviewer(self.root,bundle,profile='progressive-em',
                                       workcopy_registry=registry)
        with ExitStack() as stack:
            registry.bind_cleanup(stack.callback)
            document, identity=reviewer._source_verified(self.source)
            self.assertEqual(identity[0],'workcopy')
            self.assertTrue(reviewer._native_matches(
                {'code':'EM13MAT101','text':'synthetic body'}, {'page':191},document,identity))
            self.assertEqual(self.opener_calls,[self.data])

    def test_registry_rejects_self_claimed_historical_runtime(self):
        proof_path = self.root / self.ref['path']
        proof = json.loads(proof_path.read_bytes())
        proof['runtime']['python_version'] = '3.9.6'
        proof['runtime']['pymupdf_version'] = '1.26.5'
        proof_raw = json.dumps(proof, sort_keys=True, separators=(',', ':')).encode()
        proof_path.chmod(0o600)
        proof_path.write_bytes(proof_raw)
        forged = json.loads(json.dumps(self.set_value))
        forged['sources'][0]['proof']['sha256'] = hashlib.sha256(proof_raw).hexdigest()
        registry = self._registry(forged)
        with self.assertRaisesRegex(ValueError, 'runtime pin mismatch'):
            registry.workcopy_for(self.source)

    def test_combined_receipt_binding_uses_current_runtime_not_proof_claim(self):
        from progressive_em_canonical import (CanonicalBnccReviewer,
            COMBINED_PORTABILITY_SCHEMA, canonical_bytes)
        from progressive_em_workcopy import runtime_pin
        registry = self._registry()
        proof = json.loads((self.root / registry.proof_ref_for('rs-test')['path']).read_bytes())
        proof['runtime']['python_version'] = '3.9.6'
        receipt = {'schema': COMBINED_PORTABILITY_SCHEMA,
                   'source_pdf_workcopy': registry.proof_ref_for('rs-test')}
        receipt_path = self.root / 'var/jobs/workcopy-set-run/combined-receipt.json'
        receipt_path.write_bytes(canonical_bytes(receipt))
        seen = {}
        def validator(*_args, **kwargs):
            seen.update(kwargs)
            return {'valid': False, 'issues': ['synthetic runtime binding check'], 'targets': {}}
        with patch('progressive_em_canonical.validate_combined_metadata_successor_receipt',
                   side_effect=validator):
            CanonicalBnccReviewer(self.root, {'id': 'ca-parent', 'sources': [self.source], 'items': []},
                manifest_path=self.manifest_path,
                portability_receipt_path=str(receipt_path.relative_to(self.root)),
                portability_receipt_sha256=hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
                source_workcopy_ref=registry.proof_ref_for('rs-test'), workcopy_registry=registry)
        self.assertEqual(seen['expected_workcopy_runtime'], runtime_pin(self.root))
        self.assertNotEqual(seen['expected_workcopy_runtime'], proof['runtime'])

    def test_combined_receipt_rejects_rebound_old_runtime_proof(self):
        from pipeline.tests.test_progressive_em_canonical import CombinedCanonicalComposer
        from progressive_em_canonical import _combined_source_census
        from progressive_em_workcopy import runtime_pin
        fixture = CombinedCanonicalComposer(methodName='test_real_composer_v2_combined_fixture_positive')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        child_path, _receipt_path, receipt, child_bundle = fixture._make_fixture()
        plan = json.loads((fixture.root / 'plan.json').read_bytes())
        old_ref = plan['provenance']['evidence_pins']['rs_source_workcopy']
        proof_path = fixture.root / old_ref['path']
        proof = json.loads(proof_path.read_bytes())
        proof['runtime']['python_version'] = '3.9.6'
        proof['runtime']['pymupdf_version'] = '1.26.5'
        proof_raw = json.dumps(proof, sort_keys=True, separators=(',', ':')).encode()
        proof_path.chmod(0o600)
        proof_path.write_bytes(proof_raw)
        rebound_ref = {'path': old_ref['path'], 'sha256': hashlib.sha256(proof_raw).hexdigest()}
        plan['provenance']['evidence_pins']['rs_source_workcopy'] = rebound_ref
        child = json.loads(child_path.read_bytes())
        with self.assertRaisesRegex(ValueError, 'runtime pin mismatch'):
            _combined_source_census(fixture.root, fixture.parent, fixture.parent_sha,
                child, plan, receipt['source_metadata'], child_bundle['items'],
                expected_workcopy_ref=rebound_ref,
                expected_workcopy_runtime=runtime_pin(fixture.root))

    def test_evaluate_progressive_uses_registered_sources_without_path_fallback(self):
        # This reuses only a TemporaryDirectory-based, three-source synthetic
        # fixture. Its national-scope failure is expected; the assertion is
        # that the complete evaluator routes RS, GO and BNCC through /3.
        from pipeline.tests.test_progressive_em_canonical import CombinedCanonicalComposer
        fixture = CombinedCanonicalComposer(methodName='test_real_composer_v2_combined_fixture_positive')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        source_dir = Path(__file__).resolve().parents[1]
        for relative in GATE_RUNTIME_MODULES:
            target = fixture.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_dir / Path(relative).name, target)

        from progressive_em_canonical import make_canonical_bncc_reviewer, text_digest
        go_source = next(row for row in fixture.sources if row['id'] == fixture.GO_SOURCE)
        go_sample = next(row for row in fixture.samples if row['item_id'] == fixture.TARGET)
        go_sample.update(literal_text_in_page=False, text_sha256=text_digest(fixture.go_item['text']))
        canonical_reviewer = make_canonical_bncc_reviewer(fixture.root,
            {'id': fixture.parent['id'], 'sources': fixture.sources, 'items': fixture.items})
        go_sample['canonical_bncc_reuse'] = canonical_reviewer.prepare_native_reuse(
            fixture.go_item, go_source, go_sample)
        # A second GO sample deliberately lacks literal text on the source page
        # and carries OCR provenance. This reaches the conditional derived-OCR
        # callback while its parser result remains mocked and non-accepting.
        ocr_item = json.loads(json.dumps(fixture.go_item))
        ocr_item.update(id='synthetic:go:ocr-callback', code='SYN-OCR-1',
                        text='Synthetic words deliberately absent from page 464.',
                        normalized_text='Synthetic words deliberately absent from page 464.')
        ocr_item['evidence'] = [{'source_id': fixture.GO_SOURCE, 'page': 464,
            'excerpt': 'OCR-only locator not printed on page',
            'ocr_reference_path': 'evidence/synthetic-ocr.json',
            'ocr_reference_sha256': 'a' * 64, 'method': 'existing-ocr-derived'}]
        fixture.items.append(ocr_item)
        fixture.samples.append({'item_id': ocr_item['id'], 'source_id': fixture.GO_SOURCE,
            'uf': 'GO', 'stage': 'EM', 'component': 'Ciências Humanas e Sociais Aplicadas',
            'code': ocr_item['code'], 'page': 464, 'artifact_sha256': go_source['sha256'],
            'literal_text_in_page': True, 'text_sha256': hashlib.sha256(
                ocr_item['text'].encode()).hexdigest()})
        fixture.parent_path, fixture.parent, fixture.parent_sha = fixture._write_parent()

        from source_pdf_workspace import prepare_work_pdf
        from progressive_em_workcopy import build_workcopy_proof, runtime_pin
        proof_refs = {}
        for source in fixture.sources:
            run_id = 'set-' + source['id']
            work_pdf, _ = prepare_work_pdf(fixture.root, fixture.parent_path,
                fixture.parent_sha, source['id'], run_id, purpose='review')
            proof_refs[source['id']] = build_workcopy_proof(fixture.root,
                manifest_path=str(fixture.parent_path.relative_to(fixture.root)),
                manifest_sha256=fixture.parent_sha, source_id=source['id'],
                ledger_path=f'var/jobs/{run_id}/retention.json',
                work_pdf_path=str(work_pdf.relative_to(fixture.root)),
                proof_path=f'var/jobs/{run_id}/source-workcopy-proof.json',
                owner_actor_id='synthetic:evaluator-test', runtime=runtime_pin(fixture.root))
        set_raw = render_workcopy_set(fixture.root,
            manifest_path=str(fixture.parent_path.relative_to(fixture.root)),
            manifest_sha256=fixture.parent_sha, publication=fixture.parent['id'],
            gate_runtime=gate_runtime_pin(fixture.root), proof_refs=proof_refs)
        set_path = fixture.root / 'var/jobs/evaluate-set/source-workcopy-set.json'
        set_path.parent.mkdir(parents=True)
        set_path.write_bytes(set_raw)

        from distribution import read_publication
        from progressive_delivery import evaluate_progressive
        bundle = read_publication(fixture.root, fixture.parent_path)
        sidecar = fixture.parent_path.with_suffix(fixture.parent_path.suffix + '.sha256')
        sidecar.write_text(f'{fixture.parent_sha}  {fixture.parent_path.name}\n')
        rs_source = next(row for row in bundle['sources'] if row['id'] == fixture.RS_SOURCE)
        rs_ids = [row['id'] for row in bundle['items'] if row['source_id'] == fixture.RS_SOURCE]
        rs_source['progressive_census'] = [{'stage': 'EM', 'component': fixture.COMPONENT,
            'artifact_sha256': rs_source['sha256'], 'method': 'Synthetic evaluator callback fixture',
            'reviewer': 'synthetic:census', 'independent_of_extraction': True,
            'units': [{'label': 'Quadro 5', 'page_start': 191, 'page_end': 195,
                'evidence_page': 191, 'excerpt': 'SYNTHETIC QUADRO 5 PAGE 191',
                'expected_learning_count': len(rs_ids), 'item_ids': rs_ids}]}]
        inventory = json.loads(json.dumps(bundle['sources']))
        visited = []
        import progressive_em_workcopy_set as registry_module
        original_loader = registry_module.load_verified_workcopy
        def tracked_loader(*args, **kwargs):
            visited.append(kwargs['source']['id'])
            return original_loader(*args, **kwargs)
        set_sha = hashlib.sha256(set_raw).hexdigest()
        import source_pdf_workspace
        with patch.object(registry_module, 'load_verified_workcopy', side_effect=tracked_loader), \
             patch('progressive_delivery.verify_derived_ocr', return_value=False) as derived_ocr, \
             patch('progressive_delivery.manifest_pdf_path', side_effect=AssertionError('path fallback')), \
             patch.object(source_pdf_workspace, 'manifest_pdf_path',
                          side_effect=AssertionError('canonical path fallback')):
            result = evaluate_progressive(bundle, fixture.parent_path, inventory, fixture.root,
                required_ufs=('GO', 'RS'), profile='progressive-em',
                source_workcopy_set_path=str(set_path.relative_to(fixture.root)),
                source_workcopy_set_sha256=set_sha)
        self.assertFalse(result['passed'])  # no independent FGB scope review supplied
        self.assertTrue(result['source_pdf_workcopy_set']['fallback_disabled'])
        self.assertEqual(result['source_pdf_workcopy_set']['source_ids'],
                         [fixture.NATIONAL_SOURCE, fixture.GO_SOURCE, fixture.RS_SOURCE])
        self.assertTrue({fixture.NATIONAL_SOURCE, fixture.GO_SOURCE, fixture.RS_SOURCE}.issubset(visited))
        self.assertTrue(derived_ocr.called)
        ocr_call = derived_ocr.call_args
        self.assertEqual(ocr_call.kwargs['artifact_bytes'],
                         (fixture.root / go_source['local_path']).read_bytes())


if __name__=='__main__': unittest.main()
