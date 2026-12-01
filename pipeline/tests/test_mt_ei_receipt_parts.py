import copy,unittest
from mt_ei_receipt_parts import assemble,SOURCE,NATIONAL,_base_digest,_delta_digest

class ReceiptPartsTests(unittest.TestCase):
    def setUp(self):
        codes=[f'OLD{i}' for i in range(87)]+[f'EI{age}TS0{n}' for age in ('02','03') for n in (1,2,3)]
        self.local=[{'id':f'l{i}','source_id':SOURCE,'uf':'MT','code':f'OLD{i}','payload':{'immutable':i}} for i in range(163)]
        self.national=[{'id':f'ca:br-bncc-2018:{code}','code':code,'text':f'text-{code}','source_id':NATIONAL,'uf':'BR'} for code in codes]+[{'id':'b-extra','source_id':'br-extra','uf':'BR'}]
        self.old=[{'id':f'r{i}','rule_id':'literal-national-code','members':[{'item_id':f'l{i}','role':'source'},{'item_id':f'ca:br-bncc-2018:OLD{i}','role':'target'}],'evidence':[{'source_id':SOURCE,'old':i}]} for i in range(87)]
        scope='Literal national-code reference only; equivalence, coverage union and prerequisite not asserted.'
        self.new=[{'id':f'n{i}','source_id':SOURCE,'uf':'MT','code':code,'text':f'text-{code}','evidence':[{'source_id':SOURCE,'page':43}]} for i,code in enumerate(codes[87:])]
        self.added=[{'id':f'q{i}','rule_id':'literal-national-code','relation_type':'referencia_nacional','origin':'declaracao_fonte','technical_validation_status':'literal_code_checked','publication_status':'documented_reference','pedagogical_review_status':'not_reviewed','scope':scope,'members':[{'item_id':f'n{i}','role':'source','scope':scope},{'item_id':f'ca:br-bncc-2018:{code}','role':'target','scope':'national reference item'}],'evidence':[{'source_id':SOURCE,'page':43}]} for i,code in enumerate(codes[87:])]
        self.kw={'expected_local_ids':[x['id'] for x in self.local],'expected_relation_ids':[x['id'] for x in self.old],'expected_national_ids':[x['id'] for x in self.national],'expected_national_sources':[NATIONAL,'br-extra'],'expected_base_payload_sha256':_base_digest(self.local,self.old,self.national),'expected_delta_payload_sha256':_delta_digest(self.new,self.added)}
    def run_parts(self):return assemble(self.local,self.old,self.national,self.new,self.added,**self.kw)
    def test_preserves_full_base_and_national_context_without_aliasing(self):
        result=self.run_parts();self.assertEqual(result['items'],self.local+self.new+self.national);self.assertEqual(result['relations'],self.old+self.added)
        result['items'][0]['payload']['immutable']='changed';self.assertEqual(self.local[0]['payload']['immutable'],0)
    def test_missing_context_or_old_relation_rejected(self):
        self.national.pop()
        with self.assertRaises(ValueError):self.run_parts()
        self.setUp();self.old.pop()
        with self.assertRaises(ValueError):self.run_parts()
    def test_collision_and_dangling_reference_rejected(self):
        self.new[0]['id']=self.local[0]['id']
        with self.assertRaises(ValueError):self.run_parts()
        self.setUp();self.added[0]['members'][1]['item_id']='missing'
        with self.assertRaises(ValueError):self.run_parts()
    def test_foreign_member_in_old_relation_rejected(self):
        self.old[0]['members'].append({'item_id':'foreign','role':'source'})
        self.kw['expected_base_payload_sha256']=_base_digest(self.local,self.old,self.national)
        with self.assertRaises(ValueError):self.run_parts()
    def test_existing_payload_changed_without_id_change_rejected(self):
        self.old[0]['evidence'][0]['old']='changed'
        with self.assertRaises(ValueError):self.run_parts()
    def test_wrong_uf_or_mismatched_national_target_even_with_new_digest_rejected(self):
        self.new[0]['uf']='XX';self.kw['expected_delta_payload_sha256']=_delta_digest(self.new,self.added)
        with self.assertRaises(ValueError):self.run_parts()
        self.setUp();self.added[0]['members'][1]['item_id']=self.national[88]['id'];self.kw['expected_delta_payload_sha256']=_delta_digest(self.new,self.added)
        with self.assertRaises(ValueError):self.run_parts()
    def test_wrong_new_text_or_missing_evidence_even_with_new_digest_rejected(self):
        self.new[0]['text']='different';self.kw['expected_delta_payload_sha256']=_delta_digest(self.new,self.added)
        with self.assertRaises(ValueError):self.run_parts()
        self.setUp();self.added[0]['evidence']=[];self.kw['expected_delta_payload_sha256']=_delta_digest(self.new,self.added)
        with self.assertRaises(ValueError):self.run_parts()
    def test_wrong_relation_type_or_page_even_with_new_digest_rejected(self):
        self.added[0]['relation_type']='equivalencia';self.kw['expected_delta_payload_sha256']=_delta_digest(self.new,self.added)
        with self.assertRaises(ValueError):self.run_parts()
        self.setUp();self.new[0]['evidence'][0]['page']=999;self.added[0]['evidence'][0]['page']=999;self.kw['expected_delta_payload_sha256']=_delta_digest(self.new,self.added)
        with self.assertRaises(ValueError):self.run_parts()
