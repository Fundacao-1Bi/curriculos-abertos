import test from 'node:test';
import assert from 'node:assert/strict';
import {runReviewedTo,validateReviewedToRunOptions} from '../scripts/qa-reviewed-to-run';
import type {QaExecutor} from '../scripts/qa-executor';

const valid={reviewedPipelineSha256:'a'.repeat(64),growthBytes:4*1024**3,owner:'fixture owner'};

test('reviewed TO run requires a pinned code identity, owner and bounded growth',()=>{
 validateReviewedToRunOptions(valid);
 for(const candidate of [
  {...valid,reviewedPipelineSha256:'a'.repeat(63)},
  {...valid,reviewedPipelineSha256:'A'.repeat(64)},
  {...valid,growthBytes:4*1024**3-1},
  {...valid,growthBytes:Number.MAX_SAFE_INTEGER},
  {...valid,owner:'  '},
  {...valid,hostReceiptProjects:[{name:'curriculos-abertos-clean-one',identity_sha256:'b'.repeat(64)}]},
  {...valid,hostReceiptProjects:[{name:'curriculos-abertos-clean-one',identity_sha256:'b'.repeat(64)},{name:'curriculos-abertos-clean-one',identity_sha256:'c'.repeat(64)}]},
 ])assert.throws(()=>validateReviewedToRunOptions(candidate));
});

test('reviewed TO passes only explicitly supplied project identities to executor admission',async()=>{
 const reviewed=[{name:'curriculos-abertos-clean-one',identity_sha256:'b'.repeat(64)},{name:'curriculos-abertos-clean-two',identity_sha256:'c'.repeat(64)}];
 const executor={run:async(options:{hostReceiptProjects:unknown})=>{assert.deepEqual(options.hostReceiptProjects,reviewed);throw new Error('fixture admission rejected');}} as unknown as QaExecutor;
 await assert.rejects(runReviewedTo({...valid,hostReceiptProjects:reviewed},executor),/fixture admission rejected/);
});

test('reviewed TO orchestration requires executor admission before work',async()=>{
 const executor={run:async(options:{kind:string;requiresDocker:boolean;owner:string})=>{
  assert.equal(options.kind,'reviewed-to');assert.equal(options.requiresDocker,true);assert.equal(options.owner,valid.owner);
  throw new Error('fixture admission rejected');
 }} as unknown as QaExecutor;
 await assert.rejects(runReviewedTo(valid,executor),/fixture admission rejected/);
});
