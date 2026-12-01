/** Orchestration for a reviewed TO receipt; an explicit caller must provide
 * reviewed code identity, owner and a capacity budget.
 *
 * This is deliberately separate from the producer and materializer: a caller
 * must provide a previously reviewed pipeline identity and a calculated growth
 * budget. Merely using the minimum accepted budget is not a capacity proof.
 */
import assert from 'node:assert/strict';
import {join} from 'node:path';
import {QaExecutor,hostReceiptProjectIdentities,type HostReceiptProject} from './qa-executor';
import {createReceiptWorkspace} from './qa-source-receipt';
import {planReviewedTo} from './qa-reviewed-to';
import {materializeReviewedTo,reviewedToInputPlan} from './qa-reviewed-to-materialize';

const GIB=1024**3;
export interface ReviewedToRunOptions {
 reviewedPipelineSha256:string;
 /** Calculated maximum additional disk consumption, including all copies. */
 growthBytes:number;
 owner:string;
 /** Exact previously reviewed Docker project identities; omit for the normal one-project guard. */
 hostReceiptProjects?:HostReceiptProject[];
}

/** Read-only inspection for a human/agent to review and pass back explicitly. */
export function inspectReviewedToHostProjects(executor=new QaExecutor()):HostReceiptProject[]{
 const containers=executor.probes.containers();
 return hostReceiptProjectIdentities(containers,executor.probes.hostReceiptVolumes([]));
}

export function validateReviewedToRunOptions(options:ReviewedToRunOptions) {
 assert.match(options.reviewedPipelineSha256,/^[0-9a-f]{64}$/,'Previously reviewed pipeline identity is required');
 assert.ok(Number.isSafeInteger(options.growthBytes)&&options.growthBytes>=4*GIB&&options.growthBytes<=Number.MAX_SAFE_INTEGER-20*GIB,'A calculated growth budget of at least 4 GiB is required');
 assert.ok(typeof options.owner==='string'&&options.owner.trim(),'A retention owner is required');
 if(options.hostReceiptProjects){
  assert.ok(options.hostReceiptProjects.length===2&&new Set(options.hostReceiptProjects.map(p=>p.name)).size===2,'Exactly two reviewed QA project identities are required');
  assert.ok(options.hostReceiptProjects.every(p=>/^curriculos-abertos-clean-[a-z0-9-]+$/.test(p.name)&&/^[a-f0-9]{64}$/.test(p.identity_sha256)),'Invalid reviewed QA identity');
 }
}

export async function runReviewedTo(options:ReviewedToRunOptions,executor=new QaExecutor()) {
 validateReviewedToRunOptions(options);
 return executor.run({kind:'reviewed-to',purpose:'Prepare reviewed TO-EI source receipt against pinned ECA',owner:options.owner,
  requiresDocker:true,hostReceiptProjects:options.hostReceiptProjects,inputs:{reviewed_pipeline_sha256:options.reviewedPipelineSha256}},async qa=>{
  const plan=reviewedToInputPlan(executor.root,options.reviewedPipelineSha256);
  assert.ok(options.growthBytes>=plan.estimatedGrowthBytes,'Explicit growth budget is below the input-derived estimate');
  qa.reserve({required_free_bytes:20*GIB+options.growthBytes,reserve_bytes:20*GIB,stage:'TO receipt materialization and preparation'});
  const child=createReceiptWorkspace(qa).path;
  const materialized=materializeReviewedTo(qa,child,options.reviewedPipelineSha256);
  assert.equal(materialized.estimated_growth_bytes,plan.estimatedGrowthBytes,'Input plan changed after reservation');
  const python=join(executor.root,'var/venv-pipeline/bin/python');
  const childEnv={...qa.childEnvironment(),PYTHONPATH:'',PYTHONNOUSERSITE:'1',PYTHONHOME:''};
  const runtimeOutput=qa.commandSync(python,['-B',join(child,'pipeline/reviewed_to_runtime_identity.py'),executor.root],{
   env:childEnv,timeout:60*1000,
  });
  assert.equal(typeof runtimeOutput,'string');
  const runtime=JSON.parse(runtimeOutput as string) as Record<string,unknown>;
  assert.equal(typeof runtime.distribution_manifests_sha256,'string','Python runtime identity missing');
  // The worker recomputes this identity and only permits the exact package
  // directories identified by this interpreter inside the parent workspace.
  qa.setInputs({reviewed_to_runtime_identity:JSON.stringify(runtime)});
  // Register the receipt journal only after the identity helper completed.
  // A failed preflight must not look like an interrupted receipt writer.
  planReviewedTo(qa,new Date().toISOString(),options.reviewedPipelineSha256);
  // Keep the registered child tree immutable: Python must not create
  // unregistered __pycache__ files while the watchdog runs.
  const output=qa.commandSync(python,['-B',join(child,'pipeline/qa_reviewed_to_entry.py')],{
   env:childEnv,timeout:45*60*1000,
  });
  assert.equal(typeof output,'string');
  const result=JSON.parse(output as string) as {publication?:unknown;manifest_sha256?:unknown;validation?:unknown;preservation?:unknown};
  assert.ok(typeof result.publication==='string'&&result.publication.length>0,'Worker did not identify the receipt');
  assert.ok(typeof result.manifest_sha256==='string'&&/^[0-9a-f]{64}$/.test(result.manifest_sha256),'Worker did not identify the receipt hash');
  assert.ok(result.validation&&typeof result.validation==='object'&&result.preservation&&typeof result.preservation==='object','Worker did not return verification');
  qa.recordReport('reviewed-to-result',result);
  return {runId:qa.record.id,...result};
 });
}

// No automatic CLI: invoke explicitly after reviewing the exact code identity,
// resource estimate and current inventory. Admission remains in QaExecutor.
