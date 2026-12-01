"""Small synthetic PDFs only; no corpus/cache/database or national gate."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pymupdf
from fgb_visual_boundary import (SCOPE, METHOD, PEER_METHOD, RENDER_METHOD, canonical,
                                 digest, attestation_core_sha256, verify_visual_boundary_attestation)
from progressive_em_scope import inspect_delivery_scope


class VisualBoundary(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.pdf = self.root / 'original.pdf'
        with pymupdf.open() as document:
            page = document.new_page(width=300, height=200)
            page.insert_text((20, 40), 'FORMACAO GERAL BASICA')
            document.save(self.pdf)
        self.source = {'id': 'isolated-em-source', 'uf': 'SP', 'local_path': 'original.pdf',
                       'sha256': digest(self.pdf.read_bytes())}
        with pymupdf.open(self.pdf) as document:
            pixels = document[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=pymupdf.Rect(10, 10, 290, 80),
                                           colorspace=pymupdf.csRGB, alpha=False)
            pixels.save(self.root / 'review.png')
            render = {'method': RENDER_METHOD, 'dpi': 144, 'colorspace': 'RGB', 'alpha': False,
                      'width': pixels.width, 'height': pixels.height, 'pixel_sha256': digest(pixels.samples),
                      'path': 'review.png', 'sha256': digest((self.root / 'review.png').read_bytes())}
        self.proof = {'schema': 'curriculos/fgb-visual-boundary-attestation/1', 'scope': SCOPE,
                      'method': METHOD, 'source_id': self.source['id'], 'artifact_sha256': self.source['sha256'],
                      'page': 1, 'bbox': [10, 10, 290, 80], 'excerpt': 'FORMACAO GERAL BASICA',
                      'reviewer': 'fixture-author', 'actor_type': 'automated', 'reviewed_at': '2026-11-16',
                      'verdict': 'excerpt_matches_region',
                      'rationale': 'Independent manual reading of the heading in the pinned original crop.',
                      'render': render, 'peer_review': {'path': 'peer.json', 'sha256': '0' * 64}}
        self.peer = {'schema': 'curriculos/fgb-visual-boundary-peer/1', 'scope': SCOPE, 'method': PEER_METHOD,
                     'source_id': self.source['id'], 'artifact_sha256': self.source['sha256'], 'page': 1,
                     'excerpt': self.proof['excerpt'], 'reviewer': 'fixture-peer', 'actor_type': 'automated',
                     'reviewed_at': '2026-11-16', 'verdict': 'excerpt_matches_region',
                     'rationale': 'Second named reading agrees with the displayed heading and the exact crop.',
                     'attestation_core_sha256': attestation_core_sha256(self.proof)}
        self.evidence = {'source_id': self.source['id'], 'page': 1, 'excerpt': self.proof['excerpt']}

    def tearDown(self):
        self.temp.cleanup()

    def bind(self, proof=None, peer=None):
        proof = copy.deepcopy(proof or self.proof)
        peer = copy.deepcopy(peer or self.peer)
        raw = canonical(peer)
        (self.root / 'peer.json').write_bytes(raw)
        proof['peer_review'] = {'path': 'peer.json', 'sha256': digest(raw)}
        raw = canonical(proof)
        (self.root / 'attestation.json').write_bytes(raw)
        return {**self.evidence, 'visual_boundary_attestation': {'path': 'attestation.json', 'sha256': digest(raw)}}

    def test_reproduced_crop_and_distinct_textual_peer_pass(self):
        self.assertTrue(verify_visual_boundary_attestation(self.root, self.source, self.bind()))

    def test_source_proof_and_peer_hash_changes_are_rejected(self):
        evidence = self.bind()
        (self.root / 'attestation.json').write_text('{}')
        self.assertFalse(verify_visual_boundary_attestation(self.root, self.source, evidence))
        evidence = self.bind()
        (self.root / 'peer.json').write_text('{}')
        self.assertFalse(verify_visual_boundary_attestation(self.root, self.source, evidence))
        evidence = self.bind()
        self.pdf.write_bytes(self.pdf.read_bytes() + b'changed')
        self.assertFalse(verify_visual_boundary_attestation(self.root, self.source, evidence))

    def test_changed_region_raster_dimensions_and_excerpt_are_rejected(self):
        for field, value in [('bbox', [10, 20, 290, 90]), ('page', 2), ('excerpt', 'OTHER HEADING')]:
            proof = copy.deepcopy(self.proof)
            proof[field] = value
            self.assertFalse(verify_visual_boundary_attestation(self.root, self.source, self.bind(proof)))
        for field, value in [('pixel_sha256', '0' * 64), ('width', 999999), ('dpi', 72), ('alpha', True)]:
            proof = copy.deepcopy(self.proof)
            proof['render'][field] = value
            self.assertFalse(verify_visual_boundary_attestation(self.root, self.source, self.bind(proof)))
        evidence = self.bind()
        evidence['excerpt'] = 'OTHER HEADING'
        self.assertFalse(verify_visual_boundary_attestation(self.root, self.source, evidence))

    def test_self_review_false_verdict_missing_rationale_and_stale_core_are_rejected(self):
        for field, value in [('reviewer', '  FIXTURE-AUTHOR  '), ('verdict', 'rejected'),
                             ('rationale', 'ok'), ('attestation_core_sha256', '0' * 64),
                             ('scope', 'learning_text_accepted'), ('reviewed_at', 'not-a-date')]:
            peer = copy.deepcopy(self.peer)
            peer[field] = value
            self.assertFalse(verify_visual_boundary_attestation(self.root, self.source, self.bind(peer=peer)))

    def test_modified_png_and_outside_paths_are_rejected(self):
        evidence = self.bind()
        (self.root / 'review.png').write_bytes(b'not png')
        self.assertFalse(verify_visual_boundary_attestation(self.root, self.source, evidence))
        evidence['visual_boundary_attestation']['path'] = '../outside.json'
        self.assertFalse(verify_visual_boundary_attestation(self.root, self.source, evidence))

    def test_visual_evidence_only_changes_boundary_review_not_native_callback(self):
        evidence = self.bind()
        inventory = [self.source]
        review = {'schema': 'curriculos/em-delivery-scope/1', 'profile': 'progressive-em',
                  'curriculum_part': 'formacao_geral_basica', 'publication': 'isolated-publication',
                  'bundle_sha256': 'a' * 64, 'inventory_sha256': digest(canonical(inventory)),
                  'required_ufs': ['SP'], 'reviewer': 'fixture-boundary-reviewer', 'method': 'documentary review',
                  'reviewed_at': '2026-11-16', 'independent_of_extraction': True,
                  'sources': [{'source_id': self.source['id'], 'artifact_sha256': self.source['sha256'],
                               'scopes': [{'component': None, 'part': 'mixed', 'rationale': 'Two parts retained.',
                                           'evidence': [evidence]}]}]}
        def inspect(callback):
            raw = canonical(review)
            path = self.root / 'scope.json'
            path.write_bytes(raw)
            return inspect_delivery_scope(self.root, path, digest(raw), inventory,
                {'id': 'isolated-publication', 'sources': inventory}, 'a' * 64,
                {('SP', 'EM', None): {self.source['id']}}, ('SP',), callback)
        self.assertEqual(inspect(lambda *_: False)['status'], 'reviewed')
        # A proof that is explicitly present but invalid cannot be rescued by a
        # permissive/native reviewer. This remains a boundary-only acceptance.
        review['sources'][0]['scopes'][0]['evidence'][0]['visual_boundary_attestation']['sha256'] = '0' * 64
        self.assertEqual(inspect(lambda *_: True)['status'], 'invalid')
        self.assertEqual(self.source, inventory[0])


if __name__ == '__main__':
    unittest.main()
