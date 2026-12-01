"""Regression tests for the isolated, source-bound TO text proof."""
import copy
import hashlib
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from to_soft_hyphen_proof import verify_to_soft_hyphen_package


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True).encode()


class ToSoftHyphenProofTest(unittest.TestCase):
    def setUp(self):
        self.pdf = b'isolated pdf fixture'; self.pdf_sha = sha(self.pdf)
        field = 'Campo'; age = 'Bebês'; self.texts = ['(EI01EO01) compreendê\u00ad\n-los', '(EI01EO02) possibili\u00ad\ndades']
        self.codes = ['EI01EO01', 'EI01EO02']; self.ids = ['ca:to-dct-ei:section:a', 'ca:to-dct-ei:section:b']
        source_items = []; raw = []; checks = []; cells = []; proposals = []; decisions = [[], []]
        for n, (item_id, code, before) in enumerate(zip(self.ids, self.codes, self.texts)):
            start = before.index('\u00ad'); end = start + 2
            left = before[:start].split()[-1]; right = before[end:].split()[0]
            after = before[:start] + before[end:]; position = [{'stage':'EI','component':field,'age_label':age}]
            ev = [{'source_id':'to-dct-ei','page':1,'bbox':[0,0,20,10],'excerpt':before}]
            item = {'id':item_id,'code':code,'text_sha256':sha(before.encode()),'positions':position,'evidence':ev}
            source_items.append(item); raw.append({'key':item_id.split(':section:')[1],'source_id':'to-dct-ei','code':code,'kind':'objetivo_aprendizagem','text':before})
            checks.append({'item_id':item_id,'text_sha256':item['text_sha256']})
            cells.append({'role':'objective','text':before,'code_context':code,'field':field,'age_label':age,'page':1,'cell_id':str(n),'bbox':[0,0,20,10]})
            proposals.append({'item_id':item_id,'code':code,'field':field,'page':1,'age_label':age,'before_text':before,'before_sha256':item['text_sha256'],
                'proposed_text':after,'proposed_sha256':sha(after.encode()),'literal_evidence':copy.deepcopy(ev),'positions':copy.deepcopy(position),'independent_cell_id':str(n),'independent_cell_bbox':[0,0,20,10],
                'boundaries':[{'start':start,'end':end,'original':'\u00ad\n','preceding_token':left,'following_token':right,'proposed_replacement':'','review_status':'pending_independent_lexical_review'}]})
            if n == 0:
                decision={'start':start,'end':end,'preceding_token':left,'following_token':right,'decision':'remove_only_soft_hyphen_and_newline','result':left+right}
            else:
                decision={'start':start,'left':left,'right':right,'decision':'remove_soft_hyphen_and_linebreak','joined':left+right,'lexical_hyphen_preserved':False}
            review={k:proposals[-1][k] for k in ('item_id','code','field','page','before_sha256','proposed_sha256')};review['decisions']=[decision]
            if n==0:
                review['source_bbox']=[0,0,20,10];review['clip_sha256']=sha(before.encode())
            else:review['pdf_cell_text_sha256']=sha(before.encode())
            decisions[n].append(review)
        self.data = {
          'binding':{'source_id':'to-dct-ei','publication':'base','pins':{'manifest':'a'*64},'receipt_missing_ids':[],'receipt_extra_ids':[],'receipt_text_mismatches':[], 'fields':[{'field':field,'items':source_items}]},
          'receipt':{'source_id':'to-dct-ei','artifact_sha256':self.pdf_sha,'parts':[{'item_checks':checks}]},
          'denominator':{'artifact_sha256':self.pdf_sha,'expected':{'coded_objectives_unique':2},'coded_objectives_by_field':{field:self.codes},'learning_cells':cells},
          'source_sidecar':{'source_id':'to-dct-ei','artifact_sha256':self.pdf_sha,'items':raw},
          'review_a':{'actor_type':'automated','actor_id':'review-a','result':'pass_with_limits','source_sha256':self.pdf_sha,'items':decisions[0]},
          'review_b':{'actor_type':'automated','actor_id':'review-b','result':'pass_with_limits','source_sha256':self.pdf_sha,'items':decisions[1],'unresolved':[]},
        }
        self.data['candidate']={'source_id':'to-dct-ei','status':'candidate_not_installed_all_boundaries_pending_lexical_review','artifact_sha256':self.pdf_sha,
          'publication':'base','manifest_sha256':'a'*64,'source_objectives':2,'changed_item_count':2,'proposed_boundary_count':2,'unmatched_soft_hyphen_item_ids':[],'entries':proposals}
        self._bind()

    def _bind(self):
        for key, field in [('binding','binding_sha256'),('receipt','receipt_sha256'),('denominator','independent_denominator_sha256'),('source_sidecar','adapter_sha256')]:
            self.data['candidate'][field] = sha(encode(self.data[key]))
        candidate_sha = sha(encode(self.data['candidate']))
        self.data['review_a']['candidate_sha256'] = candidate_sha; self.data['review_b']['candidate_sha256'] = candidate_sha

    def verify(self):
        blobs={key:encode(value) for key,value in self.data.items()};blobs['pdf']=self.pdf
        pins={key:sha(value) for key,value in blobs.items()}
        clips=dict(zip(self.ids, self.texts));clips.update({key+'#sorted':value for key,value in clips.copy().items()})
        with patch('to_soft_hyphen_proof._source_clips', return_value=clips):
            return verify_to_soft_hyphen_package(**{key+'_bytes':value for key,value in blobs.items()}, expected_hashes=pins)

    def test_valid_package_preserves_lexical_hyphen(self):
        result=self.verify();self.assertEqual((result['verified_objectives'],result['verified_changes'],result['verified_spans']),(2,2,2))
        self.assertIn('compreendê-los',self.data['candidate']['entries'][0]['proposed_text'])

    def test_rehashed_proposal_cannot_remove_lexical_hyphen(self):
        row=self.data['candidate']['entries'][0];row['proposed_text']=row['proposed_text'].replace('ê-', 'ê');row['proposed_sha256']=sha(row['proposed_text'].encode())
        self.data['review_a']['items'][0]['proposed_sha256']=row['proposed_sha256'];self._bind()
        with self.assertRaisesRegex(ValueError,'unlisted text change'):self.verify()

    def test_rehashed_proposal_cannot_omit_objective(self):
        self.data['candidate']['entries'].pop();self.data['candidate']['changed_item_count']=1;self._bind()
        with self.assertRaisesRegex(ValueError,'omits or adds'):self.verify()

    def test_rehashed_review_cannot_invent_lexical_decision(self):
        self.data['review_b']['items'][0]['decisions'][0]['joined']='wrong';self._bind()
        with self.assertRaisesRegex(ValueError,'lexical review'):self.verify()

    def test_rehashed_candidate_cannot_change_position_or_bbox(self):
        self.data['candidate']['entries'][0]['literal_evidence'][0]['bbox']=[0,0,1,1];self._bind()
        with self.assertRaisesRegex(ValueError,'proposal differs'):self.verify()

    def test_duplicate_objective_codes_cannot_satisfy_the_independent_census(self):
        self.data['binding']['fields'][0]['items'][1]['code']=self.codes[0];self._bind()
        with self.assertRaisesRegex(ValueError,'independent code census'):self.verify()

    def test_reviewed_pdf_clip_must_match_exact_recomputed_clip(self):
        self.data['review_a']['items'][0]['clip_sha256']='0'*64;self._bind()
        with self.assertRaisesRegex(ValueError,'review source bounds or clip'):self.verify()

    def test_two_reviews_must_be_distinct_and_complete(self):
        self.data['review_b']['actor_id']='review-a';self._bind()
        with self.assertRaisesRegex(ValueError,'independent reviews'):self.verify()

    def test_source_pdf_must_match_external_hash(self):
        blobs={key:encode(value) for key,value in self.data.items()};blobs['pdf']=self.pdf
        pins={key:sha(value) for key,value in blobs.items()};pins['pdf']='0'*64
        with self.assertRaisesRegex(ValueError,'checksum'):verify_to_soft_hyphen_package(**{k+'_bytes':v for k,v in blobs.items()},expected_hashes=pins)


if __name__=='__main__':unittest.main()
