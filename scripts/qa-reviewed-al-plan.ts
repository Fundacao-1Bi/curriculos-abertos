/** Pinned AL-EI controls for a future host-only receipt admission.
 * Importing this module never launches a worker or creates a workspace.
 * National input planning must run only under a reserved QaExecutor watchdog.
 */
import assert from 'node:assert/strict';
import {readdirSync,realpathSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import type {QaRun} from './qa-executor';
import {nodeExecutableIdentity,barrierDependencyHash} from './qa-runtime-code-identity';
import {sourceTreeHash} from './release-check';
import {collectMsPlanFiles} from './qa-reviewed-ms-plan';
import {readReviewedPeControl} from './qa-reviewed-pe-plan';

export const AL_BASE='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json';
export const AL_DRAFT='docs/evidence/source-audit-al-ei-progressive-20261105/p83-schema-context-delta-draft-v2-20261105.json';
export const AL_PDF='data/raw/AL/al-recal-ei-2019.pdf';
export const AL_BASE_SHA='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952';
export const AL_PDF_SHA='2725a4d1ec2f423bbc8770d41316dee27047bd61797324fc881e1025cbd2ec11';
export const AL_FIXED:Readonly<Record<string,string>>={
 [AL_BASE]:AL_BASE_SHA,
 [AL_DRAFT]:'033257afe4a54bd6eed580e1580695e08fa344214fbcb5f364909630fe5bf9ee',
 [AL_PDF]:AL_PDF_SHA,
};
const PUBLICATION='ca-update-eca79f490623fc39addc954989d5e83f';
const SOURCE='al-recal-ei-2019';

/** Validate data only after the caller has authenticated its original bytes. */
export function validateAlControls(base:any,draft:any){
 assert.equal(base?.id,PUBLICATION);assert.equal(base?.format,'curriculos-abertos/sharded-v1');
 assert.ok(Array.isArray(base.sources));const sources=base.sources.filter((source:any)=>source?.id===SOURCE);
 assert.equal(sources.length,1);assert.equal(sources[0].uf,'AL');assert.equal(sources[0].local_path,AL_PDF);assert.equal(sources[0].sha256,AL_PDF_SHA);
 assert.equal(draft?.schema,'al-ei-p83-schema-context-delta-v1');assert.equal(draft?.status,'draft_not_ingestible');
 assert.equal(draft?.base_manifest_sha256,AL_BASE_SHA);assert.equal(draft?.schema_sha256,base.schema_sha256);
 assert.ok(Array.isArray(draft.new_context_items)&&draft.new_context_items.length===3);
 assert.ok(Array.isArray(draft.preserve_ids)&&draft.preserve_ids.length===5);
}

/** One bounded descriptor read binds the parsed control to its fixed SHA. */
export function readReviewedAlControl(root:string,name:string,expected:string):Buffer{
 return readReviewedPeControl(root,name,expected);
}

/** This hashes national shards and is not an entry point: call only from an
 * admitted/reserved supervised execution. No such AL entry is enabled yet. */
export function reviewedAlInputPlan(root:string,reviewedPipelineSha256:string){
 root=realpathSync(root);assert.match(reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 const base=JSON.parse(readReviewedAlControl(root,AL_BASE,AL_FIXED[AL_BASE]).toString('utf8'));
 const draft=JSON.parse(readReviewedAlControl(root,AL_DRAFT,AL_FIXED[AL_DRAFT]).toString('utf8'));
 validateAlControls(base,draft);
 return {...collectMsPlanFiles(root,base,Object.entries(AL_FIXED),reviewedPipelineSha256),source:SOURCE};
}

const GIB=1024**3;
const sha=(value:Buffer)=>createHash('sha256').update(value).digest('hex');
/** Inventory national inputs only under the fixed QaExecutor watchdog child. */
export function supervisedReviewedAlInputPlan(qa:QaRun,reviewedPipelineSha256:string):ReturnType<typeof reviewedAlInputPlan>{
 assert.equal(qa.record.kind,'reviewed-al');assert.match(reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 const root=realpathSync(qa.executor.root),node=nodeExecutableIdentity();
 qa.setInputs({reviewed_pipeline_sha256:reviewedPipelineSha256,planner_source_tree_sha256:sourceTreeHash(root),planner_dependencies_sha256:barrierDependencyHash(root),planner_node_executable:node.path,planner_node_sha256:node.sha256});
 // The exact inventory is derived in the parent from the pinned manifest and
 // current pipeline names; no national shards are opened here.
 const expected=expectedAlPlanInventory(root);
 const lease=qa.childEnvironment();
 const output=String(qa.commandSync(node.path,['--import','tsx',join(root,'scripts/qa-reviewed-al-plan-child.ts')],{timeout:30*60*1000,isolatedEnvironment:true,env:{PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',HOME:process.env.HOME,QA_EXECUTOR_ROOT:lease.QA_EXECUTOR_ROOT,QA_EXECUTOR_RUN_ID:lease.QA_EXECUTOR_RUN_ID,QA_EXECUTOR_TOKEN:lease.QA_EXECUTOR_TOKEN}}));
 let receipt:unknown;try{receipt=JSON.parse(output);}catch{throw Error('Supervised AL planner returned an invalid receipt');}
 const plan=validateSupervisedAlPlanReceipt(receipt,qa.record.id,reviewedPipelineSha256,expected);qa.throwIfAborted();return plan;
}

export type ExpectedAlInventory={pins:Readonly<Record<string,string>>;parts:Array<{path:string;sha256:string;bytes:number;decoded_bytes:number}>;schema:{path:string;sha256:string};pipelineNames:string[]};
/** This metadata-only read is authenticated against the immutable AL manifest. */
export function expectedAlPlanInventory(root:string):ExpectedAlInventory{
 root=realpathSync(root);
 const base=JSON.parse(readReviewedAlControl(root,AL_BASE,AL_FIXED[AL_BASE]).toString('utf8'));
 assert.equal(base?.id,PUBLICATION);assert.equal(base?.format,'curriculos-abertos/sharded-v1');
 assert.ok(Array.isArray(base.parts)&&base.parts.length>0&&typeof base.schema_path==='string'&&/^[a-f0-9]{64}$/.test(base.schema_sha256));
 const pipeline=join(root,'pipeline');assert.equal(realpathSync(pipeline),pipeline);
 const pipelineNames=readdirSync(pipeline).filter(name=>name.endsWith('.py')).sort();assert.ok(pipelineNames.length>0);
 return {pins:AL_FIXED,parts:base.parts,schema:{path:base.schema_path,sha256:base.schema_sha256},pipelineNames};
}

/** Treat the child result as untrusted until its scope and budget are checked. */
export function validateSupervisedAlPlanReceipt(value:unknown,runId:string,reviewedPipelineSha256:string,expected:ExpectedAlInventory):ReturnType<typeof reviewedAlInputPlan>{
 const receipt=value as {schema?:string;run_id?:string;plan?:any};
 assert.ok(receipt&&Object.keys(receipt).sort().join(',')==='plan,run_id,schema'&&receipt.schema==='curriculos/reviewed-al-plan-v1'&&receipt.run_id===runId,'Supervised AL plan receipt mismatch');
 const p=receipt.plan;assert.ok(p&&p.source===SOURCE&&p.base===PUBLICATION&&p.reviewedPipelineSha256===reviewedPipelineSha256&&Array.isArray(p.files)&&p.files.length>0);
 assert.ok(Number.isSafeInteger(p.copiedBytes)&&p.copiedBytes>=0&&Number.isSafeInteger(p.decodedBytes)&&p.decodedBytes>=0&&Number.isSafeInteger(p.estimatedGrowthBytes)&&p.estimatedGrowthBytes>=4*GIB);
 const names=new Map<string,{path:string;sha256:string;bytes:number}>();for(const row of p.files){assert.ok(row&&typeof row.path==='string'&&row.path&&!row.path.startsWith('/')&&!row.path.includes('\\')&&!row.path.split('/').some((s:string)=>!s||s==='.'||s==='..')&&/^[a-f0-9]{64}$/.test(row.sha256)&&Number.isSafeInteger(row.bytes)&&row.bytes>=0&&!names.has(row.path));names.set(row.path,row);}
 assert.equal(p.files.reduce((sum:number,row:{bytes:number})=>sum+row.bytes,0),p.copiedBytes);
 const required=new Map<string,{sha256?:string;bytes?:number}>();
 const add=(name:string,digest?:string,bytes?:number)=>{assert.ok(typeof name==='string'&&name&&!name.startsWith('/')&&!name.includes('\\')&&!name.split('/').some(s=>!s||s==='.'||s==='..'));if(digest!==undefined)assert.match(digest,/^[a-f0-9]{64}$/);if(bytes!==undefined)assert.ok(Number.isSafeInteger(bytes)&&bytes>=0);assert.ok(!required.has(name),'Duplicate expected AL input');required.set(name,{sha256:digest,bytes});};
 for(const [name,digest] of Object.entries(expected.pins))add(name,digest);
 let decoded=0;for(const part of expected.parts){assert.ok(part&&Number.isSafeInteger(part.decoded_bytes)&&part.decoded_bytes>=0);decoded+=part.decoded_bytes;assert.ok(Number.isSafeInteger(decoded));assert.ok(typeof part.sha256==='string'&&/^[a-f0-9]{64}$/.test(part.sha256)&&Number.isSafeInteger(part.bytes)&&part.bytes>=0,'Invalid AL shard identity');add(part.path,part.sha256,part.bytes);}
 add(expected.schema.path,expected.schema.sha256);
 assert.ok(expected.pipelineNames.length>0&&new Set(expected.pipelineNames).size===expected.pipelineNames.length);for(const name of expected.pipelineNames){assert.ok(/^[^/\\]+\.py$/.test(name));add(`pipeline/${name}`);}
 assert.equal(names.size,required.size,'Supervised AL plan inventory count mismatch');for(const [name,expectedRow] of required){const row=names.get(name);assert.ok(row,'Supervised AL plan input missing');if(expectedRow.sha256)assert.equal(row.sha256,expectedRow.sha256);if(expectedRow.bytes!==undefined)assert.equal(row.bytes,expectedRow.bytes);}
 assert.equal(p.decodedBytes,decoded,'Supervised AL decoded byte count mismatch');
 const pipelineDigest=sha(Buffer.from([...expected.pipelineNames].sort().map(name=>`${name}:${names.get(`pipeline/${name}`)!.sha256}\n`).join('')));assert.equal(pipelineDigest,reviewedPipelineSha256,'Supervised AL pipeline inventory mismatch');
 const estimate=Math.max(4*GIB,p.copiedBytes+2*p.decodedBytes+GIB);assert.ok(Number.isSafeInteger(estimate));assert.equal(p.estimatedGrowthBytes,estimate,'Supervised AL plan estimate mismatch');return p;
}

/** Not an alternative to admission. No materialization is allowed until the
 * AL-specific claim, writer, isolation and watchdog path is reviewed together. */
export function materializeReviewedAl(qa:QaRun,_child:string,_reviewedPipelineSha256:string,_plan:ReturnType<typeof reviewedAlInputPlan>):never{
 assert.equal(qa.record.kind,'reviewed-al');
 const budget=qa.record.budget;
 assert.ok(budget&&(budget.reserve_bytes??0)>=20*GIB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GIB);
 throw Error('AL supervised materialization is not yet enabled');
}

