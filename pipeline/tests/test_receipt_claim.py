"""Fixture-only process/crash tests: no QA resources or real bundles are touched."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import receipt_claim as claim

TOKEN='fixture-token-not-a-secret'
import distribution
from receipt_resource_plan import plan_receipt_resources
from receipt_fixture_data import META, ITEM, SCHEMA
ITEMS=[ITEM]
PLAN=plan_receipt_resources(META,ITEMS,[])
PUB=PLAN['publication']



def write_private(path,value):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as stream:
        json.dump(value,stream);stream.flush();os.fsync(stream.fileno())


def helper_watchdog(root,run_id,index,mode,token):
    root=Path(root);d=root/'var/jobs'/run_id
    parent=claim._identity(os.getppid());my=claim._identity(os.getpid())
    write_private(d/f'ready-{index}.json',{'schema':'curriculos/qa-command-watchdog-v1','run_id':run_id,'process':my,'parent':parent})
    p=subprocess.Popen([sys.executable,__file__,'worker',str(root),run_id,str(index),mode,token],start_new_session=True)
    write_private(d/f'child-{index}.json',{'schema':'curriculos/qa-command-watchdog-v1','run_id':run_id,'process':claim._identity(p.pid),'parent':my,'child_pid':p.pid,'process_group':p.pid})
    return p.wait()


def helper_worker(root,run_id,index,mode,token):
    root=Path(root); journal=f'var/jobs/{run_id}/journal-{index}.json'
    path=root/'var/jobs'/run_id/f'child-{index}.json'
    for _ in range(200):
        if path.exists() and path.stat().st_size:break
        time.sleep(0.01)
    if mode in ('run_ancestor_swap','bundles_ancestor_swap'):
        original_write=claim._exclusive_write_at
        def swap_ancestor(fd,name,data):
            if name.startswith('journal-'):
                target=(root/'var/jobs'/run_id) if mode=='run_ancestor_swap' else (root/'data/bundles')
                target.rename(target.with_name(target.name+'-moved'))
                target.symlink_to(root/'foreign',target_is_directory=True)
            return original_write(fd,name,data)
        claim._exclusive_write_at=swap_ancestor
    if mode=='crash_before_mkdir':
        original_write=claim._exclusive_write_at
        def crash_after_journal(fd,name,data):
            original_write(fd,name,data)
            if name.startswith('journal-'):os._exit(77)
        claim._exclusive_write_at=crash_after_journal
    if mode=='directory_open_swap':
        original_reserve=claim._reserve_directory
        def swap_created_directory(fd,parent,name,nonce):
            original_reserve(fd,parent,name,nonce)
            if name==PLAN['publication']:
                (root/PLAN['directory']).rename(root/(PLAN['directory']+'-moved'))
                (root/'foreign').rename(root/PLAN['directory'])
        claim._reserve_directory=swap_created_directory
    if mode in ('child_writer','child_crash'):
        from receipt_guarded_writer import write_claimed_receipt
        c=claim.ReceiptClaim(root,run_id,token,journal,PLAN,child_workspace=True)
        if mode=='child_crash':os._exit(78)
        write_claimed_receipt(c,META,ITEMS,[])
        return 0
    if mode in ('guarded_writer','schema_invalid','orphan_parent','bad_schema_pin'):
        from receipt_resource_plan import plan_receipt_resources
        from receipt_guarded_writer import write_claimed_receipt
        metadata=json.loads(json.dumps(META))
        items=json.loads(json.dumps(ITEMS))
        if mode=='schema_invalid':items[0].pop('text')
        if mode=='orphan_parent':items[0]['parent_id']='missing'
        if mode=='bad_schema_pin':metadata['schema_sha256']='0'*64
        planned=plan_receipt_resources(metadata,items,[])
        c=claim.ReceiptClaim(root,run_id,token,journal,planned)
        write_claimed_receipt(c,metadata,items,[])
        return 0
    c=claim.ReceiptClaim(root,run_id,token,journal,PLAN)
    if mode=='crash_after_mkdir':os._exit(78)
    if mode=='directory_swap':
        original=claim._exclusive_write_at
        def swap(parent_fd,name,data):
            if name.startswith('items-'):
                (root/PLAN['directory']).rename(root/(PLAN['directory']+'-moved'))
                (root/PLAN['directory']).symlink_to(root/'foreign',target_is_directory=True)
            return original(parent_fd,name,data)
        claim._exclusive_write_at=swap
    if mode=='lease_revoked':
        (root/'var/qa-executor.lock.json').unlink()
    temp=PLAN['manifest_temporary_path'];checksum=PLAN['manifest_checksum_path'];final=PLAN['manifest_path']
    shard=PLAN['shards'][0];raw=distribution.canonical(ITEMS[0])+b'\n';data=gzip.compress(raw,mtime=0);digest=hashlib.sha256(data).hexdigest()
    if mode!='missing_shard':
        c.create(shard['path'],data)
        c.create(shard['checksum_path'],(('0'*64 if mode=='bad_shard_checksum' else digest)+'  '+Path(shard['path']).name+'\n').encode())
    part={'kind':'items','path':shard['path'],'sha256':digest,'bytes':len(data),'decoded_sha256':hashlib.sha256(raw).hexdigest(),'decoded_bytes':len(raw),'records':1}
    _,identity=distribution.identity({k:v for k,v in META.items() if k not in ('id','created_at')},ITEMS,[])
    manifest={**META,'id':PUB,'format':'curriculos-abertos/sharded-v1','parts':[part],
              'item_count':1,'source_count':1,'relation_count':0,
              'content_identity':{'algorithm':'sha256-of-canonical-metadata-and-jsonl-collection-digests',
               'sha256':hashlib.sha256(distribution.canonical(identity)).hexdigest(),
               'items_jsonl_sha256':identity['items_jsonl_sha256'],
               'relations_jsonl_sha256':identity['relations_jsonl_sha256']}}
    if mode=='bad_manifest_identity':manifest['content_identity']['sha256']='0'*64
    if mode=='changed_created_at':manifest['created_at']='tampered'
    payload=json.dumps(manifest).encode();c.create(temp,payload)
    digest=hashlib.sha256(payload).hexdigest();c.create(checksum,(digest+'  '+Path(final).name+'\n').encode())
    if mode=='manifest_race':
        (root/final).write_bytes(b'foreign')
        try:c.commit_manifest()
        except FileExistsError:return 0 if (root/final).read_bytes()==b'foreign' else 5
        return 6
    if mode=='manifest_source_swap':
        original_publish=claim._publish_manifest
        def swap_source(fd,directory_fd,name,validated_bytes):
            path=root/temp
            path.rename(path.with_name(path.name+'-moved'))
            path.write_bytes(b'foreign')
            original_publish(fd,directory_fd,name,validated_bytes)
        claim._publish_manifest=swap_source
        c.commit_manifest()
        return 0 if (root/final).read_bytes()==payload else 7
    c.commit_manifest()
    return 0


class ReceiptClaimTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name).resolve();self.run='qa-receipt-fixture'
        self.directory=self.root/'var/jobs'/self.run;self.directory.mkdir(parents=True,mode=0o700);(self.root/'data/bundles').mkdir(parents=True);(self.root/'data/schema').mkdir();shutil.copyfile(SCHEMA,self.root/'data/schema/1.1.0.json')
        owner=claim._identity(os.getpid());h=hashlib.sha256(TOKEN.encode()).hexdigest()
        self.record={'schema':'curriculos/qa-run-v1','id':self.run,'root':str(self.root),'status':'running','token_sha256':h,'process':owner,'resources':[]}
        for i in range(2):
            self.record['resources'] += [{'kind':'receipt-journal','id':f'journal-{i}','owned':True,'disposition':'retain','status':'planned','path':str(self.directory/f'journal-{i}.json')},
                 {'kind':'process','id':f'process-{i}','owned':True,'status':'planned','metadata':{'watchdog_ready_path':str(self.directory/f'ready-{i}.json'),'watchdog_child_path':str(self.directory/f'child-{i}.json')}}]
        write_private(self.root/'var/qa-executor.lock.json',{'schema':'curriculos/qa-lock-v1','root':str(self.root),'run_id':self.run,'token_sha256':h,'process':owner})
        write_private(self.directory/'retention.json',self.record)

    def tearDown(self):self.temp.cleanup()

    def spawn(self,index,mode,token=TOKEN):
        return subprocess.Popen([sys.executable,__file__,'watchdog',str(self.root),self.run,str(index),mode,token],stdout=subprocess.PIPE,stderr=subprocess.PIPE)

    def setup_child(self):
        child=self.directory/'receipt-workspace';child.mkdir(mode=0o700)
        (child/'data/bundles').mkdir(parents=True);(child/'data/schema').mkdir()
        shutil.copyfile(SCHEMA,child/'data/schema/1.1.0.json')
        info=child.stat();self.record['resources'].append({'kind':'receipt-workspace','id':'receipt-workspace',
            'path':str(child),'owned':True,'status':'created','disposition':'retain',
            'metadata':{'device':str(info.st_dev),'inode':str(info.st_ino)}})
        (self.directory/'retention.json').write_text(json.dumps(self.record))
        return child

    def test_child_claim_uses_parent_lease_and_keeps_output_separate(self):
        child=self.setup_child();p=self.spawn(0,'child_writer');out=p.communicate(timeout=30)
        self.assertEqual(p.returncode,0,str(out))
        self.assertTrue((child/PLAN['manifest_path']).is_file())
        self.assertFalse((self.root/PLAN['manifest_path']).exists())
        journal=json.loads((self.directory/'journal-0.json').read_text())
        info=child.stat()
        self.assertEqual(journal['schema'],'curriculos/receipt-intent-v4')
        self.assertEqual(journal['workspace'],{'path':f'var/jobs/{self.run}/receipt-workspace',
            'device':str(info.st_dev),'inode':str(info.st_ino)})
        verify=Path(__file__).resolve().parents[2]/'scripts/qa-receipt-verify.py'
        intent=self.directory/'journal-0.json'
        result=subprocess.run([sys.executable,str(verify),str(self.root),str(intent)],capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr)
        # A complete parent copy cannot mask tampering in the child receipt.
        shutil.copytree(child/'data/bundles',self.root/'data/bundles',dirs_exist_ok=True)
        manifest=child/PLAN['manifest_path'];manifest.write_bytes(b'{}')
        result=subprocess.run([sys.executable,str(verify),str(self.root),str(intent)],capture_output=True,text=True,timeout=20)
        self.assertNotEqual(result.returncode,0)

    def test_child_claim_retains_intent_on_interruption(self):
        child=self.setup_child();p=self.spawn(0,'child_crash');out=p.communicate(timeout=30)
        self.assertEqual(p.returncode,78,str(out))
        self.assertTrue((child/PLAN['directory']).is_dir())
        self.assertEqual(json.loads((self.directory/'journal-0.json').read_text())['schema'],'curriculos/receipt-intent-v4')
        self.assertFalse((self.root/PLAN['directory']).exists())
        snapshot=Path(__file__).resolve().parents[2]/'scripts/qa-receipt-snapshot.py'
        info=child.stat();request={'root':str(self.root),'run_id':self.run,'owner':self.record['process'],
            'journals':[{'name':'journal-0.json'}],'processes':[{'ready':'ready-0.json','child':'child-0.json'}],
            'workspaces':[{'path':str(child),'owned':True,'status':'created','disposition':'retain',
                           'device':str(info.st_dev),'inode':str(info.st_ino)}]}
        result=subprocess.run([sys.executable,str(snapshot)],input=json.dumps(request),capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr)
        rows=json.loads(result.stdout)['resources'];target=f'var/jobs/{self.run}/receipt-workspace/'+PLAN['directory']
        self.assertTrue(any(r['path']==target and r['exists'] and r['type']=='directory' for r in rows))
        self.assertFalse(any(r['path']==PLAN['directory'] for r in rows))

    def test_child_claim_requires_registration_and_keeps_parent_untouched(self):
        child=self.setup_child();self.record['resources'].pop();(self.directory/'retention.json').write_text(json.dumps(self.record))
        p=self.spawn(0,'child_writer');p.communicate(timeout=30)
        self.assertNotEqual(p.returncode,0)
        self.assertFalse((child/PLAN['directory']).exists())
        self.assertFalse((self.root/PLAN['directory']).exists())

    def test_two_watchdogs_compete_for_one_publication_without_overwrite(self):
        p=self.spawn(0,'success');q=self.spawn(1,'success');out=[x.communicate(timeout=20) for x in (p,q)]
        self.assertEqual(sorted([p.returncode,q.returncode]),[0,1],str(out))
        final=self.root/PLAN['manifest_path'];self.assertEqual(json.loads(final.read_text())['id'],PUB)
        self.assertTrue((self.root/PLAN['manifest_checksum_path']).is_file())
        self.assertGreaterEqual(len(list(self.directory.glob('journal-*.json'))),1)

    def test_crash_after_journal_before_directory_retains_intent(self):
        p=self.spawn(0,'crash_before_mkdir');p.communicate(timeout=20);self.assertEqual(p.returncode,77)
        journal=self.directory/'journal-0.json';self.assertTrue(journal.exists());self.assertFalse((self.root/PLAN['directory']).exists())
        value=json.loads(journal.read_text());self.assertIn(PLAN['manifest_path'],value['paths']);self.assertIn(PLAN['shards'][0]['temporary_path'],value['paths'])

    def test_crash_after_directory_preserves_claim_and_blocks_retry(self):
        p=self.spawn(0,'crash_after_mkdir');p.communicate(timeout=20);self.assertEqual(p.returncode,78)
        self.assertTrue((self.directory/'journal-0.json').exists());self.assertTrue((self.root/PLAN['directory']).is_dir())
        intent=json.loads((self.directory/'journal-0.json').read_text())
        self.assertEqual(intent['schema'],'curriculos/receipt-intent-v3')
        self.assertTrue((self.root/intent['template_path']).is_dir())
        q=self.spawn(1,'success');q.communicate(timeout=20);self.assertEqual(q.returncode,1)
        self.assertFalse((self.root/PLAN['manifest_path']).exists())

    def test_manifest_race_fails_without_overwriting_foreign_file(self):
        p=self.spawn(0,'manifest_race');out=p.communicate(timeout=20);self.assertEqual(p.returncode,0,str(out))
        self.assertEqual((self.root/PLAN['manifest_path']).read_bytes(),b'foreign')

    def test_manifest_source_swap_cannot_publish_the_swapped_bytes(self):
        p=self.spawn(0,'manifest_source_swap');out=p.communicate(timeout=20)
        self.assertEqual(p.returncode,0,str(out))
        self.assertEqual(json.loads((self.root/PLAN['manifest_path']).read_text())['id'],PUB)
        self.assertEqual((self.root/PLAN['manifest_temporary_path']).read_bytes(),b'foreign')

    def test_invalid_token_fails_before_journal_or_allocation(self):
        p=self.spawn(0,'success','invalid');p.communicate(timeout=20);self.assertEqual(p.returncode,1)
        self.assertFalse((self.directory/'journal-0.json').exists());self.assertFalse((self.root/PLAN['directory']).exists())

    def test_run_directory_must_be_owner_only_before_any_write(self):
        self.directory.chmod(0o755)
        p=self.spawn(0,'success');p.communicate(timeout=20)
        self.assertEqual(p.returncode,1)
        self.assertFalse((self.directory/'journal-0.json').exists())
        self.assertFalse((self.root/PLAN['directory']).exists())

    def test_preexisting_checksum_blocks_without_mutating_it(self):
        path=self.root/PLAN['manifest_checksum_path'];path.write_text('foreign')
        p=self.spawn(0,'success');p.communicate(timeout=20);self.assertEqual(p.returncode,1)
        self.assertEqual(path.read_text(),'foreign');self.assertFalse((self.directory/'journal-0.json').exists())

    def test_lease_revoked_during_claim_prevents_further_writes(self):
        p=self.spawn(0,'lease_revoked');p.communicate(timeout=20);self.assertEqual(p.returncode,1)
        self.assertTrue((self.directory/'journal-0.json').exists())
        self.assertTrue((self.root/PLAN['directory']).is_dir())
        self.assertFalse((self.root/PLAN['manifest_path']).exists())

    def test_swapped_journal_and_bundle_ancestors_never_write_foreign_directory(self):
        for mode in ('run_ancestor_swap','bundles_ancestor_swap'):
            with self.subTest(mode=mode):
                self.tearDown();self.setUp()
                foreign=self.root/'foreign';foreign.mkdir()
                p=self.spawn(0,mode);p.communicate(timeout=20)
                self.assertEqual(p.returncode,1)
                self.assertEqual(list(foreign.iterdir()),[])
                self.assertFalse((self.root/PLAN['manifest_path']).exists())

    def test_directory_swapped_during_create_never_writes_foreign_directory(self):
        foreign=self.root/'foreign';foreign.mkdir()
        p=self.spawn(0,'directory_swap');p.communicate(timeout=20)
        self.assertEqual(p.returncode,1)
        self.assertEqual(list(foreign.iterdir()),[])
        self.assertTrue((self.directory/'journal-0.json').exists())
        self.assertFalse((self.root/PLAN['manifest_path']).exists())

    def test_directory_swapped_before_open_is_rejected_without_writes(self):
        (self.root/'foreign').mkdir()
        p=self.spawn(0,'directory_open_swap');p.communicate(timeout=20)
        self.assertEqual(p.returncode,1)
        self.assertEqual(list((self.root/PLAN['directory']).iterdir()),[])
        self.assertFalse((self.root/PLAN['manifest_path']).exists())
        self.assertTrue((self.directory/'journal-0.json').exists())

    def test_missing_or_corrupt_shard_does_not_publish_manifest(self):
        for mode in ('missing_shard','bad_shard_checksum','bad_manifest_identity','changed_created_at'):
            with self.subTest(mode=mode):
                self.tearDown();self.setUp()
                p=self.spawn(0,mode);p.communicate(timeout=20);self.assertEqual(p.returncode,1)
                self.assertTrue((self.directory/'journal-0.json').exists())
                self.assertFalse((self.root/PLAN['manifest_path']).exists())

    def test_guarded_writer_runs_through_watchdog_and_claim_fixture(self):
        from receipt_resource_plan import plan_receipt_resources
        metadata=META
        planned=plan_receipt_resources(metadata,ITEMS,[])
        p=self.spawn(0,'guarded_writer'); out=p.communicate(timeout=20)
        self.assertEqual(p.returncode,0,str(out))
        intent=json.loads((self.directory/'journal-0.json').read_text())
        self.assertEqual(intent['publication'],planned['publication'])
        final=self.root/planned['manifest_path'];temporary=self.root/planned['manifest_temporary_path']
        self.assertFalse(os.path.samefile(final,temporary))
        temporary.write_bytes(b'changed after publication')
        manifest=json.loads(final.read_text())
        self.assertEqual(manifest['id'],planned['publication'])
        self.assertEqual(manifest['parts'][0]['path'],planned['shards'][0]['path'])

    def test_constructor_failure_closes_open_directory_descriptors(self):
        # Repeated preexisting-path failures must not leak pinned directory fds.
        (self.root/PLAN['manifest_path']).write_text('foreign')
        opened=[]
        original=claim.ReceiptClaim._open_directory
        def track(instance,*args):
            fd=original(instance,*args);opened.append(fd);return fd
        with patch.object(claim.ReceiptClaim,'_verify_context',lambda _:None), patch.object(claim.ReceiptClaim,'_open_directory',track):
            with self.assertRaises(claim.ClaimError):
                claim.ReceiptClaim(self.root,self.run,TOKEN,f'var/jobs/{self.run}/journal-0.json',PLAN)
        self.assertGreater(len(opened),0)
        for fd in opened:
            with self.assertRaises(OSError):os.fstat(fd)

    def test_schema_and_hierarchy_fail_before_manifest_publication(self):
        for mode in ('schema_invalid','orphan_parent','bad_schema_pin'):
            with self.subTest(mode=mode):
                self.tearDown();self.setUp()
                p=self.spawn(0,mode);p.communicate(timeout=20)
                self.assertEqual(p.returncode,1)
                journal=json.loads((self.directory/'journal-0.json').read_text())
                self.assertFalse((self.root/f"data/bundles/{journal['publication']}.manifest.json").exists())

    def test_invalid_plan_rejected_without_context_or_write(self):
        bad=dict(PLAN);bad['manifest_path']='data/bundles/../foreign'
        with self.assertRaises(claim.ClaimError):claim.ReceiptClaim(self.root,self.run,TOKEN,f'var/jobs/{self.run}/journal-0.json',bad)
        self.assertFalse((self.directory/'journal-0.json').exists())


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1] in ('worker','watchdog'):
        try:
            helper=helper_worker if sys.argv[1]=='worker' else helper_watchdog
            sys.exit(helper(*sys.argv[2:]))
        except Exception as error:
            print(type(error).__name__+': '+str(error),file=sys.stderr);sys.exit(1)
    unittest.main()
