/** Synthetic fixture: real watchdog, MT worker, claim and guarded writer.
 * MT source authentication and payload preparation are intentionally replaced;
 * host-only admission and real MT data are not exercised by this test.
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFileSync,lstatSync,mkdirSync,mkdtempSync,readdirSync,readFileSync,realpathSync,statfsSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {QaExecutor} from '../scripts/qa-executor';
import {createReceiptWorkspace} from '../scripts/qa-source-receipt';

const project=fileURLToPath(new URL('..',import.meta.url));
const python=join(project,'var/venv-pipeline/bin/python');
const gib=1024**3;

test('MT worker uses watchdog, claim and writer for a synthetic scoped receipt',async()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'reviewed-mt-protocol-fixture-')));
 const retention=join(root,'fixture-retention.json');let runDirectory='';let passed=false;
 const digest=(bytes:Buffer|string)=>createHash('sha256').update(bytes).digest('hex');
 const names=readdirSync(join(project,'pipeline')).filter(n=>n.endsWith('.py')).sort();
 const pipelineInputs=names.map(name=>({name,sha256:digest(readFileSync(join(project,'pipeline',name)))}));
 const inputs={pipeline:pipelineInputs,driver_sha256:digest(readFileSync(join(project,'tests/fixtures/reviewed_mt_executor_fixture.py'))),schema_sha256:digest(readFileSync(join(project,'data/schema/1.1.0.json')))};
 const save=(status:string,bytes?:number)=>writeFileSync(retention,JSON.stringify({owner:'qa-reviewed-mt-protocol-synthetic.test.ts',purpose:'Synthetic MT worker claim and watchdog protocol',root,runDirectory,status,inputs,resources:['pipeline','var/jobs'],budget:{required_free_bytes:24*gib,reserve_bytes:20*gib},bytes_before_record:bytes,decision:'retain',review:'Review ledger and resources before any cleanup'},null,2));
 // Register ownership and purpose before allocating the fixture tree.
 save('preparing');
 try{
  const initial=JSON.parse(readFileSync(retention,'utf8'));
  assert.equal(initial.status,'preparing');assert.equal(initial.budget.reserve_bytes,20*gib);
  assert.equal(initial.inputs.driver_sha256,inputs.driver_sha256);assert.equal(initial.inputs.schema_sha256,inputs.schema_sha256);
  assert.deepEqual(initial.inputs.pipeline,inputs.pipeline);
  mkdirSync(join(root,'pipeline'),{recursive:true});
  for(const input of pipelineInputs){copyFileSync(join(project,'pipeline',input.name),join(root,'pipeline',input.name));assert.equal(digest(readFileSync(join(root,'pipeline',input.name))),input.sha256,'Fixture input changed during copy');}
  const free=()=>{const s=statfsSync(root);return Number(s.bavail)*Number(s.bsize);};
  const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
  await executor.run({kind:'reviewed-mt-fixture',purpose:'Synthetic MT claim protocol',requiresDocker:false},async qa=>{
   runDirectory=qa.directory;save('running');
   qa.reserve({required_free_bytes:24*gib,reserve_bytes:20*gib,stage:'synthetic-mt-protocol'});
   const child=createReceiptWorkspace(qa).path;
   const tree=qa.registerResource({kind:'fixture-input-tree',id:'pipeline-fixture',path:join(child,'pipeline'),owned:true,disposition:'retain'});
   mkdirSync(join(child,'pipeline'));
   for(const name of names)copyFileSync(join(root,'pipeline',name),join(child,'pipeline',name));
   copyFileSync(join(project,'tests/fixtures/reviewed_mt_executor_fixture.py'),join(child,'pipeline/fixture_driver.py'));
   assert.equal(digest(readFileSync(join(child,'pipeline/fixture_driver.py'))),inputs.driver_sha256,'Fixture driver changed during copy');
   qa.markResource(tree,'retained',{files:names.length+1});
   const schemaPath=join(child,'data/schema/1.1.0.json');
   const schema=qa.registerResource({kind:'fixture-input-file',id:'schema',path:schemaPath,owned:true,disposition:'retain'});
   mkdirSync(join(child,'data/schema'),{recursive:true});mkdirSync(join(child,'data/bundles'),{recursive:true});
   copyFileSync(join(project,'data/schema/1.1.0.json'),schemaPath);assert.equal(digest(readFileSync(schemaPath)),inputs.schema_sha256,'Fixture schema changed during copy');qa.markResource(schema,'retained');
   qa.setInputs({receipt_child_workspace:true,synthetic_fixture:true});
   qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
   const result=JSON.parse(String(qa.commandSync(python,['-B',join(child,'pipeline/fixture_driver.py')],{env:qa.childEnvironment(),timeout:30000})));
   assert.equal(result.validation.status,'verified_integrity');
   assert.match(result.manifest_sha256,/^[a-f0-9]{64}$/);
   assert.equal(result.preservation.status,'not_yet_proven_in_successor');
  });
  const ledger=JSON.parse(readFileSync(join(runDirectory,'retention.json'),'utf8'));
  const intent=JSON.parse(readFileSync(join(runDirectory,'receipt-intent.json'),'utf8'));
  assert.equal(ledger.status,'passed');assert.equal(intent.schema,'curriculos/receipt-intent-v4');
  assert.ok(ledger.resources.some((r:{kind:string;path?:string})=>r.kind==='receipt-intent-output'&&r.path?.includes('/receipt-workspace/data/bundles/')));
  passed=true;
 }finally{
  const size=(path:string):number=>{const item=lstatSync(path);return item.isDirectory()&&!item.isSymbolicLink()?readdirSync(path).reduce((sum,name)=>sum+size(join(path,name)),0):item.size;};
  save(passed?'passed':'failed',size(root));
  console.error(`Fixture sintética MT mantida: ${root}`);
 }
});
