import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from distribution import canonical
from progressive_em_page_transcription import (
    REVIEW_SCHEMA, RENDER_SCHEMA, SET_SCHEMA, TRANSCRIPTION_SCHEMA,
    make_page_transcription_reviewer,
)
from progressive_delivery import evaluate_progressive, inspect_progressive


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def write_json(root, name, value):
    raw = json.dumps(value, sort_keys=True, separators=(',', ':')).encode()
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return {'path': name, 'sha256': digest(raw)}


class Registry:
    def __init__(self, source, manifest_sha, pdf_bytes):
        self.ref = {'path': 'var/jobs/fixture/source-workcopy-proof.json', 'sha256': 'a' * 64}
        self.document = pymupdf.open(stream=pdf_bytes, filetype='pdf')
        self.workcopy = type('Verified', (), {
            'proof': {'manifest': {'path': 'data/bundles/fixture.manifest.json', 'sha256': manifest_sha},
                      'source': {'id': source['id'], 'sha256': source['sha256']}},
            'data': pdf_bytes, 'document': self.document,
        })()

    def proof_ref_for(self, source_id):
        return dict(self.ref) if source_id == 'se-curriculo-em' else None

    def workcopy_for(self, source):
        return self.workcopy


class ProgressiveEMPageTranscriptionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.manifest_path = 'data/bundles/fixture.manifest.json'
        self.manifest_sha = 'b' * 64
        self.publication = 'ca-fixture'
        pdf = pymupdf.open()
        for _ in range(41):
            pdf.new_page(width=360, height=500)
        pdf[40].insert_text((40, 80), 'EM13LGG105')
        pdf[40].insert_text((40, 120), 'expe-')
        pdf[40].insert_text((40, 140), 'rimentar novas linguagens')
        self.pdf_bytes = pdf.tobytes()
        pdf.close()
        self.source = {'id': 'se-curriculo-em', 'uf': 'SE', 'stages': ['EM'],
                       'components': ['Linguagens'], 'sha256': digest(self.pdf_bytes)}
        self.item = {'id': 'ca:se-curriculo-em:c9cf66c547b143e73881', 'source_id': 'se-curriculo-em',
                     'uf': 'SE', 'actor_id': 'author:a', 'code': 'EM13LGG105', 'kind': 'habilidade',
                     'positions': [{'stage': 'EM', 'component': 'Linguagens'}],
                     'text': 'experimentar novas linguagens',
                     'evidence': [{'source_id': 'se-curriculo-em', 'page': 41,
                                   'excerpt': 'expe- rimentar novas linguagens'}]}
        self.sample = {'item_id': self.item['id'], 'source_id': 'se-curriculo-em', 'uf': 'SE',
                       'stage': 'EM', 'component': 'Linguagens', 'artifact_sha256': self.source['sha256'],
                       'code': self.item['code'], 'page': 41, 'literal_text_in_page': False,
                       'text_sha256': digest(self.item['text'].encode())}
        self.bundle = {'id': self.publication, 'sources': [self.source], 'items': [self.item],
                       'verification': {'samples': [self.sample]}}
        self.registry = Registry(self.source, self.manifest_sha, self.pdf_bytes)
        self.sidecar_ref = self._write_sidecar()
        self.reviewer = self._reviewer()

    def tearDown(self):
        self.registry.document.close()
        self.tmp.cleanup()

    def _write_sidecar(self, *, mutate_row=None):
        import progressive_em_page_transcription as page_transcription
        rendered = self.registry.document[40].get_pixmap(
            matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csRGB, alpha=False, annots=False)
        image = rendered.tobytes('png')
        image_path = self.root / 'var/jobs/fixture/page-41.png'
        image_path.parent.mkdir(parents=True, exist_ok=True)
        image_path.write_bytes(image)
        image_ref = {'path': 'var/jobs/fixture/page-41.png', 'sha256': digest(image)}
        candidate = {'manifest_path': self.manifest_path, 'manifest_sha256': self.manifest_sha,
                     'publication': self.publication}
        receipt = {'schema': RENDER_SCHEMA, 'candidate': candidate, 'source_id': self.source['id'],
                   'source_pdf_sha256': self.source['sha256'],
                   'workcopy_proof_sha256': self.registry.ref['sha256'], 'page': 41,
                   'image_sha256': image_ref['sha256'],
                   'pixel_sha256': digest(rendered.samples), 'width': rendered.width,
                   'height': rendered.height, 'matrix': [2, 2], 'colorspace': 'rgb',
                   'alpha': False, 'annots': False, 'pymupdf_version': pymupdf.VersionBind,
                   'render_method': 'pymupdf-page-render/1'}
        receipt_ref = write_json(self.root, 'var/jobs/fixture/render-receipt.json', receipt)
        source_text = 'expe-\nrimentar novas linguagens'
        decision = {'start': 4, 'end': 6, 'source': '-\n', 'decision': 'line_break_hyphen',
                    'replacement': 'er'}
        transcription = {'schema': TRANSCRIPTION_SCHEMA, 'candidate': candidate,
                         'source_id': self.source['id'], 'source_pdf_sha256': self.source['sha256'],
                         'item_id': self.item['id'], 'item_sha256': digest(canonical(self.item)),
                         'code': self.item['code'], 'page': 41, 'image_sha256': image_ref['sha256'],
                         'source_text': source_text, 'wrap_decisions': [decision],
                         'transcriber_actor_id': 'reviewer:transcriber',
                         'method': 'manual-visual-transcription/1'}
        transcription_ref = write_json(self.root, 'var/jobs/fixture/transcription.json', transcription)
        review = {'schema': REVIEW_SCHEMA, 'candidate': candidate, 'source_id': self.source['id'],
                  'source_pdf_sha256': self.source['sha256'], 'item_id': self.item['id'],
                  'item_sha256': digest(canonical(self.item)), 'code': self.item['code'], 'page': 41,
                  'image_sha256': image_ref['sha256'],
                  'transcription_sha256': transcription_ref['sha256'],
                  'transcriber_actor_id': 'reviewer:transcriber', 'reviewer_actor_id': 'reviewer:independent',
                  'observed_code': self.item['code'],
                  'observed_source_text_sha256': digest(source_text.encode()),
                  'occurrence_decision': 'same_page_occurrence',
                  'reviewed_at': '2026-11-19', 'verdict': 'accepted', 'independent': True}
        review_ref = write_json(self.root, 'var/jobs/fixture/review.json', review)
        row = {'item_id': self.item['id'], 'sample_sha256': digest(canonical(self.sample)),
               'item_sha256': digest(canonical(self.item)), 'source_id': self.source['id'],
               'source_pdf_sha256': self.source['sha256'], 'code': self.item['code'], 'page': 41,
               'workcopy_proof': dict(self.registry.ref), 'page_image': image_ref,
               'render_receipt': receipt_ref, 'transcription': transcription_ref, 'review': review_ref}
        if mutate_row:
            mutate_row(row)
        sidecar = {'schema': SET_SCHEMA, 'candidate': candidate, 'rows': [row]}
        return write_json(self.root, 'var/jobs/fixture/page-transcription-set.json', sidecar)

    def _reviewer(self, *, proof_ref=None, manifest_sha=None):
        ref = proof_ref or self.sidecar_ref
        return make_page_transcription_reviewer(
            self.root, manifest_path=self.manifest_path, manifest_sha256=manifest_sha or self.manifest_sha,
            publication=self.publication, proof_path=ref['path'], proof_sha256=ref['sha256'],
            bundle=self.bundle, workcopy_registry=self.registry)

    def test_accepts_detached_explicit_visual_line_wrap_transform(self):
        import progressive_em_page_transcription as module
        with patch.object(module, '_REVIEW_ROUTE_ADMISSION', 'synthetic-test-only'):
            self.assertTrue(self.reviewer(self.item, self.source, self.sample))

    def test_progressive_em_consumes_opt_in_proof_without_changing_literal_matcher(self):
        import progressive_em_page_transcription as module
        with patch.object(module, '_REVIEW_ROUTE_ADMISSION', 'synthetic-test-only'):
            result = inspect_progressive(self.bundle, [self.source], ('SE',), literal_reviewer=lambda *_: False,
                profile='progressive-em', required_stages=('EM',), page_transcription_reviewer=self.reviewer)
            self.assertTrue(any(row.get('method') == 'reviewed-progressive-em-page-transcription'
                                for row in result['sample_revalidations']))

    def test_progressive_legacy_profile_does_not_consume_opt_in_proof(self):
        import progressive_em_page_transcription as module
        with patch.object(module, '_REVIEW_ROUTE_ADMISSION', 'synthetic-test-only'):
            result = inspect_progressive(self.bundle, [self.source], ('SE',), literal_reviewer=lambda *_: False,
                profile='progressive', required_stages=('EM',), page_transcription_reviewer=self.reviewer)
        self.assertFalse(any(row.get('method') == 'reviewed-progressive-em-page-transcription'
                             for row in result['sample_revalidations']))

    def test_rejects_manifest_sample_item_source_and_workcopy_rebinding(self):
        self.assertFalse(self._reviewer(manifest_sha='c' * 64)(self.item, self.source, self.sample))
        changed = dict(self.sample, page=42)
        self.assertFalse(self.reviewer(self.item, self.source, changed))
        changed_item = dict(self.item, code='EM13LGG104')
        self.assertFalse(self.reviewer(changed_item, self.source, self.sample))
        changed_source = dict(self.source, sha256='d' * 64)
        self.assertFalse(self.reviewer(self.item, changed_source, self.sample))
        bad_ref = self._write_sidecar(mutate_row=lambda row: row.update(
            workcopy_proof={'path': 'wrong.json', 'sha256': 'f' * 64}))
        self.assertFalse(self._reviewer(proof_ref=bad_ref)(self.item, self.source, self.sample))

    def test_rejects_missing_or_wrong_explicit_hyphen_decision(self):
        transcription = json.loads((self.root / 'var/jobs/fixture/transcription.json').read_bytes())
        transcription['wrap_decisions'] = []
        ref = write_json(self.root, 'var/jobs/fixture/transcription.json', transcription)
        bad_ref = self._write_sidecar(mutate_row=lambda row: row.update(transcription=ref))
        self.assertFalse(self._reviewer(proof_ref=bad_ref)(self.item, self.source, self.sample))

    def test_lexical_hyphen_choice_preserves_the_printed_hyphen(self):
        from progressive_em_page_transcription import _apply_explicit_wraps
        self.assertEqual(_apply_explicit_wraps('co-\ncriação', [{'start': 2, 'end': 4,
            'source': '-\n', 'decision': 'lexical_hyphen', 'replacement': 'o- c'}]), 'co- criação')

    def test_rejects_same_author_transcriber_or_reviewer(self):
        review = json.loads((self.root / 'var/jobs/fixture/review.json').read_bytes())
        review['reviewer_actor_id'] = 'author:a'
        ref = write_json(self.root, 'var/jobs/fixture/review.json', review)
        bad_ref = self._write_sidecar(mutate_row=lambda row: row.update(review=ref))
        self.assertFalse(self._reviewer(proof_ref=bad_ref)(self.item, self.source, self.sample))

    def test_requires_explicit_external_sidecar_and_workcopy_registry(self):
        self.assertFalse(make_page_transcription_reviewer(self.root, manifest_path=self.manifest_path,
            manifest_sha256=self.manifest_sha, publication=self.publication, proof_path=self.sidecar_ref['path'],
            proof_sha256=self.sidecar_ref['sha256'], bundle=self.bundle, workcopy_registry=None)(
                self.item, self.source, self.sample))

    def test_api_refuses_opt_in_outside_progressive_em_and_missing_hash(self):
        with self.assertRaises(ValueError):
            evaluate_progressive({}, self.root / 'bundle.json', [], self.root,
                profile='progressive', page_transcription_set_path='proof.json',
                page_transcription_set_sha256='a' * 64)
        with self.assertRaises(ValueError):
            evaluate_progressive({}, self.root / 'bundle.json', [], self.root,
                profile='progressive-em', page_transcription_set_path='proof.json')

    def test_rejects_mutated_pinned_visual_image(self):
        image = self.root / 'var/jobs/fixture/page-41.png'
        image.write_bytes(b'\x89PNG\r\n\x1a\nchanged')
        self.assertFalse(self.reviewer(self.item, self.source, self.sample))

    def test_verified_page_render_matches_pixels_and_rejects_arbitrary_png(self):
        import progressive_em_page_transcription as module
        # The synthetic fixture's PNG is regenerated from its verified in-memory PDF page.
        receipt = json.loads((self.root / 'var/jobs/fixture/render-receipt.json').read_bytes())
        original = (self.root / 'var/jobs/fixture/page-41.png').read_bytes()
        self.assertTrue(module._page_render_matches(self.registry.document[40], original, receipt,
            candidate={'manifest_path': self.manifest_path, 'manifest_sha256': self.manifest_sha,
                       'publication': self.publication}, source=self.source,
            workcopy_sha256=self.registry.ref['sha256'], page_number=41))
        blank = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, receipt['width'], receipt['height']), False)
        blank.clear_with(255)
        self.assertFalse(module._page_render_matches(self.registry.document[40], blank.tobytes('png'), receipt,
            candidate={'manifest_path': self.manifest_path, 'manifest_sha256': self.manifest_sha,
                       'publication': self.publication}, source=self.source,
            workcopy_sha256=self.registry.ref['sha256'], page_number=41))

    def test_current_review_route_is_fail_closed_and_reports_pending_assignment(self):
        self.assertFalse(self.reviewer(self.item, self.source, self.sample))
        report = self.reviewer.proof_set_report()
        self.assertEqual(report['status'], 'blocked_no_assignment_scope_source')
        self.assertFalse(report['reviewer_route_admitted'])
        self.assertEqual(report['path'], self.sidecar_ref['path'])
        self.assertEqual(report['sha256'], self.sidecar_ref['sha256'])
        self.assertEqual(report['rows'][0]['reviewer_actor_id'], 'reviewer:independent')
        self.assertIn('page_image', report['rows'][0])
        self.assertIn('review', report['rows'][0])


if __name__ == '__main__':
    unittest.main()
