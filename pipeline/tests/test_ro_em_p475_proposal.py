import importlib.util
import pathlib
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
PATH = ROOT/'docs/evidence/source-audit-ro/progressive-em-20261105/prepare_p475_delta.py'
spec = importlib.util.spec_from_file_location('ro_em_p475_proposal', PATH)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class ProposalTest(unittest.TestCase):
 def test_proposal_is_bounded_and_retains_context(self):
  result = m.build()
  self.assertEqual(len(result['changes']), 2)
  self.assertEqual(len(result['normalized_text_differences']), 7)
  self.assertEqual(result['context_id'], m.CONTEXT)
  self.assertEqual({x['code'] for x in result['changes']}, set(m.TARGETS))
  for change in result['changes']:
   old,new=change['preimage'],change['postimage']
   self.assertEqual(old['id'],new['id'])
   self.assertEqual(old['positions'],new['positions'])
   self.assertEqual(old['review_events'],new['review_events'])
 def test_rejects_wrong_target(self):
  with patch.object(m,'TARGETS',{'EM13CNT101':'missing'}):
   with self.assertRaisesRegex(ValueError,'target ambiguous'): m.build()
 def test_rejects_missing_context(self):
  with patch.object(m,'CONTEXT','missing'):
   with self.assertRaisesRegex(ValueError,'context not bound'): m.build()
 def test_rejects_changed_pin(self):
  with patch.object(m,'PINS',{m.BASE:'0'*64}):
   with self.assertRaisesRegex(ValueError,'input changed'): m.build()

if __name__=='__main__':unittest.main()
