import copy, importlib.util, unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('verify_existing_cells',Path(__file__).with_name('verify_existing_cells.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class VerifyCellsTest(unittest.TestCase):
 def test_single_cell_and_tamper(self):
  a={'code':'EI01AA01','text':'Texto íntegro.','evidence':[{'source_id':m.SOURCE,'excerpt':'Texto íntegro.','page':3}]}
  self.assertEqual(m.check(a,['(EI01AA01) Texto íntegro.']),'single_page')
  for clips in [['(EI01AA02) Texto íntegro.'],['(EI01AA01) Texto'],['(EI01AA01) Texto íntegro. extra']]:
   with self.assertRaises(ValueError):m.check(a,clips)
 def test_cross_page_fails_closed(self):
  a={'code':'EI01AA01','text':'Continuação.','cross_page_continuation':True,'evidence':[{'source_id':m.SOURCE,'evidence_role':'code_locator','page':3},{'source_id':m.SOURCE,'excerpt':'Continuação.','page':4}]}
  self.assertEqual(m.check(a,['(EI01AA01)','Continuação.']),'cross_page')
  bad=copy.deepcopy(a);bad['evidence'][1]['page']=5
  with self.assertRaises(ValueError):m.check(bad,['(EI01AA01)','Continuação.'])
  with self.assertRaises(ValueError):m.check(a,['(EI01AA01)','Continuação truncada'])
  bad=copy.deepcopy(a);bad['evidence'][1]['source_id']='other'
  with self.assertRaises(ValueError):m.check(bad,['(EI01AA01)','Continuação.'])
if __name__=='__main__':unittest.main()
