import copy
import importlib.util
import json
import unittest
from pathlib import Path

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('mt_six_draft',HERE/'prepare_six_item_delta.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class DraftTest(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.mb=module.MANIFEST.read_bytes();manifest=json.loads(cls.mb)
  parts={Path(p['path']).name:p for p in manifest['parts'] if p['kind']=='items'}
  cls.mt=module.read_part(parts['items-00031.jsonl.gz'])
  cls.br=module.read_part(parts['items-00008.jsonl.gz'])+module.read_part(parts['items-00009.jsonl.gz'])
  cls.pb=(HERE/'page43-six-proposal.json').read_bytes()
 def test_six_and_national_links(self):
  draft=module.prepare(self.mb,self.pb,self.mt,self.br)
  self.assertEqual(len(draft['additions']),6)
  self.assertEqual(len(draft['proposed_national_references']),6)
  self.assertTrue(all(i['parent_id'] is None for i in draft['additions']))
  self.assertEqual(len({i['id'] for i in draft['additions']}),6)
 def test_wrong_pins_or_national_item_rejected(self):
  with self.assertRaises(ValueError): module.prepare(self.mb,self.pb+b' ',self.mt,self.br)
  br=copy.deepcopy(self.br)
  item=next(i for i in br if i.get('source_id')=='br-bncc-2018' and i.get('code')=='EI02TS01')
  item['text']+='!'
  with self.assertRaises(ValueError): module.prepare(self.mb,self.pb,self.mt,br)
 def test_collision_rejected(self):
  draft=module.prepare(self.mb,self.pb,self.mt,self.br)
  mt=copy.deepcopy(self.mt);mt.append({'id':draft['additions'][0]['id'],'source_id':'unrelated'})
  with self.assertRaises(ValueError): module.prepare(self.mb,self.pb,mt,self.br)

if __name__=='__main__': unittest.main()
