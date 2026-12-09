/** Synthetic integration: planner, copier, worker protocol, claim and writer.
 * Pins, source authentication and payload preparation are replaced; Docker
 * probes are mocked. No real QA, database or national data is exercised. */
import { copyQaRuntime, qaRuntimeFiles } from './fixtures/qa-runtime';
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {existsSync,lstatSync,mkdirSync,mkdtempSync,readdirSync,readFileSync,realpathSync,statfsSync,symlinkSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {DF_BASE,DF_BASE_SHA,DF_PLAN,DF_BINDING,DF_DRAFT,DF_FIXED,DF_PDF,DF_PDF_SHA} from '../scripts/qa-reviewed-df-plan';
import type {QaResource,QaRun} from '../scripts/qa-executor';

const project=realpathSync(process.cwd()), gib=1024**3;
const sha=(b:Buffer|string)=>createHash('sha256').update(b).digest('hex');

test('DF planner, copier and synthetic worker protocol run under lease and watchdog',async()=>{
 const scenario='success';
 const root=realpathSync(mkdtempSync(join(tmpdir(),'qa-df-protocol-integrated-'))), retention=join(root,'fixture-retention.json');
 const sourceScript=readFileSync(join(project,'scripts/qa-reviewed-df-plan.ts'));
 const files=(dir:string):string[]=>readdirSync(join(project,dir),{withFileTypes:true}).flatMap(e=>e.isDirectory()?files(join(dir,e.name)):e.isFile()?[join(dir,e.name)]:[]).sort();
 const sourceInputs=[...files('scripts'),...qaRuntimeFiles].map(path=>({path,sha256:sha(readFileSync(join(project,path)))}));
 const pipelineInputs=readdirSync(join(project,'pipeline')).filter(name=>name.endsWith('.py')).sort().map(name=>({path:`pipeline/${name}`,sha256:sha(readFileSync(join(project,'pipeline',name)))}));
 const schemaHash=sha(readFileSync(join(project,'data/schema/1.1.0.json'))),driverHash=sha(readFileSync(join(project,'tests/fixtures/reviewed_df_protocol_fixture.py')));
 let runDirectory='',passed=false;
 const save=(status:string)=>writeFileSync(retention,JSON.stringify({owner:'qa-reviewed-df-protocol-integrated-synthetic.test.ts',purpose:'Test real DF planner copier worker claim writer and validation with synthetic inputs',scenario,root,runDirectory,status,source_test_sha256:sha(readFileSync(join(project,'tests/qa-reviewed-df-protocol-integrated-synthetic.test.ts'))),source_planner_sha256:sha(sourceScript),source_inputs:sourceInputs,pipeline_inputs:pipelineInputs,schema_sha256:schemaHash,driver_sha256:driverHash,temporary_script_hashes:Object.fromEntries(['qa-executor.ts','qa-command-watchdog.py','qa-reviewed-df-plan.ts','qa-reviewed-copy-child.ts'].flatMap(name=>{const path=join(root,'scripts',name);return existsSync(path)?[[name,sha(readFileSync(path))]]:[]})),synthetic_inputs:'Deterministic controls and bytes declared in test; no national inputs',dependency_note:'node_modules and Python virtual environment shared via symlink; not an isolated dependency proof',resources:['scripts',...qaRuntimeFiles,'pipeline','data','docs','var/jobs','node_modules and venv symlinks'],budget:{required_free_bytes:24*gib,reserve_bytes:20*gib},decision:'retain',review:'Review before cleanup'},null,2));
 save('preparing');
 try{
  copyQaRuntime(project, root);
  for(const input of sourceInputs)assert.equal(sha(readFileSync(join(root,input.path))),input.sha256,'QA runtime input changed during fixture copy');
  const wd=join(root,'scripts/qa-command-watchdog.py');let watchdog=readFileSync(wd,'utf8');
  const entry="if __name__ == '__main__':";assert.equal(watchdog.split(entry).length,2);
  watchdog=watchdog.replace(entry,"docker_free = lambda *args: 100 * 1024**3\nhost_receipt_jobs_idle = lambda *args: True\n\n"+entry);writeFileSync(wd,watchdog);
  const write=(path:string,data:Buffer|string)=>{const dest=join(root,path);mkdirSync(dirname(dest),{recursive:true});writeFileSync(dest,data);return sha(data);};
  const part='data/bundles/synthetic/items-00000.jsonl.gz',schema='data/schema/1.1.0.json';
  const partBytes=Buffer.from('synthetic shard bytes'),schemaBytes=readFileSync(join(project,'data/schema/1.1.0.json')),pdfBytes=Buffer.from('synthetic DF document');
  assert.equal(sha(schemaBytes),schemaHash,'Schema changed during fixture copy');
  const partHash=write(part,partBytes),copiedSchemaHash=write(schema,schemaBytes),pdfHash=write(DF_PDF,pdfBytes);
  const hashMap=new Map<string,string>([[DF_PDF_SHA,pdfHash]]);
  const base={id:'ca-update-eca79f490623fc39addc954989d5e83f',format:'curriculos-abertos/sharded-v1',schema_path:schema,schema_sha256:copiedSchemaHash,sources:[{id:'df-cm-ei-2018',uf:'DF',local_path:DF_PDF,sha256:pdfHash}],parts:[{kind:'items',path:part,sha256:partHash,bytes:partBytes.length,decoded_bytes:17}]};
  const baseHash=write(DF_BASE,JSON.stringify(base));hashMap.set(DF_BASE_SHA,baseHash);
  const common={publication:'ca-update-eca79f490623fc39addc954989d5e83f',source_id:'df-cm-ei-2018'};
  const draftHash=write(DF_DRAFT,JSON.stringify({...common,base_manifest_sha256:baseHash,source_pdf_sha256:pdfHash,page:100,postimages:[{},{}]}));hashMap.set(DF_FIXED[DF_DRAFT],draftHash);
  const planHash=write(DF_PLAN,JSON.stringify({...common,base_manifest_sha256:baseHash,source_pdf_sha256:pdfHash,status:'draft_not_accepted',retained_other_sample_count:44}));hashMap.set(DF_FIXED[DF_PLAN],planHash);
  const bindingHash=write(DF_BINDING,JSON.stringify({...common,manifest_sha256:baseHash,source_sha256:pdfHash,sample_count:45,samples:Array(45).fill({})}));hashMap.set(DF_FIXED[DF_BINDING],bindingHash);
  mkdirSync(join(root,'pipeline'),{recursive:true});
  for(const input of pipelineInputs){const bytes=readFileSync(join(project,input.path));assert.equal(sha(bytes),input.sha256,'Pipeline changed during fixture copy');write(input.path,bytes);}
  const driver=readFileSync(join(project,'tests/fixtures/reviewed_df_protocol_fixture.py'));assert.equal(sha(driver),driverHash);write('pipeline/qa_reviewed_df_entry.py',driver);
  const pipelineHash=sha(readdirSync(join(root,'pipeline')).filter(n=>n.endsWith('.py')).sort().map(name=>`${name}:${sha(readFileSync(join(root,'pipeline',name)))}\n`).join(''));
  mkdirSync(join(root,'var'),{recursive:true});symlinkSync(join(project,'var/venv-pipeline'),join(root,'var/venv-pipeline'),'dir');
  let planner=sourceScript.toString('utf8');for(const [oldHash,newHash] of hashMap){assert.ok(planner.includes(oldHash),`Missing reviewed pin ${oldHash}`);planner=planner.split(oldHash).join(newHash);}writeFileSync(join(root,'scripts/qa-reviewed-df-plan.ts'),planner);
  // The DF copier command is admitted unchanged; input pins remain synthetic.
  // The top-level DF orchestration remains closed.
  const {createReceiptWorkspace}=await import(pathToFileURL(join(root,'scripts/qa-source-receipt.ts')).href);
  const {QaExecutor,hostReceiptProjectIdentities}=await import(pathToFileURL(join(root,'scripts/qa-executor.ts')).href);
  const {supervisedReviewedDfInputPlan,materializeReviewedDf,assertDfMaterializationMatchesPlan}=await import(pathToFileURL(join(root,'scripts/qa-reviewed-df-plan.ts')).href);
  const names=['curriculos-abertos-clean-synthetic-a','curriculos-abertos-clean-synthetic-b'], created='2026-01-01T00:00:00Z';
  const containers=names.flatMap((name,i)=>['db','app'].map((service,j)=>({Id:String(1+2*i+j).repeat(64),Name:`/synthetic-${i}-${service}`,Image:'sha256:'+'e'.repeat(64),Created:created,State:{Running:true,StartedAt:created},Config:{Labels:{'com.docker.compose.project':name,'com.docker.compose.service':service}},Mounts:[],NetworkSettings:{Ports:{}}})));
  const reviewed=hostReceiptProjectIdentities(containers,[]),free=()=>{const s=statfsSync(root);return Number(s.bavail)*Number(s.bsize);};
  const executor=new QaExecutor({root,probes:{inventory:()=>({synthetic:true}),snapshot:()=>({host_free_bytes:free(),docker_free_bytes:100*gib,projects:names.map(name=>({name,containers:containers.filter(c=>c.Config.Labels['com.docker.compose.project']===name).map(c=>c.Id)}))}),containers:()=>containers,hostReceiptVolumes:()=>[],activeJobs:()=>[]}});
  const run=executor.run({kind:'reviewed-df',purpose:'Synthetic DF planner, copy and receipt protocol',owner:'test',requiresDocker:true,hostReceiptProjects:reviewed},async (qa:QaRun)=>{
   runDirectory=qa.directory;save('running');qa.reserve({stage:'synthetic-planner',required_free_bytes:24*gib,reserve_bytes:20*gib});
   const plan=supervisedReviewedDfInputPlan(qa,pipelineHash);
   assert.equal(plan.source,'df-cm-ei-2018');assert.ok(plan.files.some((f:{path:string})=>f.path===part));assert.ok(plan.files.some((f:{path:string})=>f.path===DF_PDF));assert.equal(plan.decodedBytes,17);
   assert.equal(qa.record.inputs.reviewed_df_verified_plan_sha256,sha(JSON.stringify(plan)),'Only validated plan is bound to the ledger');
   const workspace=createReceiptWorkspace(qa).path;
   const materialized=materializeReviewedDf(qa,workspace,pipelineHash,plan);
   assertDfMaterializationMatchesPlan(plan,materialized);
   for(const f of plan.files)assert.equal(sha(readFileSync(join(workspace,f.path))),f.sha256);
   const {planReviewedDf}=await import(pathToFileURL(join(root,'scripts/qa-reviewed-df.ts')).href);
   planReviewedDf(qa,'2026-11-05T00:00:00.000Z',pipelineHash,'synthetic-runtime');
   const python=join(root,'var/venv-pipeline/bin/python');
   const result=JSON.parse(String(qa.commandSync(python,['-B',join(workspace,'pipeline/qa_reviewed_df_entry.py')],{timeout:60000,env:qa.childEnvironment()})));
   assert.equal(result.validation.status,'verified_integrity');
   const {validateReviewedDfWorkerResult}=await import(pathToFileURL(join(root,'scripts/qa-reviewed-df-run.ts')).href);
   const journal=JSON.parse(readFileSync(join(qa.directory,'receipt-intent.json'),'utf8'));
   const manifestBytes=readFileSync(join(workspace,'data/bundles',`${result.publication}.manifest.json`));
   validateReviewedDfWorkerResult(result,journal,qa.record.id,{sha256:sha(manifestBytes),manifest:JSON.parse(manifestBytes.toString('utf8'))});
   qa.setInputs({reviewed_df_result_publication:result.publication,reviewed_df_result_manifest_sha256:result.manifest_sha256});

  });
  await run;
  const ledger=JSON.parse(readFileSync(join(runDirectory,'retention.json'),'utf8'));
  assert.equal(ledger.status,'passed');
  assert.match(ledger.inputs.reviewed_df_verified_plan_sha256,/^[a-f0-9]{64}$/);
  const receipts=readdirSync(runDirectory).filter(name=>/^command-.*\.result\.json$/.test(name));assert.equal(receipts.length,4);
  const proofs:{reason:string;exit_code:number|null}[]=receipts.map(name=>JSON.parse(readFileSync(join(runDirectory,name),'utf8')));
  assert.equal(proofs.filter(p=>p.reason==='command_completed'&&p.exit_code===0).length,4);
  const resources:QaResource[]=ledger.resources;
  const copies=resources.filter(r=>r.kind==='reviewed-input-file');assert.ok(copies.length>0);
  assert.ok(copies.every(r=>r.status==='retained'));
  passed=true;
 }finally{
  save(passed?'passed':'failed');assert.ok(existsSync(retention)&&lstatSync(root).isDirectory());
  console.error(`Fixture sintética de cópia DF mantida: ${root}`);
 }
});
