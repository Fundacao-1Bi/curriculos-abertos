import copy
import hashlib
import unittest
from pb_virtual_binding import virtual_target, inspect_hierarchy, bind_drafts


class PBVirtualBindingTests(unittest.TestCase):
    def test_parent_cycles_and_missing_edges(self):
        rows = {'a': {'parent_id': 'b'}, 'b': {'parent_id': 'external'}}
        self.assertEqual(inspect_hierarchy(rows), [('b', 'external')])
        rows['b']['parent_id'] = 'a'
        with self.assertRaisesRegex(ValueError, 'cycle'): inspect_hierarchy(rows)
        rows['b']['parent_id'] = False
        with self.assertRaisesRegex(ValueError, 'parent'): inspect_hierarchy(rows)

    def test_delta_id_and_source_guards(self):
        items = [{'id': 'a', 'source_id': 'pb-pcem'}]
        patch = [{'id': 'a', 'source_id': 'pb-pcem'}, {'id': 'b', 'source_id': 'pb-pcem'}]
        self.assertEqual(set(virtual_target(items, patch, 'b')), {'a', 'b'})
        with self.assertRaises(ValueError): virtual_target(items + [patch[1]], patch, 'b')
        bad = copy.deepcopy(patch); bad[0]['source_id'] = 'other'
        with self.assertRaises(ValueError): virtual_target(items, bad, 'b')

    def test_nine_drafts_and_changed_payload(self):
        items, samples = {}, []
        for year in (1, 2, 3):
            for risk in ('first', 'last', 'cross_page'):
                ident = f'{year}-{risk}'; text = 'objetivo ' + ident
                position = [{'stage': 'EM', 'component': 'Biologia', 'years': [year]}]
                evidence = [{'page': year}]
                items[ident] = {'id': ident, 'source_id': 'pb-pcem', 'uf': 'PB', 'text': text, 'code': None,
                                'positions': position, 'evidence': evidence}
                samples.append({'item_id': ident, 'source_id': 'pb-pcem', 'artifact_sha256': 'a',
                                'uf': 'PB', 'stage': 'EM', 'component': 'Biologia',
                                'requires_successor_binding': True, 'literal_text_in_page': False,
                                'text': text, 'text_sha256': hashlib.sha256(text.encode()).hexdigest(),
                                'code': None, 'position': position, 'evidence': evidence, 'page': year,
                                'stratum': {'year': year, 'risk': risk}})
        self.assertEqual(len(bind_drafts(items, samples, 'a')), 9)
        broken = copy.deepcopy(samples); broken[0]['position'][0]['years'] = [3]
        with self.assertRaises(ValueError): bind_drafts(items, broken, 'a')
        broken = copy.deepcopy(samples); broken[0]['page'] = True
        with self.assertRaises(ValueError): bind_drafts(items, broken, 'a')
        broken = copy.deepcopy(samples); broken[0]['page'] = 0
        with self.assertRaises(ValueError): bind_drafts(items, broken, 'a')
        broken = copy.deepcopy(samples); del broken[0]['code']
        with self.assertRaises(ValueError): bind_drafts(items, broken, 'a')
        broken_items = copy.deepcopy(items); del broken_items[samples[0]['item_id']]['code']
        with self.assertRaises(ValueError): bind_drafts(broken_items, samples, 'a')
        broken_items = copy.deepcopy(items); broken_items[samples[0]['item_id']]['evidence'][0]['page'] = True
        with self.assertRaises(ValueError): bind_drafts(broken_items, samples, 'a')
        broken_items = copy.deepcopy(items); broken = copy.deepcopy(samples)
        broken_items[samples[0]['item_id']]['positions'][0]['years'] = [True]
        broken[0]['position'][0]['years'] = [True]
        with self.assertRaises(ValueError): bind_drafts(broken_items, broken, 'a')
        broken = copy.deepcopy(samples); broken[0]['requires_successor_binding'] = False
        with self.assertRaises(ValueError): bind_drafts(items, broken, 'a')
        with self.assertRaises(ValueError): bind_drafts(items, samples[:-1], 'a')


if __name__ == '__main__': unittest.main()
