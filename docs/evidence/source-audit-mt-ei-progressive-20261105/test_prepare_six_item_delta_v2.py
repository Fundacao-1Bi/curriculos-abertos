import importlib.util,json,sys,unittest
from pathlib import Path
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
spec=importlib.util.spec_from_file_location('mt_draft_v2',HERE/'prepare_six_item_delta_v2.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class DraftTest(unittest.TestCase):
 def test_reproduces_exact_draft_with_literal_headers_and_relations(self):
  actual=module.run();expected=json.loads((HERE/'page43-six-items-draft-v2.json').read_bytes())
  self.assertEqual(actual,expected)
  self.assertEqual(len(actual['national_references']),6)
  self.assertTrue(all(r['relation_type']=='referencia_nacional' and r['origin']=='declaracao_fonte' and len(r['members'])==2 for r in actual['national_references']))
  self.assertTrue(all(i['positions'][0]['position_origin']=='explicit_printed_table_header' for i in actual['additions']))
 def test_refuses_changed_header_or_inventory_pin(self):
  with patch.object(module,'AGE',{'02':('Faixa adulterada',[241,225,385,246]),'03':module.AGE['03']}):
   with self.assertRaisesRegex(ValueError,'printed header mismatch'):module.run()
  with patch.object(module,'INVENTORY_SHA','0'*64):
   with self.assertRaisesRegex(ValueError,'pin mismatch'):module.run()

if __name__=='__main__':unittest.main()
