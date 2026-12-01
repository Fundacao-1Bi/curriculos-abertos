import copy
import importlib.util
import json
import unittest
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'docs/evidence/source-audit-pr/progressive-ei-20261105/review_sample_cell_boundaries.py'
spec = importlib.util.spec_from_file_location('pr_ei_cell_boundary_review', SCRIPT)
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


class PrEiCellBoundaryReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert review.sha(review.PDF) == review.PDF_SHA
        assert review.sha(review.DRAFT) == review.DRAFT_SHA
        cls.drafts = json.loads(review.DRAFT.read_bytes())['drafts']
        cls.doc = fitz.open(review.PDF)

    @classmethod
    def tearDownClass(cls):
        cls.doc.close()

    def test_omitted_last_word_does_not_pass(self):
        sample = copy.deepcopy(self.drafts[0])
        sample['evidence'][0]['excerpt'] = sample['evidence'][0]['excerpt'].rsplit(' ', 1)[0]
        with self.assertRaisesRegex(ValueError, 'objective differs'):
            review.review_cell(self.doc[sample['page'] - 1], sample)

    def test_omission_at_horizontal_rule_does_not_pass(self):
        report = json.loads(review.OUT.read_bytes())
        item_id = next(row['item_id'] for row in report['rows'] if row['end_kind'] == 'horizontal_rule')
        sample = copy.deepcopy(next(item for item in self.drafts if item['item_id'] == item_id))
        sample['evidence'][0]['excerpt'] = sample['evidence'][0]['excerpt'].rsplit(' ', 1)[0]
        with self.assertRaisesRegex(ValueError, 'objective differs'):
            review.review_cell(self.doc[sample['page'] - 1], sample)

    def test_other_bullet_does_not_pass(self):
        sample = copy.deepcopy(self.drafts[0])
        sample['evidence'][0]['bbox'][1] += 12.7
        sample['evidence'][0]['bbox'][3] += 12.7
        with self.assertRaisesRegex(ValueError, 'objective differs'):
            review.review_cell(self.doc[sample['page'] - 1], sample)

    def test_wrong_page_reference_does_not_pass(self):
        sample = copy.deepcopy(self.drafts[0])
        sample['evidence'][0]['page'] += 1
        with self.assertRaisesRegex(ValueError, 'inconsistent evidence'):
            review.review_cell(self.doc[sample['page'] - 1], sample)


if __name__ == '__main__':
    unittest.main()
