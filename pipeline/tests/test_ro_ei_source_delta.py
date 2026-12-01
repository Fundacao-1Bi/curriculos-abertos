import copy,unittest
from ro_ei_source_delta import prepare,apply_to_adapter,canonical,NEW_ID

class RoEiDeltaTest(unittest.TestCase):
 def setUp(self):
  old={'key':'code-p74-17-1','text':'palmas. \n77','evidence':[{'excerpt':'palmas. \n77','bbox':[0,0,9,9]}],'code':'code','parent_key':'untouched'}
  new=copy.deepcopy(old);new['text']='palmas.';new['evidence'][0]['excerpt']='palmas.';new['evidence'][0]['bbox']=[0,0,8,8]
  pos=[{'stage':'EI','age_group':'group'}]
  import hashlib
  self.a={'source_id':'ro-rcro-ei','artifact_sha256':'source','items':[old,{'key':'campo-eo-idade-02'},{'key':'code-p65-18-1','positions':pos},{'key':'contexto-pagina-65','text':'context'},{'key':'conflict','parent_key':'old'}]}
  self.f={'source_id':'ro-rcro-ei','source_sha256':'source','changes':[{'key':old['key'],'before_sha256':canonical(old),'after_sha256':canonical(new),'after':new,'source_proof':{'body_bbox':[0,0,8,8]}}]}
  self.m={'source_id':'ro-rcro-ei','source_sha256':'source','proposed_item_id':NEW_ID,'context_retained':{'key':'contexto-pagina-65','text_sha256':hashlib.sha256(b'context').hexdigest()},'proposed_item':{'key':'manual-p65-ei02o07-3','source_id':'ro-rcro-ei','kind':'objetivo_aprendizagem','code':'RO.EI02O07.3','parent_key':'campo-eo-idade-02','text':'Desenvolver a capacidade de trabalhar e conviver em grupo.','positions':pos,'page':65,'evidence':[{'source_id':'ro-rcro-ei','page':65,'bbox':[1,1,2,2],'excerpt':'Desenvolver a capacidade de trabalhar e conviver em grupo.'},{'source_id':'ro-rcro-ei','page':65,'bbox':[0,1,1,2],'excerpt':'RO.EI02O07.3'}],'source_context':{}},'geometry':{'text_bbox':[1,1,2,2],'code_bbox':[0,1,1,2]}}
  self.c={'status':'clear','proposed_id':NEW_ID,'printed_code':'RO.EI02O07.3','id_collisions':[],'same_source_exact_code_matches':[]}
 def test_patch_is_bounded_and_inputs_unchanged(self):
  before=copy.deepcopy(self.a); p=prepare(self.a,self.f,self.m,self.c)
  self.assertEqual(self.a,before);self.assertEqual(len(p['operations']),2)
  self.assertEqual(p['operations'][0]['after']['text'],'palmas.')
  self.assertEqual(p['operations'][1]['after']['code'],'RO.EI02O07.3')
  self.assertIn('19 age/parent',p['excluded'])
 def test_stale_and_collision_rejected(self):
  self.a['items'][0]['text']='changed'
  with self.assertRaises(ValueError):prepare(self.a,self.f,self.m,self.c)
  self.setUp();self.c['id_collisions']=[{'id':NEW_ID}]
  with self.assertRaises(ValueError):prepare(self.a,self.f,self.m,self.c)
 def test_unapproved_changes_and_new_existing_key_rejected(self):
  self.f['changes'][0]['after']['parent_key']='tampered';self.f['changes'][0]['after_sha256']=canonical(self.f['changes'][0]['after'])
  with self.assertRaises(ValueError):prepare(self.a,self.f,self.m,self.c)
  self.setUp();self.a['items'].append({'key':'manual-p65-ei02o07-3'})
  with self.assertRaises(ValueError):prepare(self.a,self.f,self.m,self.c)

 def test_application_is_atomic_and_preserves_every_other_item(self):
  original=copy.deepcopy(self.a); patch=prepare(self.a,self.f,self.m,self.c)
  adapter_hash=canonical(self.a);patch_hash=canonical(patch)
  result=apply_to_adapter(self.a,patch,expected_adapter_sha256=adapter_hash,expected_patch_sha256=patch_hash)
  self.assertEqual(self.a,original)
  self.assertEqual(result['items'][1:-1],original['items'][1:])
  self.assertEqual(result['items'][-1]['key'],'manual-p65-ei02o07-3')
  self.assertEqual(result['items'][0]['text'],'palmas.')
  self.a['items'][0]['text']='different'
  failed=copy.deepcopy(self.a)
  with self.assertRaises(ValueError):apply_to_adapter(self.a,patch,expected_adapter_sha256=adapter_hash,expected_patch_sha256=patch_hash)
  self.assertEqual(self.a,failed)

 def test_full_pins_reject_tampering_in_page_position_bbox_and_context(self):
  patch=prepare(self.a,self.f,self.m,self.c); ah=canonical(self.a);ph=canonical(patch)
  for field,value in [('page',66),('positions',[{'stage':'EM'}])]:
   bad=copy.deepcopy(patch);bad['operations'][1]['after'][field]=value
   with self.assertRaises(ValueError):apply_to_adapter(self.a,bad,expected_adapter_sha256=ah,expected_patch_sha256=ph)
  bad=copy.deepcopy(patch);bad['operations'][0]['after']['evidence'][0]['bbox']=[0,0,999,999]
  with self.assertRaises(ValueError):apply_to_adapter(self.a,bad,expected_adapter_sha256=ah,expected_patch_sha256=ph)
  changed=copy.deepcopy(self.a);changed['items'][3]['text']='tampered'
  with self.assertRaises(ValueError):apply_to_adapter(changed,patch,expected_adapter_sha256=ah,expected_patch_sha256=ph)
  self.m['proposed_item']['page']=66
  with self.assertRaises(ValueError):prepare(self.a,self.f,self.m,self.c)
