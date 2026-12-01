import test from 'node:test';
import assert from 'node:assert/strict';
import {cp,mkdtemp,readFile,readdir,realpath,rm,symlink,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {statfsSync} from 'node:fs';
import {QaExecutor} from '../scripts/qa-executor';
import {sourceTreeHash} from '../scripts/release-check';
import {barrierDependencyHash,nodeExecutableIdentity} from '../scripts/qa-runtime-code-identity';
import {barrierReadLeaseAuthority} from '../scripts/qa-barrier-recovery-authority';

// No pending recovery is bypassed: this is a separate synthetic workspace.
// An ordinary test lease, even with forged recovery inputs, must be rejected.
test('real recovery child rejects a generic lease with forged recovery inputs',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'qa-real-recovery-child-')));
 try{
  await cp(join(process.cwd(),'scripts'),join(root,'scripts'),{recursive:true});
  await cp(join(process.cwd(),'package.json'),join(root,'package.json'));
  await symlink(join(process.cwd(),'node_modules'),join(root,'node_modules'),'dir');
  const executor=new QaExecutor({root,probes:{inventory:()=>({synthetic:true}),snapshot:()=>{const s=statfsSync(root);return{host_free_bytes:s.bavail*s.bsize,projects:[]};}}});
  let token='',directory='';
  await assert.rejects(()=>executor.run({kind:'tests',purpose:'Synthetic real-child watchdog authentication',requiresDocker:false},async qa=>{
   directory=qa.directory;qa.reserve({required_free_bytes:1024**3,reserve_bytes:512*1024**2});
   const node=nodeExecutableIdentity(),lease=qa.childEnvironment();token=String(lease.QA_EXECUTOR_TOKEN);
   const target='qa-tests-11111111-1111-1111-1111-111111111111',ledger='a'.repeat(64);
   qa.setInputs({qa_fixture_scope:'job-barrier-fixture',target_run_id:target,target_ledger_sha256:ledger,recovery_pins:JSON.stringify({runId:target,ledgerSha256:ledger}),reviewed_source_tree_sha256:sourceTreeHash(root),runtime_dependencies_sha256:barrierDependencyHash(root),node_executable:node.path,node_executable_sha256:node.sha256});
   qa.commandSync(node.path,['--import','tsx','scripts/qa-barrier-recovery-child.ts'],{timeout:30000,isolatedEnvironment:true,sensitiveStderr:true,env:{PATH:process.env.PATH,HOME:process.env.HOME,QA_EXECUTOR_ROOT:lease.QA_EXECUTOR_ROOT,QA_EXECUTOR_RUN_ID:lease.QA_EXECUTOR_RUN_ID,QA_EXECUTOR_TOKEN:lease.QA_EXECUTOR_TOKEN}});
  }),/"phase":"lease"/);
  assert.ok(directory&&token);
  for(const name of await readdir(directory)){const contents=await readFile(join(directory,name),'utf8');assert.ok(!contents.includes(token),'lease token leaked into a receipt');}
 }finally{await rm(root,{recursive:true,force:true});}
});

test('real recovery child accepts a simulated bound lease under watchdog before rejecting a missing target',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'qa-bound-recovery-child-')));
 try{
  await cp(join(process.cwd(),'scripts'),join(root,'scripts'),{recursive:true});
  await cp(join(process.cwd(),'package.json'),join(root,'package.json'));
  await symlink(join(process.cwd(),'node_modules'),join(root,'node_modules'),'dir');
  const executor=new QaExecutor({root,probes:{inventory:()=>({synthetic:true}),snapshot:()=>{const s=statfsSync(root);return{host_free_bytes:s.bavail*s.bsize,projects:[]};}}});
  let token='',directory='';
  await assert.rejects(()=>executor.run({kind:'tests',purpose:'Synthetic bound-child watchdog authentication',requiresDocker:false},async qa=>{
   directory=qa.directory;qa.reserve({required_free_bytes:1024**3,reserve_bytes:512*1024**2});
   const node=nodeExecutableIdentity(),lease=qa.childEnvironment();token=String(lease.QA_EXECUTOR_TOKEN);
   const target='qa-tests-11111111-1111-1111-1111-111111111111',ledger='a'.repeat(64),pins=JSON.stringify({runId:target,ledgerSha256:ledger});
   qa.setInputs({qa_fixture_scope:'job-barrier-fixture',target_run_id:target,target_ledger_sha256:ledger,recovery_pins:pins,reviewed_source_tree_sha256:sourceTreeHash(root),runtime_dependencies_sha256:barrierDependencyHash(root),node_executable:node.path,node_executable_sha256:node.sha256});
   // This deliberately simulates admission only inside the disposable test
   // workspace. The separate admission test verifies real issuance; no target
   // run exists here and this does not exercise pendingRuns or Docker.
   const lockPath=join(root,'var/qa-executor.lock.json'),lock=JSON.parse(await readFile(lockPath,'utf8'));
   lock.barrier_read=barrierReadLeaseAuthority(token,root,qa.record.id,pins);
   await writeFile(lockPath,JSON.stringify(lock),{mode:0o600});
   qa.commandSync(node.path,['--import','tsx','scripts/qa-barrier-recovery-child.ts'],{timeout:30000,isolatedEnvironment:true,sensitiveStderr:true,env:{PATH:process.env.PATH,HOME:process.env.HOME,QA_EXECUTOR_ROOT:lease.QA_EXECUTOR_ROOT,QA_EXECUTOR_RUN_ID:lease.QA_EXECUTOR_RUN_ID,QA_EXECUTOR_TOKEN:lease.QA_EXECUTOR_TOKEN}});
  }),/"phase":"resource-identity"/);
  assert.ok(directory&&token);
  for(const name of await readdir(directory)){const contents=await readFile(join(directory,name),'utf8');assert.ok(!contents.includes(token),'lease token leaked into a receipt');}
 }finally{await rm(root,{recursive:true,force:true});}
});
