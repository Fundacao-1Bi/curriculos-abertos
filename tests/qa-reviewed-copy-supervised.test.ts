/** Orchestration-only synthetic test: the command is replaced; this does not
 * exercise the watchdog or establish authority to copy real inputs. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {existsSync,lstatSync,mkdirSync,mkdtempSync,readFileSync,realpathSync,symlinkSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import type {QaRun} from '../scripts/qa-executor';
import {materializeReviewedDf,assertDfMaterializationMatchesPlan} from '../scripts/qa-reviewed-df-plan';
const sha=(s:string)=>createHash('sha256').update(s).digest('hex'),gib=1024**3;

for(const mode of ['success','interrupted','bad-receipt'] as const)test(`supervised copy adapter retains registered targets: ${mode}`,()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'qa-copy-adapter-synthetic-'))),retention=join(root,'fixture-retention.json');
 const save=(status:string)=>writeFileSync(retention,JSON.stringify({owner:'qa-reviewed-copy-supervised.test.ts',purpose:'Synthetic orchestration only',mode,root,status,resources:['workspace','node_modules symlink'],decision:'retain',review:'review before cleanup'}));
 save('preparing');let passed=false;
 try{
  symlinkSync(join(process.cwd(),'node_modules'),join(root,'node_modules'),'dir');const dir=join(root,'run'),workspace=join(dir,'receipt-workspace');mkdirSync(dir);mkdirSync(workspace,{mode:0o700});
  const st=lstatSync(workspace,{bigint:true}),resources:any[]=[{kind:'receipt-workspace',path:workspace,owned:true,disposition:'retain',status:'created',metadata:{device:String(st.dev),inode:String(st.ino)}}];
  const record:any={id:'qa-reviewed-df-00000000-0000-4000-8000-000000000000',kind:'reviewed-df',budget:{required_free_bytes:24*gib,reserve_bytes:20*gib},resources,inputs:{}};
  const file={path:'data/a',bytes:5,sha256:sha('hello')};let invoked=false;
  const qa:any={executor:{root},directory:dir,record,setInputs:(v:object)=>Object.assign(record.inputs,v),registerResource:(v:any)=>{resources.push({...v,status:'planned'});return v.id;},checkpoint:()=>{},markResource:(id:string,status:string,metadata:object)=>{const r=resources.find(x=>x.id===id);r.status=status;Object.assign(r.metadata??={},metadata);},childEnvironment:()=>({QA_EXECUTOR_ROOT:root,QA_EXECUTOR_RUN_ID:record.id,QA_EXECUTOR_TOKEN:'synthetic'}),throwIfAborted:()=>{},commandSync:(_exe:string,args:string[],opts:any)=>{
   invoked=true;assert.ok(args.at(-1)?.endsWith('qa-reviewed-copy-child.ts'));assert.equal(opts.input,JSON.stringify([file]));assert.equal(opts.isolatedEnvironment,true);
   assert.equal(resources.filter(r=>r.kind==='reviewed-input-file'&&r.status==='planned').length,1);assert.equal(resources.find(r=>r.kind==='reviewed-input-directory').status,'retained');
   if(mode==='interrupted'){writeFileSync(join(workspace,'data/a'),'part');throw Error('watchdog timeout');}
   return JSON.stringify({schema:'curriculos/reviewed-copy-v1',run_id:record.id,plan_sha256:mode==='bad-receipt'?'bad':sha(opts.input),files:1,bytes:5});
  }};
  const plan={files:[file],estimatedGrowthBytes:4*gib,decodedBytes:0,copiedBytes:5,source:'df-cm-ei-2018',base:'ca-update-eca79f490623fc39addc954989d5e83f',reviewedPipelineSha256:'a'.repeat(64)} as ReturnType<typeof import('../scripts/qa-reviewed-df-plan').reviewedDfInputPlan>;
  record.inputs.reviewed_df_verified_plan_sha256=sha(JSON.stringify(plan));
  const materialize=()=>materializeReviewedDf(qa as QaRun,workspace,plan.reviewedPipelineSha256,plan);
  assert.throws(()=>materializeReviewedDf(qa as QaRun,workspace,'b'.repeat(64),plan),/supervised DF plan/);
  for(const changed of [{...plan,files:[{...file,path:'data/b'}]},{...plan,files:[{...file,bytes:6}]},{...plan,files:[{...file,sha256:'c'.repeat(64)}]},{...plan,estimatedGrowthBytes:5*gib}])
   assert.throws(()=>materializeReviewedDf(qa as QaRun,workspace,plan.reviewedPipelineSha256,changed),/plan changed after validation/);
  const expensive={...plan,estimatedGrowthBytes:5*gib};record.inputs.reviewed_df_verified_plan_sha256=sha(JSON.stringify(expensive));
  assert.throws(()=>materializeReviewedDf(qa as QaRun,workspace,plan.reviewedPipelineSha256,expensive),/estimated peak exceeds reservation/);
  record.inputs.reviewed_df_verified_plan_sha256=sha(JSON.stringify(plan));
  assert.equal(invoked,false,'Invalid DF plan must not invoke the copy child');
  if(mode==='success'){const result=materialize();assert.equal(result.bytes,5);assertDfMaterializationMatchesPlan(plan,result);}
  else assert.throws(materialize,mode==='interrupted'?/watchdog timeout/:/receipt mismatch/);
  assert.ok(invoked);const resource=resources.find(r=>r.kind==='reviewed-input-file');assert.equal(resource.status,mode==='success'?'retained':'planned');
  if(mode==='interrupted')assert.equal(readFileSync(resource.path,'utf8'),'part');passed=true;
 }finally{save(passed?'passed':'failed');assert.ok(existsSync(retention));console.error(`Fixture sintética do copiador mantida: ${root}`);}
});
