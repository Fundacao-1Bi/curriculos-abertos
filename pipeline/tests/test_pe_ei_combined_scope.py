import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import pe_ei_combined_scope as module
from pe_ei_position_update import canonical, sha


class CombinedPeScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (Path(__file__).resolve().parents[2] / 'docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/missing-hierarchy-delta-draft-v2-20261105.json').read_bytes()
        assert sha(cls.raw) == module.DRAFT_SHA

    def scope(self):
        base = [{'id': f'pe-{n}', 'source_id': module.SOURCE, 'uf': 'PE'} for n in range(187)]
        context = {'id': 'br-1', 'source_id': 'br-source', 'uf': 'BR'}
        return {'base_manifest_sha256': module.BASE_SHA, 'base_target_items': copy.deepcopy(base),
                'items': [context] + copy.deepcopy(base), 'relations': [{'id': 'r1', 'members': [{'item_id': 'br-1'}, {'item_id': 'pe-1'}]}],
                'target_source_ids': [module.SOURCE], 'context_source_ids': ['br-source'],
                'sources': [{'id': module.SOURCE, 'sha256': module.PDF_SHA, 'uf': 'PE'}, {'id': 'br-source', 'uf': 'BR'}]}

    def invoke(self, scope=None, raw=None, global_ids=None):
        scope = scope if scope is not None else self.scope()
        global_ids = global_ids if global_ids is not None else {i['id'] for i in scope['items']}
        with patch.object(module, 'BINDING_SHA', sha(b'{}')), \
             patch.object(module, 'apply_position_delta', side_effect=lambda items, *a, **kw: copy.deepcopy(items)), \
             patch.object(module, 'bind_drafts', return_value=[{'item_id': f'draft-{i}'} for i in range(14)]):
            return module.combine_pe_ei(scope, b'delta', b'{}', self.raw if raw is None else raw, global_ids)

    def test_preserves_scope_relations_and_adds_unaccepted_samples(self):
        original = self.scope(); snapshot = copy.deepcopy(original)
        result = self.invoke(original)
        self.assertEqual(original, snapshot)
        self.assertEqual(result['items'][:188], original['items'])
        self.assertEqual(len(result['items']), 248)
        self.assertEqual(result['relations'], original['relations'])
        self.assertEqual(len(result['sample_drafts']), 15)
        self.assertEqual(result['sample_drafts'][-1]['item_id'], module.SAMPLE_ID)
        self.assertEqual(result['sample_drafts'][-1]['status'], 'draft_unaccepted_requires_documentary_gate')
        result['relations'][0]['members'][0]['item_id'] = 'changed'
        self.assertEqual(original, snapshot)

    def test_rejects_foreign_collision_and_incomplete_inventory(self):
        ids = {i['id'] for i in self.scope()['items']}
        with self.assertRaisesRegex(ValueError, 'colliding'):
            self.invoke(global_ids=ids | {module.SAMPLE_ID})
        with self.assertRaisesRegex(ValueError, 'global inventory'):
            self.invoke(global_ids={'br-1'})

    def test_rejects_scope_change_or_missing_target(self):
        scope = self.scope(); scope['items'][3]['changed'] = True
        with self.assertRaisesRegex(ValueError, 'differs'):
            self.invoke(scope)
        scope = self.scope(); scope['base_target_items'].pop()
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            self.invoke(scope)

    def test_rejects_changed_parent_even_if_draft_hash_is_recomputed(self):
        draft = json.loads(self.raw); row = next(r for r in draft['items'] if r['postimage']['kind'] == 'objetivo_aprendizagem')
        row['postimage']['parent_id'] = 'missing'; row['postimage_sha256'] = sha(canonical(row['postimage']))
        raw = canonical(draft)
        with patch.object(module, 'DRAFT_SHA', sha(raw)):
            with self.assertRaisesRegex(ValueError, 'parent mismatch'):
                self.invoke(raw=raw)

    def test_rejects_untrusted_draft_and_wrong_source(self):
        with self.assertRaisesRegex(ValueError, 'untrusted'):
            self.invoke(raw=self.raw + b' ')
        scope = self.scope(); scope['sources'][0]['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'source mismatch'):
            self.invoke(scope)

    def test_rejects_untrusted_sample_binding(self):
        with self.assertRaisesRegex(ValueError, 'untrusted sample binding'):
            module.combine_pe_ei(self.scope(), b'delta', b'{"samples":[]}', self.raw, set())

    def test_rejects_dangling_relation_and_non_national_context(self):
        scope = self.scope(); scope['relations'][0]['members'][0]['item_id'] = 'nonexistent'
        with self.assertRaisesRegex(ValueError, 'relation members'):
            self.invoke(scope)
        scope = self.scope(); scope['items'][0]['uf'] = 'XX'
        with self.assertRaisesRegex(ValueError, 'scoped source'):
            self.invoke(scope)


if __name__ == '__main__':
    unittest.main()
