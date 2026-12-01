import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from progressive_to_equivalence import make_to_typographic_sample_reviewer


def digest(value):return hashlib.sha256(value).hexdigest()

def encoded(value):return json.dumps(value, ensure_ascii=False, sort_keys=True).encode()

class ToReviewerTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.pdf=b'fixture-pdf';source_sha=digest(self.pdf)
        self.position={'stage':'EI','component':'Campo','age_label':'Bebes'}
        self.evidence=[{'source_id':'to-dct-ei','page':2,'excerpt':'Texto anterior'}]
        self.item={'id':'objective','source_id':'to-dct-ei','uf':'TO','kind':'objetivo_aprendizagem','code':'EI01EO01',
                   'text':'Texto corrigido','positions':[self.position], 'evidence':self.evidence}
        old={'id':'objective','code':'EI01EO01','positions':[self.position],'evidence':self.evidence}
        self.data={
            'candidate':{'manifest_sha256':'b'*64},
            'binding':{'publication':'base','pins':{'manifest':'b'*64},'fields':[{'items':[old]}]},
            'receipt':{},'denominator':{},'source_sidecar':{},'review_a':{},'review_b':{},
        }
        self.pins={}
        for name,value in self.data.items():self.write(name,encoded(value))
        self.write('pdf',self.pdf)
        self.plan={'source_id':'to-dct-ei','base_publication':'base','base_manifest_sha256':'b'*64,
                   'source_pdf_sha256':source_sha,'inputs':{'delta':self.pins['candidate']['sha256']},
                   'samples_count':1,'samples':[{'item_id':'objective','code':'EI01EO01','stage':'EI',
                    'component':'Campo','page':2,'age_label':'Bebes','positions':[self.position],
                    'source_literal_evidence':self.evidence,'expected_text_sha256':digest(self.item['text'].encode())}]}
        self.write('sample_plan',encoded(self.plan))
        self.source={'id':'to-dct-ei','sha256':source_sha,'local_path':'pdf'}
        self.sample={'item_id':'objective','source_id':'to-dct-ei','uf':'TO','code':'EI01EO01','stage':'EI',
                     'component':'Campo','page':2,'artifact_sha256':source_sha,
                     'text_sha256':digest(self.item['text'].encode()),'literal_text_in_page':False,
                     'typographic_equivalence':{'version':'reviewed-soft-hyphen-spans/1',**{k:self.pins[k] for k in self.pins if k!='pdf'}}}
        self.result={'source_id':'to-dct-ei','publication':'base','items':[{'item_id':'objective','proposed_sha256':self.sample['text_sha256']}]}
    def write(self,name,value):
        (self.root/name).write_bytes(value);self.pins[name]={'path':name,'sha256':digest(value)}
    def tearDown(self):self.tmp.cleanup()
    def test_valid_and_cache_rechecks_input_hash(self):
        with patch('progressive_to_equivalence.verify_to_soft_hyphen_package',return_value=self.result) as verifier:
            check=make_to_typographic_sample_reviewer(self.root)
            self.assertTrue(check(self.item,self.source,self.sample));self.assertTrue(check(self.item,self.source,self.sample));self.assertEqual(verifier.call_count,1)
            (self.root/'review_a').write_bytes(b'changed');self.assertFalse(check(self.item,self.source,self.sample))
    def test_forged_fields_fail_closed(self):
        with patch('progressive_to_equivalence.verify_to_soft_hyphen_package',return_value=self.result):
            for collection,key,value in [('item','text','Texto forjado'),('item','kind','contexto'),('item','code','EI01EO02'),('item','evidence',[]),('item','positions',[]),('sample','component','Outro'),('sample','page',3),('sample','artifact_sha256','0'*64),('sample','literal_text_in_page',True)]:
                item=copy.deepcopy(self.item);sample=copy.deepcopy(self.sample);(item if collection=='item' else sample)[key]=value
                self.assertFalse(make_to_typographic_sample_reviewer(self.root)(item,self.source,sample),(collection,key))
    def test_extra_proof_key_or_wrong_version_rejected(self):
        for key,value in [('extra',1),('version','other')]:
            sample=copy.deepcopy(self.sample);sample['typographic_equivalence'][key]=value
            self.assertFalse(make_to_typographic_sample_reviewer(self.root)(self.item,self.source,sample))
    def test_unplanned_item_and_bad_plan_binding_rejected(self):
        with patch('progressive_to_equivalence.verify_to_soft_hyphen_package',return_value=self.result):
            item=copy.deepcopy(self.item);item['id']='other';sample=copy.deepcopy(self.sample);sample['item_id']='other'
            self.assertFalse(make_to_typographic_sample_reviewer(self.root)(item,self.source,sample))
            self.plan['inputs']['delta']='0'*64;self.write('sample_plan',encoded(self.plan));sample=copy.deepcopy(self.sample);sample['typographic_equivalence']['sample_plan']=self.pins['sample_plan']
            self.assertFalse(make_to_typographic_sample_reviewer(self.root)(self.item,self.source,sample))

class ToGateIntegrationTest(unittest.TestCase):
    def test_dispatches_only_known_versions(self):
        from progressive_delivery import make_typographic_reviewer
        with patch('progressive_delivery.make_typographic_sample_reviewer',return_value=lambda *_: 'sp'), patch('progressive_delivery.make_to_typographic_sample_reviewer',return_value=lambda *_: 'to'):
            review=make_typographic_reviewer(Path('.'))
            self.assertTrue(review({}, {}, {'typographic_equivalence':{'version':'reviewed-soft-hyphen-spans/1'}}))
            self.assertTrue(review({}, {}, {'typographic_equivalence':{'version':'reviewed-line-wrap-spans/1'}}))
            for proof in (None,{}, {'version':'unknown'}, {'version':[]}, {'version':{}}):
                self.assertFalse(review({}, {}, {'typographic_equivalence':proof}))

    def test_valid_typography_never_substitutes_position_proof(self):
        from progressive_delivery import inspect_progressive
        source={'id':'to-dct-ei','uf':'TO','sha256':'a'*64,'stages':['EI'],'components':['Campo']}
        item={'id':'x','source_id':'to-dct-ei','uf':'TO','kind':'objetivo_aprendizagem','code':'C',
              'text':'corrigido','positions':[{'stage':'EI','component':'Campo'}],
              'evidence':[{'source_id':'to-dct-ei','page':1,'excerpt':'original'}]}
        sample={'item_id':'x','source_id':'to-dct-ei','uf':'TO','code':'C','stage':'EI','component':'Campo','page':1,
                'artifact_sha256':'a'*64,'text_sha256':digest(item['text'].encode()),'literal_text_in_page':False,
                'typographic_equivalence':{'version':'reviewed-soft-hyphen-spans/1'}}
        report=inspect_progressive({'sources':[source],'items':[item],'verification':{'samples':[sample]}},[source],
              required_ufs=('TO',),typographic_sample_reviewer=lambda *_:True,position_reviewer=lambda *_:False)
        self.assertIn('sample_position_unverified',[e['issue'] for e in report['errors']])
        row=next(row for row in report['scope_readiness'] if row['stage']=='EI')
        self.assertFalse(row['sampled'])


if __name__=='__main__':unittest.main()
