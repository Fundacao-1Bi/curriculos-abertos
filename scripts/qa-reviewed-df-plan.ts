/** DF-EI receipt input materialization preparation.
 *
 * The draft is not a release: documentary/hierarchy review and independent
 * validation of any emitted source receipt remain required.
 * This preparatory copy runs only under an already admitted QaRun and does not
 * bypass pendingRuns or grant permission to run the Python collector directly.
 */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {constants,closeSync,fstatSync,lstatSync,openSync,readSync,readdirSync,realpathSync} from 'node:fs';
import {join,resolve,relative,sep} from 'node:path';
import type {QaRun} from './qa-executor';
import {collectMsPlanFiles} from './qa-reviewed-ms-plan';
import {supervisedReviewedCopy} from './qa-reviewed-copy-supervised';
import {nodeExecutableIdentity,barrierDependencyHash} from './qa-runtime-code-identity';
import {sourceTreeHash} from './release-check';

const GIB=1024**3;
export const DF_BASE='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json';
export const DF_DRAFT='docs/evidence/source-audit-df/progressive-ei-20261105/page100-split-delta-draft-v2-20261105.json';
export const DF_PLAN='docs/evidence/source-audit-df/progressive-ei-20261105/page100-sample-reanchoring-plan-20261105.json';
export const DF_BINDING='docs/evidence/source-audit-df/progressive-ei-20261105/sample-binding.json';
export const DF_PDF='data/raw/DF/df-cm-ei-2018.pdf';
export const DF_BASE_SHA='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952';
export const DF_PDF_SHA='c87949b1e196a909301abeab92b816a8f8322675e3c79ea61749a71793ee2e4a';
export const DF_FIXED:Readonly<Record<string,string>>={
 [DF_BASE]:DF_BASE_SHA,[DF_DRAFT]:'2a02d5807ef8609023b2d6b147b34e9ea55a57bd32a004481fbede16659d3669',
 [DF_PLAN]:'233dd1c6a1be47f6797a53c36d324e486849cf65c3e8bac3949f238be6254a6c',
 [DF_BINDING]:'10b2c6b2ebdc01670c308788245290791b7ced360eaf106ca1057ba7a0f88bc9',[DF_PDF]:DF_PDF_SHA,
};
const PUBLICATION='ca-update-eca79f490623fc39addc954989d5e83f';
const SOURCE='df-cm-ei-2018';
const sha=(value:Buffer)=>createHash('sha256').update(value).digest('hex');

/** Validate control objects only after their bytes have been authenticated. */
export function validateDfControls(base:any,draft:any,plan:any,binding:any){
 assert.equal(base?.id,PUBLICATION);assert.equal(base?.format,'curriculos-abertos/sharded-v1');
 assert.ok(Array.isArray(base.sources));const sources=base.sources.filter((s:any)=>s?.id===SOURCE);
 assert.equal(sources.length,1);assert.equal(sources[0].uf,'DF');assert.equal(sources[0].local_path,DF_PDF);assert.equal(sources[0].sha256,DF_PDF_SHA);
 for(const value of [draft,plan,binding])assert.equal(value?.source_id,SOURCE);
 assert.equal(draft?.base_manifest_sha256,DF_BASE_SHA);assert.equal(draft?.source_pdf_sha256,DF_PDF_SHA);assert.equal(draft?.page,100);assert.ok(Array.isArray(draft.postimages)&&draft.postimages.length===2);
 assert.equal(plan?.base_manifest_sha256,DF_BASE_SHA);assert.equal(plan?.source_pdf_sha256,DF_PDF_SHA);assert.equal(plan?.status,'draft_not_accepted');assert.equal(plan?.retained_other_sample_count,44);
 assert.equal(binding?.publication,PUBLICATION);assert.equal(binding?.manifest_sha256,DF_BASE_SHA);assert.equal(binding?.source_sha256,DF_PDF_SHA);assert.equal(binding?.sample_count,45);assert.ok(Array.isArray(binding.samples)&&binding.samples.length===45);
}

/** Hash a bounded regular control file once via an open descriptor. */
export function readReviewedDfControl(root:string,name:string,expected:string):Buffer{
 const path=resolve(root,name),rel=relative(root,path);assert.ok(rel&&rel!=='..'&&!rel.startsWith('..'+sep)&&realpathSync(path)===path);
 const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{
  const before=fstatSync(fd,{bigint:true}),atPath=lstatSync(path,{bigint:true});assert.ok(before.isFile()&&!atPath.isSymbolicLink()&&before.dev===atPath.dev&&before.ino===atPath.ino&&before.size<=64n*1024n*1024n);
  const buffer=Buffer.alloc(Number(before.size));let pos=0;while(pos<buffer.length){const n=readSync(fd,buffer,pos,buffer.length-pos,null);assert.ok(n>0,'Control input truncated');pos+=n;}
  const extra=Buffer.alloc(1);assert.equal(readSync(fd,extra,0,1,null),0,'Control input grew');
  const after=fstatSync(fd,{bigint:true}),current=lstatSync(path,{bigint:true});for(const s of [after,current])assert.ok(before.dev===s.dev&&before.ino===s.ino&&before.size===s.size&&before.mtimeNs===s.mtimeNs&&before.ctimeNs===s.ctimeNs,'Control input changed');
  assert.equal(sha(buffer),expected,'Reviewed DF control hash mismatch');return buffer;
 }finally{closeSync(fd);}
}

/** Derive the candidate input inventory and peak budget before creating a
 * receipt workspace. This is a national read and must only be called from an
 * admitted, reserved and independently supervised execution. */
export function reviewedDfInputPlan(root:string,reviewedPipelineSha256:string){
 root=realpathSync(root);assert.match(reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 const base=JSON.parse(readReviewedDfControl(root,DF_BASE,DF_FIXED[DF_BASE]).toString('utf8'));
 const draft=JSON.parse(readReviewedDfControl(root,DF_DRAFT,DF_FIXED[DF_DRAFT]).toString('utf8'));
 const binding=JSON.parse(readReviewedDfControl(root,DF_BINDING,DF_FIXED[DF_BINDING]).toString('utf8'));
 const samplePlan=JSON.parse(readReviewedDfControl(root,DF_PLAN,DF_FIXED[DF_PLAN]).toString('utf8'));
 validateDfControls(base,draft,samplePlan,binding);
 return {...collectMsPlanFiles(root,base,Object.entries(DF_FIXED),reviewedPipelineSha256),source:SOURCE};
}

/** Inventory national inputs only under the fixed QaExecutor watchdog child. */
export function supervisedReviewedDfInputPlan(qa:QaRun,reviewedPipelineSha256:string):ReturnType<typeof reviewedDfInputPlan>{
 assert.equal(qa.record.kind,'reviewed-df');assert.match(reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 const root=realpathSync(qa.executor.root),node=nodeExecutableIdentity();
 qa.setInputs({reviewed_pipeline_sha256:reviewedPipelineSha256,planner_source_tree_sha256:sourceTreeHash(root),planner_dependencies_sha256:barrierDependencyHash(root),planner_node_executable:node.path,planner_node_sha256:node.sha256});
 // The exact inventory is derived in the parent from the pinned manifest and
 // current pipeline names; no national shards are opened here.
 const expected=expectedDfPlanInventory(root);
 const lease=qa.childEnvironment();
 const output=String(qa.commandSync(node.path,['--import','tsx',join(root,'scripts/qa-reviewed-df-plan-child.ts')],{timeout:30*60*1000,isolatedEnvironment:true,env:{PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',HOME:process.env.HOME,QA_EXECUTOR_ROOT:lease.QA_EXECUTOR_ROOT,QA_EXECUTOR_RUN_ID:lease.QA_EXECUTOR_RUN_ID,QA_EXECUTOR_TOKEN:lease.QA_EXECUTOR_TOKEN}}));
 let receipt:unknown;try{receipt=JSON.parse(output);}catch{throw Error('Supervised DF planner returned an invalid receipt');}
 const plan=validateSupervisedDfPlanReceipt(receipt,qa.record.id,reviewedPipelineSha256,expected);qa.throwIfAborted();
 qa.setInputs({reviewed_df_verified_plan_sha256:sha(Buffer.from(JSON.stringify(plan)))});return plan;
}

type ExpectedDfInventory={pins:Readonly<Record<string,string>>;parts:Array<{path:string;sha256:string;bytes:number;decoded_bytes:number}>;schema:{path:string;sha256:string};pipelineNames:string[]};
/** This metadata-only read is authenticated against the immutable DF manifest. */
export function expectedDfPlanInventory(root:string):ExpectedDfInventory{
 root=realpathSync(root);
 const base=JSON.parse(readReviewedDfControl(root,DF_BASE,DF_FIXED[DF_BASE]).toString('utf8'));
 assert.equal(base?.id,PUBLICATION);assert.equal(base?.format,'curriculos-abertos/sharded-v1');
 assert.ok(Array.isArray(base.parts)&&base.parts.length>0&&typeof base.schema_path==='string'&&/^[a-f0-9]{64}$/.test(base.schema_sha256));
 const pipeline=join(root,'pipeline');assert.equal(realpathSync(pipeline),pipeline);
 const pipelineNames=readdirSync(pipeline).filter(name=>name.endsWith('.py')).sort();assert.ok(pipelineNames.length>0);
 return {pins:DF_FIXED,parts:base.parts,schema:{path:base.schema_path,sha256:base.schema_sha256},pipelineNames};
}

/** Treat the child result as untrusted until its scope and budget are checked. */
export function validateSupervisedDfPlanReceipt(value:unknown,runId:string,reviewedPipelineSha256:string,expected:ExpectedDfInventory):ReturnType<typeof reviewedDfInputPlan>{
 const receipt=value as {schema?:string;run_id?:string;plan?:any};
 assert.ok(receipt&&Object.keys(receipt).sort().join(',')==='plan,run_id,schema'&&receipt.schema==='curriculos/reviewed-df-plan-v1'&&receipt.run_id===runId,'Supervised DF plan receipt mismatch');
 const p=receipt.plan;assert.ok(p&&p.source===SOURCE&&p.base===PUBLICATION&&p.reviewedPipelineSha256===reviewedPipelineSha256&&Array.isArray(p.files)&&p.files.length>0);
 assert.ok(Number.isSafeInteger(p.copiedBytes)&&p.copiedBytes>=0&&Number.isSafeInteger(p.decodedBytes)&&p.decodedBytes>=0&&Number.isSafeInteger(p.estimatedGrowthBytes)&&p.estimatedGrowthBytes>=4*GIB);
 const names=new Map<string,{path:string;sha256:string;bytes:number}>();for(const row of p.files){assert.ok(row&&typeof row.path==='string'&&row.path&&!row.path.startsWith('/')&&!row.path.includes('\\')&&!row.path.split('/').some((s:string)=>!s||s==='.'||s==='..')&&/^[a-f0-9]{64}$/.test(row.sha256)&&Number.isSafeInteger(row.bytes)&&row.bytes>=0&&!names.has(row.path));names.set(row.path,row);}
 assert.equal(p.files.reduce((sum:number,row:{bytes:number})=>sum+row.bytes,0),p.copiedBytes);
 const required=new Map<string,{sha256?:string;bytes?:number}>();
 const add=(name:string,digest?:string,bytes?:number)=>{assert.ok(typeof name==='string'&&name&&!name.startsWith('/')&&!name.includes('\\')&&!name.split('/').some(s=>!s||s==='.'||s==='..'));if(digest!==undefined)assert.match(digest,/^[a-f0-9]{64}$/);if(bytes!==undefined)assert.ok(Number.isSafeInteger(bytes)&&bytes>=0);const old=required.get(name);assert.ok(!old||(!old.sha256||!digest||old.sha256===digest)&& (old.bytes===undefined||bytes===undefined||old.bytes===bytes),'Conflicting expected input');required.set(name,{sha256:digest??old?.sha256,bytes:bytes??old?.bytes});};
 for(const [name,digest] of Object.entries(expected.pins))add(name,digest);
 assert.ok(expected.parts.length>0&&/^[a-f0-9]{64}$/.test(expected.schema.sha256));
 assert.ok(!required.has(expected.schema.path),'DF schema collides with a control input');add(expected.schema.path,expected.schema.sha256);
 let decoded=0;for(const part of expected.parts){assert.ok(part&&typeof part.sha256==='string'&&/^[a-f0-9]{64}$/.test(part.sha256)&&Number.isSafeInteger(part.bytes)&&part.bytes>=0&&Number.isSafeInteger(part.decoded_bytes)&&part.decoded_bytes>=0,'Invalid expected DF shard identity');assert.ok(!required.has(part.path),'Duplicate or conflicting DF shard path');decoded+=part.decoded_bytes;assert.ok(Number.isSafeInteger(decoded));add(part.path,part.sha256,part.bytes);}
 assert.ok(expected.pipelineNames.length>0&&new Set(expected.pipelineNames).size===expected.pipelineNames.length);for(const name of expected.pipelineNames){assert.ok(/^[^/\\]+\.py$/.test(name));assert.ok(!required.has(`pipeline/${name}`),'DF pipeline input collides with another input');add(`pipeline/${name}`);}
 assert.equal(names.size,required.size,'Supervised DF plan inventory count mismatch');for(const [name,expectedRow] of required){const row=names.get(name);assert.ok(row,'Supervised DF plan input missing');if(expectedRow.sha256)assert.equal(row.sha256,expectedRow.sha256);if(expectedRow.bytes!==undefined)assert.equal(row.bytes,expectedRow.bytes);}
 assert.equal(p.decodedBytes,decoded,'Supervised DF decoded byte count mismatch');
 const pipelineDigest=sha(Buffer.from([...expected.pipelineNames].sort().map(name=>`${name}:${names.get(`pipeline/${name}`)!.sha256}\n`).join('')));assert.equal(pipelineDigest,reviewedPipelineSha256,'Supervised DF pipeline inventory mismatch');
 const estimate=Math.max(4*GIB,p.copiedBytes+2*p.decodedBytes+GIB);assert.ok(Number.isSafeInteger(estimate));assert.equal(p.estimatedGrowthBytes,estimate,'Supervised DF plan estimate mismatch');return p;
}

/** Independently bind the copier's stdin to the DF manifest inventory and the
 * previously authenticated full planner receipt.  A host-only callback must
 * not be able to turn this child into a general workspace file copier. */
export function validateDfCopyInventory(files:Array<{path:string;sha256:string;bytes:number}>,runId:string,inputs:Record<string,unknown>,expected:ExpectedDfInventory){
 const pipeline=inputs.reviewed_pipeline_sha256;
 assert.equal(typeof pipeline,'string');assert.match(pipeline as string,/^[a-f0-9]{64}$/);
 assert.ok(Array.isArray(files)&&files.length>0);
 const copiedBytes=files.reduce((sum,row)=>sum+row.bytes,0);
 const decodedBytes=expected.parts.reduce((sum,row)=>sum+row.decoded_bytes,0);
 const plan={source:SOURCE,base:PUBLICATION,files,copiedBytes,decodedBytes,estimatedGrowthBytes:inputs.reviewed_df_estimated_growth_bytes,reviewedPipelineSha256:pipeline};
 validateSupervisedDfPlanReceipt({schema:'curriculos/reviewed-df-plan-v1',run_id:runId,plan},runId,pipeline as string,expected);
 assert.equal(inputs.reviewed_df_verified_plan_sha256,sha(Buffer.from(JSON.stringify(plan))),'DF copy is not bound to the verified planner receipt');
}

/** The source inventory and estimated peak must remain identical when copied. */
export function assertDfMaterializationMatchesPlan(plan:{files:Array<{path:string;sha256:string;bytes:number}>;estimatedGrowthBytes:number},result:{plan_sha256:string;estimated_growth_bytes:number}){
 assert.equal(result.estimated_growth_bytes,plan.estimatedGrowthBytes,'DF input estimate changed after planning');
 assert.equal(result.plan_sha256,createHash('sha256').update(JSON.stringify(plan.files)).digest('hex'),'DF input inventory changed after planning');
}

/** Called only after lease, reserve and child workspace registration. The
 * fixed watchdog child copies and hashes all pinned shards as one heavy
 * operation. Real entry and command admission remain deliberately closed. */
export function materializeReviewedDf(qa:QaRun,child:string,reviewedPipelineSha256:string,reviewedPlan?:ReturnType<typeof reviewedDfInputPlan>){
 assert.equal(qa.record.kind,'reviewed-df','DF input preparation requires its dedicated admitted run');
 const budget=qa.record.budget;assert.ok(budget&&(budget.reserve_bytes??0)>=20*GIB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GIB,'DF input planning requires an admitted capacity reservation');
 assert.equal(child,join(qa.directory,'receipt-workspace'));
 const entries=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===child&&r.owned&&r.status==='created'&&r.disposition==='retain');
 assert.equal(entries.length,1,'DF child workspace not registered');
 qa.checkpoint();const root=realpathSync(qa.executor.root);
 // The supplied plan must be returned by the independently supervised planner;
 // the child rechecks every registered byte against the pinned copy inventory.
 const plan=reviewedPlan!;assert.ok(plan&&plan.reviewedPipelineSha256===reviewedPipelineSha256,'A supervised DF plan is required');
 assert.equal(qa.record.inputs.reviewed_df_verified_plan_sha256,sha(Buffer.from(JSON.stringify(plan))),'Supervised DF plan changed after validation');
 qa.checkpoint();assert.ok(budget!.required_free_bytes-(budget!.reserve_bytes??0)>=plan.estimatedGrowthBytes,'DF estimated peak exceeds reservation');
 // Copy only through the independently supervised child. The top-level DF
 // entry and the host-only child allowlist remain closed until end-to-end
 // supervision, interruption and input isolation have been verified.
 const result=supervisedReviewedCopy(qa,child,plan.files,plan.estimatedGrowthBytes);
 return {...result,estimated_growth_bytes:plan.estimatedGrowthBytes,decoded_bytes:plan.decodedBytes,source:SOURCE,base:PUBLICATION,status:'draft_not_ingestible' as const};
}
