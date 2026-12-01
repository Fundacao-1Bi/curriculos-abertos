/** Only runs as the authenticated watchdog child of an active QA refresh. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {realpathSync} from 'node:fs';
import {dirname,join,resolve} from 'node:path';
import {execFileSync} from 'node:child_process';
import pg from 'pg';
import {processIdentity} from './qa-executor';
import {executeBarrierOperation} from './qa-runtime-job-barrier-adapter';
import {jobBarrierIdentity,type BarrierPool} from './qa-runtime-job-barrier';
import {assertBarrierCodeIdentity} from './qa-runtime-code-identity';
import {barrierFailure,type BarrierPhase} from './qa-runtime-barrier-diagnostic';
import {readPrivateProof} from './qa-private-proof';

type Pid={pid:number;start:string;host:string};
function same(a:Pid|null,b:Pid|undefined){return !!a&&!!b&&a.pid===b.pid&&a.start===b.start&&a.host===b.host;}
function privateJson(path:string){return JSON.parse(readPrivateProof(path).toString('utf8'));}
function parent(pid:number){return Number(execFileSync('ps',['-p',String(pid),'-o','ppid='],{encoding:'utf8',timeout:5000}).trim());}
let phase:BarrierPhase='lease';
async function main(){
 const root=realpathSync(process.env.QA_EXECUTOR_ROOT??''),runId=process.env.QA_EXECUTOR_RUN_ID??'',token=process.env.QA_EXECUTOR_TOKEN??'';
 assert.match(runId,/^qa-(?:sp-runtime-refresh|tests)-[a-f0-9-]{36}$/);assert.ok(token);const dir=join(root,'var/jobs',runId);assert.equal(realpathSync(dir),dir);
 const record=privateJson(join(dir,'retention.json')),lease=privateJson(join(root,'var/qa-executor.lock.json'));
 const digest=createHash('sha256').update(token).digest('hex');
 const fixture=record.kind==='tests'&&record.inputs?.qa_fixture_scope==='job-barrier-fixture';
 assert.ok((record.kind==='sp-runtime-refresh'&&runId.startsWith('qa-sp-runtime-refresh-'))||(fixture&&runId.startsWith('qa-tests-')),'Unsupported barrier run scope');
 assert.equal(record.status,'running');assert.equal(record.id,runId);assert.equal(lease.run_id,runId);
 assert.equal(record.root,root);assert.equal(lease.root,root);assert.equal(record.token_sha256,digest);assert.equal(lease.token_sha256,digest);assert.deepEqual(record.process,lease.process);
 assert.ok(same(processIdentity(record.process.pid),record.process));assert.equal(parent(process.ppid),record.process.pid);
 assert.equal(Number(execFileSync('ps',['-p',String(process.pid),'-o','pgid='],{encoding:'utf8',timeout:5000}).trim()),process.pid);
 phase='watchdog';let authenticated=false;
 for(let i=0;i<60&&!authenticated;i++){
  for(const r of record.resources??[]){
   const a=r.metadata?.watchdog_ready_path,b=r.metadata?.watchdog_child_path;
   if(r.kind!=='process'||r.owned!==true||typeof a!=='string'||typeof b!=='string'||dirname(resolve(a))!==dir||dirname(resolve(b))!==dir)continue;
   try{const ready=privateJson(a),child=privateJson(b);if(ready.schema==='curriculos/qa-command-watchdog-v1'&&child.schema===ready.schema&&ready.run_id===runId&&child.run_id===runId&&same(processIdentity(process.ppid),ready.process)&&same(processIdentity(process.pid),child.process)&&JSON.stringify(ready.process)===JSON.stringify(child.parent)&&JSON.stringify(ready.parent)===JSON.stringify(record.process)&&child.process_group===process.pid){authenticated=true;break;}}catch{/* receipts may not exist yet */}
  }
  if(!authenticated)await new Promise(r=>setTimeout(r,50));
 }
 assert.ok(authenticated,'Watchdog proof unavailable');
 phase='code-identity';assertBarrierCodeIdentity(root,record.inputs.reviewed_source_tree_sha256,record.inputs.runtime_dependencies_sha256,record.inputs.node_executable,record.inputs.node_executable_sha256);
 phase='resource-identity';
 const operation=process.env.QA_BARRIER_OPERATION??'';assert.ok(['acquire','verify','release','verify-absent'].includes(operation));
 const resourceId=process.env.QA_BARRIER_RESOURCE??'',resource=(record.resources??[]).find((r:{id:string})=>r.id===resourceId);
 assert.ok(resource&&resource.kind==='qa-runtime-quiescence'&&resource.owned===true&&resource.disposition==='retain'&&resource.project===record.inputs.project);
 assert.ok(operation==='acquire'?resource.status==='planned':resource.status==='created','Barrier has unexpected lifecycle state');
 const meta=resource.metadata??{};assert.equal(meta.cluster_id,record.inputs.db_cluster_id);
 const barrierRunId=fixture?`qa-sp-runtime-refresh-${runId.slice(-36)}`:runId;
 const identity=jobBarrierIdentity(barrierRunId,meta.cluster_id,meta.database_oid,meta.jobs_oid);
 assert.equal(meta.barrier_identity,identity.marker);assert.equal(meta.function_name,identity.functionName);assert.equal(meta.trigger_name,identity.triggerName);
 phase='container-identity';const container=record.inputs.database_container_id,port=record.inputs.database_port,project=record.inputs.project;
 assert.match(container,/^[a-f0-9]{64}$/);assert.ok(Number.isInteger(port)&&port>0&&port<=65535);
 const details=JSON.parse(execFileSync('docker',['inspect',container],{encoding:'utf8',timeout:10000}));assert.equal(details.length,1);
 const d=details[0];assert.equal(d.Id,container);assert.equal(d.State.Running,true);
 if(fixture){
  const owned=(record.resources??[]).filter((r:{kind:string;owned:boolean;status:string;metadata?:Record<string,unknown>})=>r.kind==='container'&&r.owned===true&&r.status==='created'&&r.metadata?.container_id===container);
  assert.equal(owned.length,1,'Fixture container is not owned by this run');assert.equal(d.Config.Labels['org.curriculos-abertos.qa-run'],runId);
  assert.match(d.Name,/^\/ca-tests-[a-f0-9]{12}$/);assert.equal(project,`fixture/${runId}`);
  assert.equal(owned[0].id,d.Name.slice(1));assert.equal(owned[0].metadata.ownership_marker,runId);
  const volume=owned[0].metadata.data_volume;assert.match(volume,/^ca-tests-data-[a-f0-9]{12}$/);
  const volumes=(record.resources??[]).filter((r:{kind:string;id:string;owned:boolean;status:string;metadata?:Record<string,unknown>})=>r.kind==='volume'&&r.id===volume&&r.owned===true&&r.status==='created'&&r.metadata?.ownership_marker===runId);
  assert.equal(volumes.length,1,'Fixture volume is not owned by this run');
  assert.ok(d.Mounts.some((m:{Type:string;Name?:string;Destination:string})=>m.Type==='volume'&&m.Name===volume&&m.Destination==='/var/lib/postgresql/data'));
 }else{assert.equal(d.Config.Labels['com.docker.compose.project'],project);assert.equal(d.Config.Labels['com.docker.compose.service'],'db');}
 assert.deepEqual(d.NetworkSettings.Ports['5432/tcp'],[{HostIp:'127.0.0.1',HostPort:String(port)}]);
 phase='database-operation';const password=process.env.QA_BARRIER_PASSWORD??'';assert.ok(password,'QA database credential unavailable');
 const pool=new pg.Pool({host:'127.0.0.1',port,user:'curriculos_qa',database:'curriculos_qa',password,connectionTimeoutMillis:3000});
 const adapter:BarrierPool={connect:async()=>{const c=await pool.connect();return{query:async(text,values)=>({rows:(await c.query(text,values)).rows}),release:error=>c.release(error)};}};
 try{await executeBarrierOperation(adapter,operation as 'acquire'|'verify'|'release'|'verify-absent',identity);}finally{await pool.end();}
 return {operation,run_id:runId,barrier_identity:identity.marker,passed:true};
}
main().then(result=>console.log(JSON.stringify(result))).catch(error=>{console.error(JSON.stringify(barrierFailure(phase,error)));process.exitCode=1;});
