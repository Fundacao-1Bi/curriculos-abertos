/** DF orchestration under host-only QaExecutor admission. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {closeSync,constants,fstatSync,lstatSync,openSync,readFileSync,realpathSync} from 'node:fs';
import {join} from 'node:path';
import {QaExecutor,type HostReceiptProject} from './qa-executor';
import {createReceiptWorkspace} from './qa-source-receipt';
import {materializeReviewedDf,supervisedReviewedDfInputPlan,assertDfMaterializationMatchesPlan} from './qa-reviewed-df-plan';
import {planReviewedDf} from './qa-reviewed-df';

const GiB=1024**3;
export interface ReviewedDfRunOptions {owner:string;reviewedPipelineSha256:string;growthBytes:number;hostReceiptProjects:HostReceiptProject[];}
export function validateReviewedDfRunOptions(o:ReviewedDfRunOptions){
 assert.ok(typeof o.owner==='string'&&o.owner.trim(),'DF retention owner required');assert.match(o.reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 assert.ok(Number.isSafeInteger(o.growthBytes)&&o.growthBytes>=4*GiB&&o.growthBytes<=Number.MAX_SAFE_INTEGER-20*GiB,'Calculated DF growth budget required');
 assert.ok(Array.isArray(o.hostReceiptProjects)&&o.hostReceiptProjects.length===2&&new Set(o.hostReceiptProjects.map(x=>x.name)).size===2);
 assert.ok(o.hostReceiptProjects.every(x=>/^curriculos-abertos-clean-[a-z0-9-]+$/.test(x.name)&&/^[a-f0-9]{64}$/.test(x.identity_sha256)));
}
/** Treat the worker response as untrusted. The executor independently verifies
 * the receipt journal at finish; this additionally prevents a mismatched or
 * incomplete worker result from being reported as the receipt it validated. */
export function validateReviewedDfWorkerResult(value:unknown,journal:unknown,runId:string,observed:{sha256:string;manifest:Record<string,unknown>}){
 assert.ok(value&&typeof value==='object'&&!Array.isArray(value),'DF worker result missing');
 const result=value as Record<string,unknown>,publication=result.publication,digest=result.manifest_sha256;
 assert.ok(typeof publication==='string'&&/^ca-[a-f0-9]{20}$/.test(publication),'DF worker publication invalid');
 assert.ok(typeof digest==='string'&&/^[a-f0-9]{64}$/.test(digest),'DF worker manifest hash invalid');
 assert.equal(digest,observed.sha256,'DF worker manifest hash differs from the retained file');
 const validation=result.validation as Record<string,unknown>|undefined;
 assert.ok(validation&&typeof validation==='object'&&!Array.isArray(validation)&&validation.status==='verified_integrity'&&
  validation.publication===publication&&validation.artifact_sha256===digest&&
  validation.artifact===`data/bundles/${publication}.manifest.json`&&validation.format==='curriculos-abertos/sharded-v1',
  'DF worker validation does not bind the returned receipt');
 for(const key of ['item_count','source_count','relation_count','parts'])
  assert.ok(Number.isSafeInteger(validation[key])&&(validation[key] as number)>=0,`DF worker validation ${key} invalid`);
 const manifest=observed.manifest;
 assert.ok(manifest&&manifest.id===publication&&manifest.format===validation.format&&Array.isArray(manifest.parts)&&manifest.parts.length===validation.parts,
  'DF worker validation differs from retained manifest');
 for(const key of ['item_count','source_count','relation_count'])assert.equal(validation[key],manifest[key],`DF worker validation ${key} differs from retained manifest`);
 const preservation=result.preservation as Record<string,unknown>|undefined;
 assert.ok(preservation&&typeof preservation==='object'&&!Array.isArray(preservation)&&
  preservation.status==='not_yet_proven_in_successor'&&preservation.target==='df-cm-ei-2018',
  'DF worker preservation scope invalid');
 const intent=journal as Record<string,unknown>|undefined;
 assert.ok(intent&&typeof intent==='object'&&!Array.isArray(intent)&&intent.schema==='curriculos/receipt-intent-v4'&&
  intent.run_id===runId&&intent.publication===publication&&typeof intent.plan_json==='string'&&typeof intent.plan_sha256==='string',
  'DF worker result does not match its receipt journal');
 assert.equal(createHash('sha256').update(intent.plan_json as string).digest('hex'),intent.plan_sha256,'DF receipt journal plan hash mismatch');
 const plan=JSON.parse(intent.plan_json as string) as Record<string,unknown>;
 assert.ok(plan&&plan.publication===publication&&plan.manifest_path===validation.artifact,'DF worker result does not match its receipt plan');
 assert.ok(plan.item_count===manifest.item_count&&plan.relation_count===manifest.relation_count&&Array.isArray(plan.shards)&&plan.shards.length===manifest.parts.length,
  'DF receipt plan counts differ from retained manifest');
 return result;
}
/** Hash exactly the receipt manifest, refusing links, replacement and growth. */
function retainedDfManifest(workspace:string,publication:string){
 assert.match(publication,/^ca-[a-f0-9]{20}$/);
 const path=join(workspace,'data/bundles',`${publication}.manifest.json`);
 assert.equal(realpathSync(path),path,'DF receipt manifest path is not canonical');
 const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{
  const before=fstatSync(fd,{bigint:true});assert.ok(before.isFile()&&before.size<=64n*1024n*1024n,'DF receipt manifest invalid');
  const bytes=readFileSync(fd),after=fstatSync(fd,{bigint:true}),current=lstatSync(path,{bigint:true});
  for(const row of [after,current])assert.ok(row.isFile()&&row.dev===before.dev&&row.ino===before.ino&&row.size===before.size&&row.mtimeNs===before.mtimeNs&&row.ctimeNs===before.ctimeNs,'DF receipt manifest changed during read');
  assert.equal(BigInt(bytes.length),before.size);return {sha256:createHash('sha256').update(bytes).digest('hex'),manifest:JSON.parse(bytes.toString('utf8')) as Record<string,unknown>};
 }finally{closeSync(fd);}
}
function readReceiptJournal(path:string){
 assert.equal(realpathSync(path),path,'DF receipt journal path is not canonical');
 const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{
  const before=fstatSync(fd,{bigint:true});assert.ok(before.isFile()&&before.size<=4n*1024n*1024n,'DF receipt journal invalid');
  const bytes=readFileSync(fd),after=fstatSync(fd,{bigint:true}),current=lstatSync(path,{bigint:true});
  for(const row of [after,current])assert.ok(row.isFile()&&row.dev===before.dev&&row.ino===before.ino&&row.size===before.size&&row.mtimeNs===before.mtimeNs&&row.ctimeNs===before.ctimeNs,'DF receipt journal changed during read');
  assert.equal(BigInt(bytes.length),before.size);return JSON.parse(bytes.toString('utf8')) as unknown;
 }finally{closeSync(fd);}
}
export async function runReviewedDf(options:ReviewedDfRunOptions,executor=new QaExecutor()){
 validateReviewedDfRunOptions(options);
 // Do not begin national reads while the copy stage lacks its own watchdog.
 assert.fail('DF materialization requires an independently supervised copier');
 return executor.run({kind:'reviewed-df',purpose:'Prepare reviewed DF EI source receipt against pinned ECA',owner:options.owner,requiresDocker:true,
  hostReceiptProjects:options.hostReceiptProjects,inputs:{reviewed_pipeline_sha256:options.reviewedPipelineSha256}},async qa=>{
  qa.reserve({required_free_bytes:20*GiB+options.growthBytes,reserve_bytes:20*GiB,stage:'DF receipt materialization and preparation'});
  const plan=supervisedReviewedDfInputPlan(qa,options.reviewedPipelineSha256);
  assert.ok(options.growthBytes>=plan.estimatedGrowthBytes,'Explicit DF growth budget is below the authenticated input estimate');
  const child=createReceiptWorkspace(qa).path;
  const materialized=materializeReviewedDf(qa,child,options.reviewedPipelineSha256,plan);
  assertDfMaterializationMatchesPlan(plan,materialized);
  const python=join(executor.root,'var/venv-pipeline/bin/python'),env={...qa.childEnvironment(),PYTHONPATH:'',PYTHONNOUSERSITE:'1',PYTHONHOME:''};
  const runtime=JSON.parse(String(qa.commandSync(python,['-B',join(child,'pipeline/reviewed_to_runtime_identity.py'),executor.root],{env,timeout:60000})));
  assert.equal(typeof runtime.distribution_manifests_sha256,'string');
  planReviewedDf(qa,new Date().toISOString(),options.reviewedPipelineSha256,JSON.stringify(runtime));
  const output=JSON.parse(String(qa.commandSync(python,['-B',join(child,'pipeline/qa_reviewed_df_entry.py')],{env,timeout:45*60*1000})));
  const journal=join(qa.directory,'receipt-intent.json');
  assert.ok(output&&typeof output.publication==='string','DF worker publication missing');
  const result=validateReviewedDfWorkerResult(output,readReceiptJournal(journal),qa.record.id,retainedDfManifest(child,output.publication));
  qa.setInputs({reviewed_df_result_publication:String(result.publication),reviewed_df_result_manifest_sha256:String(result.manifest_sha256)});
  qa.recordReport('reviewed-df-result',result);return {runId:qa.record.id,...result};
 });
}
