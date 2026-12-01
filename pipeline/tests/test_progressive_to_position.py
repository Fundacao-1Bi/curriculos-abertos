"""Contract tests use synthetic reviews, never a real documentary verdict."""
import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline'))
import progressive_to_position as module

class ToPositionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        job = ROOT / 'var/jobs/to-ei-position-review-20261105/dossier.json'
        if not job.exists():
            raise unittest.SkipTest('local source dossier unavailable')
        cls.dossier_bytes = job.read_bytes()
        cls.dossier = json.loads(cls.dossier_bytes)
        cls.plan = json.loads((ROOT / 'docs/evidence/source-audit-to/progressive-core-20261105/corrected-samples-plan.json').read_bytes())
        cls.delta = json.loads((ROOT / 'var/jobs/to-ei-stage-extract-20261105/to-ei-source-delta.json').read_bytes())
        cls.source = {'id':'to-dct-ei','uf':'TO','sha256':module._PDF,'local_path':'data/raw/TO/to-dct-ei.pdf'}
        p = cls.plan['samples'][1]  # multipage sample
        cls.item = next(i for i in cls.delta['items'] if i['id'] == p['item_id'])
        cls.sample = {'source_id':'to-dct-ei','uf':'TO','artifact_sha256':module._PDF,'item_id':p['item_id'],
                      'code':p['code'],'stage':p['stage'],'component':p['component'],'page':p['page'],
                      'text_sha256':p['expected_text_sha256']}
        d = cls.dossier['samples'][1]; pos=p['positions'][0]; f=pos['position_evidence']['field']; a=pos['position_evidence']['age']
        row={'item_id':p['item_id'],'code':p['code'],'field_page':f['page'],'age_page':a['page'],'body_page':p['page'],
             'component':p['component'],'age_label':p['age_label'],'age_months':[pos['age_min_months'],pos['age_max_months']],
             'field_to_sample_pages':d['field_to_sample_pages'],'verdict':'no_intervening_scope_boundary','rationale':'Synthetic test only',
             'per_page_visual_review':[{'page':n,'rgb_samples_sha256':cls.dossier['pages'][str(n)]['rgb_samples_sha256'],
                                        'verdict':'visually_reviewed_for_scope_boundaries'} for n in d['field_to_sample_pages']]}
        cls.review={'schema':'curriculos/to-position-scope-review-v1','review_method':'independent-targeted-visual-scope-v1',
                    'verdict':'scope_confirmed','actor_type':'automated','actor_id':'synthetic-test-only',
                    'pdf_sha256':module._PDF,'denominator_sha256':module._CENSUS,'sample_plan_sha256':module._PLAN,
                    'dossier_sha256':hashlib.sha256(cls.dossier_bytes).hexdigest(),'samples':[row]}
        cls.pins={'denominator':{'path':'docs/evidence/source-audit-to/independent-source-denominator.json','sha256':module._CENSUS},
                  'sample_plan':{'path':'docs/evidence/source-audit-to/progressive-core-20261105/corrected-samples-plan.json','sha256':module._PLAN},
                  'dossier':{'path':str(job.relative_to(ROOT)),'sha256':cls.review['dossier_sha256']}}
    def check(self, item=None, sample=None, review=None):
        item=copy.deepcopy(item if item is not None else self.item)
        sample=copy.deepcopy(sample if sample is not None else self.sample)
        review=copy.deepcopy(review if review is not None else self.review)
        blob=json.dumps(review).encode(); pin={'path':'synthetic-review.json','sha256':hashlib.sha256(blob).hexdigest()}
        sample['position_attestation']={'version':'to-multipage-position/1',**self.pins,'review':pin}
        real_read=module._read
        def read(root, p):
            if p==pin:return blob
            return real_read(root,p)
        with patch.object(module,'_TRUSTED_REVIEWS',{pin['sha256']}), patch.object(module,'_read',side_effect=read):
            return module.make_to_position_reviewer(ROOT)(item,self.source,sample)
    def test_production_does_not_trust_synthetic_report(self):
        blob=json.dumps(self.review).encode()
        self.assertNotIn(hashlib.sha256(blob).hexdigest(), module._TRUSTED_REVIEWS)
    def test_synthetic_review_exercises_real_multipage_positions(self):
        self.assertTrue(self.check())
    def test_synthetic_contract_on_all_fifteen_source_samples(self):
        # These synthetic decisions test binding only; they are not evidence of
        # documentary review and are never written as attestations.
        for p in self.plan['samples']:
            item=next(i for i in self.delta['items'] if i['id']==p['item_id'])
            case=next(d for d in self.dossier['samples'] if d['item_id']==p['item_id'])
            pos=p['positions'][0]; field=pos['position_evidence']['field']; age=pos['position_evidence']['age']
            pages=sorted({field['page'],p['page']})
            row={'item_id':p['item_id'],'code':p['code'],'field_page':field['page'],'age_page':age['page'],
                 'body_page':p['page'],'component':p['component'],'age_label':p['age_label'],
                 'age_months':[pos['age_min_months'],pos['age_max_months']],
                 'field_to_sample_pages':case['field_to_sample_pages'],'verdict':'no_intervening_scope_boundary','rationale':'Synthetic test only',
                 'per_page_visual_review':[{'page':n,'rgb_samples_sha256':self.dossier['pages'][str(n)]['rgb_samples_sha256'],
                                            'verdict':'visually_reviewed_for_scope_boundaries'} for n in pages]}
            review=copy.deepcopy(self.review);review['samples']=[row]
            sample={'source_id':'to-dct-ei','uf':'TO','artifact_sha256':module._PDF,'item_id':p['item_id'],
                    'code':p['code'],'stage':p['stage'],'component':p['component'],'page':p['page'],
                    'text_sha256':p['expected_text_sha256']}
            self.assertTrue(self.check(item=item,sample=sample,review=review),p['code'])
    def test_reject_mutated_item_and_position(self):
        for k,v in [('kind','habilidade'),('code','EI00XX00'),('text','fake'),('positions',[]),('evidence',[])]:
            item=copy.deepcopy(self.item);item[k]=v;self.assertFalse(self.check(item=item),k)
        item=copy.deepcopy(self.item);item['positions'][0]['age_min_months']=0;self.assertFalse(self.check(item=item))
    def test_reject_incomplete_or_unreviewed_page_sequence(self):
        for mutate in (lambda r:r['samples'][0]['per_page_visual_review'].pop(0),
                       lambda r:r['samples'][0]['field_to_sample_pages'].pop(1),
                       lambda r:r['samples'][0]['per_page_visual_review'][1].update(rgb_samples_sha256='0'*64),
                       lambda r:r['samples'][0].update(verdict='partial')):
            r=copy.deepcopy(self.review);mutate(r);self.assertFalse(self.check(review=r))
    def test_reject_nonindependent_or_incomplete_report(self):
        for k,v in [('actor_id',self.item['review_events'][0]['actor_id']),('actor_id','codex:/root/to_apply'),('schema','old'),('verdict','pass_with_limits'),('denominator_sha256','0'*64)]:
            r=copy.deepcopy(self.review);r[k]=v;self.assertFalse(self.check(review=r),k)

class ToPositionDispatchTest(unittest.TestCase):
    def test_only_known_version_dispatches_and_generic_is_unchanged(self):
        import progressive_delivery
        with patch.object(progressive_delivery, 'make_to_position_reviewer', return_value=lambda *_: True), \
             patch.object(progressive_delivery, 'verify_literal_attestation', return_value=True) as generic:
            verify=progressive_delivery.make_position_reviewer(ROOT)
            self.assertTrue(verify({}, {}, {'position_attestation':{'version':'to-multipage-position/1'}}))
            self.assertFalse(verify({}, {}, {'position_attestation':{'version':'unknown'}}))
            self.assertTrue(verify({}, {}, {'position_attestation':{'path':'old','sha256':'x'}}))
            self.assertEqual(generic.call_count,1)

if __name__ == '__main__':unittest.main()
