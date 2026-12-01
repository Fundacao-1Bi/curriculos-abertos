import copy
import importlib.util
import json
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('al_p83_context_blocks', HERE / 'prepare-p83-context-blocks.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class ContextBlocksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proposal = module.load()
        cls.context = json.loads(module.CONTEXT.read_bytes())
        cls.migration = json.loads(module.MIGRATION.read_bytes())
        cls.objectives = {item_id: {'id': item_id, 'source_id': 'al-recal-ei-2019', 'uf': 'AL',
                                  'code': code, 'kind': 'objetivo_aprendizagem',
                                  'evidence': [{'page': 83}]}
                          for _, code, item_id, _ in module.OBJECTIVES}
        cls.texts = [c['text'] for c in cls.context['columns']]

    def test_proposal_matches_three_cells(self):
        self.assertEqual([b['visible_paragraphs'] for b in self.proposal['blocks']], [4, 3, 3])
        self.assertEqual([b['objective_code'] for b in self.proposal['blocks']], ['EI01EO01', 'EI02EO01', 'EI03EO01'])
        self.assertEqual(self.proposal['status'], 'draft_not_ingestible')

    def test_rejects_cross_column_and_tampered_text(self):
        objectives = copy.deepcopy(self.objectives)
        objectives[module.OBJECTIVES[0][2]]['code'] = 'EI02EO01'
        with self.assertRaises(ValueError):
            module.propose(self.context, self.migration, objectives, self.texts)
        texts = self.texts.copy()
        texts[1] += ' conteúdo forjado'
        with self.assertRaises(ValueError):
            module.propose(self.context, self.migration, self.objectives, texts)

    def test_rejects_wrong_provenance(self):
        migration = copy.deepcopy(self.migration)
        migration['base_manifest_sha256'] = '0' * 64
        with self.assertRaises(ValueError):
            module.propose(self.context, migration, self.objectives, self.texts)

if __name__ == '__main__':
    unittest.main()
