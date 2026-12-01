import copy
import importlib.util
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[1] / 'docs/evidence/source-audit-pr/progressive-ei-20261105/check_census_positions.py'
spec = importlib.util.spec_from_file_location('pr_ei_position_binding', PATH)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class TestCensusPositionBinding(unittest.TestCase):
    def setUp(self):
        self.row = {'id': 'one', 'page': 70, 'locator': 'loc', 'field': 'O EU, O OUTRO E O NÓS',
                    'header': 'ORGANIZADOR CURRICULAR – BEBÊS (ZERO A 1 ANO)'}
        self.item = {'id':'one', 'source_id':m.SOURCE, 'artifact_sha256':m.PDF_SHA, 'page':70, 'locator':'loc',
                     'positions':[{'stage':'EI', 'component':'O eu, o outro e o nós', 'age_group':'BEBÊS (ZERO A 1 ANO)'}],
                     'evidence':[{'source_id':m.SOURCE, 'page':70, 'locator':'loc', 'section':self.row['header']}]}
    def test_matching_binding(self):
        self.assertEqual(m.check_row(self.row, self.item), [])
    def test_mismatched_position_and_source(self):
        for key, value, reason in [('stage','EF','stage_field_or_age_label'), ('component','Arte','stage_field_or_age_label'),
                                   ('age_group','5 anos','stage_field_or_age_label')]:
            altered=copy.deepcopy(self.item); altered['positions'][0][key]=value
            self.assertIn(reason, m.check_row(self.row,altered))
        altered=copy.deepcopy(self.item); altered['artifact_sha256']='wrong'
        self.assertIn('source_or_artifact',m.check_row(self.row,altered))
    def test_mismatched_locator_page_and_evidence(self):
        for target, field, value, reason in [('root','page',71,'page_or_locator'), ('root','locator','other','page_or_locator'),
                                             ('evidence','page',71,'evidence_binding'), ('evidence','section','other','evidence_binding')]:
            altered=copy.deepcopy(self.item)
            (altered if target=='root' else altered['evidence'][0])[field]=value
            self.assertIn(reason,m.check_row(self.row,altered))
        self.assertEqual(m.check_row(self.row,None),['missing_id'])
    def test_unexpected_cardinality_fails(self):
        altered=copy.deepcopy(self.item); altered['positions'].append(copy.deepcopy(altered['positions'][0]))
        self.assertIn('position_cardinality',m.check_row(self.row,altered))
        altered=copy.deepcopy(self.item); altered['evidence']=[]
        self.assertIn('evidence_cardinality',m.check_row(self.row,altered))

if __name__=='__main__': unittest.main()
