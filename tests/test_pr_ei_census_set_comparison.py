import importlib.util
from pathlib import Path
import unittest

PATH=Path(__file__).resolve().parents[1]/'docs/evidence/source-audit-pr/progressive-ei-20261105/check_census_ei_set.py'
spec=importlib.util.spec_from_file_location('pr_ei_set',PATH)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class TestEiSets(unittest.TestCase):
    def test_detects_omissions_in_both_directions(self):
        c={'expected_entries':[{'id':'a','header':'ORGANIZADOR CURRICULAR – X'}, {'id':'c','header':'ORGANIZADOR CURRICULAR – X'}]}
        a=[{'id':'a','positions':[{'stage':'EI'}]}, {'id':'b','positions':[{'stage':'EI'}]}, {'id':'d','positions':[{'stage':'EF'}]}]
        r=m.compare(c,a)
        self.assertEqual(r['census_only'],['c']);self.assertEqual(r['adapter_only'],['b'])
    def test_duplicate_rejected(self):
        c={'expected_entries':[{'id':'a','header':'ORGANIZADOR CURRICULAR'}, {'id':'a','header':'ORGANIZADOR CURRICULAR'}]}
        with self.assertRaisesRegex(ValueError,'duplicate'):m.compare(c,[])
        c={'expected_entries':[]};a=[{'id':'a','positions':[{'stage':'EI'}]}]*2
        with self.assertRaisesRegex(ValueError,'duplicate'):m.compare(c,a)
    def test_stage_is_checked(self):
        c={'expected_entries':[{'id':'a','header':'ORGANIZADOR CURRICULAR'}]}
        a=[{'id':'a','positions':[{'stage':'EF'}]}]
        self.assertEqual(m.compare(c,a)['census_only'],['a'])

if __name__=='__main__':unittest.main()
