/** Protocol test with synthetic data; production TO pins are never bypassed by a CLI. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtemp,mkdir,realpath,readFile,writeFile,readdir,copyFile,cp,lstat} from 'node:fs/promises';
import {constants,statfsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {QaExecutor} from '../scripts/qa-executor';
import {createReceiptWorkspace} from '../scripts/qa-source-receipt';

const here=fileURLToPath(new URL('..',import.meta.url));
const hash=(v:Buffer|string)=>createHash('sha256').update(v).digest('hex');

test('reviewed producer protocol executes under the real executor with an explicitly synthetic payload',async()=>{
 const parent=await realpath(await mkdtemp(join(tmpdir(),'reviewed-to-fixture-')));
 let runDirectory='';
 let passed=false;
 try{
  // Parent code inventory exists only for import-isolation checks.
  await mkdir(join(parent,'pipeline'),{recursive:true});
  const filenames=(await readdir(join(here,'pipeline'))).filter(n=>n.endsWith('.py')).sort();
  for(const name of filenames)await copyFile(join(here,'pipeline',name),join(parent,'pipeline',name));
  const free=()=>{const s=statfsSync(parent);return Number(s.bavail)*Number(s.bsize);};
  const executor=new QaExecutor({root:parent,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
  await executor.run({kind:'reviewed-to-fixture',purpose:'Synthetic reviewed producer integration',requiresDocker:false},async qa=>{
   runDirectory=qa.directory;
   // The fixture is tiny but exercises the production reserve threshold.
   qa.reserve({required_free_bytes:24*1024**3,reserve_bytes:20*1024**3});
   // The worker binds the interpreter and installed packages to this workspace.
   const venv=join(parent,'var/venv-pipeline');
   const runtimeTree=qa.registerResource({kind:'fixture-python-runtime',id:'venv-pipeline',path:venv,owned:true,disposition:'retain'});
   await cp(await realpath(join(here,'var/venv-pipeline')),venv,{
    recursive:true,verbatimSymlinks:true,mode:constants.COPYFILE_FICLONE,
   });
   qa.markResource(runtimeTree,'retained');
   const python=join(venv,'bin/python');
   const child=createReceiptWorkspace(qa).path;
   const tree=qa.registerResource({kind:'fixture-input-tree',id:'pipeline-fixture',path:join(child,'pipeline'),owned:true,disposition:'retain'});
   await mkdir(join(child,'pipeline'));
   for(const name of filenames)await copyFile(join(parent,'pipeline',name),join(child,'pipeline',name));
   await copyFile(join(here,'tests/fixtures/reviewed_to_executor_fixture.py'),join(child,'pipeline/fixture_driver.py'));
   qa.markResource(tree,'retained',{files:filenames.length+1});
   await mkdir(join(child,'data/schema'),{recursive:true});await mkdir(join(child,'data/bundles'),{recursive:true});
   const contents:Record<string,string|Buffer>={
    'source.pdf':'fixture PDF','review.json':'fixture review','delta.json':'fixture delta','evidence.json':'fixture evidence',
    'data/schema/1.1.0.json':await readFile(join(here,'data/schema/1.1.0.json')),
   };
   contents['base.json']=JSON.stringify({sources:[{id:'to-dct-ei',local_path:'source.pdf',sha256:hash('fixture PDF')}]});
   contents['drafts.json']=JSON.stringify({samples:[{position_attestation:{review:{path:'review.json',sha256:hash('fixture review')}}}]});
   const pins:Record<string,[string,string]>={};
   for(const [key,path] of Object.entries({base:'base.json',delta:'delta.json',evidence:'evidence.json',drafts:'drafts.json'}))pins[key]=[path,hash(contents[path])];
   contents['fixture-pins.json']=JSON.stringify(pins);
   for(const [name,data] of Object.entries(contents)){
    const path=join(child,name),id='input-'+name.replaceAll('/','-');
    const resource=qa.registerResource({kind:'fixture-input-file',id,path,owned:true,disposition:'retain'});
    await writeFile(path,data);qa.markResource(resource,'retained',{sha256:hash(data)});
   }
   const pipelineFiles=(await readdir(join(child,'pipeline'))).filter(n=>n.endsWith('.py')).sort();
   const lines=await Promise.all(pipelineFiles.map(async name=>`${name}:${hash(await readFile(join(child,'pipeline',name)))}\n`));
   const inputs:Record<string,string|boolean>={reviewed_to_request:'to-ei-reviewed-v1',receipt_child_workspace:true,
     reviewed_to_created_at:'2026-11-05T00:00:00.000Z',reviewed_to_pipeline_sha256:hash(lines.join('')),
     reviewed_to_proof_pins:JSON.stringify([['review.json',hash('fixture review')],['source.pdf',hash('fixture PDF')]])};
   for(const [key,[path,digest]] of Object.entries(pins)){inputs[`reviewed_to_${key}_path`]=path;inputs[`reviewed_to_${key}_sha256`]=digest;}
   const env={...qa.childEnvironment(),PYTHONPATH:'',PYTHONNOUSERSITE:'1',PYTHONHOME:''};
   const identity=qa.commandSync(python,['-B',join(child,'pipeline/reviewed_to_runtime_identity.py'),parent],{env,timeout:30000});
   assert.equal(typeof identity,'string');
   const runtime=JSON.parse(identity as string);
   assert.equal(runtime.venv,venv);
   assert.ok(runtime.distribution_count>0);
   assert.match(runtime.distribution_manifests_sha256,/^[a-f0-9]{64}$/);
   qa.setInputs({...inputs,reviewed_to_runtime_identity:JSON.stringify(runtime)});
   qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
   qa.commandSync(python,['-B',join(child,'pipeline/fixture_driver.py')],{env,timeout:30000});
  });
  const record=JSON.parse(await readFile(join(runDirectory,'retention.json'),'utf8'));
  const intent=JSON.parse(await readFile(join(runDirectory,'receipt-intent.json'),'utf8'));
  assert.equal(record.status,'passed');assert.equal(intent.schema,'curriculos/receipt-intent-v4');
  assert.ok(record.resources.some((r:{kind:string;path?:string})=>r.kind==='receipt-intent-output'&&r.path?.includes('/receipt-workspace/data/bundles/')));
  passed=true;
 }finally{
  // The QA resources were registered as retain. Keep the complete fixture and
  // ledger after both success and failure until an explicit later review.
  async function size(path:string):Promise<number>{
   const s=await lstat(path);if(!s.isDirectory()||s.isSymbolicLink())return s.size;
   return (await Promise.all((await readdir(path)).map(name=>size(join(path,name))))).reduce((a,b)=>a+b,0);
  }
  const bytes=await size(parent);
  await writeFile(join(parent,'fixture-retention.json'),JSON.stringify({status:passed?'passed':'failed',owner:'qa-reviewed-to.test.ts',purpose:'Synthetic reviewed TO executor fixture',path:parent,run_directory:runDirectory,bytes_before_record:bytes,decision:'retain',review:'Review fixture and ledger before any later cleanup'},null,2));
  console.error(`Fixture mantida para revisão: ${parent} (${bytes} bytes)`);
 }
});
