import copy
import json
import unittest
from pe_ei_position_update import SOURCE, BASE, BASE_SHA, canonical, sha, apply_position_delta

class PositionUpdateTests(unittest.TestCase):
 def fixture(self):
  rows=[]; patches=[]
  for n in range(71):
   item={'id':str(n),'source_id':SOURCE,'code':f'C{n}','positions':[{'stage':'EI','age_group':None}], 'review_events':[{'actor_type':'historical'}], 'text':f'text {n}'}
   event={'actor_type':'automated'}; after=[{'stage':'EI','age_group':'bebês'}]
   new=copy.deepcopy(item);new['positions']=after;new['review_events'].append(event)
   rows.append(item);patches.append({'item_id':str(n),'code':item['code'],'before_positions':item['positions'],'after_positions':after,'review_event':event,'preimage_sha256':sha(canonical(item)),'postimage_sha256':sha(canonical(new))})
  rows.append({'id':'other','source_id':'other','text':'untouched'})
  proposal={'kind':'source-level-position-delta-not-receipt','publication':BASE,'source_id':SOURCE,'pins':{'manifest':BASE_SHA},'count':71,'patch':patches}
  data=canonical(proposal);return rows,data
 def apply(self, rows, data):
  return apply_position_delta(rows,data,expected_sha256=sha(data),base_id=BASE,base_sha256=BASE_SHA)
 def test_apply_preserves_non_target_and_input(self):
  rows,data=self.fixture();old=copy.deepcopy(rows);out=self.apply(rows,data)
  self.assertEqual(rows,old);self.assertEqual(out[-1],rows[-1]);self.assertEqual(out[0]['review_events'][:-1],rows[0]['review_events']);self.assertEqual(len(out),72)
 def test_mismatch_and_missing_are_rejected(self):
  rows,data=self.fixture()
  bad=copy.deepcopy(rows);bad[0]['text']='wrong'
  with self.assertRaises(ValueError):self.apply(bad,data)
  with self.assertRaises(ValueError):self.apply(rows[1:],data)
  with self.assertRaises(ValueError):apply_position_delta(rows,data,expected_sha256='0'*64,base_id=BASE,base_sha256=BASE_SHA)
  with self.assertRaises(ValueError):apply_position_delta(rows,data,expected_sha256=sha(data),base_id=BASE,base_sha256='0'*64)
if __name__=='__main__':unittest.main()
