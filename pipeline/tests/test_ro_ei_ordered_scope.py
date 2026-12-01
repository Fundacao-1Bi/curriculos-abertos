import copy
import json
import unittest
from unittest.mock import patch

import ro_ei_ordered_scope as m


class RoEiOrderedScopeTest(unittest.TestCase):
    def setUp(self):
        self.position = [{'stage': 'EI', 'age_group': 'age', 'component': 'field'}]
        def record(key, order):
            return {'key': key, 'source_id': m.SOURCE, 'kind': 'objetivo_aprendizagem', 'text': key,
                    'code': key, 'source_order': order, 'positions': copy.deepcopy(self.position),
                    'locator': key, 'parent_key': 'parent', 'page': 65,
                    'evidence': [{'source_id': m.SOURCE, 'page': 65, 'locator': key, 'excerpt': key}]}
        keys = list(m.MOVED) + [m.FOOTER, m.HEADING, 'parent']
        keys += [f'filler-{i}' for i in range(773-len(keys))]
        records = [record(key, n) for n, key in enumerate(keys)]
        parent = next(r for r in records if r['key'] == 'parent')
        parent['kind'] = 'grupo_etario'; parent['parent_key'] = None
        self.before = {'source_id': m.SOURCE, 'items': records}
        self.after = copy.deepcopy(self.before)
        bykey = {r['key']: r for r in self.after['items']}
        for key, _, new_order in m.MOVES[:-1]: bykey[key]['source_order'] = new_order
        for key in (m.FOOTER, m.HEADING):
            bykey[key]['text'] += ' corrected'; bykey[key]['evidence'][0]['excerpt'] += ' corrected'
        new = record(m.NEW_KEY, 81.8)
        new.update({'code': 'RO.EI02O07.3', 'text': 'new objective', 'actor_id': 'test',
                    'extraction_method': 'test', 'technical_validation_status': 'test', 'source_context': {}})
        self.after['items'].append(new)
        self.raw = json.dumps({'result_adapter_canonical_sha256': m.canonical(self.after)}).encode()
        self.scope = {'base_manifest_sha256': m.BASE, 'target_source_ids': [m.SOURCE], 'context_source_ids': ['br'],
                      'sources': [{'id': m.SOURCE, 'uf': 'RO', 'sha256': m.PDF_SHA}, {'id': 'br', 'uf': 'BR'}],
                      'items': [], 'relations': [], 'samples': []}
        for r in records:
            self.scope['items'].append({'id': f'ca:{m.SOURCE}:section:{r["key"]}', 'source_id': m.SOURCE, 'uf': 'RO',
                'text': r['text'], 'normalized_text': m.normalize(r['text']), 'code': r['code'], 'kind': r['kind'],
                'positions': copy.deepcopy(r['positions']), 'source_order': r['source_order'],
                'evidence': copy.deepcopy(r['evidence']),
                'parent_id': f'ca:{m.SOURCE}:section:{r["parent_key"]}' if r['parent_key'] else None,
                'review_events': [{'actor_type': 'automated', 'actor_id': 'original'}]})
        self.ids = {row['id'] for row in self.scope['items']}

    def run_scope(self, scope=None, ids=None, after=None, raw=None):
        with patch.object(m, 'ADAPTER_CANON', m.canonical(self.before)), patch.object(m, 'RESULT_SHA', m._sha(self.raw)), \
             patch.object(m, 'make_item', return_value={'review_events': [], 'normalized_text': 'new objective'}):
            return m.prepare_ro_ei(scope or self.scope, self.before, after or self.after, raw or self.raw,
                                   self.ids if ids is None else ids)

    def test_adds_reviewed_item_and_preserves_input(self):
        original = copy.deepcopy(self.scope)
        result = self.run_scope()
        self.assertEqual(self.scope, original)
        self.assertEqual(len(result['scope']['items']), 774)
        self.assertEqual(result['scope']['items'][-1]['id'], m.NEW)
        footer = next(i for i in result['scope']['items'] if i['id'].endswith(m.FOOTER))
        self.assertEqual(footer['normalized_text'], m.normalize(footer['text']))
        self.assertEqual(footer['review_events'][0]['actor_id'], 'original')
        self.assertEqual(footer['review_events'][-1]['result'], 'draft_pending_successor_review')

    def test_rejects_changed_preimage_and_collision(self):
        altered = copy.deepcopy(self.scope); altered['items'][0]['text'] = 'tampered'
        with self.assertRaises(ValueError): self.run_scope(scope=altered)
        with self.assertRaises(ValueError): self.run_scope(ids=self.ids | {m.NEW})
        with self.assertRaises(ValueError): self.run_scope(raw=b'{}')

    def test_rejects_ambiguous_relation_and_bad_parent(self):
        altered = copy.deepcopy(self.scope)
        altered['relations'] = [{'id': 'r', 'members': [{'item_id': f'ca:{m.SOURCE}:section:{m.FOOTER}'}]}]
        with self.assertRaises(ValueError): self.run_scope(scope=altered)
        altered = copy.deepcopy(self.scope)
        next(i for i in altered['items'] if i['id'].endswith(':parent'))['kind'] = 'wrong'
        with self.assertRaises(ValueError): self.run_scope(scope=altered)

    def test_invalidates_changed_samples_without_dropping_others(self):
        altered = copy.deepcopy(self.scope)
        affected = f'ca:{m.SOURCE}:section:{m.FOOTER}'
        other = altered['items'][-1]['id']
        altered['samples'] = [{'item_id': affected, 'source_id': m.SOURCE}, {'item_id': other, 'source_id': m.SOURCE}]
        result = self.run_scope(scope=altered)
        self.assertEqual(result['invalidated_samples'], [altered['samples'][0]])
        self.assertEqual(result['scope']['samples'], [altered['samples'][1]])
        self.assertEqual(len(altered['samples']), 2)
        altered['samples'][0]['source_id'] = 'br'
        with self.assertRaises(ValueError): self.run_scope(scope=altered)
        altered.pop('samples')
        with self.assertRaises(ValueError): self.run_scope(scope=altered)


if __name__ == '__main__': unittest.main()
