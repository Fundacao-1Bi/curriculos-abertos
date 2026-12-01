import copy
import hashlib
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from to_review_history import preserve_to_review_history
H=lambda x:hashlib.sha256(x.encode()).hexdigest()
class HistoryTest(unittest.TestCase):
 def setUp(self):
  self.base=[{'id':'a','source_id':'to-dct-ei','code':'EI01','text':'anti\u00ad\ngo','positions':[{'bbox':[1,2.0,3,4]}],'review_events':[{'actor_type':'automated','actor_id':'historic','method':'extract','at':'2026-01-01T00:00:00Z'}]}, {'id':'b','source_id':'to-dct-ei','code':'EI02','text':'fixed','positions':[],'review_events':[]}]
  self.candidate=copy.deepcopy(self.base);self.candidate[0]['text']='antigo';self.candidate[0]['review_events'][0]['at']='2026-11-05T00:00:00Z';self.candidate[0]['positions'][0]['bbox'][1]=2
  self.proof={'source_id':'to-dct-ei','publication':'base','method':'reviewed-soft-hyphen-spans/1','verified_changes':1,'items':[{'item_id':'a','code':'EI01','before_sha256':H(self.base[0]['text']),'proposed_sha256':H('antigo')}]}
 def run_it(self):return preserve_to_review_history(base_items=self.base,candidate_items=self.candidate,verified_proof=self.proof,base_publication='base',base_manifest_sha256='a'*64,proof_sha256='b'*64,corrected_at='2026-11-05T04:00:00Z')
 def test_preserves_exact_events_and_appends_only_changed(self):
  out=self.run_it();self.assertEqual(out['changed_items'],1);self.assertEqual(out['items'][0]['review_events'][0],self.base[0]['review_events'][0]);self.assertEqual(len(out['items'][0]['review_events']),2);self.assertEqual(out['items'][1],self.base[1]);self.assertEqual(self.base[0]['text'],'anti\u00ad\ngo')
 def test_rejects_unapproved_text_position_or_identity(self):
  for mutation in (lambda x:x[1].update(text='changed'),lambda x:x[0]['positions'][0]['bbox'].__setitem__(0,9),lambda x:x.pop()):
   with self.subTest(mutation=mutation):
    old=copy.deepcopy(self.candidate);mutation(self.candidate)
    with self.assertRaises(ValueError):self.run_it()
    self.candidate=old
 def test_rejects_changed_code_new_review_and_reapplication(self):
  self.candidate[0]['code']='OTHER'
  with self.assertRaises(ValueError):self.run_it()
  self.candidate[0]['code']='EI01';self.candidate[0]['review_events'][0]['result']='invented'
  with self.assertRaises(ValueError):self.run_it()
  self.candidate[0]['review_events'][0].pop('result');self.base[0]['review_events'].append({'method':'reviewed-soft-hyphen-spans/1','documentary_proof_sha256':'b'*64})
  with self.assertRaises(ValueError):self.run_it()
 def test_requires_proof_and_distinguishes_json_boolean(self):
  self.proof['publication']='other'
  with self.assertRaises(ValueError):self.run_it()
  self.proof['publication']='base';self.candidate[0]['positions'][0]['bbox'][1]=True
  with self.assertRaises(ValueError):self.run_it()
if __name__=='__main__':unittest.main()
