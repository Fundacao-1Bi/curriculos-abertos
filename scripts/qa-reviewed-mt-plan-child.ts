/** Fixed, read-only MT planner. Only an active QaExecutor watchdog child may
 * read national inputs; importing this module does not grant a QA lease. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {realpathSync} from 'node:fs';
import {dirname,join,resolve} from 'node:path';
import {execFileSync} from 'node:child_process';
import {processIdentity} from './qa-executor';
import {readPrivateProof} from './qa-private-proof';
import {assertBarrierCodeIdentity} from './qa-runtime-code-identity';
import {reviewedMtInputPlan} from './qa-reviewed-mt-plan';

type Pid={pid:number;start:string;host:string};
const same=(a:Pid|null,b:Pid|undefined)=>!!a&&!!b&&a.pid===b.pid&&a.start===b.start&&a.host===b.host;
const read=(path:string)=>JSON.parse(readPrivateProof(path).toString('utf8'));
const ps=(pid:number,field:string)=>Number(execFileSync('ps',['-p',String(pid),'-o',`${field}=`],{encoding:'utf8',timeout:5000}).trim());
async function main(){
 const root=realpathSync(process.env.QA_EXECUTOR_ROOT??''),run=process.env.QA_EXECUTOR_RUN_ID??'',token=process.env.QA_EXECUTOR_TOKEN??'';
 assert.match(run,/^qa-reviewed-mt-[a-f0-9-]{36}$/);assert.ok(token);const dir=join(root,'var/jobs',run);assert.equal(realpathSync(dir),dir);
 const record=read(join(dir,'retention.json')),lease=read(join(root,'var/qa-executor.lock.json'));
 const digest=createHash('sha256').update(token).digest('hex');
 assert.equal(record.kind,'reviewed-mt');assert.equal(record.status,'running');assert.equal(record.id,run);assert.equal(lease.run_id,run);
 assert.equal(record.root,root);assert.equal(lease.root,root);assert.equal(record.token_sha256,digest);assert.equal(lease.token_sha256,digest);assert.deepEqual(record.process,lease.process);
 assert.ok(record.budget&&record.budget.reserve_bytes>=20*1024**3&&record.budget.required_free_bytes-record.budget.reserve_bytes>=4*1024**3);
 assert.ok(same(processIdentity(record.process.pid),record.process));assert.equal(ps(process.ppid,'ppid'),record.process.pid);assert.equal(ps(process.pid,'pgid'),process.pid);
 let authenticated=false;
 for(let i=0;i<60&&!authenticated;i++){
  for(const r of record.resources??[]){const a=r.metadata?.watchdog_ready_path,b=r.metadata?.watchdog_child_path;
   if(r.kind!=='process'||r.owned!==true||typeof a!=='string'||typeof b!=='string'||dirname(resolve(a))!==dir||dirname(resolve(b))!==dir)continue;
   try{const ready=read(a),child=read(b);if(ready.schema==='curriculos/qa-command-watchdog-v1'&&child.schema===ready.schema&&ready.run_id===run&&child.run_id===run&&same(processIdentity(process.ppid),ready.process)&&same(processIdentity(process.pid),child.process)&&JSON.stringify(ready.process)===JSON.stringify(child.parent)&&JSON.stringify(ready.parent)===JSON.stringify(record.process)&&child.process_group===process.pid){authenticated=true;break;}}catch{/* Watchdog is still creating receipts. */}
  }
  if(!authenticated)await new Promise(r=>setTimeout(r,50));
 }
 assert.ok(authenticated,'Watchdog receipt unavailable');
 const inputs=record.inputs;assert.match(inputs.reviewed_pipeline_sha256,/^[a-f0-9]{64}$/);
 assertBarrierCodeIdentity(root,inputs.planner_source_tree_sha256,inputs.planner_dependencies_sha256,inputs.planner_node_executable,inputs.planner_node_sha256);
 const plan=reviewedMtInputPlan(root,inputs.reviewed_pipeline_sha256);
 assert.equal(plan.source,'mt-drc-ei-primario-2018');
 assertBarrierCodeIdentity(root,inputs.planner_source_tree_sha256,inputs.planner_dependencies_sha256,inputs.planner_node_executable,inputs.planner_node_sha256);
 assert.ok(same(processIdentity(record.process.pid),record.process));
 return {schema:'curriculos/reviewed-mt-plan-v1',run_id:run,plan};
}
main().then(x=>console.log(JSON.stringify(x))).catch(()=>{console.error('MT supervised plan failed; review retained run');process.exitCode=1;});
