/** Synthetic integration: real RO planner child, executor lease and watchdog.
 * The fixed RO pins in a temporary copy are replaced with pins for tiny synthetic
 * controls; Docker probes are mocked. No real QA, database or national data. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {cpSync,existsSync,lstatSync,mkdirSync,mkdtempSync,readdirSync,readFileSync,realpathSync,statfsSync,symlinkSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {RO_PINS,RO_BASE_SHA,RO_PDF_SHA} from '../scripts/qa-reviewed-ro';
const [RO_BASE]=RO_PINS.base,[RO_ADAPTER]=RO_PINS.adapter,[RO_PATCH]=RO_PINS.patch,[RO_COLLISION]=RO_PINS.collision,[RO_REVIEW]=RO_PINS.review,[RO_PROPOSAL]=RO_PINS.proposal,[RO_PDF]=RO_PINS.pdf;
const RO_FIXED=Object.fromEntries(Object.values(RO_PINS).map(([path,digest])=>[path,digest]));
import type {QaRun} from '../scripts/qa-executor';

const project=realpathSync(process.cwd()), gib=1024**3;
const sha=(b:Buffer|string)=>createHash('sha256').update(b).digest('hex');

for(const scenario of ['success','input-drift','watchdog-timeout'] as const)test(`real RO planner child under lease and watchdog: ${scenario}`,async()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'qa-ro-planner-positive-'))), retention=join(root,'fixture-retention.json');
 const sourceScript=readFileSync(join(project,'scripts/qa-reviewed-ro.ts'));
 const files=(dir:string):string[]=>readdirSync(join(project,dir),{withFileTypes:true}).flatMap(e=>e.isDirectory()?files(join(dir,e.name)):e.isFile()?[join(dir,e.name)]:[]).sort();
 const sourceInputs=files('scripts').map(path=>({path,sha256:sha(readFileSync(join(project,path)))}));
 let runDirectory='',passed=false;
 const save=(status:string)=>writeFileSync(retention,JSON.stringify({owner:'qa-reviewed-ro-planner-positive-synthetic.test.ts',purpose:'Test real supervised RO planner with synthetic pins and data',scenario,root,runDirectory,status,source_planner_sha256:sha(sourceScript),source_inputs:sourceInputs,synthetic_inputs:'Deterministic controls and bytes declared in test; no national inputs',dependency_note:'node_modules shared via symlink; not an isolated dependency proof',resources:['scripts','pipeline','data','docs','var/jobs','node_modules symlink'],budget:{required_free_bytes:24*gib,reserve_bytes:20*gib},decision:'retain',review:'Review before cleanup'},null,2));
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
  const partBytes=Buffer.from('synthetic shard bytes'),schemaBytes=Buffer.from('{}'),pdfBytes=Buffer.from('synthetic RO document');
  const partHash=write(part,partBytes),schemaHash=write(schema,schemaBytes),pdfHash=write(RO_PDF,pdfBytes);
  const hashMap=new Map<string,string>([[RO_PDF_SHA,pdfHash]]);
  const base={id:'ca-update-eca79f490623fc39addc954989d5e83f',format:'curriculos-abertos/sharded-v1',schema_path:schema,schema_sha256:schemaHash,sources:[{id:'ro-rcro-ei',uf:'RO',local_path:RO_PDF,sha256:pdfHash}],parts:[{kind:'items',path:part,sha256:partHash,bytes:partBytes.length,decoded_bytes:17}]};
  const baseHash=write(RO_BASE,JSON.stringify(base));hashMap.set(RO_BASE_SHA,baseHash);
  const pub='ca-update-eca79f490623fc39addc954989d5e83f';
  const controls: Array<[string, unknown]>=[
   [RO_ADAPTER,{source_id:'ro-rcro-ei',artifact_sha256:pdfHash}],
   [RO_PATCH,{source_id:'ro-rcro-ei',artifact_sha256:pdfHash,binding:{publication:pub,manifest_sha256:baseHash}}],
   [RO_COLLISION,{publication:pub,manifest_sha256:baseHash,status:'clear',id_collisions:[]}],
   [RO_REVIEW,{source_sha256:pdfHash,adapter_sha256:'ADAPTER_HASH',code_and_body_clips_exact:true}],
   [RO_PROPOSAL,{kind:'source-only-ordered-proposal-not-receipt',source_id:'ro-rcro-ei',base_manifest_sha256:baseHash,count:774}],
  ];
  let adapterHash='';for(const [path,value] of controls){const encoded=JSON.stringify(value).replace('ADAPTER_HASH',adapterHash);const digest=write(path,encoded);if(path===RO_ADAPTER)adapterHash=digest;hashMap.set(RO_FIXED[path],digest);}
  mkdirSync(join(root,'pipeline'),{recursive:true});const py='print("synthetic")\n';write('pipeline/synthetic.py',py);
  const pipelineHash=sha(`synthetic.py:${sha(py)}\n`);
  let planner=sourceScript.toString('utf8');for(const [oldHash,newHash] of hashMap){assert.ok(planner.includes(oldHash),`Missing reviewed pin ${oldHash}`);planner=planner.split(oldHash).join(newHash);}writeFileSync(join(root,'scripts/qa-reviewed-ro.ts'),planner);
  if(scenario==='watchdog-timeout'){
   const path=join(root,'scripts/qa-reviewed-ro-plan-child.ts'),source=readFileSync(path,'utf8'),needle=" const plan=reviewedRoInputPlan(root,inputs.reviewed_pipeline_sha256);";
   assert.equal(source.split(needle).length,2);writeFileSync(path,source.replace(needle," await new Promise(r=>setTimeout(r,5000));\n"+needle));
  }
  const {QaExecutor,hostReceiptProjectIdentities}=await import(pathToFileURL(join(root,'scripts/qa-executor.ts')).href);
  const {supervisedReviewedRoInputPlan}=await import(pathToFileURL(join(root,'scripts/qa-reviewed-ro-plan.ts')).href);
  const names=['curriculos-abertos-clean-synthetic-a','curriculos-abertos-clean-synthetic-b'], created='2026-01-01T00:00:00Z';
  const containers=names.flatMap((name,i)=>['db','app'].map((service,j)=>({Id:String(1+2*i+j).repeat(64),Name:`/synthetic-${i}-${service}`,Image:'sha256:'+'e'.repeat(64),Created:created,State:{Running:true,StartedAt:created},Config:{Labels:{'com.docker.compose.project':name,'com.docker.compose.service':service}},Mounts:[],NetworkSettings:{Ports:{}}})));
  const reviewed=hostReceiptProjectIdentities(containers,[]),free=()=>{const s=statfsSync(root);return Number(s.bavail)*Number(s.bsize);};
  const executor=new QaExecutor({root,probes:{inventory:()=>({synthetic:true}),snapshot:()=>({host_free_bytes:free(),docker_free_bytes:100*gib,projects:names.map(name=>({name,containers:containers.filter(c=>c.Config.Labels['com.docker.compose.project']===name).map(c=>c.Id)}))}),containers:()=>containers,hostReceiptVolumes:()=>[],activeJobs:()=>[]}});
  const run=executor.run({kind:'reviewed-ro',purpose:'Synthetic RO planner only',owner:'test',requiresDocker:true,hostReceiptProjects:reviewed},async (qa:QaRun)=>{
   runDirectory=qa.directory;save('running');qa.reserve({stage:'synthetic-planner',required_free_bytes:24*gib,reserve_bytes:20*gib});
   if(scenario==='input-drift')writeFileSync(join(root,part),Buffer.from('changed shard bytes'));
   if(scenario==='watchdog-timeout'){
    const command=qa.commandSync.bind(qa);qa.commandSync=((exe,args,options)=>command(exe,args,{...options,timeout:500})) as typeof qa.commandSync;
   }
   const plan=supervisedReviewedRoInputPlan(qa,pipelineHash);
   assert.equal(plan.source,'ro-rcro-ei');assert.ok(plan.files.some((f:{path:string})=>f.path===part));assert.ok(plan.files.some((f:{path:string})=>f.path===RO_PDF));assert.equal(plan.decodedBytes,17);
  });
  if(scenario==='success')await run;else await assert.rejects(run,/QA command failed\/contained/);
  assert.equal(JSON.parse(readFileSync(join(runDirectory,'retention.json'),'utf8')).status,scenario==='success'?'passed':'failed');
  const receipts=readdirSync(runDirectory).filter(name=>/^command-.*\.result\.json$/.test(name));assert.equal(receipts.length,1);
  const proof=JSON.parse(readFileSync(join(runDirectory,receipts[0]),'utf8'));
  assert.equal(proof.reason,scenario==='success'?'command_completed':scenario==='input-drift'?'command_failed':'command_timeout');
  assert.equal(proof.exit_code,scenario==='success'?0:scenario==='input-drift'?1:124);passed=true;
 }finally{
  save(passed?'passed':'failed');assert.ok(existsSync(retention)&&lstatSync(root).isDirectory());
  console.error(`Fixture sintética de planejador RO mantida: ${root}`);
 }
});
