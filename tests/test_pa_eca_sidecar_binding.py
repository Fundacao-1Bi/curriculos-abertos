import copy
import importlib.util
import unittest
from pathlib import Path

PATH=Path(__file__).resolve().parents[1]/'docs/evidence/source-audit-pa/eca-sidecar-binding-20261105.py'
spec=importlib.util.spec_from_file_location('pa_eca_binding',PATH)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class PaEcaBindingTest(unittest.TestCase):
 def setUp(self):
  self.item={'key':'a','source_id':m.SOURCE,'artifact_sha256':m.PINS[m.PDF], 'text':'Texto', 'kind':'habilidade','code':'X1', 'positions':[{'stage':'EF'}], 'source_context':{'axis':'A'}, 'locator':'pa:a','evidence':[{'source_id':m.SOURCE,'page':2,'locator':'fragment'}, {'source_id':m.SOURCE,'page':3,'locator':'continuation'}]}
  self.sidecar={'source_id':m.SOURCE,'artifact_sha256':m.PINS[m.PDF],'items':[self.item]}
  self.record={'id':f'ca:{m.SOURCE}:section:a','source_id':m.SOURCE,**{k:copy.deepcopy(self.item[k]) for k in ('text','kind','code','positions','source_context','evidence')}}
  self.record['evidence'][0]['locator']='pa:a'
 def test_positive_and_first_locator_mapping(self):
  self.assertEqual(m.bind(self.sidecar,[self.record])['matched'],1)
 def test_reject_mutated_values_and_evidence(self):
  for field,value in [('text','outro'),('code','X2'),('kind','objetivo'),('positions',[]),('source_context',{}),('parent_id','wrong')]:
   changed=copy.deepcopy(self.record);changed[field]=value
   with self.subTest(field=field),self.assertRaises(ValueError):m.bind(self.sidecar,[changed])
  changed=copy.deepcopy(self.record);changed['evidence'][1]['locator']='alterado'
  with self.assertRaises(ValueError):m.bind(self.sidecar,[changed])
 def test_reject_missing_and_duplicate(self):
  with self.assertRaises(ValueError):m.bind(self.sidecar,[])
  with self.assertRaises(ValueError):m.bind(self.sidecar,[self.record,self.record])
  sidecar=copy.deepcopy(self.sidecar);sidecar['items'].append(copy.deepcopy(sidecar['items'][0]))
  with self.assertRaises(ValueError):m.bind(sidecar,[self.record])
 def test_reject_absent_parent(self):
  s=copy.deepcopy(self.sidecar);r=copy.deepcopy(self.record);s['items'][0]['parent_key']='p';r['parent_id']=f'ca:{m.SOURCE}:section:p'
  with self.assertRaises(ValueError):m.bind(s,[r])

if __name__=='__main__':unittest.main()
