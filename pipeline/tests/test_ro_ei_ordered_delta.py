import copy
from pathlib import Path
import unittest
from unittest.mock import patch
import ro_ei_ordered_delta as m

ROOT=Path(__file__).resolve().parents[2]

class OrderedRoDeltaTest(unittest.TestCase):
 def test_real_pinned_source_orders_and_preserves_other_fields(self):
  before=m._read_pinned(ROOT,'adapter')
  after=m.apply_reviewed(ROOT)
  orig={x['key']:x for x in before['items']};changed={x['key']:x for x in after['items']}
  self.assertEqual(len(after['items']),len(before['items'])+1)
  for key,old,new in m.MOVES:
   self.assertEqual(changed[key]['source_order'],new)
   if old is not None:
    expected=copy.deepcopy(orig[key]);expected['source_order']=new
    self.assertEqual(changed[key],expected)
  for key in orig.keys()-{x[0] for x in m.MOVES}-{'code-p74-17-1','campo-eo-idade-03'}:
   self.assertEqual(changed[key],orig[key])
  self.assertEqual(changed['contexto-pagina-65'],orig['contexto-pagina-65'])
  self.assertEqual(changed['campo-eo-idade-03']['text'],'Crianças pequenas (4 anos a 5 anos e\n11 meses)')
  self.assertEqual(changed['campo-eo-idade-03']['evidence'][1]['excerpt'],'11 meses)')

 def test_tampered_inputs_cannot_replace_fixed_pins(self):
  original=m._read_pinned
  for key in ('adapter','patch','collision','review','base'):
   with self.subTest(key=key):
    def corrupt(root,name):
     data=original(root,name)
     if name==key:
      if name=='adapter':
       next(x for x in data['items'] if x['key']=='code-p64-12-1')['text']+=' changed'
      elif name=='patch':data['operations'][1]['after']['text']+=' changed'
      elif name=='collision':data['status']='other'
      elif name=='review':data['proposal_sha256']='x'*64
      else:data['id']='other'
     return data
    with patch.object(m,'_read_pinned',side_effect=corrupt):
     with self.assertRaises(ValueError):m.apply_reviewed(ROOT)

 def test_both_order_anchors_are_bound_to_eca(self):
  original=m._read_pinned
  for key in ('code-p64-12-1','campo-eo-idade-03'):
   with self.subTest(key=key):
    def corrupt(root,name):
     data=original(root,name)
     if name=='adapter':next(x for x in data['items'] if x['key']==key)['source_order']+=1
     return data
    with patch.object(m,'_read_pinned',side_effect=corrupt):
     with self.assertRaisesRegex(ValueError,'base preimage mismatch'):m.apply_reviewed(ROOT)

 def test_files_changed_after_review_are_rejected(self):
  with patch.object(m.hashlib,'sha256',return_value=type('H',(),{'hexdigest':lambda self:'0'*64})()):
   with self.assertRaisesRegex(ValueError,'pin mismatch'):m._read_pinned(ROOT,'patch')

if __name__=='__main__':unittest.main()
