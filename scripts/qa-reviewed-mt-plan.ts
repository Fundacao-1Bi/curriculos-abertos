/** MT-EI receipt input materialization preparation.
 *
 * The draft is not a release: documentary/hierarchy review and independent
 * validation of any emitted source receipt remain required.
 * This preparatory copy runs only under an already admitted QaRun and does not
 * bypass pendingRuns or grant permission to run the Python collector directly.
 */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {constants,closeSync,fstatSync,lstatSync,openSync,readSync,realpathSync,readdirSync} from 'node:fs';
import {join,resolve,relative,sep} from 'node:path';
import type {QaRun} from './qa-executor';
import {collectMsPlanFiles} from './qa-reviewed-ms-plan';
import {materializeReviewedInputs} from './qa-reviewed-to-materialize';
import {sourceTreeHash} from './release-check';
import {barrierDependencyHash,nodeExecutableIdentity} from './qa-runtime-code-identity';

const GIB=1024**3;
export const MT_BASE='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json';
export const MT_DELTA='docs/evidence/source-audit-mt-ei-progressive-20261105/page43-six-items-draft-v2.json';
export const MT_AGE_DELTA='docs/evidence/source-audit-mt-ei-progressive-20261105/existing-age-delta-draft-v2-20261105.json';
export const MT_PDF='data/raw/MT/mt-drc-ei-primario-2018.pdf';
export const MT_BASE_SHA='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952';
export const MT_PDF_SHA='2e09792783f770cb97325ebf3acc92ad672988a168519de9d84bdd5ac20eb30c';
export const MT_FIXED:Readonly<Record<string,string>>={
 [MT_BASE]:MT_BASE_SHA,
 [MT_DELTA]:'732aa5d2c086f754aec10a4d62a9cb9053cf8042c105b4992b4093165483cc66',
 [MT_AGE_DELTA]:'031a5be67889367e6571fc4c0c3d12cbd5258d53adff9986b9cfa809765897e7',
 [MT_PDF]:MT_PDF_SHA,
 'docs/evidence/source-audit-mt-ei-progressive-20261105/page43-six-proposal.json':'41ea1bbbeffed6c9a150c1a8bd88146a2e4e90ab0652e8e02f4596e85c59b5c2',
 'docs/evidence/source-audit-mt-ei-progressive-20261105/global-reference-inventory-20261105.json':'b7fd01201841632e19b4fceb17c58dd385d637290ebb05cd2ca7dd5a8533e69f',
 'docs/evidence/source-audit-mt-ei-progressive-20261105/relation-scope-audit-v2-20261105.json':'9a0e9a298211ead8e05f2504c87e92379253fee9990fbd34ef1201735936fa12',
 'docs/evidence/source-audit-mt-ei-progressive-20261105/relation-preservation-plan-20261105.json':'52d51139261975adc64f6eabb160e0931a825901f6e03bf9796258187c8e7838',
};
const PUBLICATION='ca-update-eca79f490623fc39addc954989d5e83f';
const SOURCE='mt-drc-ei-primario-2018';
const sha=(value:Buffer)=>createHash('sha256').update(value).digest('hex');

/** Validate control objects only after their bytes have been authenticated. */
export function validateMtControls(base:any,delta:any){
 assert.equal(base?.id,PUBLICATION);assert.equal(base?.format,'curriculos-abertos/sharded-v1');
 assert.ok(Array.isArray(base.sources));const sources=base.sources.filter((s:any)=>s?.id===SOURCE);
 assert.equal(sources.length,1);assert.equal(sources[0].uf,'MT');assert.equal(sources[0].local_path,MT_PDF);assert.equal(sources[0].sha256,MT_PDF_SHA);
 assert.equal(delta?.schema,'mt-ei-page43-additions-draft/2');assert.equal(delta?.status,'draft_not_ingestible');
 assert.equal(delta?.base_manifest_sha256,MT_BASE_SHA);assert.equal(delta?.pdf_sha256,MT_PDF_SHA);
 assert.equal(delta?.global_inventory_sha256,MT_FIXED['docs/evidence/source-audit-mt-ei-progressive-20261105/global-reference-inventory-20261105.json']);
 assert.ok(Array.isArray(delta.additions)&&delta.additions.length===6&&Array.isArray(delta.national_references)&&delta.national_references.length===6);
}

/** Hash a bounded regular control file once via an open descriptor. */
export function readReviewedMtControl(root:string,name:string,expected:string):Buffer{
 const path=resolve(root,name),rel=relative(root,path);assert.ok(rel&&rel!=='..'&&!rel.startsWith('..'+sep)&&realpathSync(path)===path);
 const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{
  const before=fstatSync(fd,{bigint:true}),atPath=lstatSync(path,{bigint:true});assert.ok(before.isFile()&&!atPath.isSymbolicLink()&&before.dev===atPath.dev&&before.ino===atPath.ino&&before.size<=64n*1024n*1024n);
  const buffer=Buffer.alloc(Number(before.size));let pos=0;while(pos<buffer.length){const n=readSync(fd,buffer,pos,buffer.length-pos,null);assert.ok(n>0,'Control input truncated');pos+=n;}
  const extra=Buffer.alloc(1);assert.equal(readSync(fd,extra,0,1,null),0,'Control input grew');
  const after=fstatSync(fd,{bigint:true}),current=lstatSync(path,{bigint:true});for(const s of [after,current])assert.ok(before.dev===s.dev&&before.ino===s.ino&&before.size===s.size&&before.mtimeNs===s.mtimeNs&&before.ctimeNs===s.ctimeNs,'Control input changed');
  assert.equal(sha(buffer),expected,'Reviewed MT control hash mismatch');return buffer;
 }finally{closeSync(fd);}
}

/** A national read: call only inside an admitted run after the caller has
 * recorded the owner, reviewed pipeline identity and purpose. This authenticates
 * controls before parsing and derives an input-based peak estimate before any
 * receipt workspace or copied input is created. */
export function reviewedMtInputPlan(root:string,reviewedPipelineSha256:string){
 root=realpathSync(root);assert.match(reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 const base=JSON.parse(readReviewedMtControl(root,MT_BASE,MT_FIXED[MT_BASE]).toString('utf8'));
 const delta=JSON.parse(readReviewedMtControl(root,MT_DELTA,MT_FIXED[MT_DELTA]).toString('utf8'));
 validateMtControls(base,delta);
 return asMtPlan(collectMsPlanFiles(root,base,Object.entries(MT_FIXED),reviewedPipelineSha256));
}

/** The shared collector uses MS defaults; do not propagate that source into an
 * MT receipt plan. All reviewed inputs are independently checked above. */
export function asMtPlan<T extends {source:string}>(plan:T):T{return {...plan,source:SOURCE};}

/** Run the national inventory only as a child monitored by QaExecutor's
 * independent watchdog. The lease, process and pinned code are rechecked by
 * the fixed child before and after the inventory. */
export function supervisedReviewedMtInputPlan(qa:QaRun,reviewedPipelineSha256:string):ReturnType<typeof reviewedMtInputPlan>{
 assert.equal(qa.record.kind,'reviewed-mt');assert.match(reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 const root=realpathSync(qa.executor.root),node=nodeExecutableIdentity();
 qa.setInputs({reviewed_pipeline_sha256:reviewedPipelineSha256,planner_source_tree_sha256:sourceTreeHash(root),planner_dependencies_sha256:barrierDependencyHash(root),planner_node_executable:node.path,planner_node_sha256:node.sha256});
 const expected=expectedMtPlanInventory(root);
 const lease=qa.childEnvironment();
 const output=String(qa.commandSync(node.path,['--import','tsx',join(root,'scripts/qa-reviewed-mt-plan-child.ts')],{
  timeout:30*60*1000,isolatedEnvironment:true,env:{PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',HOME:process.env.HOME,
   QA_EXECUTOR_ROOT:lease.QA_EXECUTOR_ROOT,QA_EXECUTOR_RUN_ID:lease.QA_EXECUTOR_RUN_ID,QA_EXECUTOR_TOKEN:lease.QA_EXECUTOR_TOKEN},
 }));
 let receipt:unknown;try{receipt=JSON.parse(output);}catch{throw Error('Supervised MT planner returned an invalid receipt');}
 const p=validateSupervisedMtPlanReceipt(receipt,qa.record.id,reviewedPipelineSha256,expected);qa.throwIfAborted();return p;
}

type ExpectedMtInventory={pins:Readonly<Record<string,string>>;parts:Array<{path:string;sha256:string;bytes:number;decoded_bytes:number}>;schema:{path:string;sha256:string};pipelineNames:string[]};
/** Metadata only: derive the required inventory from the pinned manifest, not
 * from a child-controlled list. No shard is read on this path. */
export function expectedMtPlanInventory(root:string):ExpectedMtInventory{
 root=realpathSync(root);
 const base=JSON.parse(readReviewedMtControl(root,MT_BASE,MT_FIXED[MT_BASE]).toString('utf8'));
 assert.equal(base?.id,PUBLICATION);assert.equal(base?.format,'curriculos-abertos/sharded-v1');
 assert.ok(Array.isArray(base.parts)&&base.parts.length>0&&typeof base.schema_path==='string'&&/^[a-f0-9]{64}$/.test(base.schema_sha256));
 const pipeline=join(root,'pipeline');assert.equal(realpathSync(pipeline),pipeline);
 const pipelineNames=readdirSync(pipeline).filter(name=>name.endsWith('.py')).sort();assert.ok(pipelineNames.length>0);
 return {pins:MT_FIXED,parts:base.parts,schema:{path:base.schema_path,sha256:base.schema_sha256},pipelineNames};
}

/** Validate the complete untrusted child response before using its paths or
 * budget. The watchdog and lease authentication remain separate requirements. */
export function validateSupervisedMtPlanReceipt(value:unknown,runId:string,reviewedPipelineSha256:string,expected:ExpectedMtInventory):ReturnType<typeof reviewedMtInputPlan>{
 const receipt=value as {schema?:string;run_id?:string;plan?:any};
 assert.ok(receipt&&Object.keys(receipt).sort().join(',')==='plan,run_id,schema'&&receipt.schema==='curriculos/reviewed-mt-plan-v1'&&receipt.run_id===runId,'Supervised MT plan receipt mismatch');
 const p=receipt.plan;assert.ok(p&&p.source===SOURCE&&p.base===PUBLICATION&&p.reviewedPipelineSha256===reviewedPipelineSha256&&Array.isArray(p.files)&&p.files.length>0);
 assert.ok(Number.isSafeInteger(p.copiedBytes)&&p.copiedBytes>=0&&Number.isSafeInteger(p.decodedBytes)&&p.decodedBytes>=0&&Number.isSafeInteger(p.estimatedGrowthBytes)&&p.estimatedGrowthBytes>=4*GIB);
 const names=new Map<string,{path:string;sha256:string;bytes:number}>();for(const row of p.files){assert.ok(row&&typeof row.path==='string'&&row.path&&!row.path.startsWith('/')&&!row.path.includes('\\')&&!row.path.split('/').some((s:string)=>!s||s==='.'||s==='..')&&/^[a-f0-9]{64}$/.test(row.sha256)&&Number.isSafeInteger(row.bytes)&&row.bytes>=0&&!names.has(row.path));names.set(row.path,row);}
 assert.equal(p.files.reduce((sum:number,row:{bytes:number})=>sum+row.bytes,0),p.copiedBytes);
 const required=new Map<string,{sha256?:string;bytes?:number}>();
 const add=(name:string,digest?:string,bytes?:number)=>{assert.ok(typeof name==='string'&&name&&!name.startsWith('/')&&!name.includes('\\')&&!name.split('/').some(s=>!s||s==='.'||s==='..'));if(digest!==undefined)assert.match(digest,/^[a-f0-9]{64}$/);if(bytes!==undefined)assert.ok(Number.isSafeInteger(bytes)&&bytes>=0);const old=required.get(name);assert.ok(!old||(!old.sha256||!digest||old.sha256===digest)&&(old.bytes===undefined||bytes===undefined||old.bytes===bytes),'Conflicting expected input');required.set(name,{sha256:digest??old?.sha256,bytes:bytes??old?.bytes});};
 for(const [name,digest] of Object.entries(expected.pins))add(name,digest);
 let decoded=0;for(const part of expected.parts){assert.ok(part&&typeof part.sha256==='string'&&/^[a-f0-9]{64}$/.test(part.sha256)&&Number.isSafeInteger(part.bytes)&&part.bytes>=0&&Number.isSafeInteger(part.decoded_bytes)&&part.decoded_bytes>=0,'Invalid expected MT shard identity');decoded+=part.decoded_bytes;assert.ok(Number.isSafeInteger(decoded));add(part.path,part.sha256,part.bytes);}
 add(expected.schema.path,expected.schema.sha256);
 assert.ok(expected.pipelineNames.length>0&&new Set(expected.pipelineNames).size===expected.pipelineNames.length);for(const name of expected.pipelineNames){assert.ok(/^[^/\\]+\.py$/.test(name));add(`pipeline/${name}`);}
 assert.equal(names.size,required.size,'Supervised MT plan inventory count mismatch');for(const [name,expectedRow] of required){const row=names.get(name);assert.ok(row,'Supervised MT plan input missing');if(expectedRow.sha256)assert.equal(row.sha256,expectedRow.sha256);if(expectedRow.bytes!==undefined)assert.equal(row.bytes,expectedRow.bytes);}
 assert.equal(p.decodedBytes,decoded,'Supervised MT decoded byte count mismatch');
 const pipelineDigest=sha(Buffer.from([...expected.pipelineNames].sort().map(name=>`${name}:${names.get(`pipeline/${name}`)!.sha256}\n`).join('')));assert.equal(pipelineDigest,reviewedPipelineSha256,'Supervised MT pipeline inventory mismatch');
 const estimate=Math.max(4*GIB,p.copiedBytes+2*p.decodedBytes+GIB);assert.ok(Number.isSafeInteger(estimate));assert.equal(p.estimatedGrowthBytes,estimate,'Supervised MT plan estimate mismatch');return p;
}

/** Compare both peak and all input identities across planning and copying. */
export function assertMtMaterializationMatchesPlan(plan:{files:Array<{path:string;sha256:string;bytes:number}>;estimatedGrowthBytes:number},result:{plan_sha256:string;estimated_growth_bytes:number}){
 assert.equal(result.estimated_growth_bytes,plan.estimatedGrowthBytes,'MT input estimate changed after planning');
 assert.equal(result.plan_sha256,createHash('sha256').update(JSON.stringify(plan.files)).digest('hex'),'MT input inventory changed after planning');
}

/** Called only after lease, reserve and child workspace registration.
 * It hashes all pinned shards; callers must schedule it as one heavy operation.
 */
export function materializeReviewedMt(qa:QaRun,child:string,reviewedPipelineSha256:string,reviewedPlan?:ReturnType<typeof reviewedMtInputPlan>){
 assert.equal(qa.record.kind,'reviewed-mt','MT input preparation requires its dedicated admitted run');
 const budget=qa.record.budget;assert.ok(budget&&(budget.reserve_bytes??0)>=20*GIB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GIB,'MT input planning requires an admitted capacity reservation');
 // Keep closed until the dedicated host-only admission and supervised worker
 // have been integrated and independently reviewed together.
 assert.fail('MT host-only executor admission and supervised worker are not implemented');
 assert.equal(child,join(qa.directory,'receipt-workspace'));const entries=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===child&&r.owned&&r.status==='created'&&r.disposition==='retain');assert.equal(entries.length,1,'MT child workspace not registered');
 qa.checkpoint();const root=realpathSync(qa.executor.root);
 // Collects schema, all shards, full Python pipeline, PDF and fixed proofs.
 // The separately reviewed pipeline hash is mandatory; no receipt is emitted.
 const plan=reviewedPlan!;assert.ok(plan&&plan.reviewedPipelineSha256===reviewedPipelineSha256,'A supervised MT plan is required');
 qa.checkpoint();assert.ok(budget!.required_free_bytes-(budget!.reserve_bytes??0)>=plan.estimatedGrowthBytes,'MT estimated peak exceeds reservation');
 const result=materializeReviewedInputs(qa,child,plan.files,plan.estimatedGrowthBytes,'reviewed_mt');
 return {...result,estimated_growth_bytes:plan.estimatedGrowthBytes,decoded_bytes:plan.decodedBytes,source:SOURCE,base:PUBLICATION,status:'draft_not_ingestible' as const};
}
