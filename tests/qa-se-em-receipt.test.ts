import test from 'node:test';
import assert from 'node:assert/strict';
import {isSeEmReceiptCommand} from '../scripts/qa-executor';
import {seEmReceiptEnvironment} from '../scripts/qa-se-em-receipt-run';

test('SE receipt permits only the exact reviewed filesystem worker',()=>{
 const root='/workspace';
 const python='/workspace/var/venv-pipeline/bin/python',args=['-B','/workspace/pipeline/qa_se_em_delta_worker.py'];
 assert.equal(isSeEmReceiptCommand(root,python,args),true);
 for(const [bin,argv] of [['python3',args],[python,[...args,'--other']],[python,['-B','/workspace/pipeline/ingest.py']],[python,['-c','pass']]] as [string,string[]][])assert.equal(isSeEmReceiptCommand(root,bin,argv),false);
});
test('SE worker startup drops inherited credentials and startup hooks',()=>{
 const env=seEmReceiptEnvironment({QA_EXECUTOR_RUN_ID:'id',QA_EXECUTOR_TOKEN:'token',QA_EXECUTOR_ROOT:'/workspace',QA_EXECUTOR_PARENT_PID:'12',AWS_SECRET_ACCESS_KEY:'secret',NODE_OPTIONS:'--require hook',PYTHONPATH:'evil',PATH:'/bad'},'/user');
 assert.equal(env.QA_EXECUTOR_TOKEN,'token');assert.equal(env.HOME,'/user');
 assert.equal(env.AWS_SECRET_ACCESS_KEY,undefined);assert.equal(env.NODE_OPTIONS,undefined);assert.equal(env.PYTHONPATH,'');assert.notEqual(env.PATH,'/bad');
 assert.throws(()=>seEmReceiptEnvironment({},'/user'));
});

import {assertSeDeferredFixtureObservation,QaExecutor,assertSeReceiptResource} from '../scripts/qa-executor';
import {createHash} from 'node:crypto';
const sha=(bytes:Buffer)=>createHash('sha256').update(bytes).digest('hex');
function observation(){
 const record={schema:'curriculos/qa-run-v1',id:'qa-tests-fixture',root:'/workspace',kind:'tests',status:'failed',
  inputs:{qa_fixture_scope:'job-barrier-fixture'},process:{pid:12,start:'old',host:'host'},children:[],
  resources:[{kind:'qa-runtime-quiescence',status:'planned'}]};
 const bytes=Buffer.from(JSON.stringify(record));
 return {record,bytes,pin:{id:record.id,sha256:sha(bytes)}};
}
test('SE observation preserves the unresolved fixture and rejects drift/live identities',()=>{
 const {record,bytes,pin}=observation();
 const result=assertSeDeferredFixtureObservation('/workspace',pin,bytes,()=>null,'host');
 assert.deepEqual(result,record);assert.equal(result.resources[0].status,'planned');
 assert.throws(()=>assertSeDeferredFixtureObservation('/workspace',pin,Buffer.from(bytes.toString()+' '),()=>null,'host'),/changed/);
 assert.throws(()=>assertSeDeferredFixtureObservation('/workspace',pin,bytes,()=>record.process,'host'),/live/);
 assert.throws(()=>assertSeDeferredFixtureObservation('/workspace',pin,bytes,()=>null,'other-host'),/another host/);
 assert.throws(()=>assertSeDeferredFixtureObservation('/other',pin,bytes,()=>null,'host'));
});
test('SE observation rejects live recorded children even when the old owner is dead',()=>{
 const {record}=observation();const child={pid:14,start:'child',host:'host'};
 const bytes=Buffer.from(JSON.stringify({...record,children:[child]}));
 assert.throws(()=>assertSeDeferredFixtureObservation('/workspace',{id:record.id,sha256:sha(bytes)},bytes,pid=>pid===14?child:null,'host'),/child is live/);
});
test('generic QA cannot acquire the private SE authority or a callback escape',async()=>{
 const executor=new QaExecutor();let invoked=false;
 await assert.rejects(()=>executor.run({kind:'se-source-receipt',purpose:'untrusted callback',requiresDocker:false},()=>{invoked=true;}),/fixed filesystem scope/);
 assert.equal(invoked,false);
});

test('SE receipt cannot claim Docker/database or arbitrary filesystem resources',()=>{
 assertSeReceiptResource({kind:'process',id:'worker',owned:true,disposition:'disposable'});
 assertSeReceiptResource({kind:'receipt-journal',id:'journal',owned:true,disposition:'retain',path:'/own/run/journal'});
 for(const kind of ['compose-project','container','volume','database','file','directory'])assert.throws(()=>assertSeReceiptResource({kind,id:'outside',owned:true,disposition:'retain'}));
 assert.throws(()=>assertSeReceiptResource({kind:'process',id:'other',owned:false,disposition:'disposable'}));
});

import {mkdtemp,mkdir,readFile,writeFile,rm,realpath,copyFile,symlink} from 'node:fs/promises';
import {statfsSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
test('SE fixed worker plus exact completion verifier closes a real one-item receipt through watchdog',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'se-receipt-finish-')));
 const project=fileURLToPath(new URL('..',import.meta.url));
 try{
  await mkdir(join(root,'data/bundles'),{recursive:true});await mkdir(join(root,'data/schema'),{recursive:true});
  await mkdir(join(root,'pipeline'),{recursive:true});await mkdir(join(root,'var'),{recursive:true});
  await copyFile(join(project,'data/schema/1.1.0.json'),join(root,'data/schema/1.1.0.json'));
  await symlink(join(project,'var/venv-pipeline'),join(root,'var/venv-pipeline'),'dir');
  const worker=(await readFile(join(project,'tests/fixtures/guarded_receipt_worker.py'),'utf8')).replace('PROJECT=Path(__file__).resolve().parents[2]',`PROJECT=Path(${JSON.stringify(project)})`);
  await writeFile(join(root,'pipeline/qa_se_em_delta_worker.py'),worker);
  const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>{const stat=statfsSync(root);return{host_free_bytes:stat.bavail*stat.bsize,projects:[]};}}});
  // Substitute only the preparation callback with a one-item fixture. The
  // private admission, actual QaRun, fixed executable, watchdog, ReceiptClaim,
  // serializer, completion command allowlist and verifier all run unchanged.
  const original=executor.run.bind(executor);let directory='';
  executor.run=(options)=>original(options,async qa=>{
   directory=qa.directory;qa.reserve({required_free_bytes:32*1024**2,reserve_bytes:16*1024**2});
   qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
   qa.commandSync(join(root,'var/venv-pipeline/bin/python'),['-B',join(root,'pipeline/qa_se_em_delta_worker.py')],{
    env:seEmReceiptEnvironment(qa.childEnvironment()),isolatedEnvironment:true,timeout:30000});
   return undefined as never;
  });
  await executor.createIsolatedSeReceipt('synthetic fixture');
  const ledger=JSON.parse(await readFile(join(directory,'retention.json'),'utf8'));
  assert.equal(ledger.status,'passed');assert.equal(ledger.resources.filter((r:{kind:string})=>r.kind==='process').length,2);
  assert.ok(ledger.resources.filter((r:{kind:string})=>r.kind==='process').every((r:{status:string})=>r.status==='cleaned'));
  assert.ok(ledger.resources.some((r:{kind:string})=>r.kind==='receipt-intent-output'));
 }finally{await rm(root,{recursive:true,force:true});}
});

import {assertSePreclaimPhase} from '../scripts/qa-executor';
test('preclaim retention phase refuses ambiguous outcomes or evidence of allocation',()=>{
 const journal='/run/receipt-intent.json',process={pid:1,start:'old',host:'host'};
 const record={kind:'se-source-receipt',status:'failed',children:[],id:'fixed',process,
  resources:[{kind:'receipt-journal',id:'journal',path:journal,owned:true,disposition:'retain' as const,status:'planned' as const},
   {kind:'process',id:'guard',owned:true,disposition:'disposable' as const,status:'cleaned' as const}],
  error:"Traceback: raise ClaimError('SE EM producer code differs from the admitted identity')"};
 const result={run_id:'fixed',parent:process,exit_code:1,reason:'command_failed',data_removed:false,owned_container_stop:{requested:false},owned_database_operation_stop:{requested:false}};
 assertSePreclaimPhase(record,result,journal);
 for(const mutation of [{status:'running'},{kind:'tests'},{error:'later failure'},{resources:[...record.resources,{kind:'file',id:'output',owned:true,disposition:'retain' as const,status:'retained' as const}]}])assert.throws(()=>assertSePreclaimPhase({...record,...mutation},result,journal));
 for(const mutation of [{exit_code:0},{reason:'deadline_exceeded'},{data_removed:true},{owned_container_stop:{requested:true}}])assert.throws(()=>assertSePreclaimPhase(record,{...result,...mutation},journal));
});

test('fixed SE before-claim retention preserves exact failed bytes and leaves the unrelated fixture unresolved',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'se-preclaim-retain-')));
 const failedId='qa-se-source-receipt-08bd372e-411a-4564-89ff-fcff4ae97553',fixtureId='qa-tests-9ffedad5-7eb3-4643-ac47-5e02f1ef8d62';
 try{
  const process={pid:987654,start:'dead',host:'host'};
  const failedDir=join(root,'var/jobs',failedId);await mkdir(failedDir,{recursive:true});await mkdir(join(root,'var/jobs',fixtureId));
  const path=join(failedDir,'retention.json'),journal=join(failedDir,'receipt-intent.json');
  const target={schema:'curriculos/qa-run-v1',id:failedId,root,kind:'se-source-receipt',status:'failed',process,inputs:{},children:[],reports:[],resources:[{kind:'receipt-journal',id:'journal',path:journal,owned:true,disposition:'retain',status:'planned'},{kind:'process',id:'guard',owned:true,disposition:'disposable',status:'cleaned'}]};
  const bytes=Buffer.from(JSON.stringify(target));await writeFile(path,bytes);
  const fixture={schema:'curriculos/qa-run-v1',id:fixtureId,root,kind:'tests',status:'failed',process,inputs:{qa_fixture_scope:'job-barrier-fixture'},children:[],reports:[],resources:[{kind:'qa-runtime-quiescence',id:'barrier',owned:true,disposition:'retain',status:'planned'}]};
  const fixturePath=join(root,'var/jobs',fixtureId,'retention.json'),fixtureBytes=Buffer.from(JSON.stringify(fixture));await writeFile(fixturePath,fixtureBytes);
  const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>{const stat=statfsSync(root);return{host_free_bytes:stat.bavail*stat.bsize,projects:[]};}}});
  // Inject only observation data, as in other executor probe fixtures. The
  // real private authority, pending-run set, lease, write ordering, evidence
  // backup, readback and closure run unchanged. Pure guard tests above cover
  // the strict real-world observation predicates independently.
  const inspector=executor as unknown as {inspectSeFailedPreclaim:()=>unknown;observeSeDeferredFixture:()=>unknown};
  inspector.inspectSeFailedPreclaim=()=>({path,bytes,target:JSON.parse(bytes.toString()),journal,proof:{phase:'synthetic before-claim observation'}});
  inspector.observeSeDeferredFixture=()=>{assert.deepEqual(readFileSync(fixturePath),fixtureBytes);return{resources_touched:false};};
  const result=await executor.retainFailedSePreclaim('fixture owner','Preserve only the synthetic fingerprint refusal before receipt allocation');
  const retained=JSON.parse(await readFile(path,'utf8'));assert.equal(retained.status,'retained');assert.equal(retained.resources[0].metadata.observed_exists,false);
  const backup=await readFile(join(root,'var/jobs',result.run_id,'original-failed-ledger.json'));assert.deepEqual(backup,bytes);
  assert.deepEqual(await readFile(fixturePath),fixtureBytes);
  assert.equal(JSON.parse(await readFile(join(root,'var/jobs',result.run_id,'retention.json'),'utf8')).status,'passed');
  await assert.rejects(()=>executor.run({kind:'unit',purpose:'The barrier must still block unrelated QA',requiresDocker:false},()=>{}),/Unreconciled QA runs/);
 }finally{await rm(root,{recursive:true,force:true});}
});

test('portability preclaim phase is distinct from fingerprint refusal and requires the exact before-claim stack',()=>{
 const journal='/run/receipt-intent.json',process={pid:1,start:'old',host:'host'};
 const record={kind:'se-source-receipt',status:'failed',children:[],id:'fixed',process,
  resources:[{kind:'receipt-journal',id:'journal',path:journal,owned:true,disposition:'retain' as const,status:'planned' as const},
   {kind:'process',id:'guard',owned:true,disposition:'disposable' as const,status:'cleaned' as const}],
  error:'payload=prepare_payload(parent,created_at)\nportability = verify_portability(historical, base, package)\nValueError: Portability requires unchanged content_identity\n'};
 const result={run_id:'fixed',parent:process,exit_code:1,reason:'command_failed',data_removed:false,owned_container_stop:{requested:false},owned_database_operation_stop:{requested:false}};
 assertSePreclaimPhase(record,result,journal,'portability');
 assert.throws(()=>assertSePreclaimPhase(record,result,journal,'fingerprint'));
 for(const error of ['ValueError: Portability requires unchanged content_identity','payload=prepare_payload\nValueError: Portability requires unchanged content_identity',record.error+'during writing'])assert.throws(()=>assertSePreclaimPhase({...record,error},result,journal,'portability'));
});
