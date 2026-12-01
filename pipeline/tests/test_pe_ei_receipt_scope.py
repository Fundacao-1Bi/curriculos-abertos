import copy
import unittest
from pe_ei_position_update import SOURCE, BASE, canonical, sha
from pe_ei_receipt_scope import PDF_SHA, DELTA_SHA, bind_drafts

class ReceiptDraftTests(unittest.TestCase):
 def fixture(self):
  items=[];drafts=[]
  for n in range(14):
   pos={'stage':'EI','component':f'field {n//3}','age_group':f'age {n%3}',
        'position_evidence':{'source_id':SOURCE,'page':85,'excerpt':'legend'},
        'component_heading_evidence':{'source_id':SOURCE,'page':n+1,'excerpt':'header'}}
   item={'id':str(n),'source_id':SOURCE,'uf':'PE','code':f'C{n}','text':f'text {n}',
         'positions':[pos],'evidence':[{'source_id':SOURCE,'page':n+1}]}
   items.append(item);drafts.append({'item_id':item['id'],'code':item['code'],'page':n+1,
    'text_sha256':sha(item['text'].encode()),'postimage_sha256':sha(canonical(item)),
    'post_positions':[pos],'status':'virtual_draft_not_accepted'})
  return {'publication':BASE,'source_id':SOURCE,'status':'virtual_drafts_not_accepted',
          'pins':{'position-delta-proposal.json':DELTA_SHA},'samples':drafts},items,{'id':SOURCE,'sha256':PDF_SHA,'uf':'PE'}
 def test_drafts_remain_unaccepted(self):
  binding,items,source=self.fixture(); out=bind_drafts(binding,items,source)
  self.assertEqual(len(out),14);self.assertTrue(all(x['status']=='draft_unaccepted_requires_documentary_gate' for x in out))
 def test_wrong_or_ambiguous_binding_rejected(self):
  binding,items,source=self.fixture()
  for field,value in [('page',True),('code','other'),('text_sha256','0'*64)]:
   changed=copy.deepcopy(binding);changed['samples'][0][field]=value
   with self.assertRaises(ValueError):bind_drafts(changed,items,source)
  changed=copy.deepcopy(binding);changed['samples'][1]=copy.deepcopy(changed['samples'][0])
  with self.assertRaises(ValueError):bind_drafts(changed,items,source)
  with self.assertRaises(ValueError):bind_drafts(binding,items,{**source,'sha256':'0'*64})
if __name__=='__main__':unittest.main()
