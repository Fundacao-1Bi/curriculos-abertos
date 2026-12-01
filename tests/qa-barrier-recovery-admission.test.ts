import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {statfsSync,readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {mkdtemp,mkdir,writeFile,readFile,rm,realpath,readdir,symlink} from 'node:fs/promises';
import {join} from 'node:path';
import {tmpdir,hostname} from 'node:os';
import {QaExecutor,QaRun,hostReceiptProjectIdentities} from '../scripts/qa-executor';
import {runRetainedBarrierRead} from '../scripts/qa-barrier-recovery-run';
import {barrierReadLeaseAuthority} from '../scripts/qa-barrier-recovery-authority';

const sha=(v:Buffer)=>createHash('sha256').update(v).digest('hex');
const target='qa-tests-11111111-1111-1111-1111-111111111111';
const other='qa-tests-22222222-2222-2222-2222-222222222222';
const projects=['curriculos-abertos-clean-a','curriculos-abertos-clean-b'].map(name=>({name,identity_sha256:'c'.repeat(64)}));
test('lease authority binds exact token, workspace, run and recovery pins',()=>{
 const pinned=barrierReadLeaseAuthority('secret','/workspace',target,'{"id":"a"}');
 assert.notDeepEqual(pinned,barrierReadLeaseAuthority('other','/workspace',target,'{"id":"a"}'));
 assert.notDeepEqual(pinned,barrierReadLeaseAuthority('secret','/other',target,'{"id":"a"}'));
 assert.notDeepEqual(pinned,barrierReadLeaseAuthority('secret','/workspace',other,'{"id":"a"}'));
 assert.notDeepEqual(pinned,barrierReadLeaseAuthority('secret','/workspace',target,'{"id":"b"}'));
 assert.ok(!JSON.stringify(pinned).includes('secret'));
});
async function fixture(fn:(root:string,executor:QaExecutor,pins:any,original:Buffer)=>Promise<void>){
 const root=await realpath(await mkdtemp(join(tmpdir(),'barrier-admission-test-')));
 const self={pid:process.pid,start:'self',host:hostname()};
 const executor=new QaExecutor({root,probes:{inventory:()=>({}),processIdentity:pid=>pid===self.pid?self:null}});
 const record={schema:'curriculos/qa-run-v1',id:target,kind:'tests',root,status:'failed',process:{pid:2147483647,start:'dead',host:hostname()},inputs:{qa_fixture_scope:'job-barrier-fixture'},resources:[{kind:'qa-runtime-quiescence',id:'pending',owned:true,status:'planned'}],children:[],reports:[]};
 const original=Buffer.from(JSON.stringify(record));await mkdir(join(root,'var/jobs',target),{recursive:true});await writeFile(join(root,'var/jobs',target,'retention.json'),original,{mode:0o600});
 const pins={runId:target,ledgerSha256:sha(original),containerId:'a'.repeat(64),containerCreated:'2026-01-01T00:00:00Z',imageId:'sha256:'+'b'.repeat(64),volumeName:'ca-tests-data-123456abcdef',volumeCreated:'2026-01-01T00:00:00Z',port:12345};
 try{await fn(root,executor,pins,original);}finally{await rm(root,{recursive:true,force:true});}
}
test('recovery refuses a second pending run and does not change either ledger',()=>fixture(async(root,executor,pins,original)=>{
 const extra={schema:'curriculos/qa-run-v1',id:other,status:'failed',children:[],resources:[{status:'retained'}]};const bytes=Buffer.from(JSON.stringify(extra));
 await mkdir(join(root,'var/jobs',other));await writeFile(join(root,'var/jobs',other,'retention.json'),bytes);
 await assert.rejects(()=>executor.readRetainedBarrierFixture(pins,projects,'test'),/exactly its own pending run/);
 assert.deepEqual(await readFile(join(root,'var/jobs',target,'retention.json')),original);assert.deepEqual(await readFile(join(root,'var/jobs',other,'retention.json')),bytes);
}));
test('recovery rejects changed target ledger before any Docker or SQL access',()=>fixture(async(root,executor,pins,original)=>{
 pins.ledgerSha256='f'.repeat(64);
 await assert.rejects(()=>executor.readRetainedBarrierFixture(pins,projects,'test'),/ledger changed/);
 assert.deepEqual(await readFile(join(root,'var/jobs',target,'retention.json')),original);
}));
test('recovery refuses an unfinished reconciliation lock on its target',()=>fixture(async(root,executor,pins,original)=>{
 const lock=join(root,'var/jobs',target,'reconciliation.lock.json');
 const content=Buffer.from('{"owner":"interrupted-review"}\n');await writeFile(lock,content,{mode:0o600,flag:'wx'});
 await assert.rejects(()=>executor.readRetainedBarrierFixture(pins,projects,'test'),/Target reconciliation review is unfinished/);
 assert.deepEqual(await readFile(join(root,'var/jobs',target,'retention.json')),original);
 assert.deepEqual(await readFile(lock),content);
}));
test('recovery refuses a dangling symlink used as target reconciliation lock',()=>fixture(async(root,executor,pins,original)=>{
 const lock=join(root,'var/jobs',target,'reconciliation.lock.json');
 await symlink('missing-review-target',lock);
 await assert.rejects(()=>executor.readRetainedBarrierFixture(pins,projects,'test'),/Target reconciliation review is unfinished/);
 assert.deepEqual(await readFile(join(root,'var/jobs',target,'retention.json')),original);
 const {readlink}=await import('node:fs/promises');assert.equal(await readlink(lock),'missing-review-target');
}));
test('ordinary executor entry never inherits recovery exception',()=>fixture(async(_root,executor)=>{
 let called=false;await assert.rejects(()=>executor.run({kind:'unit',purpose:'probe',requiresDocker:false},()=>{called=true;}),/Unreconciled QA runs/);assert.equal(called,false);
}));
test('a live target owner blocks recovery without touching the target ledger',()=>fixture(async(root,executor,pins,original)=>{
 const path=join(root,'var/jobs',target,'retention.json'),record=JSON.parse(original.toString());record.process={pid:process.pid,start:'self',host:hostname()};const bytes=Buffer.from(JSON.stringify(record));await writeFile(path,bytes,{mode:0o600});pins.ledgerSha256=sha(bytes);
 await assert.rejects(()=>executor.readRetainedBarrierFixture(pins,projects,'test'),/owner is alive/);assert.deepEqual(await readFile(path),bytes);
}));
test('a live recorded target child blocks recovery without touching the target ledger',()=>fixture(async(root,executor,pins,original)=>{
 const path=join(root,'var/jobs',target,'retention.json'),record=JSON.parse(original.toString());record.children=[{pid:process.pid,start:'self',host:hostname()}];const bytes=Buffer.from(JSON.stringify(record));await writeFile(path,bytes,{mode:0o600});pins.ledgerSha256=sha(bytes);
 await assert.rejects(()=>executor.readRetainedBarrierFixture(pins,projects,'test'),/child is alive/);assert.deepEqual(await readFile(path),bytes);
}));
test('recovery child refuses direct invocation with fixed sanitized diagnostic',()=>{
 const result=spawnSync(process.execPath,['--import','tsx','scripts/qa-barrier-recovery-child.ts'],{encoding:'utf8',env:{NODE_ENV:'test',PATH:process.env.PATH}});
 assert.notEqual(result.status,0);assert.equal(result.stdout,'');const value=JSON.parse(result.stderr);assert.equal(value.schema,'curriculos/qa-barrier-failure-v1');assert.equal(value.phase,'lease');assert.equal(value.requires_review,true);
});
test('fixed runner preserves target and records an explicitly uncertain observation',async()=>{
 const pins={runId:target,ledgerSha256:'a'.repeat(64),containerId:'b'.repeat(64),containerCreated:'2026-01-01T00:00:00Z',imageId:'sha256:'+'c'.repeat(64),volumeName:'ca-tests-data-123456abcdef',volumeCreated:'2026-01-01T00:00:00Z',port:12345};
 const reports:any[]=[],events:string[]=[];const qa:any={executor:{root:process.cwd()},record:{id:other,inputs:{}},setInputs(v:any){Object.assign(this.record.inputs,v);events.push('inputs');},reserve(){events.push('reserve');},childEnvironment(){return {QA_EXECUTOR_RUN_ID:other,QA_EXECUTOR_TOKEN:'synthetic-token',QA_EXECUTOR_ROOT:process.cwd(),POSTGRES_PASSWORD:'must-not-pass'};},commandSync(binary:string,args:string[],opts:any){events.push('command');assert.equal(binary,this.record.inputs.node_executable);assert.deepEqual(args,['--import','tsx','scripts/qa-barrier-recovery-child.ts']);assert.equal(opts.isolatedEnvironment,true);assert.equal(opts.sensitiveStderr,true);assert.equal(opts.env.POSTGRES_PASSWORD,undefined);return JSON.stringify({run_id:other,target_run_id:target,target_ledger_sha256:pins.ledgerSha256,classification:'uncertain',observation:{runtime:null,clients:{visibility:'unknown'}}});},recordReport(name:string,value:any){events.push('report');reports.push({name,value});}};
 const result=await runRetainedBarrierRead(qa,pins);assert.equal(result.classification,'uncertain');assert.deepEqual(events,['inputs','reserve','command','report']);assert.equal(reports[0].value.reconciled,false);assert.equal(reports[0].value.resources_preserved,true);
});
test('fixed runner rejects the old unqualified absent label',async()=>{
 const pins={runId:target,ledgerSha256:'a'.repeat(64),containerId:'b'.repeat(64),containerCreated:'2026-01-01T00:00:00Z',imageId:'sha256:'+'c'.repeat(64),volumeName:'ca-tests-data-123456abcdef',volumeCreated:'2026-01-01T00:00:00Z',port:12345};
 let wroteReport=false;
 const qa:any={executor:{root:process.cwd()},record:{id:other,inputs:{}},setInputs(v:any){Object.assign(this.record.inputs,v);},reserve(){},childEnvironment(){return {QA_EXECUTOR_RUN_ID:other,QA_EXECUTOR_TOKEN:'synthetic-token',QA_EXECUTOR_ROOT:process.cwd()};},commandSync(){return JSON.stringify({run_id:other,target_run_id:target,target_ledger_sha256:pins.ledgerSha256,classification:'absent'});},recordReport(){wroteReport=true;}};
 await assert.rejects(()=>runRetainedBarrierRead(qa,pins));assert.equal(wroteReport,false);
});
test('real watchdog supervises a synthetic lease-authenticated, secret-free read child',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'barrier-watchdog-test-'))),path=fileURLToPath(new URL('./fixtures/qa-barrier-read-watchdog-synthetic.ts',import.meta.url)),tsx=createRequire(import.meta.url).resolve('tsx');
 const executor=new QaExecutor({root,probes:{inventory:()=>({synthetic:true}),snapshot:()=>{const fs=statfsSync(root);return{host_free_bytes:fs.bavail*fs.bsize,projects:[]};}}});
 const previous=process.env.RECOVERY_TEST_SECRET;process.env.RECOVERY_TEST_SECRET='synthetic-private-marker';
 try{await executor.run({kind:'synthetic',purpose:'Watchdog lease and secret isolation only',requiresDocker:false},async qa=>{
  qa.reserve({required_free_bytes:1024**3,reserve_bytes:512*1024**2});const lease=qa.childEnvironment();
  const output=String(qa.commandSync(process.execPath,['--import',tsx,path],{timeout:10000,isolatedEnvironment:true,env:{NODE_ENV:'test',PATH:process.env.PATH,QA_EXECUTOR_ROOT:lease.QA_EXECUTOR_ROOT,QA_EXECUTOR_RUN_ID:lease.QA_EXECUTOR_RUN_ID,QA_EXECUTOR_TOKEN:lease.QA_EXECUTOR_TOKEN}}));
  assert.deepEqual(JSON.parse(output),{passed:true,classification:'uncertain',no_database:true});assert.equal(qa.record.resources.filter(r=>r.kind==='process'&&r.status==='cleaned').length,1);
  assert.ok(qa.record.reports.some(r=>r.endsWith('.result.json')));
  const files=await readdir(qa.directory);for(const name of files){const contents=await readFile(join(qa.directory,name),'utf8');assert.ok(!contents.includes('synthetic-private-marker'));assert.ok(!contents.includes(String(lease.QA_EXECUTOR_TOKEN)));}
 });}finally{if(previous===undefined)delete process.env.RECOVERY_TEST_SECRET;else process.env.RECOVERY_TEST_SECRET=previous;await rm(root,{recursive:true,force:true});}
});
test('fixed recovery admission holds the real workspace lock and preserves the target (transport simulated)',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'barrier-recovery-positive-'))),self={pid:process.pid,start:'self',host:hostname()};
 const pins={runId:target,ledgerSha256:'',containerId:'a'.repeat(64),containerCreated:'2026-01-01T00:00:00Z',imageId:'sha256:'+'b'.repeat(64),volumeName:'ca-tests-data-123456abcdef',volumeCreated:'2026-01-01T00:00:00Z',port:12345};
 const original=Buffer.from(JSON.stringify({schema:'curriculos/qa-run-v1',id:target,kind:'tests',root,status:'failed',process:{pid:2147483647,start:'dead',host:hostname()},inputs:{qa_fixture_scope:'job-barrier-fixture'},resources:[{kind:'qa-runtime-quiescence',id:'pending',owned:true,status:'planned'}],children:[],reports:[]}));pins.ledgerSha256=sha(original);
 const containers=projects.map((p,i)=>({Id:String(i+1).repeat(64),Name:'/qa-'+i,Image:'sha256:'+'d'.repeat(64),Created:'2026-01-01T00:00:00Z',State:{Running:true,StartedAt:'2026-01-01T00:00:00Z'},Config:{Labels:{'com.docker.compose.project':p.name,'com.docker.compose.service':'db'}},Mounts:[],NetworkSettings:{Ports:{}}}));
 const reviewed=hostReceiptProjectIdentities(containers,[]),snap={host_free_bytes:100*1024**3,docker_free_bytes:100*1024**3,projects:containers.map((c,i)=>({name:projects[i].name,containers:[c.Id]})),test_fixtures:[{kind:'container' as const,id:pins.containerId,name:'ca-tests-123456abcdef'},{kind:'volume' as const,id:pins.volumeName,name:pins.volumeName}]};
 const executor=new QaExecutor({root,probes:{inventory:()=>({synthetic:true}),processIdentity:pid=>pid===self.pid?self:null,snapshot:()=>snap,containers:()=>containers,hostReceiptVolumes:()=>[],activeJobs:()=>[]}});
 const command=QaRun.prototype.commandSync;
 try{
  await mkdir(join(root,'var/jobs',target),{recursive:true});await writeFile(join(root,'var/jobs',target,'retention.json'),original,{mode:0o600});await symlink(join(process.cwd(),'node_modules'),join(root,'node_modules'));
  QaRun.prototype.commandSync=function(_binary,args,options){const lock=JSON.parse(readFileSync(join(root,'var/qa-executor.lock.json'),'utf8'));assert.equal(lock.run_id,this.record.id);assert.equal(this.record.status,'running');assert.deepEqual(lock.barrier_read,barrierReadLeaseAuthority(String(options?.env?.QA_EXECUTOR_TOKEN),root,this.record.id,String(this.record.inputs.recovery_pins)));assert.deepEqual(args,['--import','tsx','scripts/qa-barrier-recovery-child.ts']);assert.equal(options?.sensitiveStderr,true);assert.equal(options?.isolatedEnvironment,true);return JSON.stringify({run_id:this.record.id,target_run_id:target,target_ledger_sha256:pins.ledgerSha256,classification:'uncertain',observation:{runtime:null,clients:{visibility:'unknown'}}});};
  const result=await executor.readRetainedBarrierFixture(pins,reviewed,'synthetic operator');assert.equal(result.classification,'uncertain');assert.deepEqual(await readFile(join(root,'var/jobs',target,'retention.json')),original);
  const pending=executor.list().find(row=>row.id===target);assert.equal(pending?.status,'failed');
 }finally{QaRun.prototype.commandSync=command;await rm(root,{recursive:true,force:true});}
});
