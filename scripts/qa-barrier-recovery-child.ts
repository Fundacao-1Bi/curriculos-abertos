/** Only the authenticated child of the fixed QaExecutor recovery entry. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {realpathSync,lstatSync} from 'node:fs';
import {dirname,join,resolve} from 'node:path';
import {execFileSync} from 'node:child_process';
import pg from 'pg';
import {processIdentity} from './qa-executor';
import {validateRecoveryIdentity,type RecoveryPins} from './qa-barrier-recovery-identity';
import {readBarrierState,type BarrierReadResult} from './qa-runtime-barrier-adjudication-read';
import type {BarrierPool} from './qa-runtime-job-barrier';
import {assertBarrierCodeIdentity} from './qa-runtime-code-identity';
import {barrierFailure,type BarrierPhase} from './qa-runtime-barrier-diagnostic';
import {barrierReadLeaseAuthority} from './qa-barrier-recovery-authority';
import {readPrivateProof} from './qa-private-proof';
import {fixtureClientObservation,fixtureRuntimeObservation} from './qa-fixture-observation';

type Pid={pid:number;start:string;host:string};
const same=(a:Pid|null,b:Pid|undefined)=>!!a&&!!b&&a.pid===b.pid&&a.start===b.start&&a.host===b.host;
const privateBytes=readPrivateProof;
const privateJson=(path:string)=>JSON.parse(privateBytes(path).toString('utf8'));
const ps=(pid:number,field:string)=>Number(execFileSync('ps',['-p',String(pid),'-o',`${field}=`],{encoding:'utf8',timeout:5000}).trim());
function inspect(args:string[]){return JSON.parse(execFileSync('docker',args,{encoding:'utf8',timeout:10000,env:{NODE_ENV:'production',HOME:process.env.HOME,PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'},stdio:['ignore','pipe','ignore']}));}
function runtimeSnapshot(target:any,volumeName:string){
 try{
  const raw=execFileSync('docker',['ps','-aq','--no-trunc'],{encoding:'utf8',timeout:10000,env:{NODE_ENV:'production',HOME:process.env.HOME,PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'},stdio:['ignore','pipe','ignore']}).trim();
  const ids=raw?raw.split(/\s+/):[];assert.ok(ids.length>0&&ids.length<=500&&ids.every(id=>/^[a-f0-9]{64}$/.test(id)));
  const all=inspect(['inspect',...ids]);assert.ok(Array.isArray(all));assert.deepEqual(all.map((c:any)=>c.Id).sort(),[...ids].sort());
  return fixtureRuntimeObservation(target,all,volumeName);
 }catch{return null;}
}
function entryPresent(path:string){try{lstatSync(path);return true;}catch(error){if((error as NodeJS.ErrnoException).code==='ENOENT')return false;throw error;}}
let phase:BarrierPhase='lease';
async function main(){
 const root=realpathSync(process.env.QA_EXECUTOR_ROOT??''),runId=process.env.QA_EXECUTOR_RUN_ID??'',token=process.env.QA_EXECUTOR_TOKEN??'';
 assert.match(runId,/^qa-tests-[a-f0-9-]{36}$/);assert.ok(token);const dir=join(root,'var/jobs',runId);assert.equal(realpathSync(dir),dir);
 const record=privateJson(join(dir,'retention.json')),lease=privateJson(join(root,'var/qa-executor.lock.json'));
 assert.equal(record.status,'running');assert.equal(record.id,runId);assert.equal(record.kind,'tests');assert.equal(record.inputs.qa_fixture_scope,'job-barrier-fixture');
 assert.equal(record.root,root);assert.equal(lease.root,root);assert.equal(lease.run_id,runId);assert.deepEqual(record.process,lease.process);
 const digest=createHash('sha256').update(token).digest('hex');assert.equal(record.token_sha256,digest);assert.equal(lease.token_sha256,digest);
 assert.equal(lease.schema,'curriculos/qa-lock-v1');assert.equal(typeof record.inputs.recovery_pins,'string');
 assert.deepEqual(lease.barrier_read,barrierReadLeaseAuthority(token,root,runId,record.inputs.recovery_pins),'Lease is not authorized for this exact recovery');
 assert.ok(same(processIdentity(record.process.pid),record.process));assert.equal(ps(process.ppid,'ppid'),record.process.pid);assert.equal(ps(process.pid,'pgid'),process.pid);
 phase='watchdog';let authenticated=false;
 for(let i=0;i<60&&!authenticated;i++){
  for(const r of record.resources??[]){const a=r.metadata?.watchdog_ready_path,b=r.metadata?.watchdog_child_path;if(r.kind!=='process'||r.owned!==true||typeof a!=='string'||typeof b!=='string'||dirname(resolve(a))!==dir||dirname(resolve(b))!==dir)continue;
   try{const ready=privateJson(a),child=privateJson(b);if(ready.schema==='curriculos/qa-command-watchdog-v1'&&child.schema===ready.schema&&ready.run_id===runId&&child.run_id===runId&&same(processIdentity(process.ppid),ready.process)&&same(processIdentity(process.pid),child.process)&&JSON.stringify(ready.process)===JSON.stringify(child.parent)&&JSON.stringify(ready.parent)===JSON.stringify(record.process)&&child.process_group===process.pid){authenticated=true;break;}}catch{/* receipt creation races child start */}}
  if(!authenticated)await new Promise(r=>setTimeout(r,50));
 }
 assert.ok(authenticated);phase='code-identity';assertBarrierCodeIdentity(root,record.inputs.reviewed_source_tree_sha256,record.inputs.runtime_dependencies_sha256,record.inputs.node_executable,record.inputs.node_executable_sha256);
 phase='resource-identity';const pins=JSON.parse(record.inputs.recovery_pins) as RecoveryPins;assert.equal(pins.runId,record.inputs.target_run_id);assert.equal(pins.ledgerSha256,record.inputs.target_ledger_sha256);
 const targetDir=join(root,'var/jobs',pins.runId);assert.equal(realpathSync(targetDir),targetDir);const ledgerPath=join(targetDir,'retention.json');const reviewLock=join(targetDir,'reconciliation.lock.json');assert.ok(!entryPresent(reviewLock),'Target reconciliation review is unfinished');const ledger=privateBytes(ledgerPath);
 phase='container-identity';const c=inspect(['inspect',pins.containerId]),v=inspect(['volume','inspect',pins.volumeName]);assert.equal(c.length,1);assert.equal(v.length,1);
 const identity=validateRecoveryIdentity(ledger,pins,c[0],v[0]);
 const entries=c[0].Config.Env.filter((s:unknown)=>typeof s==='string'&&s.startsWith('POSTGRES_PASSWORD='));assert.equal(entries.length,1);
 const password=entries[0].slice('POSTGRES_PASSWORD='.length);assert.match(password,/^[a-f0-9]{64}$/);
 // Inspection and code identity are checked again immediately before use.
 assertBarrierCodeIdentity(root,record.inputs.reviewed_source_tree_sha256,record.inputs.runtime_dependencies_sha256,record.inputs.node_executable,record.inputs.node_executable_sha256);
 const before=inspect(['inspect',pins.containerId]),beforeVolume=inspect(['volume','inspect',pins.volumeName]);assert.equal(before.length,1);assert.equal(beforeVolume.length,1);assert.ok(!entryPresent(reviewLock),'Target reconciliation review began');validateRecoveryIdentity(privateBytes(ledgerPath),pins,before[0],beforeVolume[0]);
 phase='database-operation';const pool=new pg.Pool({host:'127.0.0.1',port:pins.port,user:'curriculos_qa',database:'curriculos_qa',password,connectionTimeoutMillis:3000});
 const adapter:BarrierPool={connect:async()=>{const client=await pool.connect();return{query:async(text,values)=>({rows:(await client.query(text,values)).rows}),release:error=>client.release(error)};}};
 let classification:BarrierReadResult='uncertain';let clients:Awaited<ReturnType<typeof fixtureClientObservation>>={visibility:'unknown'};
 try{classification=await readBarrierState(adapter,identity);clients=await fixtureClientObservation(adapter,identity);}finally{try{await pool.end();}catch{classification='uncertain';clients={visibility:'unknown'};}}
 phase='container-identity';const c2=inspect(['inspect',pins.containerId]),v2=inspect(['volume','inspect',pins.volumeName]);assert.equal(c2.length,1);assert.equal(v2.length,1);assert.ok(!entryPresent(reviewLock),'Target reconciliation review began');validateRecoveryIdentity(privateBytes(ledgerPath),pins,c2[0],v2[0]);
 phase='code-identity';assertBarrierCodeIdentity(root,record.inputs.reviewed_source_tree_sha256,record.inputs.runtime_dependencies_sha256,record.inputs.node_executable,record.inputs.node_executable_sha256);
 assert.equal(createHash('sha256').update(privateBytes(ledgerPath)).digest('hex'),pins.ledgerSha256);assert.ok(same(processIdentity(record.process.pid),record.process));
 // This observation is advisory: a client or container can change immediately
 // after inspection. Null means inspection failed, never that no use exists.
 const runtime=runtimeSnapshot(c2[0],pins.volumeName);
 return {run_id:runId,target_run_id:pins.runId,target_ledger_sha256:pins.ledgerSha256,classification,observation:{runtime,clients}};
}
main().then(result=>console.log(JSON.stringify(result))).catch(error=>{console.error(JSON.stringify(barrierFailure(phase,error)));process.exitCode=1;});
