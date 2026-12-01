import test from 'node:test';
import assert from 'node:assert/strict';
import type {QaRun} from '../scripts/qa-executor';
import {spawnSync} from 'node:child_process';
import {jobBarrierRefreshHook,watchdogBarrierTransport,type SupervisedBarrierTransport} from '../scripts/qa-runtime-job-barrier-adapter';
import {jobBarrierIdentity} from '../scripts/qa-runtime-job-barrier';
import {nodeExecutableIdentity} from '../scripts/qa-runtime-code-identity';
import {barrierFailure,safeBarrierStderr} from '../scripts/qa-runtime-barrier-diagnostic';

function fixture(fail?:string){
 const events:string[]=[];const resource={id:'qa/barrier',project:'qa-project',kind:'qa-runtime-quiescence',owned:true,disposition:'retain',status:'planned',metadata:{cluster_id:'123',database_oid:'16384',jobs_oid:'16385'}};
 const qa={record:{id:'qa-sp-runtime-refresh-11111111-1111-4111-8111-111111111111',kind:'sp-runtime-refresh',inputs:{project:'qa-project',db_cluster_id:'123'},resources:[resource]},throwIfAborted:()=>{},updateResource:(_id:string,update:{metadata:object})=>{events.push('intent');Object.assign(resource.metadata,update.metadata);}} as unknown as QaRun;
 const transport:SupervisedBarrierTransport=async(_qa,operation)=>{events.push(operation);if(operation===fail)throw Error('uncertain '+operation);};
 return {qa,events,resource,acquire:()=>jobBarrierRefreshHook(transport)(qa,resource.id)};
}

test('records deterministic identity before acquire and confirms absence after release',async()=>{
 const f=fixture();const barrier=await f.acquire();await barrier.verify();await barrier.release();
 assert.deepEqual(f.events,['intent','acquire','verify','release','verify-absent']);
 assert.match(barrier.identity,/^curriculos\/qa-runtime-quiescence-v1:/);
});

test('uncertain acquisition or readback fails closed and leaves the resource registered',async()=>{
 for(const failure of ['acquire','release','verify-absent']){
  const f=fixture(failure);
  if(failure==='acquire')await assert.rejects(f.acquire(),/uncertain acquire/);
  else {const barrier=await f.acquire();await assert.rejects(barrier.release(),/uncertain/);}
  assert.equal(f.resource.status,'planned');assert.ok(f.events.includes('intent'));
 }
});

test('watchdog transport passes credential privately and checks exact receipt',async()=>{
 const identity=jobBarrierIdentity('qa-sp-runtime-refresh-11111111-1111-4111-8111-111111111111','123','16384','16385');
 let bad=false;const node=nodeExecutableIdentity();
 const qa={record:{id:identity.runId,inputs:{node_executable:node.path,node_executable_sha256:node.sha256},resources:[{id:'intent',kind:'qa-runtime-quiescence',owned:true,metadata:{barrier_identity:identity.marker}}]},throwIfAborted:()=>{},childEnvironment:()=>({QA_EXECUTOR_TOKEN:'token',NODE_OPTIONS:'--require evil',NODE_PATH:'/evil',NODE_PG_FORCE_NATIVE:'1'}),
  commandSync:(exe:string,args:string[],options:{env:Record<string,string>;isolatedEnvironment:boolean})=>{assert.equal(exe,node.path);assert.equal(options.isolatedEnvironment,true);assert.deepEqual(args,['--import','tsx','scripts/qa-runtime-job-barrier-transport-child.ts']);assert.equal(options.env.QA_BARRIER_PASSWORD,'secret');assert.equal(options.env.QA_BARRIER_RESOURCE,'intent');for(const name of ['NODE_OPTIONS','NODE_PATH','NODE_PG_FORCE_NATIVE'])assert.equal(options.env[name],undefined);return JSON.stringify({passed:true,operation:bad?'release':'verify',run_id:identity.runId,barrier_identity:identity.marker});}} as unknown as QaRun;
 const transport=watchdogBarrierTransport('secret');await transport(qa,'verify',identity);bad=true;await assert.rejects(transport(qa,'verify',identity),/receipt mismatch/);
});

test('transport child refuses direct invocation without an executor lease',()=>{
 const result=spawnSync(process.execPath,['--import','tsx','scripts/qa-runtime-job-barrier-transport-child.ts'],{encoding:'utf8',env:{PATH:process.env.PATH??'',NODE_ENV:'test'},timeout:10000});
 assert.notEqual(result.status,0);assert.deepEqual(JSON.parse(result.stderr),{schema:'curriculos/qa-barrier-failure-v1',phase:'lease',category:'guard-rejected',requires_review:true});assert.equal(result.stdout,'');
});

test('failure diagnostic does not disclose exception details',()=>{
 const secret='password token sql path';
 for(const error of [new Error(secret),new assert.AssertionError({message:secret}),{message:secret,code:secret}]){
  const output=JSON.stringify(barrierFailure('database-operation',error));
  assert.doesNotMatch(output,/password|token|sql|path/);
 }
 assert.equal(barrierFailure('resource-identity',new assert.AssertionError({message:secret})).category,'guard-rejected');
 assert.equal(safeBarrierStderr(`Error loading module: ${secret}`),'Barrier child failed; details withheld');
 assert.equal(safeBarrierStderr(JSON.stringify({...barrierFailure('lease',Error()),extra:secret})),'Barrier child failed; details withheld');
 assert.equal(safeBarrierStderr(JSON.stringify(barrierFailure('lease',Error()))),JSON.stringify(barrierFailure('lease',Error())));
});

test('untrusted stdout never appears in transport errors',async()=>{
 const secret='private-secret-from-child',identity=jobBarrierIdentity('qa-sp-runtime-refresh-11111111-1111-4111-8111-111111111111','123','16384','16385'),node=nodeExecutableIdentity();
 for(const output of [secret,JSON.stringify({passed:true,operation:secret,run_id:identity.runId,barrier_identity:identity.marker}),JSON.stringify({passed:true,operation:'verify',run_id:identity.runId,barrier_identity:identity.marker,extra:secret})]){
  const qa={record:{id:identity.runId,inputs:{node_executable:node.path,node_executable_sha256:node.sha256},resources:[{id:'intent',kind:'qa-runtime-quiescence',owned:true,metadata:{barrier_identity:identity.marker}}]},throwIfAborted:()=>{},childEnvironment:()=>({}),commandSync:()=>output} as unknown as QaRun;
  await assert.rejects(watchdogBarrierTransport('password')(qa,'verify',identity),(error:unknown)=>{assert.ok(error instanceof Error);assert.ok(!error.message.includes(secret));return true;});
 }
});
