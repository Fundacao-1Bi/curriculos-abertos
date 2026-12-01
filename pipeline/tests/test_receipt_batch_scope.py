import copy
import unittest

from receipt_batch_scope import combine_receipt_scopes


def scope(target, digest):
    br = {'id': 'br-source', 'uf': 'BR'}
    local = {'id': target, 'uf': target.upper()}
    national_item = {'id': 'br-item', 'source_id': 'br-source', 'text': 'National'}
    item = {'id': target + '-item', 'source_id': target, 'text': 'Local'}
    relation = {'id': target + '-relation', 'members': [
        {'item_id': item['id'], 'role': 'source', 'scope': 'local'},
        {'item_id': 'br-item', 'role': 'target', 'scope': 'national'}]}
    return {'artifact_sha256': digest * 64, 'metadata': {
        'publication_kind': 'source_update_receipt', 'base_publication': 'base',
        'base_publication_sha256': 'b' * 64, 'base_artifact_sha256': 'c' * 64,
        'target_source_ids': [target], 'context_source_ids': ['br-source'],
        'sources': [br, local]}, 'items': [national_item, item], 'relations': [relation]}


class BatchScopeTest(unittest.TestCase):
    def setUp(self):
        self.a, self.b = scope('aa', 'a'), scope('bb', 'd')

    def test_union_is_deterministic_and_independent_of_input_mutation(self):
        result = combine_receipt_scopes([self.a, self.b])
        self.assertEqual(result, combine_receipt_scopes([self.b, self.a]))
        self.assertEqual(result['target_source_ids'], ['aa', 'bb'])
        self.assertEqual([x['id'] for x in result['items']], ['br-item', 'aa-item', 'bb-item'])
        self.assertEqual(len(result['relations']), 2)
        self.a['items'][0]['text'] = 'changed'
        self.assertEqual(result['items'][0]['text'], 'National')

    def test_refuses_base_context_and_target_conflicts(self):
        for mutation in ('base', 'source', 'item', 'target'):
            bad = copy.deepcopy(self.b)
            if mutation == 'base': bad['metadata']['base_artifact_sha256'] = 'e' * 64
            if mutation == 'source': bad['metadata']['sources'][0]['uf'] = 'AA'
            if mutation == 'item': bad['items'][0]['text'] = 'different'
            if mutation == 'target': bad = copy.deepcopy(self.a); bad['artifact_sha256'] = 'e' * 64
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                combine_receipt_scopes([self.a, bad])

    def test_refuses_collisions_and_unresolvable_relations(self):
        for mutation in ('local-id', 'outside-member', 'context-only', 'relation-collision'):
            bad = copy.deepcopy(self.b)
            if mutation == 'local-id': bad['items'][1]['id'] = 'aa-item'
            if mutation == 'outside-member': bad['relations'][0]['members'][0]['item_id'] = 'aa-item'
            if mutation == 'context-only': bad['relations'][0]['members'] = [bad['relations'][0]['members'][1]]
            if mutation == 'relation-collision': bad['relations'][0]['id'] = 'aa-relation'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                combine_receipt_scopes([self.a, bad])

    def test_refuses_duplicate_artifact_or_empty_scope(self):
        bad = copy.deepcopy(self.b); bad['artifact_sha256'] = self.a['artifact_sha256']
        with self.assertRaises(ValueError): combine_receipt_scopes([self.a, bad])
        with self.assertRaises(ValueError): combine_receipt_scopes([])


if __name__ == '__main__': unittest.main()
