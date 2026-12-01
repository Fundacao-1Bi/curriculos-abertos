/**
 * Exercise the orchestration sequence in a disposable synthetic workspace.
 * This test evaluates an in-memory copy with Docker probing changed, and replaces
 * the reviewed TO plan and ECA producer with explicit synthetic adapters.
 * QaExecutor, watchdog, input copying, claim, writer and validation are real.
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {chmodSync,lstatSync,mkdtempSync,mkdirSync,readdirSync,readFileSync,realpathSync,statfsSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
import ts from 'typescript';
import {QaExecutor,type QaRun} from '../scripts/qa-executor';
import * as executorModule from '../scripts/qa-executor';
import * as sourceReceipt from '../scripts/qa-source-receipt';
import {materializeReviewedInputs,type ReviewedCopy} from '../scripts/qa-reviewed-to-materialize';

const project=fileURLToPath(new URL('..',import.meta.url));
const nodeRequire=createRequire(import.meta.url);
const hash=(s:Buffer|string)=>createHash('sha256').update(s).digest('hex');
const gib=1024**3;

test('reviewed TO orchestration sequence runs under one real lease with synthetic inputs',async()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'reviewed-to-sequence-fixture-')));
 let runDirectory='';let passed=false;
 try{
  const put=(name:string,data:Buffer|string)=>{const path=join(root,name);mkdirSync(dirname(path),{recursive:true});writeFileSync(path,data);};
  const pipelineNames=readdirSync(join(project,'pipeline')).filter(n=>n.endsWith('.py')).sort();
  for(const name of pipelineNames)put(`pipeline/${name}`,readFileSync(join(project,'pipeline',name)));
  const driver=readFileSync(join(project,'tests/fixtures/reviewed_to_executor_fixture.py'),'utf8');
  // The synthetic workspace uses the project venv wrapper; it is not a real
  // workspace venv. Runtime identity is exercised separately against the
  // actual interpreter, rather than misrepresenting this fixture's identity.
  put('pipeline/reviewed_to_runtime_identity.py',
   'import json\ndef capture(parent): return {"distribution_manifests_sha256":"fixture","purelib":"/tmp","platlib":"/tmp"}\nif __name__ == "__main__": print(json.dumps(capture(None),sort_keys=True,separators=(",",":")))\n');
  const originalPrint="print(json.dumps({'publication':result['publication'],'fixture':True}))";
  assert.equal(driver.split(originalPrint).length,2,'Fixture driver changed; review instrumentation');
  put('pipeline/qa_reviewed_to_entry.py',driver.replace(originalPrint,'print(json.dumps(result,ensure_ascii=False))'));
  const content:Record<string,string|Buffer>={
   'source.pdf':'fixture PDF','review.json':'fixture review','delta.json':'fixture delta','evidence.json':'fixture evidence',
   'data/bundles/input.json':'synthetic input needed to create the receipt parent directory',
   'data/schema/1.1.0.json':readFileSync(join(project,'data/schema/1.1.0.json')),
  };
  content['base.json']=JSON.stringify({sources:[{id:'to-dct-ei',local_path:'source.pdf',sha256:hash('fixture PDF')}]});
  content['drafts.json']=JSON.stringify({samples:[{position_attestation:{review:{path:'review.json',sha256:hash('fixture review')}}}]});
  const pins:Record<string,[string,string]>={};
  for(const [key,path] of Object.entries({base:'base.json',delta:'delta.json',evidence:'evidence.json',drafts:'drafts.json'}))pins[key]=[path,hash(content[path])];
  content['fixture-pins.json']=JSON.stringify(pins);
  for(const [name,data] of Object.entries(content))put(name,data);
  mkdirSync(join(root,'var/venv-pipeline/bin'),{recursive:true});
  const python=join(project,'var/venv-pipeline/bin/python');assert.ok(!python.includes("'"));
  const wrapper=join(root,'var/venv-pipeline/bin/python');
  writeFileSync(wrapper,`#!/bin/sh\nexec '${python}' "$@"\n`);chmodSync(wrapper,0o700);
  const names=[...pipelineNames.map(n=>`pipeline/${n}`),...Object.keys(content)].sort();
  const files:ReviewedCopy[]=names.map(path=>{const bytes=readFileSync(join(root,path));return {path,bytes:bytes.length,sha256:hash(bytes)};});
  const pipelineHash=hash(pipelineNames.map(name=>`${name}:${hash(readFileSync(join(root,'pipeline',name)))}\n`).join(''));
  const plan={files,estimatedGrowthBytes:4*gib};
  const syntheticPlan=(qa:QaRun,createdAt:string,reviewedHash:string)=>{
   assert.equal(reviewedHash,pipelineHash);runDirectory=qa.directory;
   const inputs:Record<string,string|boolean>={reviewed_to_request:'to-ei-reviewed-v1',receipt_child_workspace:true,
    reviewed_to_created_at:createdAt,reviewed_to_pipeline_sha256:pipelineHash,
    reviewed_to_proof_pins:JSON.stringify([['review.json',hash('fixture review')],['source.pdf',hash('fixture PDF')]])};
   for(const [key,[path,digest]] of Object.entries(pins)){inputs[`reviewed_to_${key}_path`]=path;inputs[`reviewed_to_${key}_sha256`]=digest;}
   qa.setInputs(inputs);
   qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
  };
  let source=readFileSync(join(project,'scripts/qa-reviewed-to-run.ts'),'utf8');
  assert.ok(source.indexOf("qa.setInputs({reviewed_to_runtime_identity:JSON.stringify(runtime)})")<source.indexOf('planReviewedTo(qa,new Date()'),
   'A failed runtime helper must precede registration of a receipt journal');
  const replacements:[string,string][]=[
   ['requiresDocker:true,hostReceiptProjects:options.hostReceiptProjects,inputs:', 'requiresDocker:false,inputs:'],
  ];
  for(const [before,after] of replacements){assert.equal(source.split(before).length,2,'Production instrumentation target changed');source=source.replace(before,after);}
  const code=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
  const exports:Record<string,unknown>={};const fixtureModule={exports};
  const fixtureRequire=(id:string)=>{
   if(id==='./qa-executor')return executorModule;
   if(id==='./qa-source-receipt')return sourceReceipt;
   if(id==='./qa-reviewed-to')return {planReviewedTo:syntheticPlan};
   if(id==='./qa-reviewed-to-materialize')return {
    reviewedToInputPlan:()=>plan,
    materializeReviewedTo:(qa:QaRun,child:string)=>({...materializeReviewedInputs(qa,child,files,plan.estimatedGrowthBytes),estimated_growth_bytes:plan.estimatedGrowthBytes}),
   };
   return nodeRequire(id);
  };
  new Function('require','module','exports',code)(fixtureRequire,fixtureModule,exports);
  const run=fixtureModule.exports.runReviewedTo as (options:unknown,executor:QaExecutor)=>Promise<{runId:string;publication:string}>;
  const free=()=>{const d=statfsSync(root);return Number(d.bavail)*Number(d.bsize);};
  const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
  const result=await run({reviewedPipelineSha256:pipelineHash,growthBytes:4*gib,owner:'sequence fixture'},executor);
  const ledger=JSON.parse(readFileSync(join(runDirectory,'retention.json'),'utf8'));
  const report=JSON.parse(readFileSync(join(runDirectory,'reviewed-to-result.json'),'utf8'));
  assert.equal(ledger.status,'passed');assert.equal(result.runId,ledger.id);assert.equal(result.publication,report.publication);
  assert.ok(ledger.resources.some((r:{kind:string;status:string})=>r.kind==='reviewed-input-file'&&r.status==='retained'));
  assert.ok(ledger.resources.some((r:{kind:string;status:string})=>r.kind==='receipt-intent-output'&&r.status==='retained'));
  assert.equal(readdirSync(join(runDirectory,'receipt-workspace','pipeline')).includes('__pycache__'),false,
   'The worker must not create unregistered Python bytecode');
  passed=true;
 }finally{
  const size=(path:string):number=>{const item=lstatSync(path);return item.isDirectory()&&!item.isSymbolicLink()?readdirSync(path).reduce((sum,name)=>sum+size(join(path,name)),0):item.size;};
  writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-to-sequence.test.ts',purpose:'Synthetic orchestration sequence',root,runDirectory,bytes_before_record:size(root),status:passed?'passed':'failed',decision:'retain',review:'Review ledger and resources before any cleanup'},null,2));
  console.error(`Fixture de sequência mantida: ${root}`);
 }
});
