import copy
import unittest

from pipeline.sp_position_delta import _canonical, _sha, prepare_ei_position_patches


class SpPositionDeltaTests(unittest.TestCase):
    def setUp(self):
        self.item = {'id': 'one', 'source_id': 'sp-curriculo-eief-isbn', 'code': 'EI01EO01',
                     'text': 'literal', 'positions': [{'stage': 'EI', 'component': 'Campo',
                                                      'position_evidence': [{'page': 1}]}]}
        pos = self.item['positions']
        proposed = copy.deepcopy(pos)
        proposed[0]['position_evidence'].append({'page': 2, 'source_id': 'sp-curriculo-eief-isbn', 'excerpt': 'Campo'})
        self.row = {'item_id': 'one', 'code': 'EI01EO01', 'current_positions': copy.deepcopy(pos),
                    'positions_preimage_sha256': _sha(_canonical(pos)), 'proposed_positions': proposed,
                    'preimage': {'item': copy.deepcopy(self.item), 'canonical_item_sha256': _sha(_canonical(self.item))}}
        self.delta = {'manifest_sha256': 'manifest', 'source_sha256': 'source', 'items': [self.row]}

    def run_delta(self, delta=None, items=None):
        return prepare_ei_position_patches(delta or self.delta, items or [self.item],
                                           manifest_sha256='manifest', source_sha256='source')

    def test_appends_only_and_leaves_input_unmodified(self):
        before = copy.deepcopy(self.item)
        patch = self.run_delta()[0]
        self.assertEqual(self.item, before)
        self.assertEqual(patch['item']['positions'][0]['position_evidence'], [{'page': 1}, {'page': 2, 'source_id': 'sp-curriculo-eief-isbn', 'excerpt': 'Campo'}])
        self.assertEqual(patch['item']['text'], before['text'])

    def test_rejects_stale_base_and_mutations_outside_appended_evidence(self):
        for mutation in ('base', 'item', 'scope', 'remove', 'rewrite', 'duplicate', 'foreign', 'empty_excerpt', 'duplicate_evidence'):
            delta, item = copy.deepcopy(self.delta), copy.deepcopy(self.item)
            row = delta['items'][0]
            if mutation == 'base': delta['manifest_sha256'] = 'other'
            if mutation == 'item': item['text'] = 'changed'
            if mutation == 'scope': row['proposed_positions'][0]['component'] = 'Outra'
            if mutation == 'remove': row['proposed_positions'][0]['position_evidence'] = []
            if mutation == 'rewrite': row['proposed_positions'][0]['position_evidence'][0]['page'] = 99
            if mutation == 'duplicate': delta['items'].append(copy.deepcopy(row))
            if mutation == 'foreign': row['proposed_positions'][0]['position_evidence'][-1]['source_id'] = 'other'
            if mutation == 'empty_excerpt': row['proposed_positions'][0]['position_evidence'][-1]['excerpt'] = ' '
            if mutation == 'duplicate_evidence': row['proposed_positions'][0]['position_evidence'].append(copy.deepcopy(row['proposed_positions'][0]['position_evidence'][-1]))
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.run_delta(delta, [item])


if __name__ == '__main__':
    unittest.main()
