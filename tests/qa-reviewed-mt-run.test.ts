import test from 'node:test';
import assert from 'node:assert/strict';
import {QaExecutor} from '../scripts/qa-executor';
import {runReviewedMt,validateReviewedMtRunOptions} from '../scripts/qa-reviewed-mt-run';
import {planReviewedMt} from '../scripts/qa-reviewed-mt';

const GiB=1024**3;
const valid={owner:'test',reviewedPipelineSha256:'a'.repeat(64),growthBytes:4*GiB,hostReceiptProjects:[
 {name:'curriculos-abertos-clean-1',identity_sha256:'b'.repeat(64)},
 {name:'curriculos-abertos-clean-2',identity_sha256:'c'.repeat(64)}]};

test('MT options require owner, reviewed code, budget and two distinct project pins',()=>{
 assert.doesNotThrow(()=>validateReviewedMtRunOptions(valid));
 for(const invalid of [{...valid,owner:''},{...valid,reviewedPipelineSha256:'x'},
  {...valid,growthBytes:4*GiB-1},{...valid,hostReceiptProjects:[valid.hostReceiptProjects[0],valid.hostReceiptProjects[0]]}])
  assert.throws(()=>validateReviewedMtRunOptions(invalid));
});

test('MT orchestration uses the dedicated host-only scope without bypassing admission',async()=>{
 // Do not enter the callback: this test must not read real inputs or allocate a workspace.
 const executor={run:async(options:any)=>{assert.equal(options.kind,'reviewed-mt');assert.equal(options.requiresDocker,true);assert.deepEqual(options.hostReceiptProjects,valid.hostReceiptProjects);throw Error('synthetic pending run');}} as unknown as QaExecutor;
 await assert.rejects(runReviewedMt(valid,executor),/synthetic pending run/);
});

test('MT orchestration refuses before reserve or workspace allocation even after admission',async()=>{
 let touched=false;
 const executor={run:async(_options:any,body:(qa:any)=>unknown)=>body({reserve:()=>{touched=true;throw Error('unexpected reserve');}})} as unknown as QaExecutor;
 await assert.rejects(runReviewedMt(valid,executor),/materialization remains disabled/);
 assert.equal(touched,false);
});

test('MT worker binding rejects an unrelated run before accessing workspace',()=>{
 const qa:any={record:{kind:'tests'},directory:'/missing'};
 assert.throws(()=>planReviewedMt(qa,'2026-11-05T12:00:00.000Z','a'.repeat(64),'{}'));
});
