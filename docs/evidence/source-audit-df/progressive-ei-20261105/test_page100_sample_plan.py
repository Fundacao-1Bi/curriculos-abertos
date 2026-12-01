import copy
import importlib.util
import json
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('sample_plan', HERE / 'plan-page100-samples.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SamplePlanTest(unittest.TestCase):
    def setUp(self):
        self.binding = json.loads((HERE / module.PINS['binding'][0]).read_bytes())
        self.delta = json.loads((HERE / module.PINS['delta'][0]).read_bytes())

    def test_invalidates_old_combined_text_and_separately_anchors_both_cells(self):
        result = module.plan(self.binding, self.delta)
        self.assertEqual(result['retained_other_sample_count'], 44)
        self.assertEqual(result['historical_sample_count_after_replacement'], 45)
        self.assertEqual(result['invalidated_sample']['item_id'], module.OLD)
        for sample, item in zip((result['replacement_for_historical_selection'], result['additional_cell_sample']), self.delta['postimages']):
            self.assertEqual(sample['item_id'], item['id'])
            self.assertEqual(sample['evidence'], item['evidence'][0])
            self.assertEqual(sample['text_sha256'], module.sha(item['text'].encode()))
            self.assertEqual(sample['status'], 'draft_pending_successor_and_review')

    def test_rejects_changed_preimage_anchor_or_postimage_even_if_hash_recomputed(self):
        altered = copy.deepcopy(self.binding)
        next(s for s in altered['samples'] if s['item_id'] == module.OLD)['positions'][0]['stage'] = 'EF'
        with self.assertRaises(ValueError): module.plan(altered, self.delta)
        altered = copy.deepcopy(self.delta)
        altered['postimages'][1]['evidence'][0]['page'] = 101
        altered['postimage_sha256'][1] = module.sha(module.canonical(altered['postimages'][1]))
        with self.assertRaises(ValueError): module.plan(self.binding, altered)


if __name__ == '__main__': unittest.main()
