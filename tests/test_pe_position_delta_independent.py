import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / 'docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/review_71_position_delta_independent.py'
spec = importlib.util.spec_from_file_location('pe_position_review_independent', PATH)
reviewer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reviewer)


class PositionReviewTests(unittest.TestCase):
    def test_report_reproduces_and_altered_pin_fails(self):
        result = reviewer.review()
        report = json.loads((PATH.parent / 'independent-position-delta-review-20261105.json').read_text())
        self.assertEqual(result, report)
        self.assertEqual(result['reviewed'], 71)
        self.assertEqual(len(result['strata']), 14)
        original_path, _ = reviewer.PINS['pdf']
        with patch.dict(reviewer.PINS, {'pdf': (original_path, '0' * 64)}):
            with self.assertRaisesRegex(ValueError, 'pin mismatch: pdf'):
                reviewer.review()

    def test_altered_postimage_fails_even_with_pinned_source_objects(self):
        original = reviewer.pinned
        def tampered(name):
            data = original(name)
            if name == 'delta':
                obj = json.loads(data)
                obj['patch'][0]['after_positions'][0]['age_group'] = 'faixa adulterada'
                return json.dumps(obj, ensure_ascii=False).encode()
            return data
        with patch.object(reviewer, 'pinned', side_effect=tampered):
            with self.assertRaisesRegex(ValueError, 'position binding mismatch'):
                reviewer.review()


if __name__ == '__main__':
    unittest.main()
