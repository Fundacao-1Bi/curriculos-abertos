/** Refresh-side barrier integration. The transport MUST execute its operation
 * under an authenticated QaExecutor watchdog; a direct Pool on the owner process
 * does not satisfy this contract. No production transport/CLI is supplied here.
 */
import assert from 'node:assert/strict';
import type {QaRun} from './qa-executor';
import {jobBarrierIdentity,acquireJobBarrier,verifyJobBarrier,releaseJobBarrier,verifyJobBarrierAbsent,type BarrierPool,type JobBarrierIdentity} from './qa-runtime-job-barrier';
import {nodeExecutableIdentity} from './qa-runtime-code-identity';

type Operation='acquire'|'verify'|'release'|'verify-absent';
export type SupervisedBarrierTransport=(qa:QaRun,operation:Operation,identity:JobBarrierIdentity)=>Promise<void>;

/** Use only with an independently reviewed QA database container/port and a
 * credential supplied in memory. The worker authenticates the lease, watchdog,
 * resource and Docker endpoint again before opening the connection. */
export function watchdogBarrierTransport(password:string):SupervisedBarrierTransport {
 assert.ok(password,'QA database credential required');
 return async(qa,operation,identity)=>{
  qa.throwIfAborted();
  const matches=qa.record.resources.filter(r=>r.kind==='qa-runtime-quiescence'&&r.owned&&r.metadata?.barrier_identity===identity.marker);
  assert.equal(matches.length,1,'Expected exactly one registered barrier');
  const node=nodeExecutableIdentity();assert.equal(node.path,qa.record.inputs.node_executable,'Node path differs from review');assert.equal(node.sha256,qa.record.inputs.node_executable_sha256,'Node executable differs from review');
  const lease=qa.childEnvironment();
  const env={PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',HOME:process.env.HOME,
   QA_EXECUTOR_RUN_ID:lease.QA_EXECUTOR_RUN_ID,QA_EXECUTOR_TOKEN:lease.QA_EXECUTOR_TOKEN,QA_EXECUTOR_ROOT:lease.QA_EXECUTOR_ROOT,
   QA_EXECUTOR_PARENT_PID:lease.QA_EXECUTOR_PARENT_PID,QA_BARRIER_PASSWORD:password,QA_BARRIER_OPERATION:operation,QA_BARRIER_RESOURCE:matches[0].id};
  const output=String(qa.commandSync(node.path,['--import','tsx','scripts/qa-runtime-job-barrier-transport-child.ts'],{
   timeout:60000,isolatedEnvironment:true,sensitiveStderr:true,env,
  }));
  let receipt:{passed?:boolean;operation?:string;run_id?:string;barrier_identity?:string};try{receipt=JSON.parse(output);}catch{throw Error('Barrier worker returned invalid receipt');}
  assert.ok(receipt&&Object.keys(receipt).sort().join(',')==='barrier_identity,operation,passed,run_id'&&receipt.passed===true&&receipt.operation===operation&&receipt.run_id===qa.record.id&&receipt.barrier_identity===identity.marker,'Barrier worker receipt mismatch');qa.throwIfAborted();
 };
}

/** Worker-side dispatch, only after the transport has authenticated the lease,
 * watchdog, exact QA container and private connection. No standalone CLI. */
export async function executeBarrierOperation(pool:BarrierPool,operation:Operation,identity:JobBarrierIdentity){
 switch(operation){
  case 'acquire':return acquireJobBarrier(pool,identity);
  case 'verify':return verifyJobBarrier(pool,identity);
  case 'release':return releaseJobBarrier(pool,identity);
  case 'verify-absent':return verifyJobBarrierAbsent(pool,identity);
  default:throw Error('Unsupported barrier operation');
 }
}

/** The resource and reviewed object identities are committed before acquisition.
 * A release is reported only after a separate absence readback succeeds. */
export function jobBarrierRefreshHook(transport:SupervisedBarrierTransport){
 return async (qa:QaRun,resourceId:string)=>{
  qa.throwIfAborted();
  assert.equal(qa.record.kind,'sp-runtime-refresh','Only a refresh lease may install its barrier');
  const resource=qa.record.resources.find(r=>r.id===resourceId);
  assert.ok(resource&&resource.kind==='qa-runtime-quiescence'&&resource.owned&&resource.disposition==='retain'&&resource.status==='planned','Barrier intent is not registered');
  assert.equal(resource.project,qa.record.inputs.project,'Barrier belongs to another QA project');
  const meta=resource.metadata??{};
  assert.equal(typeof meta.cluster_id,'string');assert.equal(typeof meta.database_oid,'string');assert.equal(typeof meta.jobs_oid,'string');
  assert.equal(meta.cluster_id,qa.record.inputs.db_cluster_id,'Barrier cluster differs from reviewed run');
  const identity=jobBarrierIdentity(qa.record.id,meta.cluster_id as string,meta.database_oid as string,meta.jobs_oid as string);
  qa.updateResource(resourceId,{metadata:{barrier_identity:identity.marker,function_name:identity.functionName,trigger_name:identity.triggerName}});
  await transport(qa,'acquire',identity);qa.throwIfAborted();
  return {identity:identity.marker,
   verify:async()=>{qa.throwIfAborted();await transport(qa,'verify',identity);qa.throwIfAborted();},
   release:async()=>{qa.throwIfAborted();await transport(qa,'release',identity);qa.throwIfAborted();await transport(qa,'verify-absent',identity);qa.throwIfAborted();},
   retain:async(reason:string)=>{void reason;/* The registered barrier remains for adjudication. */}};
 };
}
