import copy
import hashlib
import unittest
from to_ei_delta_apply import apply_source, SOURCE, BASE, BASE_SHA, PROOF_SHA


def fixture():
    base=[]; items=[]; entries=[]
    for n in range(459):
        old={'id':f'item-{n}','source_id':SOURCE,'code':f'code-{n}','text':f'old {n}',
             'review_events':[{'actor_type':'human','actor_id':'prior'}], 'positions':[{'stage':'EI'}]}
        new=copy.deepcopy(old)
        if n<88:
            after=f'new {n}'
            before_sha=hashlib.sha256(old['text'].encode()).hexdigest()
            after_sha=hashlib.sha256(after.encode()).hexdigest()
            entries.append({'item_id':old['id'],'code':old['code'],'before_text':old['text'],
                            'proposed_text':after,'before_sha256':before_sha,'proposed_sha256':after_sha})
            new['text']=after
            new['review_events'].append({'actor_type':'automated','actor_id':'curriculos-abertos:to-ei-soft-hyphen-review',
                'method':'reviewed-soft-hyphen-spans/1','base_manifest_sha256':BASE_SHA,'base_publication':BASE,
                'documentary_proof_sha256':PROOF_SHA,'before_text_sha256':before_sha,'after_text_sha256':after_sha,
                'result':'canonical_text_corrected_with_original_evidence_preserved'})
        base.append(old);items.append(new)
    delta={'source_id':SOURCE,'base_publication':BASE,'base_manifest_sha256':BASE_SHA,'documentary_proof_sha256':PROOF_SHA,'items':items}
    evidence={'source_id':SOURCE,'publication':BASE,'manifest_sha256':BASE_SHA,'entries':entries}
    return base,delta,evidence

class ApplyTest(unittest.TestCase):
    def test_application_and_nonmutation(self):
        base,delta,evidence=fixture(); old_base=copy.deepcopy(base); old_delta=copy.deepcopy(delta)
        result=apply_source(base,delta,evidence)
        self.assertEqual(result,delta['items']);self.assertEqual(base,old_base);self.assertEqual(delta,old_delta)
        self.assertEqual(sum(a['text']!=b['text'] for a,b in zip(base,result)),88)
    def test_guards(self):
        def check(fn):
            base,delta,evidence=fixture();fn(base,delta,evidence)
            with self.assertRaises(ValueError):apply_source(base,delta,evidence)
        for mutation in (
            lambda b,d,e: b[0].update(text='bad'),
            lambda b,d,e: d['items'][0].update(positions=[]),
            lambda b,d,e: d['items'][100].update(text='bad'),
            lambda b,d,e: d['items'][0]['review_events'].pop(),
            lambda b,d,e: d['items'][0]['review_events'][-1].update(actor_type='human'),
            lambda b,d,e: d['items'].pop(),
            lambda b,d,e: d.update(base_manifest_sha256='0'*64),
            lambda b,d,e: e['entries'][0].update(code='bad'),
            lambda b,d,e: b[0].update(synthetic=True),
            lambda b,d,e: d['items'][0]['review_events'][0].update(actor_type=True),
        ):
            with self.subTest(mutation=mutation):check(mutation)
if __name__=='__main__':unittest.main()
