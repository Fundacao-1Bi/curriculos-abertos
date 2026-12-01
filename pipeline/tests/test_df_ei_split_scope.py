import copy
import json
import unittest
from unittest.mock import patch

import df_ei_split_scope as m


class DfEiSplitScopeTest(unittest.TestCase):
    def setUp(self):
        self.source = {'id': m.SOURCE, 'sha256': m.PDF_SHA, 'uf': 'DF'}
        self.parent = {'id': 'parent', 'source_id': m.SOURCE, 'uf': 'DF', 'kind': 'grupo_etario',
                       'positions': [{'stage': 'EI', 'age_group': 'small', 'component': 'field'}]}
        self.old = {'id': m.OLD, 'source_id': m.SOURCE, 'uf': 'DF', 'kind': 'objetivo_aprendizagem',
                    'parent_id': 'parent', 'positions': [{'stage': 'EI', 'age_group': 'small', 'component': 'field'}], 'text': 'first second'}
        self.br = {'id': 'br', 'source_id': 'bncc', 'uf': 'BR'}
        self.other = {'id': 'other', 'source_id': m.SOURCE, 'uf': 'DF'}
        self.rel = {'id': 'rel', 'members': [{'item_id': 'br'}, {'item_id': 'other'}], 'evidence': []}
        self.scope = {'base_manifest_sha256': m.BASE_SHA, 'sources': [self.source, {'id': 'bncc', 'uf': 'BR'}],
                      'target_source_ids': [m.SOURCE], 'context_source_ids': ['bncc'],
                      'items': [self.parent, self.old, self.other, self.br], 'relations': [self.rel],
                      'samples': [{'source_id': m.SOURCE, 'item_id': m.OLD, 'page': 100},
                                  {'source_id': m.SOURCE, 'item_id': 'other', 'page': 99}]}
        self.ids = {i['id'] for i in self.scope['items']}
        self.post = [dict(self.old, id=item_id, text=text, evidence=[{'page': 100, 'excerpt': text}])
                     for item_id, text in [(m.OLD, 'first'), (m.NEW, 'second')]]
        self.draft = {'kind': 'source-level-split-draft-not-receipt', 'source_id': m.SOURCE,
                      'base_manifest_sha256': m.BASE_SHA, 'source_pdf_sha256': m.PDF_SHA,
                      'preimage_id': m.OLD, 'preimage_sha256': m.sha(m.canonical(self.old)),
                      'postimages': self.post, 'postimage_sha256': [m.sha(m.canonical(p)) for p in self.post]}
        samples = [{'item_id': p['id'], 'source_id': m.SOURCE, 'status': 'draft_pending_successor_and_review',
                    'text_sha256': m.sha(p['text'].encode()), 'positions': p['positions'], 'evidence': p['evidence'][0]}
                   for p in self.post]
        self.binding = {'source_id': m.SOURCE, 'source_sha256': m.PDF_SHA, 'manifest_sha256': m.BASE_SHA,
                        'samples': [{'item_id': m.OLD}] + [{'item_id': f'sample-{i}'} for i in range(44)]}
        self.plan = {'kind': 'sample-reanchoring-plan-not-receipt', 'source_id': m.SOURCE,
                     'base_manifest_sha256': m.BASE_SHA, 'source_pdf_sha256': m.PDF_SHA,
                     'status': 'draft_not_accepted', 'replacement_for_historical_selection': samples[0],
                     'additional_cell_sample': samples[1], 'invalidated_sample': {'item_id': m.OLD},
                     'retained_other_sample_count': 44,
                     'retained_other_samples_sha256': m.sha(m.canonical(self.binding['samples'][1:]))}

    def run_prepare(self, scope=None, ids=None, draft=None, plan=None, binding=None):
        d, p, b = m.canonical(draft or self.draft), m.canonical(plan or self.plan), m.canonical(binding or self.binding)
        with patch.object(m, 'DRAFT_SHA', m.sha(d)), patch.object(m, 'PLAN_SHA', m.sha(p)), patch.object(m, 'BINDING_SHA', m.sha(b)):
            return m.prepare_df_ei_split(scope or self.scope, d, p, b, ids if ids is not None else self.ids)

    def test_preserves_scope_and_invalidates_old_sample(self):
        before = copy.deepcopy(self.scope)
        result = self.run_prepare()
        self.assertEqual(self.scope, before)
        self.assertEqual(result['scope']['items'], [self.parent, *self.post, self.other, self.br])
        self.assertEqual(result['scope']['relations'], [self.rel])
        self.assertEqual(result['invalidated_review_draft']['item_id'], m.OLD)
        self.assertEqual(result['invalidated_active_samples'], [before['samples'][0]])
        self.assertEqual(result['scope']['samples'], [before['samples'][1]])
        self.assertEqual(len(result['retained_review_drafts']), 44)
        result['scope']['relations'][0]['members'].clear()
        self.assertEqual(self.scope, before)

    def test_review_draft_invalidation_is_not_active_sample_invalidation(self):
        scope = copy.deepcopy(self.scope)
        scope['samples'] = [scope['samples'][1]]
        result = self.run_prepare(scope=scope)
        self.assertEqual(result['invalidated_active_samples'], [])
        self.assertEqual(result['scope']['samples'], scope['samples'])
        self.assertEqual(result['invalidated_review_draft']['item_id'], m.OLD)

    def test_rejects_collision_preimage_and_relation_reference(self):
        with self.assertRaises(ValueError): self.run_prepare(ids=self.ids | {m.NEW})
        changed = copy.deepcopy(self.scope); changed['items'][1]['text'] = 'changed'
        with self.assertRaises(ValueError): self.run_prepare(scope=changed)
        changed = copy.deepcopy(self.scope); changed['relations'][0]['evidence'] = [{'item_id': m.OLD}]
        with self.assertRaises(ValueError): self.run_prepare(scope=changed)

    def test_rejects_wrong_source_parent_and_sample(self):
        changed = copy.deepcopy(self.scope); changed['sources'][0]['sha256'] = 'b' * 64
        with self.assertRaises(ValueError): self.run_prepare(scope=changed)
        changed = copy.deepcopy(self.scope); changed['items'][0]['kind'] = 'outro'
        with self.assertRaises(ValueError): self.run_prepare(scope=changed)
        changed = copy.deepcopy(self.scope); changed['items'][0]['positions'][0]['age_group'] = 'other'
        with self.assertRaises(ValueError): self.run_prepare(scope=changed)
        bad = copy.deepcopy(self.plan); bad['additional_cell_sample']['text_sha256'] = 'c' * 64
        with self.assertRaises(ValueError): self.run_prepare(plan=bad)
        changed_binding = copy.deepcopy(self.binding); changed_binding['samples'][1]['item_id'] = 'altered'
        with self.assertRaises(ValueError): self.run_prepare(binding=changed_binding)
        changed = copy.deepcopy(self.scope); changed['samples'][1]['item_id'] = 'missing'
        with self.assertRaises(ValueError): self.run_prepare(scope=changed)
        changed = copy.deepcopy(self.scope); changed.pop('samples')
        with self.assertRaises(ValueError): self.run_prepare(scope=changed)
        changed = copy.deepcopy(self.scope); changed['verification'] = {'samples': []}
        with self.assertRaises(ValueError): self.run_prepare(scope=changed)

    def test_rejects_unpinned_documents(self):
        with self.assertRaises(ValueError): m.prepare_df_ei_split(self.scope, b'{}', b'{}', b'{}', self.ids)


if __name__ == '__main__': unittest.main()
