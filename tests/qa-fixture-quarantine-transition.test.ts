import test from 'node:test';
import assert from 'node:assert/strict';
import {quarantineFixture,type QuarantineHooks,type QuarantineObservation} from '../scripts/qa-fixture-quarantine-transition';
import {fixtureQuarantineLeaseAuthority} from '../scripts/qa-fixture-quarantine-authority';
import {assertOriginalFixtureProcessesInactive} from '../scripts/qa-fixture-quarantine-owners';
import {QaExecutor} from '../scripts/qa-executor';

const pins={runId:'qa-tests-11111111-2222-4333-8444-555555555555',ledgerSha256:'a'.repeat(64),containerId:'b'.repeat(64),volumeName:'ca-tests-data-123456789abc'};
const initial:QuarantineObservation={runtime:{restart_policy:'no',restart_maximum_retry_count:0,running:true,restarting:false,started_at:'2026-11-05T00:00:00Z',volume_consumers:[{container_id:pins.containerId,running:true}]},clients:{visibility:'superuser',other_client_backends:0}};
const stopped:QuarantineObservation={runtime:{...initial.runtime!,running:false,volume_consumers:[{container_id:pins.containerId,running:false}]},clients:{visibility:'unknown'}};
function fixture(observations:QuarantineObservation[]){
 const events:string[]=[];let index=0;
 const hooks:QuarantineHooks={inspect:async()=>{events.push('inspect');return observations[Math.min(index++,observations.length-1)];},persistIntent:()=>{events.push('intent');},stopContainer:async id=>{assert.equal(id,pins.containerId);events.push('stop');},persistReceipt:()=>{events.push('receipt');}};
 return {events,hooks};
}
test('quarentena registra intenção antes da parada e não afirma liberação',async()=>{
 const f=fixture([initial,initial,stopped]);const result=await quarantineFixture(pins,f.hooks);
 assert.deepEqual(f.events,['inspect','intent','inspect','stop','inspect','receipt']);assert.equal(result.barrier_released,false);assert.equal(result.reconciled,false);
});
test('recusa visibilidade insuficiente ou alteração após intenção sem parar',async()=>{
 const unknown=fixture([{...initial,clients:{visibility:'unknown'}}]);await assert.rejects(quarantineFixture(pins,unknown.hooks));assert.deepEqual(unknown.events,['inspect']);
 const drift=fixture([initial,{...initial,clients:{visibility:'superuser',other_client_backends:1}}]);await assert.rejects(quarantineFixture(pins,drift.hooks));assert.deepEqual(drift.events,['inspect','intent','inspect']);
});
test('erro de intenção, parada ou readback nunca grava recibo de sucesso',async()=>{
 const intent=fixture([initial]);intent.hooks.persistIntent=()=>{throw Error('fsync failed');};await assert.rejects(quarantineFixture(pins,intent.hooks));assert.ok(!intent.events.includes('stop'));
 const stop=fixture([initial,initial]);stop.hooks.stopContainer=async()=>{throw Error('stop failed');};await assert.rejects(quarantineFixture(pins,stop.hooks));assert.ok(!stop.events.includes('receipt'));
 const readback=fixture([initial,initial,{...stopped,runtime:null}]);await assert.rejects(quarantineFixture(pins,readback.hooks));assert.ok(!readback.events.includes('receipt'));
 const extra=fixture([initial,initial,{...stopped,runtime:{...stopped.runtime!,volume_consumers:[{container_id:pins.containerId,running:false},{container_id:'c'.repeat(64),running:false}]}}]);await assert.rejects(quarantineFixture(pins,extra.hooks));assert.ok(!extra.events.includes('receipt'));
});
test('autoridade é específica à lease, raiz e pins',()=>{
 const authority=fixtureQuarantineLeaseAuthority('token','/a','run','pins');
 assert.notDeepEqual(authority,fixtureQuarantineLeaseAuthority('token','/a','run','different'));
 assert.notDeepEqual(authority,fixtureQuarantineLeaseAuthority('token','/b','run','pins'));
 assert.notDeepEqual(authority,fixtureQuarantineLeaseAuthority('other','/a','run','pins'));
});
test('proprietário e filhos antigos ativos bloqueiam contenção',()=>{
 const owner={pid:20,start:'then',host:'host'},child={pid:21,start:'then',host:'host'};
 const record={id:pins.runId,process:owner,children:[]};
 assert.doesNotThrow(()=>assertOriginalFixtureProcessesInactive(record,[{schema:'curriculos/qa-command-watchdog-v1',run_id:pins.runId,process:child}],()=>null,'host'));
 assert.throws(()=>assertOriginalFixtureProcessesInactive(record,[],id=>id===20?owner:null,'host'));
 assert.throws(()=>assertOriginalFixtureProcessesInactive(record,[{schema:'curriculos/qa-command-watchdog-v1',run_id:pins.runId,process:child}],id=>id===21?child:null,'host'));
 assert.throws(()=>assertOriginalFixtureProcessesInactive(record,[{schema:'curriculos/qa-command-watchdog-v1',run_id:pins.runId,child_pid:22}],id=>id===22?{pid:22,start:'unknown',host:'host'}:null,'host'));
 assert.throws(()=>assertOriginalFixtureProcessesInactive(record,[{schema:'unknown',run_id:pins.runId,process:child}],()=>null,'host'));
});
test('entrada fixa permanece desabilitada antes de criar lease ou recursos',async()=>{
 const executor=new QaExecutor();
 await assert.rejects(executor.quarantineRetainedBarrierFixture({} as never,[],'test'),/not yet enabled/);
});
