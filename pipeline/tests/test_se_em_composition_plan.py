import copy
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[2] / 'scripts/prepare-se-em-delta-composition.py'
spec = importlib.util.spec_from_file_location('se_em_plan', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SeCompositionSampleTests(unittest.TestCase):
    def test_changed_position_sample_is_archived_not_rebound(self):
        samples = [{'item_id': 'changed', 'literal_text_in_page': True, 'page': 91},
                   {'item_id': 'untouched', 'literal_text_in_page': True, 'page': 94}]
        before = copy.deepcopy(samples)
        kept, archived, decisions = module.sample_delta(samples, {'changed'})
        self.assertEqual(samples, before)
        self.assertEqual(kept, [before[1]])
        self.assertEqual(archived, [before[0]])
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]['preimage_sha256'], module.digest(module.canonical(before[0])))
        self.assertIn('fresh deterministic', decisions[0]['reason'])

    def test_duplicate_historical_observations_keep_multiplicity(self):
        sample = {'item_id': 'changed', 'literal_text_in_page': True}
        kept, archived, decisions = module.sample_delta([sample, sample], {'changed'})
        self.assertEqual(kept, [])
        self.assertEqual(len(archived), 2)
        self.assertEqual(len(decisions), 2)


if __name__ == '__main__':
    unittest.main()
