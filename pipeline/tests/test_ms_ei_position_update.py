import copy
import hashlib
import json
import unittest
from ms_ei_position_update import apply_position_delta, BASE, BASE_SHA, SOURCE, _canonical

def sha(b):return hashlib.sha256(b).hexdigest()

class PositionDeltaTest(unittest.TestCase):
    def fixture(self):
        items=[];patch=[]
        for n in range(162):
            old={'id':f'i{n}','source_id':SOURCE,'positions':[{'stage':'EI','age_group':None}], 'review_events':[], 'text':str(n)}
            new=copy.deepcopy(old);new['positions']=[{'stage':'EI','age_group':'label'}];new['review_events']=[{'actor_type':'automated'}]
            patch.append({'item_id':old['id'],'preimage_sha256':sha(_canonical(old)),'postimage_sha256':sha(_canonical(new)),'before_positions':old['positions'],'after_positions':new['positions'],'review_event':new['review_events'][0]})
            items.append(old)
        items.append({'id':'other','source_id':'outside','positions':[],'review_events':[]})
        data={'publication':BASE,'manifest_sha256':BASE_SHA,'source_id':SOURCE,'kind':'source-level-position-delta-not-receipt','count':162,'patch':patch}
        raw=json.dumps(data).encode();return items,raw,sha(raw)
    def test_preserves_non_targets_and_old_items(self):
        items,raw,digest=self.fixture();original=copy.deepcopy(items)
        result=apply_position_delta(items,raw,expected_sha256=digest,base_id=BASE,base_sha256=BASE_SHA)
        self.assertEqual(items,original);self.assertEqual(result[-1],items[-1]);self.assertEqual(result[0]['positions'][0]['age_group'],'label');self.assertEqual(len(result[0]['review_events']),1)
    def test_rejects_preimage_missing_and_untrusted_patch(self):
        items,raw,digest=self.fixture();kwargs=dict(expected_sha256=digest,base_id=BASE,base_sha256=BASE_SHA)
        bad=copy.deepcopy(items);bad[0]['text']='changed'
        for source,payload in [(bad,raw),(items[1:],raw),(items,raw+b' ')]:
            with self.assertRaises(ValueError):apply_position_delta(source,payload,**kwargs)
        with self.assertRaises(ValueError):apply_position_delta(items,raw,expected_sha256=digest,base_id=BASE,base_sha256='0'*64)
if __name__=='__main__':unittest.main()
