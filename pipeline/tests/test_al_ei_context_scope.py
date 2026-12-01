import copy
import json
import unittest
from unittest.mock import patch

from pipeline import al_ei_context_scope as m


class ContextScopeTest(unittest.TestCase):
    def setUp(self):
        self.items = [
            {'id': m.SECTION, 'source_id': m.SOURCE, 'uf': 'AL', 'kind': 'secao_normativa'},
            {'id': m.AGGREGATE, 'source_id': m.SOURCE, 'uf': 'AL', 'kind': 'objetivo_aprendizagem',
             'code': 'old', 'positions': [{'stage': 'EI', 'component': 'campo'}],
             'evidence': [{'source_id': m.SOURCE, 'page': 83}]},
        ]
        for index, item_id in enumerate(m.OBJECTIVES):
            self.items.append({'id': item_id, 'source_id': m.SOURCE, 'uf': 'AL',
                               'kind': 'objetivo_aprendizagem', 'curriculum_id': 'al',
                               'code': f'code-{index}', 'positions': [{'stage': 'EI', 'age_group': str(index)}]})
        self.items.append({'id': 'br-item', 'source_id': 'br', 'uf': 'BR', 'kind': 'objetivo_aprendizagem'})
        self.scope = {'base_manifest_sha256': m.BASE_SHA, 'target_source_ids': [m.SOURCE],
                      'context_source_ids': ['br'],
                      'sources': [{'id': m.SOURCE, 'sha256': m.PDF_SHA, 'uf': 'AL'}, {'id': 'br', 'uf': 'BR'}],
                      'items': self.items, 'relations': [{'id': 'rel', 'members': [
                          {'item_id': m.AGGREGATE}, {'item_id': 'br-item'}]}],
                      'samples': [{'item_id': m.AGGREGATE, 'source_id': m.SOURCE, 'status': 'historical',
                                   'uf': 'AL', 'code': 'old', 'stage': 'EI', 'component': 'campo', 'page': 83,
                                   'artifact_sha256': m.PDF_SHA}]}
        self.changes = []
        for index, target in enumerate(self.items[2:5]):
            text = f'Contexto {index}'
            item = {'id': f'context-{index}', 'source_id': m.SOURCE, 'uf': 'AL', 'curriculum_id': 'al',
                    'kind': 'secao_normativa', 'parent_id': None, 'positions': copy.deepcopy(target['positions']),
                    'context_for_item_id': target['id'], 'context_for_code': target['code'],
                    'preserved_section_id': m.SECTION, 'aggregate_preimage_id': m.AGGREGATE,
                    'text': text, 'evidence': [{'source_id': m.SOURCE, 'page': 83, 'excerpt': text}]}
            self.changes.append({'id': item['id'], 'objective_sha256': m._sha(m._canonical(target)),
                                 'postimage_sha256': m._sha(m._canonical(item)), 'postimage': item})
        self.draft = {'schema': 'al-ei-p83-schema-context-delta-v1', 'status': 'draft_not_ingestible',
                      'base_manifest_sha256': m.BASE_SHA, 'preserve_ids': [m.SECTION, m.AGGREGATE, *m.OBJECTIVES],
                      'new_context_items': self.changes}

    def apply(self, draft=None, scope=None, ids=None):
        raw = json.dumps(draft or self.draft, ensure_ascii=False).encode()
        with patch.object(m, 'DRAFT_SHA', m._sha(raw)), \
             patch.object(m, 'SECTION_SHA', m._sha(m._canonical(self.items[0]))), \
             patch.object(m, 'AGGREGATE_SHA', m._sha(m._canonical(self.items[1]))):
            return m.prepare_al_ei_context(scope or self.scope, raw, ids if ids is not None else {i['id'] for i in self.items})

    def test_preserves_originals_and_explicit_proposals(self):
        before = copy.deepcopy(self.scope)
        result = self.apply()
        self.assertEqual(self.scope, before)
        self.assertEqual(result['scope']['items'][:len(self.items)], before['items'])
        self.assertEqual(result['scope']['relations'], before['relations'])
        self.assertEqual(result['scope']['samples'], before['samples'])
        self.assertEqual([x['context_for_item_id'] for x in result['scope']['items'][-3:]], list(m.OBJECTIVES))
        result['scope']['samples'][0]['status'] = 'changed'
        self.assertEqual(self.scope, before)

    def test_rejects_wrong_target_even_with_rehashed_postimage(self):
        bad = copy.deepcopy(self.draft)
        change = bad['new_context_items'][0]
        change['postimage']['context_for_item_id'] = m.OBJECTIVES[1]
        change['postimage_sha256'] = m._sha(m._canonical(change['postimage']))
        with self.assertRaises(ValueError): self.apply(draft=bad)

    def test_rejects_collision_missing_aggregate_or_relation_member(self):
        with self.assertRaises(ValueError): self.apply(ids={i['id'] for i in self.items} | {'context-0'})
        missing = copy.deepcopy(self.scope); missing['items'] = [i for i in missing['items'] if i['id'] != m.AGGREGATE]
        with self.assertRaises(ValueError): self.apply(scope=missing)
        dangling = copy.deepcopy(self.scope); dangling['relations'][0]['members'][1]['item_id'] = 'missing'
        with self.assertRaises(ValueError): self.apply(scope=dangling)

    def test_rejects_untrusted_draft_and_opaque_verification(self):
        with self.assertRaises(ValueError): m.prepare_al_ei_context(self.scope, b'{}', {i['id'] for i in self.items})
        opaque = copy.deepcopy(self.scope); opaque['verification'] = {'samples': []}
        with self.assertRaises(ValueError): self.apply(scope=opaque)

    def test_rejects_forged_preserved_preimages(self):
        for index in (0, 1):
            bad = copy.deepcopy(self.scope)
            bad['items'][index]['text'] = 'forged'
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, 'preimage'):
                self.apply(scope=bad)

    def test_rejects_sample_with_missing_or_mismatched_binding(self):
        for field, value in [('item_id', 'missing'), ('source_id', 'missing'), ('page', 99),
                             ('code', 'wrong'), ('stage', 'EM'), ('artifact_sha256', 'wrong'),
                             ('text_sha256', '0' * 64)]:
            bad = copy.deepcopy(self.scope)
            bad['samples'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.apply(scope=bad)


if __name__ == '__main__':
    unittest.main()
