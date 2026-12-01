import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {chmodSync,symlinkSync} from 'node:fs';
import {mkdir,mkdtemp,readFile,realpath,rename,rm,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {validateFixtureRecoveryTarget,type FixtureRecoveryPins} from '../scripts/qa-fixture-recovery-identity';
import {appendFixtureRecoveryEvent,assertRecoveryJournalDirectoryIdentity,validateFixtureRecoveryJournal,validateFixtureRecoveryResult,type FixtureRecoveryState} from '../scripts/qa-fixture-recovery-journal';
import {jobBarrierIdentity} from '../scripts/qa-runtime-job-barrier';

const targetRun='qa-tests-11111111-1111-1111-1111-111111111111';
const ledgerHash='a'.repeat(64);
const identity={pid:123,start:'123456',host:'synthetic-host'};

function targetFixture(){
 const containerId='b'.repeat(64),imageId='sha256:'+'c'.repeat(64),volumeName='ca-tests-data-123456abcdef';
 const barrier=jobBarrierIdentity(`qa-sp-runtime-refresh-${targetRun.slice(-36)}`,'123','456','789');
 const row={schema:'curriculos/qa-run-v1',id:targetRun,status:'interrupted',kind:'tests',inputs:{qa_fixture_scope:'job-barrier-fixture',project:`fixture/${targetRun}`,database_container_id:containerId,fixture_image_id:imageId,database_port:58357,db_cluster_id:'123'},resources:[
  {kind:'container',id:'ca-tests-123456abcdef',owned:true,status:'retained',metadata:{container_id:containerId,ownership_marker:targetRun,image_id:imageId,data_volume:volumeName}},
  {kind:'volume',id:volumeName,owned:true,status:'retained',metadata:{ownership_marker:targetRun,created_at:'2026-11-01T00:00:00Z'}},
  {kind:'qa-runtime-quiescence',id:`transport/${targetRun}`,owned:true,status:'planned',project:`fixture/${targetRun}`,disposition:'retain',metadata:{cluster_id:'123',database_oid:'456',jobs_oid:'789',barrier_identity:barrier.marker,function_name:barrier.functionName,trigger_name:barrier.triggerName}}]};
 const bytes=Buffer.from(JSON.stringify(row));
 const pins:FixtureRecoveryPins={runId:targetRun,ledgerSha256:createHash('sha256').update(bytes).digest('hex'),containerId,imageId,volumeName,volumeCreated:'2026-11-01T00:00:00Z',port:58357};
 return {bytes,pins,row};
}

test('fixture recovery target validation binds bytes, target status, and unique retained resources',()=>{
 const {bytes,pins,row}=targetFixture();assert.equal(validateFixtureRecoveryTarget(bytes,pins).id,targetRun);
 assert.throws(()=>validateFixtureRecoveryTarget(Buffer.from(bytes.toString()+' '),pins),/ledger differs/i);
 for(const bad of [
  {...row,status:'passed'},
  {...row,resources:[...row.resources,row.resources[0]]},
  {...row,resources:row.resources.map((resource,index)=>index===0?{...resource,status:'created'}:resource)},
  {...row,resources:row.resources.filter(resource=>resource.id!==`transport/${targetRun}`)},
 ]){
  const altered=Buffer.from(JSON.stringify(bad));assert.throws(()=>validateFixtureRecoveryTarget(altered,{...pins,ledgerSha256:createHash('sha256').update(altered).digest('hex')}));
 }
});

test('fixture recovery journal appends a durable chain and validates transitions',async()=>temporary(async directory=>{
 const first=appendFixtureRecoveryEvent(directory,{from:null,to:'admitted',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,at:'2026-11-18T10:00:00.000Z',result:{classification:'pending'}});
 const second=appendFixtureRecoveryEvent(directory,{from:'admitted',to:'container_identity_verified_stopped',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,at:'2026-11-18T10:00:01.000Z',result:{running:false,identity_match:true}});
 const bytes=await readFile(join(directory,'recovery-events.jsonl'));
 assert.deepEqual(validateFixtureRecoveryJournal(bytes,targetRun,ledgerHash),[first,second]);
 assert.throws(()=>appendFixtureRecoveryEvent(directory,{from:'admitted',to:'start_intent',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,result:{}}),/Illegal recovery state transition/i);
}));

test('fixture recovery journal rejects truncation, tampering, wrong target, and illegal transitions',async()=>temporary(async directory=>{
 appendFixtureRecoveryEvent(directory,{from:null,to:'admitted',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,result:{classification:'pending'}});
 const valid=await readFile(join(directory,'recovery-events.jsonl'));
 assert.throws(()=>validateFixtureRecoveryJournal(valid.subarray(0,valid.length-1),targetRun,ledgerHash),/truncated/i);
 assert.throws(()=>validateFixtureRecoveryJournal(valid,targetRun,'d'.repeat(64)),/ledger pin changed/i);
 const tampered=Buffer.from(valid.toString().replace('"classification":"pending"','"classification":"uncertain"'));
 assert.throws(()=>validateFixtureRecoveryJournal(tampered,targetRun,ledgerHash));
 await writeFile(join(directory,'recovery-events.jsonl'),valid);
 assert.throws(()=>appendFixtureRecoveryEvent(directory,{from:'admitted',to:'release_intent',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,result:{}}),/Illegal recovery state transition/i);
}));

test('fixture recovery journal refuses sensitive output and non-private directories',async()=>temporary(async directory=>{
 assert.throws(()=>appendFixtureRecoveryEvent(directory,{from:null,to:'admitted',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,result:{password:'sentinel'}}),/complete and exact/i);
 chmodSync(directory,0o755);
 assert.throws(()=>appendFixtureRecoveryEvent(directory,{from:null,to:'admitted',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,result:{classification:'pending'}}),/private/i);
}));

test('fixture recovery journal fails closed on writer contention and symlinked journal paths',async()=>temporary(async directory=>{
 const lock=join(directory,'recovery-events.writer.lock');await writeFile(lock,'held by another writer\n',{mode:0o600});
 assert.throws(()=>appendFixtureRecoveryEvent(directory,{from:null,to:'admitted',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,result:{classification:'pending'}}));
 assert.equal(await readFile(lock,'utf8'),'held by another writer\n');await rm(lock);
 const foreign=join(directory,'foreign.jsonl');await writeFile(foreign,'preserve');symlinkSync(foreign,join(directory,'recovery-events.jsonl'));
 assert.throws(()=>appendFixtureRecoveryEvent(directory,{from:null,to:'admitted',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,result:{classification:'pending'}}));
 assert.equal(await readFile(foreign,'utf8'),'preserve');
}));

test('fixture recovery journal bounds bytes/events and detects a swapped directory identity',async()=>temporary(async directory=>{
 appendFixtureRecoveryEvent(directory,{from:null,to:'admitted',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,result:{classification:'pending'}});
 const valid=await readFile(join(directory,'recovery-events.jsonl'));
 assert.throws(()=>validateFixtureRecoveryJournal(Buffer.alloc(8*1024*1024+1),targetRun,ledgerHash),/bounded size/i);
 assert.throws(()=>validateFixtureRecoveryJournal(Buffer.concat(Array(4097).fill(valid)),targetRun,ledgerHash),/event limit/i);
 const journal=join(directory,'recovery-events.jsonl');
 for(const oversized of [Buffer.alloc(8*1024*1024+1,0x20),Buffer.concat(Array(4097).fill(valid))]){
  await writeFile(journal,oversized,{mode:0o600});
  assert.throws(()=>appendFixtureRecoveryEvent(directory,{from:null,to:'admitted',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,result:{classification:'pending'}}));
  assert.deepEqual(await readFile(journal),oversized,'Rejected overflow must preserve the prior journal bytes');
 }
 const target=join(directory,'swap-target');await mkdir(target,{mode:0o700});const original=await realpath(target);
 const {lstatSync}=await import('node:fs');const stat=lstatSync(original,{bigint:true});
 await rename(original,join(directory,'swap-old'));await mkdir(original,{mode:0o700});
 assert.throws(()=>assertRecoveryJournalDirectoryIdentity(original,{dev:stat.dev,ino:stat.ino}),/identity changed/i);
}));

test('fixture recovery journal rejects invalid timestamps before creating a lock',async()=>temporary(async directory=>{
 assert.throws(()=>appendFixtureRecoveryEvent(directory,{from:null,to:'admitted',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,at:'not-a-time',result:{classification:'pending'}}),/timestamp/i);
 await assert.rejects(()=>readFile(join(directory,'recovery-events.writer.lock')));
 await assert.rejects(()=>readFile(join(directory,'recovery-events.jsonl')));
}));

test('each recovery journal state requires complete, true, state-specific evidence',()=>{
 const valid:Record<FixtureRecoveryState,Record<string,unknown>>={
  admitted:{classification:'pending'},container_identity_verified_stopped:{running:false,identity_match:true},start_intent:{requested:true},
  start_acknowledged:{running:true,readback:true},database_identity_verified:{identity_match:true},classified_absent:{signals_absent:true},
  present_exact:{objects_exact:true},uncertain:{reason_code:'inventory_uncertain'},release_intent:{requested:true},
  release_acknowledged:{commit_acknowledged:true},postcondition_verified_absent:{signals_absent:true,independent_readback:true},
  retained_interrupted:{reason_code:'interrupted'},review_required:{reason_code:'operator_review'},retained_final:{decision:'retain'},
 };
 for(const state of Object.keys(valid) as FixtureRecoveryState[]){
  const evidence=valid[state];assert.doesNotThrow(()=>validateFixtureRecoveryResult(state,evidence),`valid ${state} evidence`);
  assert.throws(()=>validateFixtureRecoveryResult(state,{}),new RegExp(`complete and exact for ${state}`),`empty ${state} evidence`);
  const falsy={...evidence};const booleanKey=Object.keys(falsy).find(key=>typeof falsy[key]==='boolean');
  if(booleanKey){falsy[booleanKey]=!falsy[booleanKey];assert.throws(()=>validateFixtureRecoveryResult(state,falsy),/./,`false ${state} evidence`);}
  const cross={...evidence};
  if('classification' in cross)cross.classification='uncertain';
  else if('decision' in cross)cross.decision='release';
  else if('reason_code' in cross)cross.reason_code='password=sentinel';
  else cross.unrelated=true;
  assert.throws(()=>validateFixtureRecoveryResult(state,cross),/./,`cross-state ${state} evidence`);
 }
});

test('journal reader and writer both reject missing positive-state evidence',async()=>temporary(async directory=>{
 const unsigned={schema:'curriculos/qa-fixture-recovery-event-v1',sequence:1,from:null,to:'admitted',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,at:'2026-11-18T10:00:00.000Z',result:{},previous_sha256:null};
 const canonical=(value:unknown):string=>value===null||typeof value!=='object'?JSON.stringify(value):Array.isArray(value)?`[${value.map(canonical).join(',')}]`:`{${Object.keys(value as object).sort().map(key=>`${JSON.stringify(key)}:${canonical((value as Record<string,unknown>)[key])}`).join(',')}}`;
 const event={...unsigned,event_sha256:createHash('sha256').update(canonical(unsigned)).digest('hex')};
 assert.throws(()=>validateFixtureRecoveryJournal(Buffer.from(canonical(event)+'\n'),targetRun,ledgerHash),/complete and exact/i);
 assert.throws(()=>appendFixtureRecoveryEvent(directory,{from:null,to:'admitted',target_run_id:targetRun,target_ledger_sha256:ledgerHash,process:identity,result:{}}),/complete and exact/i);
 await assert.rejects(()=>readFile(join(directory,'recovery-events.writer.lock')));
}));

async function temporary(body:(directory:string)=>Promise<void>){
 const directory=await realpath(resolve(await mkdtemp(join(tmpdir(),'fixture-recovery-pure-'))));chmodSync(directory,0o700);
 try{await body(directory);}finally{await rm(directory,{recursive:true,force:true});}
}
