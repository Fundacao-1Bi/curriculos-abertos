import copy
import hashlib
import unittest
from sc_ei_receipt_scope import bind_occurrences
from sc_ei_typography_delta import canonical


def fixture():
    source={'id':'sc','uf':'SC','sha256':'a'*64}
    binding={'source_id':'sc','publication':'base','manifest_sha256':'b'*64,'pdf_sha256':'a'*64,
             'source_occurrences':2,'source_minus_candidate':[],'candidate_minus_source':[],'bindings':[]}
    items=[];delta={'patch':[]}
    for n in range(2):
        page=n+1; text=f'text {n}';bbox=[1,2,3,4]; pos=[{'stage':'EI','component':'field','age_group':None}]
        item={'id':f'i{n}','source_id':'sc','uf':'SC','code':f'code{n}','text':text,'positions':pos,
              'evidence':[{'source_id':'sc','page':page,'bbox':bbox,'excerpt':text}]}
        before=text
        if n==1:
            before='old text'; delta['patch'].append({'item_id':item['id'],'before_text':before,
                'after_text':text,'postimage_sha256':hashlib.sha256(canonical(item)).hexdigest()})
        h=hashlib.sha256(before.encode()).hexdigest()
        binding['bindings'].append({'id':item['id'],'code':item['code'],'page':page,'positions':copy.deepcopy(pos),
            'clips':[{'bbox':bbox,'text_sha256':h,'excerpt_sha256':h}]})
        items.append(item)
    return binding,items,source,delta


def bind(b,i,s,d):
    return bind_occurrences(b,i,s,d,expected_source='sc',expected_base='base',expected_base_sha='b'*64,expected_count=2)


class ScopeTest(unittest.TestCase):
    def test_binds_unaccepted_occurrences_without_inferring_age(self):
        b,i,s,d=fixture(); result=bind(b,i,s,d)
        self.assertEqual(len(result),2)
        self.assertTrue(all(row['status']=='draft_unaccepted_requires_documentary_gate' for row in result))
        self.assertIsNone(result[0]['positions'][0]['age_group'])
        result[0]['positions'][0]['stage']='changed'
        self.assertEqual(i[0]['positions'][0]['stage'],'EI')
    def test_rejects_binding_or_record_mutations(self):
        for mutation in ('base','code','page_bool','page','bbox','position','text','postimage','duplicate','count'):
            b,i,s,d=fixture()
            if mutation=='base': b['manifest_sha256']='c'*64
            if mutation=='code': i[0]['code']='other'
            if mutation=='page_bool': b['bindings'][0]['page']=True
            if mutation=='page': b['bindings'][0]['page']=9
            if mutation=='bbox': b['bindings'][0]['clips'][0]['bbox']=[4,3,2,1]
            if mutation=='position': i[0]['positions'][0]['age_group']='inferred'
            if mutation=='text': i[0]['text']='different'
            if mutation=='postimage': i[1]['extra']='different'
            if mutation=='duplicate': b['bindings'][1]=copy.deepcopy(b['bindings'][0])
            if mutation=='count': b['source_occurrences']=1
            with self.subTest(mutation=mutation),self.assertRaises(ValueError): bind(b,i,s,d)

if __name__=='__main__': unittest.main()
