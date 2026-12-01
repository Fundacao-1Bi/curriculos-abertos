"""Small isolated fixtures; no real source, corpus, database or receipt."""
import copy,hashlib,json,sys,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import sp_typographic_update as mod
from distribution import canonical

class UpdateTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  source={'id':mod.SOURCE_ID,'uf':'SP','sha256':'a'*64}
  manifest={'id':mod.BASE_ID,'sources':[source]};mbytes=canonical(manifest);msha=hashlib.sha256(mbytes).hexdigest()
  self.raw=[];entries={};proposals=[];samples=[]
  for n in range(19):
   ident=f'i{n:02d}';before='abc- def';after='abcdef';item={'id':ident,'source_id':mod.SOURCE_ID,'uf':'SP','code':f'C{n}',
     'text':before,'normalized_text':mod._normalize(after),'positions':[{'stage':'EF','component':'Ciencias'},{'stage':'EF','component':'Outra'}],
     'evidence':[{'page':1,'source_id':mod.SOURCE_ID,'excerpt':before}],'parent_id':'p','metadata':{'a':n}}
   entries[ident]={'payload':copy.deepcopy(item),'semantic_sha256':mod.digest(canonical(item))}
   proposals.append({'item_id':ident,'source_id':mod.SOURCE_ID,'code':item['code'],'before_text':before,
      'before_text_sha256':mod.digest(before.encode()),'proposed_text':after,'proposed_text_sha256':mod.digest(after.encode())})
   samples.append({'item_id':ident,'source_id':mod.SOURCE_ID,'uf':'SP','stage':'EF','component':'Ciencias',
                   'code':item['code'],'page':1,'artifact_sha256':'a'*64,
                   'literal_text_in_page':False,'text_sha256':mod.digest(after.encode())})
   self.raw.append(item)
  base={'base_publication':mod.BASE_ID,'base_manifest_sha256':msha,'source_id':mod.SOURCE_ID,'source_sha256':source['sha256']}
  inputs={'manifest':manifest,'preimages':{'kind':'selective-preimages-not-publication',**base,'items':entries},
    'proposal':{'kind':'isolated-proposal-not-integrated',**base,'items':proposals},
    'drafts':{'kind':'unbound-reviewed-typographic-sample-drafts',**base,'samples':samples}}
  self.pins={}
  for name,value in inputs.items():
   p=self.root/(name+'.json');p.write_bytes(canonical(value));self.pins[name]=(p.name,hashlib.sha256(p.read_bytes()).hexdigest())
  self.guard=patch.object(mod,'PINS',self.pins);self.guard.start();self.addCleanup(self.guard.stop)
  self.reviewer=patch.object(mod,'make_typographic_sample_reviewer',return_value=lambda item,source,sample:sample['literal_text_in_page'] is False and sample['text_sha256']==mod.digest(item['text'].encode()))
  self.reviewer.start();self.addCleanup(self.reviewer.stop)
 def tearDown(self):self.tmp.cleanup()
 def test_success_changes_only_text_and_does_not_modify_inputs(self):
  before=copy.deepcopy(self.raw);out=mod.prepare_sp_typographic_batch(self.root,self.raw)
  self.assertEqual(self.raw,before);self.assertEqual(out['kind'],'verified-source-delta-not-receipt');self.assertEqual(len(out['records']),19)
  for old,new in zip(before,out['records']):
   self.assertEqual(new['text'],'abcdef');self.assertEqual({k:v for k,v in old.items() if k!='text'},{k:v for k,v in new.items() if k!='text'})
  self.assertTrue(all(s['literal_text_in_page'] is False for s in out['sample_drafts']))
 def test_changed_preimage_fields_missing_duplicate_or_extra_fail(self):
  for field in ('text','code','positions','evidence','parent_id','normalized_text','metadata'):
   with self.subTest(field=field):
    altered=copy.deepcopy(self.raw);altered[0][field]='tampered'
    with self.assertRaises(ValueError):mod.prepare_sp_typographic_batch(self.root,altered)
  for changed in (self.raw[:-1],self.raw+[copy.deepcopy(self.raw[0])],self.raw+[{'id':'extra'}]):
   with self.assertRaises(ValueError):mod.prepare_sp_typographic_batch(self.root,changed)
 def test_unverified_proof_and_changed_pinned_inputs_fail(self):
  with patch.object(mod,'make_typographic_sample_reviewer',return_value=lambda *_:False):
   with self.assertRaisesRegex(ValueError,'proof failed'):mod.prepare_sp_typographic_batch(self.root,self.raw)
  p=self.root/self.pins['proposal'][0];p.write_bytes(p.read_bytes()+b' ')
  with self.assertRaisesRegex(ValueError,'hash mismatch'):mod.prepare_sp_typographic_batch(self.root,self.raw)
 def test_normalized_search_text_cannot_change_silently(self):
  # Re-pin all synthetic artifacts to ensure this is semantic, not SHA failure.
  p=self.root/self.pins['proposal'][0];v=json.loads(p.read_bytes());v['items'][0]['proposed_text']='different';v['items'][0]['proposed_text_sha256']=mod.digest(b'different');p.write_bytes(canonical(v));self.pins['proposal']=(p.name,mod.digest(p.read_bytes()))
  with self.assertRaisesRegex(ValueError,'Normalized text would change'):mod.prepare_sp_typographic_batch(self.root,self.raw)
 def test_source_plan_replaces_only_target_items_and_explicitly_invalidates_old_samples(self):
  untouched={'id':'outside','source_id':mod.SOURCE_ID,'uf':'SP','code':'ctx','text':'Contexto inalterado',
             'positions':[{'stage':'EF','component':'Ciencias'}],
             'evidence':[{'source_id':mod.SOURCE_ID,'page':1,'excerpt':'Contexto inalterado'}],
             'metadata':{'nested':[1,2]}}
  items=[copy.deepcopy(self.raw[0]),untouched,*copy.deepcopy(self.raw[1:])]
  common={'source_id':mod.SOURCE_ID,'uf':'SP','stage':'EF','page':1,'artifact_sha256':'a'*64,'literal_text_in_page':True}
  old=[{**common,'item_id':'i00','code':'C0','component':'Ciencias','text_sha256':'old'},
       {**common,'item_id':'i00','code':'C0','component':'Outra','text_sha256':'old'},
       {**common,'item_id':'outside','code':'ctx','component':'Ciencias','text_sha256':'keep'}]
  before_items=copy.deepcopy(items);before_samples=copy.deepcopy(old)
  plan=mod.apply_sp_batch_to_source(self.root,items,old)
  self.assertEqual(items,before_items);self.assertEqual(old,before_samples)
  self.assertEqual([r['id'] for r in plan['items']],[r['id'] for r in items]);self.assertEqual(plan['items'][1],untouched)
  self.assertEqual(len(plan['changed_item_ids']),19);self.assertEqual(len(plan['invalidated_samples']),2)
  self.assertEqual({x['reason'] for x in plan['invalidated_samples']},{'replaced_by_reviewed_draft','changed_item_requires_new_sample'})
  self.assertEqual(next(x for x in plan['samples'] if x['item_id']=='outside'),old[-1]);self.assertEqual(len(plan['samples']),20)
  self.assertTrue(all(x['literal_text_in_page'] is False for x in plan['samples'] if x['item_id']!='outside'))
 def test_source_plan_rejects_ambiguous_samples_and_changed_source_items(self):
  sample={'item_id':'i00','source_id':mod.SOURCE_ID,'uf':'SP','stage':'EF','component':'Ciencias',
          'code':'C0','page':1,'artifact_sha256':'a'*64,'literal_text_in_page':True}
  for invalid in ([sample,copy.deepcopy(sample)],[{**sample,'item_id':'missing'}],[{**sample,'source_id':'other'}]):
   with self.subTest(invalid=invalid):
    with self.assertRaises(ValueError):mod.apply_sp_batch_to_source(self.root,copy.deepcopy(self.raw),invalid)
  changed=copy.deepcopy(self.raw);changed[0]['metadata']['a']=999
  with self.assertRaisesRegex(ValueError,'preimage'):mod.apply_sp_batch_to_source(self.root,changed,[])
 def test_import_does_not_replace_process_signal_handlers(self):
  script="""import signal,sys
def custom(*args): pass
signal.signal(signal.SIGTERM,custom);signal.signal(signal.SIGINT,custom)
sys.path.insert(0,'pipeline')
import sp_typographic_update
assert signal.getsignal(signal.SIGTERM) is custom
assert signal.getsignal(signal.SIGINT) is custom
"""
  result=subprocess.run([sys.executable,'-c',script],capture_output=True,text=True,check=False)
  self.assertEqual(result.returncode,0,result.stderr)
 def test_changed_normalizer_syntax_requires_explicit_review(self):
  changed=self.root/'changed-ingest.py';changed.write_text('def normalize(text):\n    return text\n')
  with patch.object(mod,'_RUNTIME_PATHS',(*mod._RUNTIME_PATHS[:-1],changed)):
   with self.assertRaisesRegex(ValueError,'normalizer changed'):mod._assert_normalizer_contract()

if __name__=='__main__':unittest.main()
