import hashlib,importlib.util,json,os,tempfile,unittest
from pathlib import Path

SCRIPT=Path(__file__).resolve().parents[2]/'scripts/qa-preclaim-adjudicate.py'
spec=importlib.util.spec_from_file_location('qa_preclaim_adjudicate',SCRIPT)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class PreclaimInventoryTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
  (self.root/'pipeline/__pycache__').mkdir(parents=True)
  (self.root/'pipeline/a.py').write_bytes(b'source')
  (self.root/'pipeline/__pycache__/a.pyc').write_bytes(b'compiled')
  self.declared={'pipeline':{'kind':'reviewed-input-directory'},'pipeline/a.py':{'kind':'reviewed-input-file','bytes':6,'sha256':hashlib.sha256(b'source').hexdigest()}}
  self.pyc={'a.pyc':hashlib.sha256(b'compiled').hexdigest()}
 def tearDown(self):self.temp.cleanup()
 def inspect(self):
  fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
  try:return module.inspect_tree(fd,self.declared,self.pyc)
  finally:os.close(fd)
 def test_exact_inputs_and_cache_are_retained(self):
  result=self.inspect();self.assertEqual(len(result),2);self.assertEqual(next(r['sha256'] for r in result if r['type']=='file'),self.pyc['a.pyc'])
 def test_unknown_missing_and_changed_are_refused(self):
  (self.root/'extra').write_bytes(b'x')
  with self.assertRaisesRegex(ValueError,'unregistered'):self.inspect()
  (self.root/'extra').unlink();(self.root/'pipeline/a.py').write_bytes(b'changed')
  with self.assertRaisesRegex(ValueError,'input bytes'):self.inspect()
  (self.root/'pipeline/a.py').unlink()
  with self.assertRaisesRegex(ValueError,'missing'):self.inspect()
 def test_symlink_and_changed_cache_are_refused(self):
  (self.root/'pipeline/__pycache__/a.pyc').write_bytes(b'changed')
  with self.assertRaisesRegex(ValueError,'changed cache'):self.inspect()
  (self.root/'pipeline/__pycache__/a.pyc').unlink();(self.root/'pipeline/__pycache__/a.pyc').symlink_to(self.root/'pipeline/a.py')
  with self.assertRaisesRegex(ValueError,'symlink'):self.inspect()
 def test_adjudication_rejects_other_run_or_nonfailed_record(self):
  request={'root':str(self.root.resolve()),'run_id':'qa-reviewed-to-other','status':'failed','pipeline_sha256':module.PIPELINE}
  with self.assertRaisesRegex(ValueError,'wrong run'):module.adjudicate(request)
  request.update(run_id=module.RUN,status='running')
  with self.assertRaisesRegex(ValueError,'wrong run'):module.adjudicate(request)
 def test_watchdog_proofs_share_exact_command_identity(self):
  names=[n for n in module.PROOFS if n.startswith('command-')]
  self.assertEqual(len(names),3)
  self.assertEqual(len({n.rsplit('.',2)[0] for n in names}),1)
 def test_inputs_and_workspace_must_match_pinned_completion(self):
  workspace={'kind':'receipt-workspace','status':'created','owned':True,'disposition':'retain','metadata':{'device':'1','inode':'2'}}
  input_row={'kind':'reviewed-input-file','path':'/child/a','status':'retained','owned':True,'disposition':'retain','metadata':{'bytes':1,'sha256':'a'*64}}
  completion={'id':module.RUN,'status':'failed','resources':[workspace,input_row]}
  request={'device':'1','inode':'2','inputs':[{'kind':'reviewed-input-file','path':'/child/a','bytes':1,'sha256':'a'*64}]}
  module.validate_completion(completion,request)
  request['inputs'][0]['sha256']='b'*64
  with self.assertRaisesRegex(ValueError,'inputs differ'):module.validate_completion(completion,request)
  request['inputs'][0]['sha256']='a'*64;request['inode']='3'
  with self.assertRaisesRegex(ValueError,'workspace differs'):module.validate_completion(completion,request)
 def test_adjudication_requires_pinned_completion_and_no_journal(self):
  run='qa-reviewed-to-fixture'; run_dir=self.root.resolve()/'var/jobs'/run; child=run_dir/'receipt-workspace';child.mkdir(parents=True,mode=0o700)
  (child/'pipeline/__pycache__').mkdir(parents=True);(child/'pipeline/a.py').write_bytes(b'source');(child/'pipeline/__pycache__/a.pyc').write_bytes(b'compiled')
  st=child.stat();meta={'device':str(st.st_dev),'inode':str(st.st_ino)}
  workspace={'kind':'receipt-workspace','path':str(child),'status':'created','owned':True,'disposition':'retain','metadata':meta}
  inputs=[{'kind':'reviewed-input-directory','path':str(child/'pipeline'),'bytes':None,'sha256':None},{'kind':'reviewed-input-file','path':str(child/'pipeline/a.py'),'bytes':6,'sha256':hashlib.sha256(b'source').hexdigest()}]
  completion={'id':run,'status':'failed','resources':[workspace,*[{'kind':r['kind'],'path':r['path'],'status':'retained','owned':True,'disposition':'retain','metadata':{'bytes':r['bytes'],'sha256':r['sha256']}} for r in inputs]]}
  proofs={'completion-test.json':json.dumps(completion).encode(),'command.result.json':b'proof'}
  old=(module.RUN,module.PROOFS,module.PYC)
  try:
   module.RUN=run;module.PROOFS={name:hashlib.sha256(data).hexdigest() for name,data in proofs.items()};module.PYC={'a.pyc':hashlib.sha256(b'compiled').hexdigest()}
   for name,data in proofs.items():
    path=run_dir/name;path.write_bytes(data);path.chmod(0o600)
   req={'root':str(self.root.resolve()),'run_id':run,'status':'failed','pipeline_sha256':module.PIPELINE,'device':meta['device'],'inode':meta['inode'],'inputs':inputs}
   self.assertEqual(len(module.adjudicate(req)),2)
   (run_dir/'receipt-intent.json').write_text('{}')
   with self.assertRaisesRegex(ValueError,'journal or template'):module.adjudicate(req)
   (run_dir/'receipt-intent.json').unlink()
   (run_dir/'completion-test.json').write_text('{}')
   with self.assertRaisesRegex(ValueError,'phase proof differs'):module.adjudicate(req)
  finally:module.RUN,module.PROOFS,module.PYC=old

if __name__=='__main__':unittest.main()
