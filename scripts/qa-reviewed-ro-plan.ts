/** RO-EI planning only. All real allocation and materialization remain refused. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readdirSync,realpathSync} from 'node:fs';
import {join} from 'node:path';
import type {QaRun} from './qa-executor';
import {collectMsPlanFiles} from './qa-reviewed-ms-plan';
import {readReviewedPeControl} from './qa-reviewed-pe-plan';
import {materializeReviewedInputs} from './qa-reviewed-to-materialize';
import {RO_PINS,validateRoControls} from './qa-reviewed-ro';
import {nodeExecutableIdentity,barrierDependencyHash} from './qa-runtime-code-identity';
import {sourceTreeHash} from './release-check';
const GIB=1024**3;
const [RO_BASE]=RO_PINS.base,[RO_ADAPTER]=RO_PINS.adapter,[RO_PATCH]=RO_PINS.patch,[RO_COLLISION]=RO_PINS.collision,[RO_REVIEW]=RO_PINS.review,[RO_PROPOSAL]=RO_PINS.proposal;
export const RO_FIXED:Readonly<Record<string,string>>=Object.fromEntries(Object.values(RO_PINS).map(([path,digest])=>[path,digest]));
const PUBLICATION='ca-update-eca79f490623fc39addc954989d5e83f';
const SOURCE='ro-rcro-ei';
const sha=(value:Buffer)=>createHash('sha256').update(value).digest('hex');

/** Derive the candidate input inventory and peak budget before creating a
 * receipt workspace. This is a national read and must only be called from an
 * admitted, reserved and independently supervised execution. */
export function reviewedRoInputPlan(root:string,reviewedPipelineSha256:string){
 root=realpathSync(root);assert.match(reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 const base=JSON.parse(readReviewedPeControl(root,RO_BASE,RO_FIXED[RO_BASE]).toString('utf8'));
 const adapter=JSON.parse(readReviewedPeControl(root,RO_ADAPTER,RO_FIXED[RO_ADAPTER]).toString('utf8'));
 const patch=JSON.parse(readReviewedPeControl(root,RO_PATCH,RO_FIXED[RO_PATCH]).toString('utf8'));
 const collision=JSON.parse(readReviewedPeControl(root,RO_COLLISION,RO_FIXED[RO_COLLISION]).toString('utf8'));
 const review=JSON.parse(readReviewedPeControl(root,RO_REVIEW,RO_FIXED[RO_REVIEW]).toString('utf8'));
 const proposal=JSON.parse(readReviewedPeControl(root,RO_PROPOSAL,RO_FIXED[RO_PROPOSAL]).toString('utf8'));
 validateRoControls(base,adapter,patch,collision,review,proposal);
 return {...collectMsPlanFiles(root,base,Object.entries(RO_FIXED),reviewedPipelineSha256),source:SOURCE};
}

/** Inventory national inputs only under the fixed QaExecutor watchdog child. */
export function supervisedReviewedRoInputPlan(qa:QaRun,reviewedPipelineSha256:string):ReturnType<typeof reviewedRoInputPlan>{
 assert.equal(qa.record.kind,'reviewed-ro');assert.match(reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 const root=realpathSync(qa.executor.root),node=nodeExecutableIdentity();
 qa.setInputs({reviewed_pipeline_sha256:reviewedPipelineSha256,planner_source_tree_sha256:sourceTreeHash(root),planner_dependencies_sha256:barrierDependencyHash(root),planner_node_executable:node.path,planner_node_sha256:node.sha256});
 // The exact inventory is derived in the parent from the pinned manifest and
 // current pipeline names; no national shards are opened here.
 const expected=expectedRoPlanInventory(root);
 const lease=qa.childEnvironment();
 const output=String(qa.commandSync(node.path,['--import','tsx',join(root,'scripts/qa-reviewed-ro-plan-child.ts')],{timeout:30*60*1000,isolatedEnvironment:true,env:{PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',HOME:process.env.HOME,QA_EXECUTOR_ROOT:lease.QA_EXECUTOR_ROOT,QA_EXECUTOR_RUN_ID:lease.QA_EXECUTOR_RUN_ID,QA_EXECUTOR_TOKEN:lease.QA_EXECUTOR_TOKEN}}));
 let receipt:unknown;try{receipt=JSON.parse(output);}catch{throw Error('Supervised RO planner returned an invalid receipt');}
 const plan=validateSupervisedRoPlanReceipt(receipt,qa.record.id,reviewedPipelineSha256,expected);qa.throwIfAborted();return plan;
}

type ExpectedRoInventory={pins:Readonly<Record<string,string>>;parts:Array<{path:string;sha256:string;bytes:number;decoded_bytes:number}>;schema:{path:string;sha256:string};pipelineNames:string[]};
/** This metadata-only read is authenticated against the immutable RO manifest. */
export function expectedRoPlanInventory(root:string):ExpectedRoInventory{
 root=realpathSync(root);
 const base=JSON.parse(readReviewedPeControl(root,RO_BASE,RO_FIXED[RO_BASE]).toString('utf8'));
 assert.equal(base?.id,PUBLICATION);assert.equal(base?.format,'curriculos-abertos/sharded-v1');
 assert.ok(Array.isArray(base.parts)&&base.parts.length>0&&typeof base.schema_path==='string'&&/^[a-f0-9]{64}$/.test(base.schema_sha256));
 const pipeline=join(root,'pipeline');assert.equal(realpathSync(pipeline),pipeline);
 const pipelineNames=readdirSync(pipeline).filter(name=>name.endsWith('.py')).sort();assert.ok(pipelineNames.length>0);
 return {pins:RO_FIXED,parts:base.parts,schema:{path:base.schema_path,sha256:base.schema_sha256},pipelineNames};
}

/** Treat the child result as untrusted until its scope and budget are checked. */
export function validateSupervisedRoPlanReceipt(value:unknown,runId:string,reviewedPipelineSha256:string,expected:ExpectedRoInventory):ReturnType<typeof reviewedRoInputPlan>{
 const receipt=value as {schema?:string;run_id?:string;plan?:any};
 assert.ok(receipt&&Object.keys(receipt).sort().join(',')==='plan,run_id,schema'&&receipt.schema==='curriculos/reviewed-ro-plan-v1'&&receipt.run_id===runId,'Supervised RO plan receipt mismatch');
 const p=receipt.plan;assert.ok(p&&p.source===SOURCE&&p.base===PUBLICATION&&p.reviewedPipelineSha256===reviewedPipelineSha256&&Array.isArray(p.files)&&p.files.length>0);
 assert.ok(Number.isSafeInteger(p.copiedBytes)&&p.copiedBytes>=0&&Number.isSafeInteger(p.decodedBytes)&&p.decodedBytes>=0&&Number.isSafeInteger(p.estimatedGrowthBytes)&&p.estimatedGrowthBytes>=4*GIB);
 const names=new Map<string,{path:string;sha256:string;bytes:number}>();for(const row of p.files){assert.ok(row&&typeof row.path==='string'&&row.path&&!row.path.startsWith('/')&&!row.path.includes('\\')&&!row.path.split('/').some((s:string)=>!s||s==='.'||s==='..')&&/^[a-f0-9]{64}$/.test(row.sha256)&&Number.isSafeInteger(row.bytes)&&row.bytes>=0&&!names.has(row.path));names.set(row.path,row);}
 assert.equal(p.files.reduce((sum:number,row:{bytes:number})=>sum+row.bytes,0),p.copiedBytes);
 const required=new Map<string,{sha256?:string;bytes?:number}>();
 const add=(name:string,digest?:string,bytes?:number)=>{assert.ok(typeof name==='string'&&name&&!name.startsWith('/')&&!name.includes('\\')&&!name.split('/').some(s=>!s||s==='.'||s==='..'));if(digest!==undefined)assert.match(digest,/^[a-f0-9]{64}$/);if(bytes!==undefined)assert.ok(Number.isSafeInteger(bytes)&&bytes>=0);const old=required.get(name);assert.ok(!old||(!old.sha256||!digest||old.sha256===digest)&& (old.bytes===undefined||bytes===undefined||old.bytes===bytes),'Conflicting expected input');required.set(name,{sha256:digest??old?.sha256,bytes:bytes??old?.bytes});};
 for(const [name,digest] of Object.entries(expected.pins))add(name,digest);
 let decoded=0;for(const part of expected.parts){assert.ok(part&&Number.isSafeInteger(part.decoded_bytes)&&part.decoded_bytes>=0);decoded+=part.decoded_bytes;assert.ok(Number.isSafeInteger(decoded));add(part.path,part.sha256,part.bytes);}
 add(expected.schema.path,expected.schema.sha256);
 assert.ok(expected.pipelineNames.length>0&&new Set(expected.pipelineNames).size===expected.pipelineNames.length);for(const name of expected.pipelineNames){assert.ok(/^[^/\\]+\.py$/.test(name));add(`pipeline/${name}`);}
 assert.equal(names.size,required.size,'Supervised RO plan inventory count mismatch');for(const [name,expectedRow] of required){const row=names.get(name);assert.ok(row,'Supervised RO plan input missing');if(expectedRow.sha256)assert.equal(row.sha256,expectedRow.sha256);if(expectedRow.bytes!==undefined)assert.equal(row.bytes,expectedRow.bytes);}
 assert.equal(p.decodedBytes,decoded,'Supervised RO decoded byte count mismatch');
 const pipelineDigest=sha(Buffer.from([...expected.pipelineNames].sort().map(name=>`${name}:${names.get(`pipeline/${name}`)!.sha256}\n`).join('')));assert.equal(pipelineDigest,reviewedPipelineSha256,'Supervised RO pipeline inventory mismatch');
 const estimate=Math.max(4*GIB,p.copiedBytes+2*p.decodedBytes+GIB);assert.ok(Number.isSafeInteger(estimate));assert.equal(p.estimatedGrowthBytes,estimate,'Supervised RO plan estimate mismatch');return p;
}

/** The source inventory and estimated peak must remain identical when copied. */
export function assertRoMaterializationMatchesPlan(plan:{files:Array<{path:string;sha256:string;bytes:number}>;estimatedGrowthBytes:number},result:{plan_sha256:string;estimated_growth_bytes:number}){
 assert.equal(result.estimated_growth_bytes,plan.estimatedGrowthBytes,'RO input estimate changed after planning');
 assert.equal(result.plan_sha256,createHash('sha256').update(JSON.stringify(plan.files)).digest('hex'),'RO input inventory changed after planning');
}

/** Closed until the full admission, worker, watchdog and isolation are reviewed together. */
export function materializeReviewedRo(qa:QaRun,child:string,reviewedPipelineSha256:string,plan:ReturnType<typeof reviewedRoInputPlan>){
 assert.equal(qa.record.kind,'reviewed-ro');
 const budget=qa.record.budget;assert.ok(budget&&(budget.reserve_bytes??0)>=20*GIB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GIB);
 assert.fail('RO supervised materialization is not yet enabled');
 assert.equal(child,join(qa.directory,'receipt-workspace'));
 assert.equal(qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===child&&r.owned&&r.status==='created'&&r.disposition==='retain').length,1);
 assert.ok(plan&&plan.reviewedPipelineSha256===reviewedPipelineSha256);
 qa.checkpoint();assert.ok(budget!.required_free_bytes-(budget!.reserve_bytes??0)>=plan.estimatedGrowthBytes);
 const result=materializeReviewedInputs(qa,child,plan.files,plan.estimatedGrowthBytes,'reviewed_ro');
 return {...result,estimated_growth_bytes:plan.estimatedGrowthBytes,decoded_bytes:plan.decodedBytes,source:SOURCE,base:PUBLICATION,status:'draft_not_ingestible' as const};
}

