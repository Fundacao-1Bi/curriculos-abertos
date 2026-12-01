/** Synthetic integration: real MT planner child, executor lease and watchdog.
 * The fixed MT pins in a temporary copy are replaced with pins for tiny synthetic
 * controls; Docker probes are mocked. No real QA, database or national data. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {cpSync,existsSync,lstatSync,mkdirSync,mkdtempSync,readdirSync,readFileSync,realpathSync,statfsSync,symlinkSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {MT_BASE,MT_BASE_SHA,MT_DELTA,MT_FIXED,MT_PDF,MT_PDF_SHA} from '../scripts/qa-reviewed-mt-plan';
import type {QaRun} from '../scripts/qa-executor';

const project=realpathSync(process.cwd()), gib=1024**3;
const sha=(b:Buffer|string)=>createHash('sha256').update(b).digest('hex');

for(const scenario of ['success','input-drift','watchdog-timeout'] as const)test(`real MT planner child under lease and watchdog: ${scenario}`,async()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'qa-mt-planner-positive-'))), retention=join(root,'fixture-retention.json');
 const sourceScript=readFileSync(join(project,'scripts/qa-reviewed-mt-plan.ts'));
 const files=(dir:string):string[]=>readdirSync(join(project,dir),{withFileTypes:true}).flatMap(e=>e.isDirectory()?files(join(dir,e.name)):e.isFile()?[join(dir,e.name)]:[]).sort();
 const sourceInputs=files('scripts').map(path=>({path,sha256:sha(readFileSync(join(project,path)))}));
 let runDirectory='',passed=false;
 const save=(status:string)=>writeFileSync(retention,JSON.stringify({owner:'qa-reviewed-mt-planner-positive-synthetic.test.ts',purpose:'Test real supervised MT planner with synthetic pins and data',scenario,root,runDirectory,status,source_planner_sha256:sha(sourceScript),source_inputs:sourceInputs,synthetic_inputs:'Deterministic controls and bytes declared in test; no national inputs',dependency_note:'node_modules shared via symlink; not an isolated dependency proof',resources:['scripts','pipeline','data','docs','var/jobs','node_modules symlink'],budget:{required_free_bytes:24*gib,reserve_bytes:20*gib},decision:'retain',review:'Review before cleanup'},null,2));
 save('preparing');
 try{
  cpSync(join(project,'scripts'),join(root,'scripts'),{recursive:true});
  for(const input of sourceInputs)assert.equal(sha(readFileSync(join(root,input.path))),input.sha256,'Script changed during fixture copy');
  cpSync(join(project,'package.json'),join(root,'package.json'));
  symlinkSync(join(project,'node_modules'),join(root,'node_modules'),'dir');
  const wd=join(root,'scripts/qa-command-watchdog.py');let watchdog=readFileSync(wd,'utf8');
  const entry="if __name__ == '__main__':";assert.equal(watchdog.split(entry).length,2);
  watchdog=watchdog.replace(entry,"docker_free = lambda *args: 100 * 1024**3\nhost_receipt_jobs_idle = lambda *args: True\n\n"+entry);writeFileSync(wd,watchdog);
  const write=(path:string,data:Buffer|string)=>{const dest=join(root,path);mkdirSync(dirname(dest),{recursive:true});writeFileSync(dest,data);return sha(data);};
  const part='data/bundles/synthetic/items-00000.jsonl.gz',schema='data/schema/synthetic.json';
  const partBytes=Buffer.from('synthetic shard bytes'),schemaBytes=Buffer.from('{}'),pdfBytes=Buffer.from('synthetic MT document');
  const partHash=write(part,partBytes),schemaHash=write(schema,schemaBytes),pdfHash=write(MT_PDF,pdfBytes);
  const hashMap=new Map<string,string>([[MT_PDF_SHA,pdfHash]]);
  for(const [path,digest] of Object.entries(MT_FIXED))if(path!==MT_BASE&&path!==MT_DELTA&&path!==MT_PDF)hashMap.set(digest,write(path,`synthetic control ${path}\n`));
  const inventory='docs/evidence/source-audit-mt-ei-progressive-20261105/global-reference-inventory-20261105.json';
  const base={id:'ca-update-eca79f490623fc39addc954989d5e83f',format:'curriculos-abertos/sharded-v1',schema_path:schema,schema_sha256:schemaHash,sources:[{id:'mt-drc-ei-primario-2018',uf:'MT',local_path:MT_PDF,sha256:pdfHash}],parts:[{kind:'items',path:part,sha256:partHash,bytes:partBytes.length,decoded_bytes:17}]};
  const baseHash=write(MT_BASE,JSON.stringify(base));hashMap.set(MT_BASE_SHA,baseHash);
  const delta={schema:'mt-ei-page43-additions-draft/2',status:'draft_not_ingestible',base_manifest_sha256:baseHash,pdf_sha256:pdfHash,global_inventory_sha256:hashMap.get(MT_FIXED[inventory]),additions:Array(6).fill({}),national_references:Array(6).fill({})};
  const deltaHash=write(MT_DELTA,JSON.stringify(delta));hashMap.set(MT_FIXED[MT_DELTA],deltaHash);
  mkdirSync(join(root,'pipeline'),{recursive:true});const py='print("synthetic")\n';write('pipeline/synthetic.py',py);
  const pipelineHash=sha(`synthetic.py:${sha(py)}\n`);
  let planner=sourceScript.toString('utf8');for(const [oldHash,newHash] of hashMap){assert.ok(planner.includes(oldHash),`Missing reviewed pin ${oldHash}`);planner=planner.split(oldHash).join(newHash);}writeFileSync(join(root,'scripts/qa-reviewed-mt-plan.ts'),planner);
  if(scenario==='watchdog-timeout'){
   const path=join(root,'scripts/qa-reviewed-mt-plan-child.ts'),source=readFileSync(path,'utf8'),needle=" const plan=reviewedMtInputPlan(root,inputs.reviewed_pipeline_sha256);";
   assert.equal(source.split(needle).length,2);writeFileSync(path,source.replace(needle," await new Promise(r=>setTimeout(r,5000));\n"+needle));
  }
  const {QaExecutor,hostReceiptProjectIdentities}=await import(pathToFileURL(join(root,'scripts/qa-executor.ts')).href);
  const {supervisedReviewedMtInputPlan}=await import(pathToFileURL(join(root,'scripts/qa-reviewed-mt-plan.ts')).href);
  const names=['curriculos-abertos-clean-synthetic-a','curriculos-abertos-clean-synthetic-b'], created='2026-01-01T00:00:00Z';
  const containers=names.flatMap((name,i)=>['db','app'].map((service,j)=>({Id:String(1+2*i+j).repeat(64),Name:`/synthetic-${i}-${service}`,Image:'sha256:'+'e'.repeat(64),Created:created,State:{Running:true,StartedAt:created},Config:{Labels:{'com.docker.compose.project':name,'com.docker.compose.service':service}},Mounts:[],NetworkSettings:{Ports:{}}})));
  const reviewed=hostReceiptProjectIdentities(containers,[]),free=()=>{const s=statfsSync(root);return Number(s.bavail)*Number(s.bsize);};
  const executor=new QaExecutor({root,probes:{inventory:()=>({synthetic:true}),snapshot:()=>({host_free_bytes:free(),docker_free_bytes:100*gib,projects:names.map(name=>({name,containers:containers.filter(c=>c.Config.Labels['com.docker.compose.project']===name).map(c=>c.Id)}))}),containers:()=>containers,hostReceiptVolumes:()=>[],activeJobs:()=>[]}});
  const run=executor.run({kind:'reviewed-mt',purpose:'Synthetic MT planner only',owner:'test',requiresDocker:true,hostReceiptProjects:reviewed},async (qa:QaRun)=>{
   runDirectory=qa.directory;save('running');qa.reserve({stage:'synthetic-planner',required_free_bytes:24*gib,reserve_bytes:20*gib});
   if(scenario==='input-drift')writeFileSync(join(root,part),Buffer.from('changed shard bytes'));
   if(scenario==='watchdog-timeout'){
    const command=qa.commandSync.bind(qa);qa.commandSync=((exe,args,options)=>command(exe,args,{...options,timeout:500})) as typeof qa.commandSync;
   }
   const plan=supervisedReviewedMtInputPlan(qa,pipelineHash);
   assert.equal(plan.source,'mt-drc-ei-primario-2018');assert.ok(plan.files.some((f:{path:string})=>f.path===part));assert.ok(plan.files.some((f:{path:string})=>f.path===MT_PDF));assert.equal(plan.decodedBytes,17);
  });
  if(scenario==='success')await run;else await assert.rejects(run,/QA command failed\/contained/);
  assert.equal(JSON.parse(readFileSync(join(runDirectory,'retention.json'),'utf8')).status,scenario==='success'?'passed':'failed');
  const receipts=readdirSync(runDirectory).filter(name=>/^command-.*\.result\.json$/.test(name));assert.equal(receipts.length,1);
  const proof=JSON.parse(readFileSync(join(runDirectory,receipts[0]),'utf8'));
  assert.equal(proof.reason,scenario==='success'?'command_completed':scenario==='input-drift'?'command_failed':'command_timeout');
  assert.equal(proof.exit_code,scenario==='success'?0:scenario==='input-drift'?1:124);passed=true;
 }finally{
  save(passed?'passed':'failed');assert.ok(existsSync(retention)&&lstatSync(root).isDirectory());
  console.error(`Fixture sintética de planejador MT mantida: ${root}`);
 }
});
