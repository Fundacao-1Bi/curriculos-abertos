/** Synthetic integration: real DF planner child, executor lease and watchdog.
 * The fixed DF pins in a temporary copy are replaced with pins for tiny synthetic
 * controls; Docker probes are mocked. No real QA, database or national data. */
import { copyQaRuntime, qaRuntimeFiles } from './fixtures/qa-runtime';
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {existsSync,lstatSync,mkdirSync,mkdtempSync,readdirSync,readFileSync,realpathSync,statfsSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {spawnSync} from 'node:child_process';
import {DF_BASE,DF_BASE_SHA,DF_PLAN,DF_BINDING,DF_DRAFT,DF_FIXED,DF_PDF,DF_PDF_SHA} from '../scripts/qa-reviewed-df-plan';
import type {QaResource,QaRun} from '../scripts/qa-executor';

const project=realpathSync(process.cwd()), gib=1024**3;
const sha=(b:Buffer|string)=>createHash('sha256').update(b).digest('hex');

for(const scenario of ['success','copy-drift','copy-timeout','copy-foreign','copy-env'] as const)test(`real DF planner and copy children under lease and watchdog: ${scenario}`,async()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'qa-df-copy-integrated-'))), retention=join(root,'fixture-retention.json');
 const sourceScript=readFileSync(join(project,'scripts/qa-reviewed-df-plan.ts'));
 const files=(dir:string):string[]=>readdirSync(join(project,dir),{withFileTypes:true}).flatMap(e=>e.isDirectory()?files(join(dir,e.name)):e.isFile()?[join(dir,e.name)]:[]).sort();
 const sourceInputs=[...files('scripts'),...qaRuntimeFiles].map(path=>({path,sha256:sha(readFileSync(join(project,path)))}));
 let runDirectory='',passed=false;
 const save=(status:string)=>writeFileSync(retention,JSON.stringify({owner:'qa-reviewed-df-copy-integrated-synthetic.test.ts',purpose:'Test real supervised DF planner and copier with synthetic pins and data',scenario,root,runDirectory,status,source_test_sha256:sha(readFileSync(join(project,'tests/qa-reviewed-df-copy-integrated-synthetic.test.ts'))),source_planner_sha256:sha(sourceScript),source_inputs:sourceInputs,temporary_script_hashes:Object.fromEntries(['qa-executor.ts','qa-command-watchdog.py','qa-reviewed-df-plan.ts','qa-reviewed-copy-child.ts'].flatMap(name=>{const path=join(root,'scripts',name);return existsSync(path)?[[name,sha(readFileSync(path))]]:[]})),synthetic_inputs:'Deterministic controls and bytes declared in test; no national inputs',dependency_note:'node_modules shared via symlink; not an isolated dependency proof',resources:['scripts',...qaRuntimeFiles,'pipeline','data','docs','var/jobs','node_modules symlink'],budget:{required_free_bytes:24*gib,reserve_bytes:20*gib},decision:'retain',review:'Review before cleanup'},null,2));
 save('preparing');
 try{
  copyQaRuntime(project, root);
  for(const input of sourceInputs)assert.equal(sha(readFileSync(join(root,input.path))),input.sha256,'QA runtime input changed during fixture copy');
  const wd=join(root,'scripts/qa-command-watchdog.py');let watchdog=readFileSync(wd,'utf8');
  const entry="if __name__ == '__main__':";assert.equal(watchdog.split(entry).length,2);
  watchdog=watchdog.replace(entry,"docker_free = lambda *args: 100 * 1024**3\nhost_receipt_jobs_idle = lambda *args: True\n\n"+entry);writeFileSync(wd,watchdog);
  const write=(path:string,data:Buffer|string)=>{const dest=join(root,path);mkdirSync(dirname(dest),{recursive:true});writeFileSync(dest,data);return sha(data);};
  const part='data/bundles/synthetic/items-00000.jsonl.gz',schema='data/schema/synthetic.json';
  const partBytes=Buffer.from('synthetic shard bytes'),schemaBytes=Buffer.from('{}'),pdfBytes=Buffer.from('synthetic DF document');
  const partHash=write(part,partBytes),schemaHash=write(schema,schemaBytes),pdfHash=write(DF_PDF,pdfBytes);
  const hashMap=new Map<string,string>([[DF_PDF_SHA,pdfHash]]);
  const base={id:'ca-update-eca79f490623fc39addc954989d5e83f',format:'curriculos-abertos/sharded-v1',schema_path:schema,schema_sha256:schemaHash,sources:[{id:'df-cm-ei-2018',uf:'DF',local_path:DF_PDF,sha256:pdfHash}],parts:[{kind:'items',path:part,sha256:partHash,bytes:partBytes.length,decoded_bytes:17}]};
  const baseHash=write(DF_BASE,JSON.stringify(base));hashMap.set(DF_BASE_SHA,baseHash);
  const common={publication:'ca-update-eca79f490623fc39addc954989d5e83f',source_id:'df-cm-ei-2018'};
  const draftHash=write(DF_DRAFT,JSON.stringify({...common,base_manifest_sha256:baseHash,source_pdf_sha256:pdfHash,page:100,postimages:[{},{}]}));hashMap.set(DF_FIXED[DF_DRAFT],draftHash);
  const planHash=write(DF_PLAN,JSON.stringify({...common,base_manifest_sha256:baseHash,source_pdf_sha256:pdfHash,status:'draft_not_accepted',retained_other_sample_count:44}));hashMap.set(DF_FIXED[DF_PLAN],planHash);
  const bindingHash=write(DF_BINDING,JSON.stringify({...common,manifest_sha256:baseHash,source_sha256:pdfHash,sample_count:45,samples:Array(45).fill({})}));hashMap.set(DF_FIXED[DF_BINDING],bindingHash);
  mkdirSync(join(root,'pipeline'),{recursive:true});const py='print("synthetic")\n';write('pipeline/synthetic.py',py);
  const pipelineHash=sha(`synthetic.py:${sha(py)}\n`);
  let planner=sourceScript.toString('utf8');for(const [oldHash,newHash] of hashMap){assert.ok(planner.includes(oldHash),`Missing reviewed pin ${oldHash}`);planner=planner.split(oldHash).join(newHash);}writeFileSync(join(root,'scripts/qa-reviewed-df-plan.ts'),planner);
  if(scenario==='copy-timeout'){
   const path=join(root,'scripts/qa-reviewed-copy-child.ts'),source=readFileSync(path,'utf8'),needle=" const proofs=files.map(file=>copyReviewedFile(root,workspace,file));";
   assert.equal(source.split(needle).length,2);writeFileSync(path,source.replace(needle," await new Promise(r=>setTimeout(r,5000));\n"+needle));
  }
  // The DF copier command is admitted unchanged; input pins remain synthetic.
  // The top-level DF orchestration remains closed.
  const {createReceiptWorkspace}=await import(pathToFileURL(join(root,'scripts/qa-source-receipt.ts')).href);
  const {QaExecutor,hostReceiptProjectIdentities}=await import(pathToFileURL(join(root,'scripts/qa-executor.ts')).href);
  const {supervisedReviewedDfInputPlan,materializeReviewedDf,assertDfMaterializationMatchesPlan}=await import(pathToFileURL(join(root,'scripts/qa-reviewed-df-plan.ts')).href);
  const names=['curriculos-abertos-clean-synthetic-a','curriculos-abertos-clean-synthetic-b'], created='2026-01-01T00:00:00Z';
  const containers=names.flatMap((name,i)=>['db','app'].map((service,j)=>({Id:String(1+2*i+j).repeat(64),Name:`/synthetic-${i}-${service}`,Image:'sha256:'+'e'.repeat(64),Created:created,State:{Running:true,StartedAt:created},Config:{Labels:{'com.docker.compose.project':name,'com.docker.compose.service':service}},Mounts:[],NetworkSettings:{Ports:{}}})));
  const reviewed=hostReceiptProjectIdentities(containers,[]),free=()=>{const s=statfsSync(root);return Number(s.bavail)*Number(s.bsize);};
  const executor=new QaExecutor({root,probes:{inventory:()=>({synthetic:true}),snapshot:()=>({host_free_bytes:free(),docker_free_bytes:100*gib,projects:names.map(name=>({name,containers:containers.filter(c=>c.Config.Labels['com.docker.compose.project']===name).map(c=>c.Id)}))}),containers:()=>containers,hostReceiptVolumes:()=>[],activeJobs:()=>[]}});
  const run=executor.run({kind:'reviewed-df',purpose:'Synthetic DF planner only',owner:'test',requiresDocker:true,hostReceiptProjects:reviewed},async (qa:QaRun)=>{
   runDirectory=qa.directory;save('running');qa.reserve({stage:'synthetic-planner',required_free_bytes:24*gib,reserve_bytes:20*gib});
   const plan=supervisedReviewedDfInputPlan(qa,pipelineHash);
   assert.equal(plan.source,'df-cm-ei-2018');assert.ok(plan.files.some((f:{path:string})=>f.path===part));assert.ok(plan.files.some((f:{path:string})=>f.path===DF_PDF));assert.equal(plan.decodedBytes,17);
   assert.equal(qa.record.inputs.reviewed_df_verified_plan_sha256,sha(JSON.stringify(plan)),'Only validated plan is bound to the ledger');
   const workspace=createReceiptWorkspace(qa).path;
   if(scenario==='copy-drift')writeFileSync(join(root,part),Buffer.from('changed shard bytes'));
   if(scenario==='copy-timeout'){
    const command=qa.commandSync.bind(qa);qa.commandSync=((exe,args,options)=>command(exe,args,{...options,timeout:500})) as typeof qa.commandSync;
   }
   if(scenario==='copy-foreign'){
    // Model an arbitrary callback forging ledger inputs and stdin: even with
    // matching hashes, the fixed child must reject an extra source path before
    // creating any destination. No real private data is involved.
    const command=qa.commandSync.bind(qa);qa.commandSync=((exe,args,options)=>{
     if(args[2]!==join(root,'scripts/qa-reviewed-copy-child.ts'))return command(exe,args,options);
     const extra={path:'foreign.txt',sha256:sha('foreign'),bytes:7};write('foreign.txt','foreign');
     const forged=[...plan.files,extra],forgedPlan={...plan,files:forged,copiedBytes:plan.copiedBytes+extra.bytes};
     qa.setInputs({reviewed_df_materialization_plan_sha256:sha(JSON.stringify(forged)),reviewed_df_materialization_bytes:forgedPlan.copiedBytes,reviewed_df_verified_plan_sha256:sha(JSON.stringify(forgedPlan))});
     return command(exe,args,{...options,input:JSON.stringify(forged)});
    }) as typeof qa.commandSync;
   }
   if(scenario==='copy-env'){
    const preload=join(root,'preload.cjs'),nodeMarker=join(root,'injected-node'),pythonMarker=join(root,'injected-python');
    writeFileSync(preload,`require('node:fs').writeFileSync(${JSON.stringify(nodeMarker)},'executed')`);
    const positiveMarker=join(root,'python-hook-positive');
    writeFileSync(join(root,'sitecustomize.py'),`from pathlib import Path\nPath(${JSON.stringify(positiveMarker)}).write_text('executed')\n`);
    const positive=spawnSync('python3',['-c','pass'],{env:{PATH:'/usr/bin:/bin',NODE_ENV:'test',PYTHONPATH:root,PYTHONDONTWRITEBYTECODE:'1'},encoding:'utf8'});
    assert.equal(positive.status,0,'Python positive control failed');assert.ok(existsSync(positiveMarker),'Python startup hook positive control did not execute');
    writeFileSync(join(root,'sitecustomize.py'),`from pathlib import Path\nPath(${JSON.stringify(pythonMarker)}).write_text('executed')\n`);
    const command=qa.commandSync.bind(qa);qa.commandSync=((exe,args,options)=>{
     if(args[2]!==join(root,'scripts/qa-reviewed-copy-child.ts'))return command(exe,args,options);
     return command(exe,args,{...options,isolatedEnvironment:false,env:{...options?.env,NODE_OPTIONS:`--require ${preload}`,PYTHONPATH:root,PATH:'/nonexistent'}});
    }) as typeof qa.commandSync;
   }
   const materialized=materializeReviewedDf(qa,workspace,pipelineHash,plan);
   assertDfMaterializationMatchesPlan(plan,materialized);
   for(const f of plan.files)assert.equal(sha(readFileSync(join(workspace,f.path))),f.sha256);
  });
  const succeeds=scenario==='success'||scenario==='copy-env';
  if(succeeds)await run;else await assert.rejects(run,/QA command failed\/contained/);
  const ledger=JSON.parse(readFileSync(join(runDirectory,'retention.json'),'utf8'));
  assert.equal(ledger.status,succeeds?'passed':'failed');
  assert.match(ledger.inputs.reviewed_df_verified_plan_sha256,/^[a-f0-9]{64}$/);
  const receipts=readdirSync(runDirectory).filter(name=>/^command-.*\.result\.json$/.test(name));assert.equal(receipts.length,2);
  const proofs:{reason:string;exit_code:number|null}[]=receipts.map(name=>JSON.parse(readFileSync(join(runDirectory,name),'utf8')));
  assert.equal(proofs.filter(p=>p.reason==='command_completed').length,succeeds?2:1);
  if(!succeeds)assert.ok(proofs.some(p=>p.reason===(scenario==='copy-timeout'?'command_timeout':'command_failed')&&p.exit_code===(scenario==='copy-timeout'?124:1)));
  const resources:QaResource[]=ledger.resources;
  const copies=resources.filter(r=>r.kind==='reviewed-input-file');assert.ok(copies.length>0);
  assert.ok(copies.every(r=>r.status===(succeeds?'retained':'planned')));
  if(scenario==='copy-drift')assert.ok(copies.some(r=>r.path!==undefined&&existsSync(r.path)),'A failed partial copy must be retained for review');
  if(scenario==='copy-foreign')assert.ok(copies.every(r=>r.path!==undefined&&!existsSync(r.path)),'Foreign plan must be rejected before any file copy');
  if(scenario==='copy-env')assert.ok(!existsSync(join(root,'injected-node'))&&!existsSync(join(root,'injected-python')),'Runtime startup hooks must not execute');
  passed=true;
 }finally{
  save(passed?'passed':'failed');assert.ok(existsSync(retention)&&lstatSync(root).isDirectory());
  console.error(`Fixture sintética de cópia DF mantida: ${root}`);
 }
});
