import copy
import importlib.util
import json
import unittest

from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('al_context_schema', HERE / 'prepare-p83-schema-blocks.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class ContextDeltaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = module.load()
        cls.proposal = json.loads(module.PROPOSAL.read_bytes())
        cls.schema = json.loads(module.SCHEMA.read_bytes())
        cls.objectives = {}
        for entry in cls.result['new_context_items']:
            item = entry['postimage']
            cls.objectives[item['context_for_item_id']] = {
                'id': item['context_for_item_id'], 'source_id': module.SOURCE, 'uf': 'AL',
                'kind': 'objetivo_aprendizagem', 'code': item['context_for_code'],
                'curriculum_id': item['curriculum_id'], 'positions': item['positions']}

    def test_produces_three_pending_contexts_not_learnings(self):
        self.assertEqual(len(self.result['new_context_items']), 3)
        # Binding and postimage bytes must still match the reviewed, immutable draft.
        reviewed = json.loads((HERE / 'p83-schema-context-delta-draft-v2-20261105.json').read_bytes())
        self.assertEqual(self.result, reviewed)
        for entry in self.result['new_context_items']:
            item = entry['postimage']
            self.assertEqual(item['kind'], 'secao_normativa')
            self.assertEqual(item['technical_validation_status'], 'pending_literal_and_documentary_verification')
            self.assertIsNone(item['parent_id'])
            self.assertEqual(item['evidence'][0]['page'], 83)

    def test_rejects_text_or_objective_tampering(self):
        altered = copy.deepcopy(self.proposal)
        altered['blocks'][0]['text'] += '!'
        with self.assertRaises(ValueError):
            module.build(altered, self.objectives, set(), self.schema)
        altered = copy.deepcopy(self.proposal)
        altered['blocks'][1]['objective_id'] = altered['blocks'][0]['objective_id']
        with self.assertRaises(ValueError):
            module.build(altered, self.objectives, set(), self.schema)
        objectives = copy.deepcopy(self.objectives)
        objectives[module.OBJECTIVES[0]]['id'] = module.OBJECTIVES[1]
        with self.assertRaises(ValueError):
            module.build(self.proposal, objectives, set(), self.schema)

    def test_rejects_collision_in_inspected_inventory(self):
        with self.assertRaises(ValueError):
            module.build(self.proposal, self.objectives, {self.result['new_context_items'][0]['id']}, self.schema)

if __name__ == '__main__':
    unittest.main()
