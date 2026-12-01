import copy
import hashlib
import unittest
from ms_ei_receipt_scope import AGE_GROUPS, bind_sample_drafts


def fixture():
    source={'id':'ms','uf':'MS','sha256':'a'*64}
    binding={'publication':'base','source_id':'ms','inputs':{'bundle':{'sha256':'b'*64},'pdf':{'sha256':'a'*64}},'sample_drafts':[]}
    items=[]
    for n in range(15):
        component='field'+str(n//3); age='age'+str(n%3); page=n+1; text='text'+str(n)
        evidence=[{'source_id':'ms','page':page}]
        position={'stage':'EI','component':component,'age_group':age,
                  'position_evidence':{'source_id':'ms','page':page,'section':'heading'+str(n//3),'excerpt':age}}
        item={'id':'i'+str(n),'source_id':'ms','uf':'MS','code':'c'+str(n),'text':text,
              'positions':[position],'evidence':evidence}
        items.append(item)
        binding['sample_drafts'].append({'item_id':item['id'],'stored_code':item['code'],
            'text_sha256':hashlib.sha256(text.encode()).hexdigest(),'page':page,
            'component_in_eca':[component],'age_header':age,'field_heading':'heading'+str(n//3)})
    return binding,items,source


def bind(b,i,s):
    return bind_sample_drafts(b,i,s,expected_source='ms',expected_base='base',expected_base_sha='b'*64)


class SamplesTest(unittest.TestCase):
    def test_searchable_group_keeps_literal_header_binding(self):
        b,i,s=fixture(); headers=list(AGE_GROUPS)
        for n,(draft,item) in enumerate(zip(b['sample_drafts'],i)):
            header=headers[n%3]
            draft['age_header']=header
            position=item['positions'][0]
            position['age_group']=AGE_GROUPS[header]
            position['age_label']=header
            position['position_evidence']['excerpt']=header
        result=bind(b,i,s)
        self.assertEqual(len(result),15)
        self.assertEqual(result[0]['positions'][0]['age_label'],headers[0])
        for field,value in [('age_group',AGE_GROUPS[headers[1]]),('age_label',headers[1])]:
            changed=copy.deepcopy(i); changed[0]['positions'][0][field]=value
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,'position mismatch'):
                bind(b,changed,s)

    def test_binds_each_stratum_without_claiming_approval(self):
        b,i,s=fixture(); out=bind(b,i,s)
        self.assertEqual(len(out),15)
        self.assertTrue(all(x['status']=='draft_unaccepted_requires_documentary_gate' for x in out))
        out[0]['positions'][0]['age_group']='changed'
        self.assertEqual(i[0]['positions'][0]['age_group'],'age0')
    def test_rejects_item_text_code_page_and_position_changes(self):
        for change in ('text','code','page','position','position_evidence','position_page_bool'):
            b,i,s=fixture()
            if change=='text': i[0]['text']='different'
            if change=='code': i[0]['code']='different'
            if change=='page': b['sample_drafts'][0]['page']=True
            if change=='position': i[0]['positions'][0]['age_group']='different'
            if change=='position_evidence': i[0]['positions'][0]['position_evidence']['page']=99
            if change=='position_page_bool': i[0]['positions'][0]['position_evidence']['page']=True
            with self.subTest(change=change),self.assertRaises(ValueError): bind(b,i,s)
    def test_rejects_duplicate_stratum_and_untrusted_binding(self):
        b,i,s=fixture(); b['sample_drafts'][1]=copy.deepcopy(b['sample_drafts'][0])
        with self.assertRaises(ValueError): bind(b,i,s)
        b,i,s=fixture(); b['inputs']['bundle']['sha256']='c'*64
        with self.assertRaises(ValueError): bind(b,i,s)

if __name__ == '__main__': unittest.main()
