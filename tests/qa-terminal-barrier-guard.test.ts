import test from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {mkdtempSync,realpathSync,mkdirSync,writeFileSync,readFileSync,unlinkSync,symlinkSync,existsSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {QaExecutor,processIdentity} from '../scripts/qa-executor';

const GiB=1024**3;
function fixture(resources:unknown[],scope?:string){
 const root=realpathSync(mkdtempSync(join(tmpdir(),'qa-terminal-barrier-guard-')));
 // Synthetic fixtures are retained for review; never delete another run's data.
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-terminal-barrier-guard-test',purpose:'Synthetic terminal-ledger admission checks',decision:'retain for review',resources:['var/jobs']}));
 const id=`qa-tests-${randomUUID()}`,dir=join(root,'var/jobs',id);mkdirSync(dir,{recursive:true});
 const ledger={schema:'curriculos/qa-run-v1',id,root,status:'retained',kind:'tests',process:processIdentity(process.pid),inputs:scope?{qa_fixture_scope:scope}:{},resources,children:[]};
 const path=join(dir,'retention.json');writeFileSync(path,JSON.stringify(ledger));
 const qa=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:100*GiB,docker_free_bytes:100*GiB,projects:[]})}});
 return {root,path,ledger,qa};
}
const options={kind:'unit',purpose:'Synthetic terminal barrier validation',requiresDocker:false};

test('terminal ledger cannot hide an unresolved quiescence barrier',async()=>{
 const f=fixture([{kind:'qa-runtime-quiescence',id:'barrier',owned:true,disposition:'retain',status:'planned'}]);
 console.error(`Fixture terminal mantida: ${f.root}`);let invoked=false;
 await assert.rejects(()=>f.qa.run(options,()=>{invoked=true;}),/Unreconciled QA runs/);
 assert.equal(invoked,false);assert.deepEqual(JSON.parse(readFileSync(f.path,'utf8')),f.ledger);
});

test('failed ledger cannot hide an unproven barrier release behind cleaned status',async()=>{
 const f=fixture([{kind:'qa-runtime-quiescence',id:'barrier',owned:true,disposition:'retain',status:'cleaned'}]);
 console.error(`Fixture terminal mantida: ${f.root}`);
 const ledger={...f.ledger,status:'failed'};writeFileSync(f.path,JSON.stringify(ledger));
 const pending=(f.qa as unknown as {pendingRuns():string[]}).pendingRuns();
 assert.ok(pending.includes(ledger.id),'A cleaned marker does not prove a quiescence barrier was released');
 let invoked=false;
 await assert.rejects(()=>f.qa.run(options,()=>{invoked=true;}),/Unreconciled QA runs/);
 assert.equal(invoked,false,'A failed barrier must block the worker before it starts');
 assert.deepEqual(JSON.parse(readFileSync(f.path,'utf8')),ledger);
 // Admission failures that never registered resources still close normally.
 const empty={...ledger,resources:[]};writeFileSync(f.path,JSON.stringify(empty));
 assert.ok(!(f.qa as unknown as {pendingRuns():string[]}).pendingRuns().includes(ledger.id));
});

test('failed ledger with cleaned but malformed resource or inputs cannot establish closure',async()=>{
 const f=fixture([]);console.error(`Fixture terminal mantida: ${f.root}`);
 const valid={kind:'process',id:'command-example',owned:true,disposition:'disposable',status:'cleaned'};
 for(const patch of [
  {resources:[{status:'cleaned'}]},
  {resources:[{...valid,owned:'true'}]},
  {resources:[],inputs:null},
  {resources:[],inputs:{qa_fixture_scope:'unknown'}},
 ]){
  const ledger={...f.ledger,status:'failed',...patch};writeFileSync(f.path,JSON.stringify(ledger));
  let invoked=false;
  await assert.rejects(()=>f.qa.run(options,()=>{invoked=true;}),/Unreconciled QA runs/);
  assert.equal(invoked,false);assert.deepEqual(JSON.parse(readFileSync(f.path,'utf8')),ledger);
 }
 const closed={...f.ledger,status:'failed',resources:[valid]};writeFileSync(f.path,JSON.stringify(closed));
 assert.ok(!(f.qa as unknown as {pendingRuns():string[]}).pendingRuns().includes(closed.id));
});

test('terminal fixture cannot hide owned container or volume not closed',async()=>{
 const f=fixture([{kind:'qa-runtime-quiescence',id:'barrier',owned:true,disposition:'retain',status:'retained',metadata:{released:true}},{kind:'volume',id:'v',owned:true,disposition:'retain',status:'retained'}],'job-barrier-fixture');
 console.error(`Fixture terminal mantida: ${f.root}`);let invoked=false;
 await assert.rejects(()=>f.qa.run(options,()=>{invoked=true;}),/Unreconciled QA runs/);
 assert.equal(invoked,false);assert.deepEqual(JSON.parse(readFileSync(f.path,'utf8')),f.ledger);
});

test('terminal fixture with proven barrier release and closed resources is accepted',async()=>{
 const f=fixture([{kind:'qa-runtime-quiescence',id:'barrier',owned:true,disposition:'retain',status:'retained',metadata:{released:true}},{kind:'volume',id:'v',owned:true,disposition:'disposable',status:'cleaned'}],'job-barrier-fixture');
 console.error(`Fixture terminal mantida: ${f.root}`);let invoked=false;
 await f.qa.run(options,()=>{invoked=true;});assert.equal(invoked,true);
 assert.deepEqual(JSON.parse(readFileSync(f.path,'utf8')),f.ledger);
});

test('fixture markers and missing inputs cannot hide an unclosed fixture',async()=>{
 const f=fixture([{kind:'volume',id:'fixture-volume',owned:true,disposition:'retain',status:'retained',metadata:{fixture:true}}]);
 console.error(`Fixture terminal mantida: ${f.root}`);let invoked=false;
 await assert.rejects(()=>f.qa.run(options,()=>{invoked=true;}),/Unreconciled QA runs/);
 assert.equal(invoked,false);
 const missing={...f.ledger,resources:[],inputs:undefined};writeFileSync(f.path,JSON.stringify(missing));
 await assert.rejects(()=>f.qa.run(options,()=>{invoked=true;}),/Unreconciled QA runs/);
 assert.equal(invoked,false);
 const stripped={...f.ledger,resources:[{kind:'volume',id:'ca-tests-data-012345abcdef',owned:true,disposition:'retain',status:'retained'}],inputs:{}};writeFileSync(f.path,JSON.stringify(stripped));
 await assert.rejects(()=>f.qa.run(options,()=>{invoked=true;}),/Unreconciled QA runs/);
 const invalidScope={...f.ledger,resources:[],inputs:{qa_fixture_scope:'unrecognized'}};writeFileSync(f.path,JSON.stringify(invalidScope));
 await assert.rejects(()=>f.qa.run(options,()=>{invoked=true;}),/Unreconciled QA runs/);
 assert.equal(invoked,false);
});

test('admission refuses symlink and FIFO ledgers without following or blocking',async()=>{
 const f=fixture([]);console.error(`Fixture terminal mantida: ${f.root}`);
 unlinkSync(f.path);symlinkSync(join(f.root,'fixture-retention.json'),f.path);
 await assert.rejects(()=>f.qa.run(options,()=>{}),/Symlink|ELOOP/);
 unlinkSync(f.path);execFileSync('mkfifo',[f.path]);
 await assert.rejects(()=>f.qa.run(options,()=>{}),/Invalid QA admission ledger/);
});

test('reconciliation refuses unclosed marked or named fixture even when scope is missing',()=>{
 const f=fixture([]);console.error(`Fixture terminal mantida: ${f.root}`);
 const self=processIdentity(process.pid)!;
 const dead={...self,pid:2147483646};
 const qa=new QaExecutor({root:f.root,probes:{processIdentity:pid=>pid===process.pid?self:null}});
 for(const resource of [
  {kind:'volume',id:'some-volume',owned:true,disposition:'retain',status:'retained',metadata:{fixture:true}},
  {kind:'container',id:'ca-tests-012345abcdef',owned:true,disposition:'retain',status:'planned'},
 ]){
  const ledger={...f.ledger,status:'failed',process:dead,resources:[resource],inputs:{}};
  const before=JSON.stringify(ledger);writeFileSync(f.path,before);
  assert.throws(()=>qa.reconcile({runId:ledger.id,decision:'retain',reason:'Keep the fixture evidence for explicit review'}),/fixture resources require explicit adjudication/);
  assert.equal(readFileSync(f.path,'utf8'),before);
  assert.equal(existsSync(join(f.root,'var/jobs',ledger.id,'reconciliation.lock.json')),false);
 }
});
