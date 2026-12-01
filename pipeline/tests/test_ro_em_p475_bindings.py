import importlib.util
import io
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / 'docs/evidence/source-audit-ro/progressive-em-20261105/verify_p475_bindings.py'
spec = importlib.util.spec_from_file_location('ro_p475_bindings', SCRIPT)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class AuditTests(unittest.TestCase):
 def setup_data(self):
  before={'id':'a','text':'old','normalized_text':'old','evidence':[],'source_id':'s'}
  after={**before,'text':'new','normalized_text':'new'}
  c={'id':'a','preimage':before,'postimage':after,'preimage_sha256':m.sha(m.canonical(before)),'postimage_sha256':m.sha(m.canonical(after))}
  proposal={'base_sha256':'placeholder','changes':[c]}
  manifest={'parts':[{'kind':'items','path':'i'},{'kind':'relations','path':'r'}], 'verification':{'samples':[{'item_id':'a','literal_text_in_page':False}]}}
  base=json.dumps(manifest).encode();proposal['base_sha256']=m.sha(base);raw=json.dumps(proposal).encode()
  return before,after,base,raw
 def audit(self, data, *, targets=None):
  before,after,base,raw=self.setup_data()
  patches=[patch.object(m,'BASE',SimpleNamespace(read_bytes=lambda:base)),patch.object(m,'PROPOSAL',SimpleNamespace(read_bytes=lambda:raw)),patch.object(m,'BASE_SHA',m.sha(base)),patch.object(m,'PROPOSAL_SHA',m.sha(raw)),patch.object(m,'TARGETS',targets or {'a'}),patch.object(m,'rows',side_effect=lambda part:iter(data[part['kind']]))]
  from contextlib import ExitStack
  with ExitStack() as s:
   for p in patches:s.enter_context(p)
   return m.build()
 def test_binding_collects_relation_child_and_prior_sample(self):
  before,_,_,_=self.setup_data()
  result=self.audit({'items':[before,{'id':'child','parent_id':'a'}], 'relations':[{'id':'r','members':[{'item_id':'a','role':'source'}]}]})
  self.assertEqual(result['target_occurrences'],{'a':1})
  self.assertEqual(result['target_children'],[{'id':'child','parent_id':'a'}])
  self.assertEqual(result['affected_relations'][0]['id'],'r')
  self.assertFalse(result['affected_verification_samples'][0]['literal_text_in_page'])
 def test_missing_and_duplicate_target_rejected(self):
  before,_,_,_=self.setup_data()
  for items in ([],[before,before]):
   with self.subTest(items=len(items)), self.assertRaisesRegex(ValueError,'nonunique'):
    self.audit({'items':items,'relations':[]})
 def test_changed_preimage_rejected(self):
  before,_,_,_=self.setup_data(); before['text']='different'
  with self.assertRaisesRegex(ValueError,'preimage differs'):
   self.audit({'items':[before],'relations':[]})
 def test_reader_rejects_hash_size_and_count_mismatch(self):
  compressed=b'compressed fixture'; decoded=b'{"id":"a"}\n'
  part={'path':'fake','sha256':m.sha(compressed),'bytes':len(compressed),
        'decoded_sha256':m.sha(decoded),'decoded_bytes':len(decoded),'records':1}
  path=SimpleNamespace(open=lambda mode:io.BytesIO(compressed))
  def read(p):
   with patch.object(m,'safe_part',return_value=path),patch.object(m.gzip,'open',side_effect=lambda *_:io.BytesIO(decoded)):
    return list(m.rows(p))
  self.assertEqual(read(part),[{'id':'a'}])
  for key,bad in [('sha256','0'*64),('bytes',1),('decoded_sha256','0'*64),('decoded_bytes',1),('records',2)]:
   with self.subTest(key=key),self.assertRaisesRegex(ValueError,'shard mismatch'):
    read({**part,key:bad})

if __name__=='__main__':unittest.main()
