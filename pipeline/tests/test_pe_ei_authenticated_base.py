import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pe_ei_authenticated_base as pe


class PeAuthenticatedBaseTests(unittest.TestCase):
    def test_pinned_inputs_and_complete_collector_scope_are_passed_to_combiner(self):
        with tempfile.TemporaryDirectory() as directory:
            target = {'id': 'pe1', 'source_id': pe.SOURCE, 'uf': 'PE'}
            national = {'id': 'br1', 'source_id': 'br-source', 'uf': 'BR'}
            updated = dict(target, positions=['updated'])
            relation = {'id': 'r1', 'members': [{'item_id': 'pe1'}, {'item_id': 'br1'}]}
            base = {'local': [target], 'national': [national], 'relations': [relation],
                    'national_sources': ['br-source'], 'all_item_ids': {'pe1', 'br1', 'outside'},
                    'manifest': {'sources': [{'id': pe.SOURCE, 'uf': 'PE'},
                                             {'id': 'br-source', 'uf': 'BR'},
                                             {'id': 'outside', 'uf': 'SP'}]}}
            reads = {pe.DELTA_PATH: b'proposal', pe.BINDING_PATH: b'binding', pe.DRAFT_PATH: b'hierarchy'}
            def read(root, path, digest, size, limit):
                expected = {pe.DELTA_PATH: pe.DELTA_SHA, pe.BINDING_PATH: pe.BINDING_SHA, pe.DRAFT_PATH: pe.DRAFT_SHA}
                self.assertEqual(digest, expected[path])
                return reads[path]
            with patch.object(pe, '_read_verified', side_effect=read), \
                 patch.object(pe, 'collect_verified_base', return_value=base) as collect, \
                 patch.object(pe, 'apply_position_delta', return_value=[updated]), \
                 patch.object(pe, 'combine_pe_ei', return_value={'draft': True}) as combine:
                self.assertEqual(pe.prepare_pinned_pe_parts(Path(directory)), {'draft': True})
            self.assertEqual(collect.call_args.kwargs, {'target_source': pe.SOURCE, 'target_uf': 'PE'})
            scope, proposal, binding, hierarchy, ids = combine.call_args.args
            self.assertEqual(scope['items'], [national, updated])
            self.assertEqual(scope['base_target_items'], [target])
            self.assertEqual(scope['relations'], [relation])
            self.assertEqual([s['id'] for s in scope['sources']], [pe.SOURCE, 'br-source'])
            self.assertEqual((proposal, binding, hierarchy), (b'proposal', b'binding', b'hierarchy'))
            self.assertEqual(ids, {'pe1', 'br1', 'outside'})

    def test_fails_before_collection_on_untrusted_input(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(pe, '_read_verified', side_effect=ValueError('bad pin')), \
             patch.object(pe, 'collect_verified_base') as collect:
            with self.assertRaisesRegex(ValueError, 'bad pin'):
                pe.prepare_pinned_pe_parts(Path(directory))
            collect.assert_not_called()


if __name__ == '__main__':
    unittest.main()
