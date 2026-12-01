/** PE-EI receipt input materialization preparation.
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
import {materializeReviewedInputs} from './qa-reviewed-to-materialize';
import {nodeExecutableIdentity,barrierDependencyHash} from './qa-runtime-code-identity';
import {sourceTreeHash} from './release-check';

const GIB=1024**3;
export const PE_BASE='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json';
export const PE_DELTA='docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/position-delta-proposal.json';
export const PE_BINDING='docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/post-delta-sample-binding.json';
export const PE_DRAFT='docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/missing-hierarchy-delta-draft-v2-20261105.json';
export const PE_PDF='data/raw/PE/pe-curriculo-ei.pdf';
export const PE_BASE_SHA='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952';
export const PE_PDF_SHA='a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3';
export const PE_FIXED:Readonly<Record<string,string>>={
 [PE_BASE]:PE_BASE_SHA,[PE_DELTA]:'0a396be9182dca679c6582b84b9de39b7568e2ae2a6f3dd1798014a758496ec6',
 [PE_BINDING]:'e9b94d6760209d4d510d845f9d20d171cd28d9c417d5f7ced3b128033f450a89',
 [PE_DRAFT]:'e0c48ea9eb55e8881948e6f9d81ab6c10214c10ee609796c37bc6f6eb5d5d7f9',
 [PE_PDF]:PE_PDF_SHA,
};
const PUBLICATION='ca-update-eca79f490623fc39addc954989d5e83f';
const SOURCE='pe-curriculo-ei';
const sha=(value:Buffer)=>createHash('sha256').update(value).digest('hex');

/** Validate control objects only after their bytes have been authenticated. */
export function validatePeControls(base:any,delta:any,binding:any,draft:any){
 assert.equal(base?.id,PUBLICATION);assert.equal(base?.format,'curriculos-abertos/sharded-v1');
 assert.ok(Array.isArray(base.sources));const sources=base.sources.filter((s:any)=>s?.id===SOURCE);
 assert.equal(sources.length,1);assert.equal(sources[0].uf,'PE');assert.equal(sources[0].local_path,PE_PDF);assert.equal(sources[0].sha256,PE_PDF_SHA);
 for(const value of [delta,binding,draft]){assert.equal(value?.publication,PUBLICATION);assert.equal(value?.source_id,SOURCE);}
 assert.equal(delta?.count,71);assert.ok(Array.isArray(delta.patch)&&delta.patch.length===71);
 assert.equal(binding?.status,'virtual_drafts_not_accepted');assert.ok(Array.isArray(binding.samples)&&binding.samples.length===14);
 assert.equal(draft?.status,'draft_not_ingestible');assert.ok(Array.isArray(draft.items)&&draft.items.length===60);
}

/** Hash a bounded regular control file once via an open descriptor. */
export function readReviewedPeControl(root:string,name:string,expected:string):Buffer{
 const path=resolve(root,name),rel=relative(root,path);assert.ok(rel&&rel!=='..'&&!rel.startsWith('..'+sep)&&realpathSync(path)===path);
 const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{
  const before=fstatSync(fd,{bigint:true}),atPath=lstatSync(path,{bigint:true});assert.ok(before.isFile()&&!atPath.isSymbolicLink()&&before.dev===atPath.dev&&before.ino===atPath.ino&&before.size<=64n*1024n*1024n);
  const buffer=Buffer.alloc(Number(before.size));let pos=0;while(pos<buffer.length){const n=readSync(fd,buffer,pos,buffer.length-pos,null);assert.ok(n>0,'Control input truncated');pos+=n;}
  const extra=Buffer.alloc(1);assert.equal(readSync(fd,extra,0,1,null),0,'Control input grew');
  const after=fstatSync(fd,{bigint:true}),current=lstatSync(path,{bigint:true});for(const s of [after,current])assert.ok(before.dev===s.dev&&before.ino===s.ino&&before.size===s.size&&before.mtimeNs===s.mtimeNs&&before.ctimeNs===s.ctimeNs,'Control input changed');
  assert.equal(sha(buffer),expected,'Reviewed PE control hash mismatch');return buffer;
 }finally{closeSync(fd);}
}

/** Derive the candidate input inventory and peak budget before creating a
 * receipt workspace. This is a national read and must only be called from an
 * admitted, reserved and independently supervised execution. */
export function reviewedPeInputPlan(root:string,reviewedPipelineSha256:string){
 root=realpathSync(root);assert.match(reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 const base=JSON.parse(readReviewedPeControl(root,PE_BASE,PE_FIXED[PE_BASE]).toString('utf8'));
 const delta=JSON.parse(readReviewedPeControl(root,PE_DELTA,PE_FIXED[PE_DELTA]).toString('utf8'));
 const binding=JSON.parse(readReviewedPeControl(root,PE_BINDING,PE_FIXED[PE_BINDING]).toString('utf8'));
 const draft=JSON.parse(readReviewedPeControl(root,PE_DRAFT,PE_FIXED[PE_DRAFT]).toString('utf8'));
 validatePeControls(base,delta,binding,draft);
 return {...collectMsPlanFiles(root,base,Object.entries(PE_FIXED),reviewedPipelineSha256),source:SOURCE};
}

/** Inventory national inputs only under the fixed QaExecutor watchdog child. */
export function supervisedReviewedPeInputPlan(qa:QaRun,reviewedPipelineSha256:string):ReturnType<typeof reviewedPeInputPlan>{
 assert.equal(qa.record.kind,'reviewed-pe');assert.match(reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 const root=realpathSync(qa.executor.root),node=nodeExecutableIdentity();
 qa.setInputs({reviewed_pipeline_sha256:reviewedPipelineSha256,planner_source_tree_sha256:sourceTreeHash(root),planner_dependencies_sha256:barrierDependencyHash(root),planner_node_executable:node.path,planner_node_sha256:node.sha256});
 // The exact inventory is derived in the parent from the pinned manifest and
 // current pipeline names; no national shards are opened here.
 const expected=expectedPePlanInventory(root);
 const lease=qa.childEnvironment();
 const output=String(qa.commandSync(node.path,['--import','tsx',join(root,'scripts/qa-reviewed-pe-plan-child.ts')],{timeout:30*60*1000,isolatedEnvironment:true,env:{PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',HOME:process.env.HOME,QA_EXECUTOR_ROOT:lease.QA_EXECUTOR_ROOT,QA_EXECUTOR_RUN_ID:lease.QA_EXECUTOR_RUN_ID,QA_EXECUTOR_TOKEN:lease.QA_EXECUTOR_TOKEN}}));
 let receipt:unknown;try{receipt=JSON.parse(output);}catch{throw Error('Supervised PE planner returned an invalid receipt');}
 const plan=validateSupervisedPePlanReceipt(receipt,qa.record.id,reviewedPipelineSha256,expected);qa.throwIfAborted();return plan;
}

type ExpectedPeInventory={pins:Readonly<Record<string,string>>;parts:Array<{path:string;sha256:string;bytes:number;decoded_bytes:number}>;schema:{path:string;sha256:string};pipelineNames:string[]};
/** This metadata-only read is authenticated against the immutable PE manifest. */
export function expectedPePlanInventory(root:string):ExpectedPeInventory{
 root=realpathSync(root);
 const base=JSON.parse(readReviewedPeControl(root,PE_BASE,PE_FIXED[PE_BASE]).toString('utf8'));
 assert.equal(base?.id,PUBLICATION);assert.equal(base?.format,'curriculos-abertos/sharded-v1');
 assert.ok(Array.isArray(base.parts)&&base.parts.length>0&&typeof base.schema_path==='string'&&/^[a-f0-9]{64}$/.test(base.schema_sha256));
 const pipeline=join(root,'pipeline');assert.equal(realpathSync(pipeline),pipeline);
 const pipelineNames=readdirSync(pipeline).filter(name=>name.endsWith('.py')).sort();assert.ok(pipelineNames.length>0);
 return {pins:PE_FIXED,parts:base.parts,schema:{path:base.schema_path,sha256:base.schema_sha256},pipelineNames};
}

/** Treat the child result as untrusted until its scope and budget are checked. */
export function validateSupervisedPePlanReceipt(value:unknown,runId:string,reviewedPipelineSha256:string,expected:ExpectedPeInventory):ReturnType<typeof reviewedPeInputPlan>{
 const receipt=value as {schema?:string;run_id?:string;plan?:any};
 assert.ok(receipt&&Object.keys(receipt).sort().join(',')==='plan,run_id,schema'&&receipt.schema==='curriculos/reviewed-pe-plan-v1'&&receipt.run_id===runId,'Supervised PE plan receipt mismatch');
 const p=receipt.plan;assert.ok(p&&p.source===SOURCE&&p.base===PUBLICATION&&p.reviewedPipelineSha256===reviewedPipelineSha256&&Array.isArray(p.files)&&p.files.length>0);
 assert.ok(Number.isSafeInteger(p.copiedBytes)&&p.copiedBytes>=0&&Number.isSafeInteger(p.decodedBytes)&&p.decodedBytes>=0&&Number.isSafeInteger(p.estimatedGrowthBytes)&&p.estimatedGrowthBytes>=4*GIB);
 const names=new Map<string,{path:string;sha256:string;bytes:number}>();for(const row of p.files){assert.ok(row&&typeof row.path==='string'&&row.path&&!row.path.startsWith('/')&&!row.path.includes('\\')&&!row.path.split('/').some((s:string)=>!s||s==='.'||s==='..')&&/^[a-f0-9]{64}$/.test(row.sha256)&&Number.isSafeInteger(row.bytes)&&row.bytes>=0&&!names.has(row.path));names.set(row.path,row);}
 assert.equal(p.files.reduce((sum:number,row:{bytes:number})=>sum+row.bytes,0),p.copiedBytes);
 const required=new Map<string,{sha256?:string;bytes?:number}>();
 const add=(name:string,digest?:string,bytes?:number)=>{assert.ok(typeof name==='string'&&name&&!name.startsWith('/')&&!name.includes('\\')&&!name.split('/').some(s=>!s||s==='.'||s==='..'));if(digest!==undefined)assert.match(digest,/^[a-f0-9]{64}$/);if(bytes!==undefined)assert.ok(Number.isSafeInteger(bytes)&&bytes>=0);const old=required.get(name);assert.ok(!old||(!old.sha256||!digest||old.sha256===digest)&& (old.bytes===undefined||bytes===undefined||old.bytes===bytes),'Conflicting expected input');required.set(name,{sha256:digest??old?.sha256,bytes:bytes??old?.bytes});};
 for(const [name,digest] of Object.entries(expected.pins))add(name,digest);
 assert.ok(expected.parts.length>0&&/^[a-f0-9]{64}$/.test(expected.schema.sha256));
 assert.ok(!required.has(expected.schema.path),'PE schema collides with a control input');add(expected.schema.path,expected.schema.sha256);
 let decoded=0;for(const part of expected.parts){assert.ok(part&&typeof part.sha256==='string'&&/^[a-f0-9]{64}$/.test(part.sha256)&&Number.isSafeInteger(part.bytes)&&part.bytes>=0&&Number.isSafeInteger(part.decoded_bytes)&&part.decoded_bytes>=0,'Invalid expected PE shard identity');assert.ok(!required.has(part.path),'Duplicate or conflicting PE shard path');decoded+=part.decoded_bytes;assert.ok(Number.isSafeInteger(decoded));add(part.path,part.sha256,part.bytes);}
 assert.ok(expected.pipelineNames.length>0&&new Set(expected.pipelineNames).size===expected.pipelineNames.length);for(const name of expected.pipelineNames){assert.ok(/^[^/\\]+\.py$/.test(name));assert.ok(!required.has(`pipeline/${name}`),'PE pipeline input collides with another input');add(`pipeline/${name}`);}
 assert.equal(names.size,required.size,'Supervised PE plan inventory count mismatch');for(const [name,expectedRow] of required){const row=names.get(name);assert.ok(row,'Supervised PE plan input missing');if(expectedRow.sha256)assert.equal(row.sha256,expectedRow.sha256);if(expectedRow.bytes!==undefined)assert.equal(row.bytes,expectedRow.bytes);}
 assert.equal(p.decodedBytes,decoded,'Supervised PE decoded byte count mismatch');
 const pipelineDigest=sha(Buffer.from([...expected.pipelineNames].sort().map(name=>`${name}:${names.get(`pipeline/${name}`)!.sha256}\n`).join('')));assert.equal(pipelineDigest,reviewedPipelineSha256,'Supervised PE pipeline inventory mismatch');
 const estimate=Math.max(4*GIB,p.copiedBytes+2*p.decodedBytes+GIB);assert.ok(Number.isSafeInteger(estimate));assert.equal(p.estimatedGrowthBytes,estimate,'Supervised PE plan estimate mismatch');return p;
}

/** The source inventory and estimated peak must remain identical when copied. */
export function assertPeMaterializationMatchesPlan(plan:{files:Array<{path:string;sha256:string;bytes:number}>;estimatedGrowthBytes:number},result:{plan_sha256:string;estimated_growth_bytes:number}){
 assert.equal(result.estimated_growth_bytes,plan.estimatedGrowthBytes,'PE input estimate changed after planning');
 assert.equal(result.plan_sha256,createHash('sha256').update(JSON.stringify(plan.files)).digest('hex'),'PE input inventory changed after planning');
}

/** Called only after lease, reserve and child workspace registration.
 * It hashes all pinned shards; callers must schedule it as one heavy operation.
 */
export function materializeReviewedPe(qa:QaRun,child:string,reviewedPipelineSha256:string,reviewedPlan?:ReturnType<typeof reviewedPeInputPlan>){
 assert.equal(qa.record.kind,'reviewed-pe','PE input preparation requires its dedicated admitted run');
 const budget=qa.record.budget;assert.ok(budget&&(budget.reserve_bytes??0)>=20*GIB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GIB,'PE input planning requires an admitted capacity reservation');
 // Keep closed until the dedicated host-only admission and supervised worker
 // have been integrated and independently reviewed together.
 assert.fail('PE host-only executor admission and supervised materializer are not implemented');
 assert.equal(child,join(qa.directory,'receipt-workspace'));
 const entries=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===child&&r.owned&&r.status==='created'&&r.disposition==='retain');
 assert.equal(entries.length,1,'PE child workspace not registered');
 qa.checkpoint();const root=realpathSync(qa.executor.root);
 // Authenticate each control before parsing. The fixed inventory and the
 // manifest then drive the same materializer used by the supervised workers.
 const plan=reviewedPlan!;assert.ok(plan&&plan.reviewedPipelineSha256===reviewedPipelineSha256,'A supervised PE plan is required');
 qa.checkpoint();assert.ok(budget!.required_free_bytes-(budget!.reserve_bytes??0)>=plan.estimatedGrowthBytes,'PE estimated peak exceeds reservation');
 const result=materializeReviewedInputs(qa,child,plan.files,plan.estimatedGrowthBytes,'reviewed_pe');
 return {...result,estimated_growth_bytes:plan.estimatedGrowthBytes,decoded_bytes:plan.decodedBytes,source:SOURCE,base:PUBLICATION,status:'draft_not_ingestible' as const};
}
