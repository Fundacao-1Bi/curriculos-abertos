import copy
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
SCRIPT=ROOT/'docs/evidence/source-audit-pr/progressive-ei-20261105/review_sample_headings.py'
spec=importlib.util.spec_from_file_location('pr_heading_review_test',SCRIPT)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class PrSampleHeadingBindingTest(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.drafts=json.loads(module.DRAFT.read_text())['drafts']
  cls.items=json.loads(module.ADAPTER.read_text())
 def test_matching_real_items_and_negative_sample_changes(self):
  self.assertTrue(module.bind_drafts(self.drafts,self.items))
  for field,value in [('item_id','invented'),('page',1),('code','fabricated'),('text_sha256','0'*64)]:
   with self.subTest(field=field):
    draft=copy.deepcopy(self.drafts);draft[0][field]=value
    with self.assertRaises(ValueError):module.bind_drafts(draft,self.items)
  for field in ('positions','evidence'):
   with self.subTest(field=field):
    draft=copy.deepcopy(self.drafts);draft[0][field]=[]
    with self.assertRaises(ValueError):module.bind_drafts(draft,self.items)
 def test_pin_rejects_changed_draft_before_pdf_review(self):
  actual=module.sha
  with patch.object(module,'sha',side_effect=lambda path:'0'*64 if path==module.DRAFT else actual(path)):
   with self.assertRaisesRegex(ValueError,'draft hash'):module.review()
 def test_pin_rejects_changed_adapter_before_pdf_review(self):
  actual=module.sha
  with patch.object(module,'sha',side_effect=lambda path:'0'*64 if path==module.ADAPTER else actual(path)):
   with self.assertRaisesRegex(ValueError,'adapter hash'):module.review()

if __name__=='__main__':unittest.main()
