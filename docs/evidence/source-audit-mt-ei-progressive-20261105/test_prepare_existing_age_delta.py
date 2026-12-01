import copy
import unittest

import prepare_existing_age_delta as m


class ExistingAgeDeltaTests(unittest.TestCase):
    def item(self):
        return {'id': 'example', 'source_id': m.SOURCE, 'code': 'EI02EO01',
                'text': 'Texto preservado', 'positions': [{'stage': 'EI', 'age_group': None, 'component': 'Campo'}],
                'evidence': [{'source_id': m.SOURCE, 'page': 30, 'bbox': [236.3, 400, 387.4, 450]}]}

    def test_changes_only_position_and_preserves_input(self):
        item = self.item()
        original = copy.deepcopy(item)
        result = m.postimage(item, m.AGES)
        self.assertEqual(item, original)
        self.assertEqual(result['text'], original['text'])
        self.assertEqual(result['evidence'], original['evidence'])
        self.assertEqual(result['positions'][0]['age_group'], m.AGE_GROUPS[1])
        self.assertEqual(result['positions'][0]['age_label'], m.AGES[1])
        self.assertNotIn('age_min_months', result['positions'][0])
        self.assertNotIn('age_evidence', result['positions'][0])
        self.assertEqual(result['positions'][0]['position_evidence']['page'], 30)

    def test_rejects_wrong_column_header_and_preimage(self):
        item = self.item()
        for field, value in [('code', 'EI01EO01'), ('source_id', 'outside')]:
            bad = copy.deepcopy(item)
            bad[field] = value
            with self.assertRaises(ValueError): m.postimage(bad, m.AGES)
        bad = copy.deepcopy(item)
        bad['evidence'][0]['bbox'][0] += 10
        with self.assertRaises(ValueError): m.postimage(bad, m.AGES)
        bad = copy.deepcopy(item)
        bad['positions'][0]['age_group'] = 'previous'
        with self.assertRaises(ValueError): m.postimage(bad, m.AGES)
        with self.assertRaises(ValueError): m.postimage(item, ['wrong', *m.AGES[1:]])

    def test_rejects_cross_page_wrong_column(self):
        item = self.item()
        item['evidence'][0].update(page=57, bbox=[241.3, 700, 382.7, 730])
        item['evidence'].append({'source_id': m.SOURCE, 'page': 58, 'bbox': [382.9, 88, 553.0, 130]})
        item['cross_page_continuation'] = True
        with self.assertRaisesRegex(ValueError, 'continuation column'):
            m.postimage(item, m.AGES)
        item['evidence'][1]['bbox'] = [241.1, 88, 382.9, 130]
        self.assertEqual(m.postimage(item, m.AGES)['positions'][0]['age_group'], m.AGE_GROUPS[1])

    def test_all_real_postimages_validate(self):
        result = m.run()
        self.assertEqual(len(result['changes']), 87)
        self.assertTrue(all(change['before_sha256'] != change['after_sha256'] for change in result['changes']))


if __name__ == '__main__':
    unittest.main()
