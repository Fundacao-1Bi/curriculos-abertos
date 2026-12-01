/** Prepared PE orchestration. Host-only admission and materialization remain
 * fail-closed until the executor and worker are independently reviewed. */
import assert from 'node:assert/strict';
import {join} from 'node:path';
import {QaExecutor,type HostReceiptProject} from './qa-executor';
import {createReceiptWorkspace} from './qa-source-receipt';
import {materializeReviewedPe,supervisedReviewedPeInputPlan,assertPeMaterializationMatchesPlan} from './qa-reviewed-pe-plan';
import {planReviewedPe} from './qa-reviewed-pe';

const GiB=1024**3;
export interface ReviewedPeRunOptions {owner:string;reviewedPipelineSha256:string;growthBytes:number;hostReceiptProjects:HostReceiptProject[];}
export function validateReviewedPeRunOptions(o:ReviewedPeRunOptions){
 assert.ok(typeof o.owner==='string'&&o.owner.trim(),'PE retention owner required');assert.match(o.reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 assert.ok(Number.isSafeInteger(o.growthBytes)&&o.growthBytes>=4*GiB&&o.growthBytes<=Number.MAX_SAFE_INTEGER-20*GiB,'Calculated PE growth budget required');
 assert.ok(Array.isArray(o.hostReceiptProjects)&&o.hostReceiptProjects.length===2&&new Set(o.hostReceiptProjects.map(x=>x.name)).size===2);
 assert.ok(o.hostReceiptProjects.every(x=>/^curriculos-abertos-clean-[a-z0-9-]+$/.test(x.name)&&/^[a-f0-9]{64}$/.test(x.identity_sha256)));
}
export async function runReviewedPe(options:ReviewedPeRunOptions,executor=new QaExecutor()){
 validateReviewedPeRunOptions(options);
 // PE admission and materialization are not implemented. Refuse before a
 // workspace or resource is registered even if another caller changes the
 // executor's supported kinds later.
 assert.fail('PE reviewed receipt admission and materialization are not implemented');
 return executor.run({kind:'reviewed-pe',purpose:'Prepare reviewed PE EI source receipt against pinned ECA',owner:options.owner,requiresDocker:true,
  hostReceiptProjects:options.hostReceiptProjects,inputs:{reviewed_pipeline_sha256:options.reviewedPipelineSha256}},async qa=>{
  qa.reserve({required_free_bytes:20*GiB+options.growthBytes,reserve_bytes:20*GiB,stage:'PE receipt materialization and preparation'});
  const plan=supervisedReviewedPeInputPlan(qa,options.reviewedPipelineSha256);
  assert.ok(options.growthBytes>=plan.estimatedGrowthBytes,'Explicit PE growth budget is below the authenticated input estimate');
  const child=createReceiptWorkspace(qa).path;
  const materialized=materializeReviewedPe(qa,child,options.reviewedPipelineSha256,plan);
  assertPeMaterializationMatchesPlan(plan,materialized);
  const python=join(executor.root,'var/venv-pipeline/bin/python'),env={...qa.childEnvironment(),PYTHONPATH:'',PYTHONNOUSERSITE:'1',PYTHONHOME:''};
  const runtime=JSON.parse(String(qa.commandSync(python,['-B',join(child,'pipeline/reviewed_to_runtime_identity.py'),executor.root],{env,timeout:60000})));
  assert.equal(typeof runtime.distribution_manifests_sha256,'string');
  planReviewedPe(qa,new Date().toISOString(),options.reviewedPipelineSha256,JSON.stringify(runtime));
  const result=JSON.parse(String(qa.commandSync(python,['-B',join(child,'pipeline/qa_reviewed_pe_entry.py')],{env,timeout:45*60*1000})));
  assert.ok(typeof result.publication==='string'&&result.publication.length>0&&typeof result.manifest_sha256==='string'&&/^[a-f0-9]{64}$/.test(result.manifest_sha256));
  assert.ok(result.validation&&typeof result.validation==='object'&&result.preservation&&typeof result.preservation==='object');
  qa.recordReport('reviewed-pe-result',result);return {runId:qa.record.id,...result};
 });
}
