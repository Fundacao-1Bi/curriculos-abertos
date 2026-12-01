import copy
import json
import unittest
from sc_ei_typography_delta import BASE, BASE_SHA, EVENT, PENDING_ID, PROPOSAL_SHA, SOURCE, apply_patch, canonical, digest, normalize

class TypographyDeltaTests(unittest.TestCase):
    def fixture(self):
        items=[];rows=[]
        for i in range(39):
            old={'id':f'item-{i}','source_id':SOURCE,'text':'artifci iais','normalized_text':normalize('artifci iais'),
                 'evidence':[{'source_id':SOURCE,'page':1,'bbox':[0,0,1,1],'excerpt':'artifci iais'}],
                 'review_events':[{'actor_type':'automated','result':'pending'}], 'positions':[{'stage':'EI'}]}
            new=copy.deepcopy(old);new['text']='artificiais';new['normalized_text']=normalize(new['text'])
            new['evidence'][0]['excerpt']=new['text'];new['review_events'].append(copy.deepcopy(EVENT))
            rows.append({'item_id':old['id'],'preimage_sha256':digest(canonical(old)),'postimage_sha256':digest(canonical(new)),
                         'before_text':old['text'],'after_text':new['text'],'before_normalized_text':old['normalized_text'],
                         'after_normalized_text':new['normalized_text'],'evidence_index':0,
                         'evidence_before':old['evidence'][0], 'evidence_after':new['evidence'][0], 'review_event':EVENT})
            items.append(old)
        items.append({'id':PENDING_ID,'source_id':SOURCE,'text':'pending glyph','review_events':[]})
        delta={'kind':'source-level-text-delta-draft-not-receipt','source_id':SOURCE,'publication':BASE,
               'manifest_sha256':BASE_SHA,'proposal_sha256':PROPOSAL_SHA,'count':39,'pending_ids':[PENDING_ID],'patch':rows}
        return items,delta
    def apply(self,items,delta):
        b=json.dumps(delta,ensure_ascii=False).encode()
        return apply_patch(items,b,expected_sha256=digest(b),base_id=BASE,base_sha256=BASE_SHA)
    def test_updates_text_search_and_excerpt_and_keeps_pending_and_history(self):
        items,delta=self.fixture();before=copy.deepcopy(items);out=self.apply(items,delta)
        self.assertEqual(items,before);self.assertEqual(out[-1],items[-1]);self.assertEqual(out[0]['text'],'artificiais')
        self.assertEqual(out[0]['normalized_text'],'artificiais');self.assertEqual(out[0]['evidence'][0]['excerpt'],'artificiais')
        self.assertEqual(out[0]['review_events'][:-1],items[0]['review_events']);self.assertEqual(out[0]['positions'],items[0]['positions'])
    def test_rejects_mutated_preimage_and_evidence_and_duplicates(self):
        for mutation in ('preimage','evidence','duplicate','pending','normalized','postimage'):
            items,delta=self.fixture()
            if mutation=='preimage':items[0]['positions'][0]['stage']='EF'
            elif mutation=='evidence':delta['patch'][0]['evidence_after']['bbox']=[0,0,2,2]
            elif mutation=='duplicate':delta['patch'][1]['item_id']=delta['patch'][0]['item_id']
            elif mutation=='pending':delta['patch'][0]['item_id']=PENDING_ID
            elif mutation=='normalized':delta['patch'][0]['after_normalized_text']='wrong'
            elif mutation=='postimage':delta['patch'][0]['postimage_sha256']='0'*64
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):self.apply(items,delta)
    def test_rejects_missing_target_and_untrusted_hash(self):
        items,delta=self.fixture()
        with self.assertRaises(ValueError):self.apply(items[1:],delta)
        b=json.dumps(delta).encode()
        with self.assertRaises(ValueError):apply_patch(items,b,expected_sha256='0'*64,base_id=BASE,base_sha256=BASE_SHA)

if __name__=='__main__':unittest.main()
