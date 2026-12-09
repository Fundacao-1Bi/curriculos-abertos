"""Race controls for read-only receipt reconciliation snapshots."""
import hashlib,importlib.util,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('qa_receipt_snapshot',ROOT/'scripts/qa-receipt-snapshot.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class SnapshotTest(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name).resolve();self.run='qa-fixture-123';self.pub='ca-'+'a'*20
  self.run_dir=self.root/'var/jobs'/self.run;self.run_dir.mkdir(parents=True);self.bundles=self.root/'data/bundles';self.bundles.mkdir(parents=True);(self.bundles/self.pub).mkdir()
  self.owner={'pid':123,'start':'owner','host':'host'};watchdog={'pid':124,'start':'watchdog','host':'host'};child={'pid':125,'start':'child','host':'host'}
  self.private('ready.json',{'schema':'curriculos/qa-command-watchdog-v1','run_id':self.run,'process':watchdog,'parent':self.owner})
  self.private('child.json',{'schema':'curriculos/qa-command-watchdog-v1','run_id':self.run,'process':child,'parent':watchdog,'child_pid':125,'process_group':125})
  directory=f'data/bundles/{self.pub}';manifest=f'data/bundles/{self.pub}.manifest.json';shard=f'{directory}/items-0001.jsonl.gz'
  self.plan={'publication':self.pub,'directory':directory,'manifest_path':manifest,'manifest_temporary_path':manifest+'.tmp','manifest_checksum_path':manifest+'.sha256','metadata_sha256':'b'*64,'identity_payload_sha256':'c'*64,'items_jsonl_sha256':'d'*64,'relations_jsonl_sha256':'e'*64,'item_count':1,'relation_count':0,'total_decoded_bytes':3,'shards':[{'kind':'items','path':shard,'temporary_path':shard+'.tmp','checksum_path':shard+'.sha256','records':1,'decoded_bytes':3}]}
  plan_json=json.dumps(self.plan,sort_keys=True,separators=(',',':'));paths=sorted([manifest,manifest+'.tmp',manifest+'.sha256',shard,shard+'.tmp',shard+'.sha256'])
  self.private('intent.json',{'schema':'curriculos/receipt-intent-v2','run_id':self.run,'publication':self.pub,'directory':directory,'paths':paths,'owner_pid':125,'plan_json':plan_json,'plan_sha256':hashlib.sha256(plan_json.encode()).hexdigest()})
  self.req={'root':str(self.root),'run_id':self.run,'owner':self.owner,'journals':[{'name':'intent.json'}],'processes':[{'ready':'ready.json','child':'child.json'}]}
 def tearDown(self):self.temp.cleanup()
 def private(self,name,value):
  path=self.run_dir/name;path.write_text(json.dumps(value));path.chmod(0o600)
 def setup_child_intent(self):
  workspace=self.run_dir/'receipt-workspace';workspace.mkdir(mode=0o700)
  bundles=workspace/'data/bundles';bundles.mkdir(parents=True)
  (bundles/self.pub).mkdir()
  info=workspace.stat()
  row={'path':str(workspace),'owned':True,'status':'created','disposition':'retain','device':str(info.st_dev),'inode':str(info.st_ino)}
  self.req['workspaces']=[row]
  intent=json.loads((self.run_dir/'intent.json').read_text())
  intent.update({'schema':'curriculos/receipt-intent-v4','template_path':f'var/jobs/{self.run}/receipt-template-'+('b'*32),
                 'workspace':{'path':f'var/jobs/{self.run}/receipt-workspace','device':row['device'],'inode':row['inode']}})
  self.private('intent.json',intent)
  return workspace,bundles,row
 def test_child_intent_inventories_registered_root_not_parent(self):
  workspace,bundles,_=self.setup_child_intent()
  parent_file=self.bundles/(self.pub+'.manifest.json');parent_file.write_bytes(b'parent')
  child_file=bundles/(self.pub+'.manifest.json');child_file.write_bytes(b'child')
  result=module.snapshot(self.req)
  selected=[r for r in result if r['path'].endswith('.manifest.json') and r['exists']]
  self.assertEqual(len(selected),1)
  self.assertEqual(selected[0]['path'],f'var/jobs/{self.run}/receipt-workspace/data/bundles/{self.pub}.manifest.json')
  self.assertEqual(selected[0]['sha256'],hashlib.sha256(b'child').hexdigest())
  self.assertEqual(parent_file.read_bytes(),b'parent')
 def test_interrupted_directory_reservation_must_be_planned_and_empty(self):
  self.setup_child_intent()
  intent=json.loads((self.run_dir/'intent.json').read_text())
  template=self.root/intent['template_path'];template.mkdir(mode=0o700)
  staged=template/'reservation';staged.mkdir(mode=0o700)
  with self.assertRaises(module.SnapshotError):module.snapshot(self.req)
  intent['reservation_path']=intent['template_path']+'/reservation';self.private('intent.json',intent)
  outputs=module.snapshot(self.req)
  self.assertEqual([r['ino'] for r in outputs if r['path']==intent['reservation_path']],[str(staged.stat().st_ino)])
  (staged/'unexpected').touch()
  with self.assertRaises(module.SnapshotError):module.snapshot(self.req)
 def test_child_intent_refuses_unregistered_or_replaced_root(self):
  workspace,_,row=self.setup_child_intent()
  self.req['workspaces']=[]
  with self.assertRaises(module.SnapshotError):module.snapshot(self.req)
  self.req['workspaces']=[row,row]
  with self.assertRaises(module.SnapshotError):module.snapshot(self.req)
  self.req['workspaces']=[row]
  workspace.rename(self.run_dir/'old-workspace');workspace.mkdir(mode=0o700)
  with self.assertRaises(module.SnapshotError):module.snapshot(self.req)
 def test_child_intent_rejects_unsafe_root_and_permissions(self):
  workspace,_,row=self.setup_child_intent()
  workspace.chmod(0o755)
  with self.assertRaises(module.SnapshotError):module.snapshot(self.req)
  workspace.chmod(0o700)
  workspace.rename(self.run_dir/'old-workspace');workspace.symlink_to(self.run_dir/'old-workspace',target_is_directory=True)
  with self.assertRaises(OSError):module.snapshot(self.req)
 def test_directory_swap_between_stat_and_open_is_rejected(self):
  real_open=os.open;done=False
  def racing_open(path,flags,*args,**kwargs):
   nonlocal done
   if path==self.pub and not done:
    done=True;(self.bundles/self.pub).rename(self.bundles/'displaced');(self.bundles/self.pub).mkdir()
   return real_open(path,flags,*args,**kwargs)
  with patch.object(module.os,'open',side_effect=racing_open):
   with self.assertRaisesRegex(module.SnapshotError,'directory changed'):module.snapshot(self.req)
  self.assertTrue(done)
 def test_swapped_jobs_ancestor_symlink_is_never_followed(self):
  real_open=os.open;done=False
  def racing_open(path,flags,*args,**kwargs):
   nonlocal done
   if path=='jobs' and not done:
    done=True;(self.root/'var/jobs').rename(self.root/'var/displaced');(self.root/'var/jobs').symlink_to(self.root/'var/displaced',target_is_directory=True)
   return real_open(path,flags,*args,**kwargs)
  with patch.object(module.os,'open',side_effect=racing_open):
   with self.assertRaises(OSError):module.snapshot(self.req)
  self.assertTrue(done)
if __name__=='__main__':unittest.main()
