/** Not currently admitted by QaExecutor. Only an authenticated fixed-entry
 * child may use this file; no CLI or generic callback is exposed. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {lstatSync,realpathSync} from 'node:fs';
import {dirname,join,resolve} from 'node:path';
import pg from 'pg';
import {processIdentity} from './qa-executor';
import {validateRecoveryIdentity,type RecoveryPins} from './qa-barrier-recovery-identity';
import {fixtureQuarantineLeaseAuthority} from './qa-fixture-quarantine-authority';
import {quarantineFixture} from './qa-fixture-quarantine-transition';
import {persistQuarantineRecord} from './qa-fixture-quarantine-persistence';
import {assertOriginalFixtureProcessesInactive} from './qa-fixture-quarantine-owners';
import {fixtureClientObservation,fixtureRuntimeObservation} from './qa-fixture-observation';
import {assertBarrierCodeIdentity} from './qa-runtime-code-identity';
import {readPrivateProof} from './qa-private-proof';
import {barrierFailure,type BarrierPhase} from './qa-runtime-barrier-diagnostic';
import type {BarrierPool} from './qa-runtime-job-barrier';

type Pid={pid:number;start:string;host:string};
const same=(a:Pid|null,b:Pid|undefined)=>!!a&&!!b&&a.pid===b.pid&&a.start===b.start&&a.host===b.host;
const read=(path:string)=>JSON.parse(readPrivateProof(path).toString('utf8'));
const ps=(pid:number,field:string)=>Number(execFileSync('ps',['-p',String(pid),'-o',`${field}=`],{encoding:'utf8',timeout:5000}).trim());
const dockerEnv:NodeJS.ProcessEnv={NODE_ENV:'production',HOME:process.env.HOME,PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'};
function docker(args:string[]){return execFileSync('docker',args,{encoding:'utf8',timeout:20000,env:dockerEnv,stdio:['ignore','pipe','ignore']});}
function inspect(args:string[]){const rows=JSON.parse(docker(args));assert.ok(Array.isArray(rows));return rows;}
function present(path:string){try{lstatSync(path);return true;}catch(e){if((e as NodeJS.ErrnoException).code==='ENOENT')return false;throw e;}}
let phase:BarrierPhase='lease';
async function main(){
 const root=realpathSync(process.env.QA_EXECUTOR_ROOT??''),runId=process.env.QA_EXECUTOR_RUN_ID??'',token=process.env.QA_EXECUTOR_TOKEN??'';
 assert.match(runId,/^qa-tests-[a-f0-9-]{36}$/);assert.ok(token);const dir=join(root,'var/jobs',runId);assert.equal(realpathSync(dir),dir);
 const record=read(join(dir,'retention.json')),lease=read(join(root,'var/qa-executor.lock.json'));
 assert.equal(record.status,'running');assert.equal(record.id,runId);assert.equal(record.kind,'tests');assert.equal(record.inputs.qa_fixture_scope,'job-barrier-fixture');
 assert.equal(record.root,root);assert.equal(lease.root,root);assert.equal(lease.run_id,runId);assert.deepEqual(record.process,lease.process);
 const digest=createHash('sha256').update(token).digest('hex');assert.equal(record.token_sha256,digest);assert.equal(lease.token_sha256,digest);assert.equal(lease.schema,'curriculos/qa-lock-v1');
 assert.equal(typeof record.inputs.recovery_pins,'string');assert.deepEqual(lease.fixture_quarantine,fixtureQuarantineLeaseAuthority(token,root,runId,record.inputs.recovery_pins));
 assert.ok(same(processIdentity(record.process.pid),record.process));assert.equal(ps(process.ppid,'ppid'),record.process.pid);assert.equal(ps(process.pid,'pgid'),process.pid);
 phase='watchdog';let authenticated=false;
 for(let i=0;i<60&&!authenticated;i++){
  for(const r of record.resources??[]){const a=r.metadata?.watchdog_ready_path,b=r.metadata?.watchdog_child_path;if(r.kind!=='process'||r.owned!==true||typeof a!=='string'||typeof b!=='string'||dirname(resolve(a))!==dir||dirname(resolve(b))!==dir)continue;
   try{const ready=read(a),child=read(b);if(ready.schema==='curriculos/qa-command-watchdog-v1'&&child.schema===ready.schema&&ready.run_id===runId&&child.run_id===runId&&same(processIdentity(process.ppid),ready.process)&&same(processIdentity(process.pid),child.process)&&JSON.stringify(ready.process)===JSON.stringify(child.parent)&&JSON.stringify(ready.parent)===JSON.stringify(record.process)&&child.process_group===process.pid){authenticated=true;break;}}catch{/* receipt creation races child start */}}
  if(!authenticated)await new Promise(r=>setTimeout(r,50));
 }
 assert.ok(authenticated,'Authenticated watchdog missing');
 const pins=JSON.parse(record.inputs.recovery_pins) as RecoveryPins;assert.equal(pins.runId,record.inputs.target_run_id);assert.equal(pins.ledgerSha256,record.inputs.target_ledger_sha256);
 const targetDir=join(root,'var/jobs',pins.runId);assert.equal(realpathSync(targetDir),targetDir);const ledgerPath=join(targetDir,'retention.json'),reviewLock=join(targetDir,'reconciliation.lock.json');
 const verifyCode=()=>assertBarrierCodeIdentity(root,record.inputs.reviewed_source_tree_sha256,record.inputs.runtime_dependencies_sha256,record.inputs.node_executable,record.inputs.node_executable_sha256);
 const target=()=>{
  assert.ok(!present(reviewLock),'Target reconciliation review is unfinished');assert.ok(same(processIdentity(record.process.pid),record.process));verifyCode();
  const bytes=readPrivateProof(ledgerPath),old=JSON.parse(bytes.toString('utf8'));assert.equal(old.id,pins.runId);assert.ok(Array.isArray(old.resources));
  const receipts:any[]=[];
  for(const r of old.resources)for(const key of ['watchdog_ready_path','watchdog_child_path']){
   const path=r.metadata?.[key];if(path===undefined)continue;assert.equal(typeof path,'string');assert.equal(dirname(resolve(path)),targetDir,'Watchdog receipt outside target run');
   assert.ok(present(path),'Target watchdog receipt missing');receipts.push(read(path));
  }
  const host=processIdentity(process.pid)?.host;assert.ok(host);assertOriginalFixtureProcessesInactive(old,receipts,processIdentity,host);
  return bytes;
 };
 let stopped=false;let initialContainer:any;
 const observe=async()=>{
  phase='container-identity';const c=inspect(['inspect',pins.containerId]),v=inspect(['volume','inspect',pins.volumeName]);assert.equal(c.length,1);assert.equal(v.length,1);
  const ledger=target();
  if(!stopped){validateRecoveryIdentity(ledger,pins,c[0],v[0]);initialContainer=c[0];}
  else{
   assert.equal(createHash('sha256').update(ledger).digest('hex'),pins.ledgerSha256);
   assert.equal(c[0].Id,pins.containerId);assert.equal(c[0].Image,pins.imageId);assert.equal(c[0].Created,pins.containerCreated);assert.equal(c[0].Name,initialContainer.Name);
   assert.equal(c[0].Config?.Labels?.['org.curriculos-abertos.qa-run'],pins.runId);
   assert.equal(v[0].Name,pins.volumeName);assert.equal(v[0].Driver,'local');assert.equal(v[0].CreatedAt,pins.volumeCreated);assert.equal(v[0].Labels?.['org.curriculos-abertos.qa-run'],pins.runId);
   const mounts=c[0].Mounts.filter((m:any)=>m.Destination==='/var/lib/postgresql/data');assert.equal(mounts.length,1);assert.equal(mounts[0].Type,'volume');assert.equal(mounts[0].Name,pins.volumeName);
  }
  const raw=docker(['ps','-aq','--no-trunc']).trim(),ids=raw?raw.split(/\s+/):[];
  assert.ok(ids.length>0&&ids.length<=500&&ids.every((id:string)=>/^[a-f0-9]{64}$/.test(id)));const all=inspect(['inspect',...ids]);assert.deepEqual(all.map((x:any)=>x.Id).sort(),[...ids].sort());
  const runtime=fixtureRuntimeObservation(c[0],all,pins.volumeName);
  if(stopped)return {runtime,clients:{visibility:'unknown' as const}};
  const env=c[0].Config.Env.filter((s:unknown)=>typeof s==='string'&&s.startsWith('POSTGRES_PASSWORD='));assert.equal(env.length,1);const password=env[0].slice('POSTGRES_PASSWORD='.length);assert.match(password,/^[a-f0-9]{64}$/);
  const identity=validateRecoveryIdentity(ledger,pins,c[0],v[0]);const pool=new pg.Pool({host:'127.0.0.1',port:pins.port,user:'curriculos_qa',database:'curriculos_qa',password,connectionTimeoutMillis:3000});
  const adapter:BarrierPool={connect:async()=>{const client=await pool.connect();return{query:async(text,values)=>({rows:(await client.query(text,values)).rows}),release:error=>client.release(error)};}};
  try{return {runtime,clients:await fixtureClientObservation(adapter,identity)};}finally{await pool.end();}
 };
 phase='resource-identity';const receipt=await quarantineFixture(pins,{
  inspect:observe,
  persistIntent:value=>persistQuarantineRecord(dir,'quarantine-intent.json',{...value,run_id:runId}),
  stopContainer:async id=>{
   assert.equal(id,pins.containerId);const c=inspect(['inspect',id]),v=inspect(['volume','inspect',pins.volumeName]);assert.equal(c.length,1);assert.equal(v.length,1);
   validateRecoveryIdentity(target(),pins,c[0],v[0]);
   docker(['stop','--time','10',id]);stopped=true;
  },
  persistReceipt:value=>persistQuarantineRecord(dir,'quarantine-receipt.json',{...value,run_id:runId}),
 });
 return {run_id:runId,target_run_id:pins.runId,target_ledger_sha256:pins.ledgerSha256,container_stopped:receipt.container_stopped,barrier_released:false,reconciled:false};
}
main().then(value=>console.log(JSON.stringify(value))).catch(error=>{console.error(JSON.stringify(barrierFailure(phase,error)));process.exitCode=1;});
