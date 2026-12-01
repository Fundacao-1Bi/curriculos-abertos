"""Small isolated OCR provenance fixtures; no OCR engine or database."""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from progressive_ocr import verify_derived_ocr


class ProgressiveOCRTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        doc = pymupdf.open(); doc.new_page(width=100, height=100); doc.save(self.root / 'source.pdf'); doc.close()
        self.source = {'id': 's', 'sha256': self.sha('source.pdf'), 'local_path': 'source.pdf'}
        raw = {'artifact_sha256': self.source['sha256'], 'page': 1, 'page_rect': [0, 0, 100, 100],
               'layout_rect': [0, 0, 100, 100], 'layout_to_original': [1, 0, 0, 1, 0, 0],
               'layout_words': [{'text': 'Exemplo', 'x0': 10, 'x1': 40, 'top': 10, 'bottom': 20,
                                 'block': 1, 'paragraph': 1, 'line': 1}]}
        self.write('raw.json', raw)
        self.write('peer.json', {'result': 'pass'})
        self.write('derivation.json', {'fixture': True})
        (self.root / 'render.png').write_bytes(b'fixture render')
        (self.root / 'cell.png').write_bytes(b'fixture cell')
        proof = {'method': 'derived-ocr-region-word-order-v1', 'artifact_sha256': self.source['sha256'],
                 'page': 1, 'source_ocr_path': 'raw.json', 'source_ocr_sha256': self.sha('raw.json'),
                 'peer_review_sha256': self.sha('peer.json'), 'layout_bbox': [5, 5, 45, 25],
                 'original_pdf_bbox': [5, 5, 45, 25],
                 'words': [{'text': 'Exemplo', 'raw_text': 'Exemplo', 'raw_word_index': 0,
                            'layout_box': [10, 10, 40, 20]}], 'excluded_border_words': []}
        self.write('proof.json', proof)
        self.item = {'id': 'ca:s:section:cell', 'structural_key': 'cell', 'source_id': 's', 'text': 'Exemplo',
                     'positions': [{'stage': 'EI', 'component': 'Arte'}], 'source_context': {'table_row': 1},
                     'review_events': [{'actor_id': 'author'}]}
        self.write('candidate.json', {'source_id': 's', 'artifact_sha256': self.source['sha256'],
                                      'items': [{**self.item, 'key': 'cell'}]})
        self.evidence = {'source_id': 's', 'artifact_sha256': self.source['sha256'], 'page': 1,
                         'excerpt': 'Exemplo', 'bbox': [5, 5, 45, 25], 'coordinate_space': 'original_pdf_display_points',
                         'ocr_reference_path': 'proof.json', 'ocr_reference_sha256': self.sha('proof.json'),
                         'geometry_review_path': 'review.json'}
        review = {'source_id': 's', 'artifact_sha256': self.source['sha256'], 'page': 1,
                  'actor_type': 'automated', 'actor_id': 'peer', 'method': 'visual comparison',
                  'page_render_path': 'render.png', 'page_render_sha256': self.sha('render.png'),
                  'candidate_path': 'candidate.json', 'candidate_sha256': self.sha('candidate.json'),
                  'peer_review_path': 'peer.json', 'peer_review_sha256': self.sha('peer.json'),
                  'derivation_peer_report_path': 'derivation.json', 'derivation_peer_report_sha256': self.sha('derivation.json'),
                  'items': [{'structural_key': 'cell', 'item_id': self.item['id'], 'page': 1,
                             'bbox_original_pdf': [5, 5, 45, 25], 'coordinate_space': 'original_pdf_display_points',
                             'derived_ocr_sha256': self.sha('proof.json'),
                             'text_sha256': hashlib.sha256(b'Exemplo').hexdigest(), 'position': self.item['positions'][0],
                             'table_row': 1, 'component': 'Arte', 'visual_verdict': 'cell_text_and_location_match_original_raster',
                             'cell_render_path': 'cell.png', 'cell_render_sha256': self.sha('cell.png')}]}
        self.write('review.json', review)
        self.evidence['geometry_review_sha256'] = self.sha('review.json')

    def tearDown(self):
        self.temp.cleanup()

    def sha(self, path):
        return hashlib.sha256((self.root / path).read_bytes()).hexdigest()

    def write(self, path, value):
        (self.root / path).write_text(json.dumps(value))

    def verify(self):
        return verify_derived_ocr(self.root, self.item, self.source, self.evidence)

    def test_valid_and_impossible_bbox(self):
        self.assertTrue(self.verify())
        self.evidence['bbox'] = [0, 0, 1, 1]
        self.assertFalse(self.verify())

    def test_pinned_input_and_geometry_changes_fail(self):
        for path in ('raw.json', 'proof.json', 'review.json', 'render.png', 'cell.png', 'source.pdf'):
            with self.subTest(path=path):
                original = (self.root / path).read_bytes()
                (self.root / path).write_bytes(original + b' ')
                self.assertFalse(self.verify())
                (self.root / path).write_bytes(original)
        self.item['code'] = 'FAKE'
        self.assertFalse(self.verify())
        self.item.pop('code')
        self.item['positions'][0]['component'] = 'Outra'
        self.assertFalse(self.verify())

    def test_missing_review_unknown_ocr_and_nonindependent_review_fail(self):
        self.evidence.pop('geometry_review_path')
        self.assertFalse(self.verify())
        self.evidence['geometry_review_path'] = 'review.json'
        review = json.loads((self.root / 'review.json').read_text())
        review['actor_id'] = 'author'; self.write('review.json', review)
        self.evidence['geometry_review_sha256'] = self.sha('review.json')
        self.assertFalse(self.verify())
        proof = json.loads((self.root / 'proof.json').read_text()); proof['method'] = 'unrecognized'
        self.write('proof.json', proof); self.evidence['ocr_reference_sha256'] = self.sha('proof.json')
        self.assertFalse(self.verify())


if __name__ == '__main__':
    unittest.main()
