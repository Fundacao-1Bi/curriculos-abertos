import copy
import importlib.util
import unittest
from pathlib import Path

path = Path(__file__).with_name('prepare-p86-editorial-risk.py')
spec = importlib.util.spec_from_file_location('al_p86_risk', path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class AnnotationTest(unittest.TestCase):
    def setUp(self):
        self.before = {'id': m.ITEM, 'source_id':'al-recal-ei-2019', 'code':'EI02EO04',
            'editorial_note':None, 'source_context':{'source_column_index':2},
            'evidence':[{'page':86}], 'text':'Comunicar- se com os colegas e os adultos, buscando compreendê- los e fazendo-se compreender.',
            'positions':[{'age_group':'Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)', 'position_origin':'documented_source_code_rule', 'position_rule_id':'al-ei-national-code-convention', 'position_note':'original', 'position_evidence':{'page':80}}], 'other':'preserve'}

    def test_only_risk_fields_change_and_input_stays_intact(self):
        before = copy.deepcopy(self.before)
        result = m.make_postimage(self.before)
        self.assertEqual(self.before, before)
        self.assertEqual(result.pop('editorial_note'), m.NOTE)
        before.pop('editorial_note')
        self.assertIsNone(result['positions'][0]['age_group'])
        self.assertEqual(result['positions'][0]['position_origin'], 'unresolved_documentary_conflict')
        self.assertIn('terceira coluna', result['positions'][0]['position_note'])
        for field in ('age_group', 'position_origin', 'position_note'):
            result['positions'][0][field] = before['positions'][0][field]
        self.assertEqual(result, before)

    def test_rejects_incompatible_identity_column_code_or_previous_note(self):
        for key, value in [('id','other'), ('code','EI03EO04'), ('editorial_note','existing')]:
            bad = copy.deepcopy(self.before); bad[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError): m.make_postimage(bad)
        bad = copy.deepcopy(self.before); bad['source_context']['source_column_index'] = 1
        with self.assertRaises(ValueError): m.make_postimage(bad)
        bad = copy.deepcopy(self.before); bad['evidence'][0]['page'] = 85
        with self.assertRaises(ValueError): m.make_postimage(bad)
        bad = copy.deepcopy(self.before); bad['positions'][0]['age_group'] = None
        with self.assertRaises(ValueError): m.make_postimage(bad)

if __name__ == '__main__': unittest.main()
