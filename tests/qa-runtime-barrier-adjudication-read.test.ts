import test from 'node:test';
import assert from 'node:assert/strict';
import {readBarrierState} from '../scripts/qa-runtime-barrier-adjudication-read';
import {jobBarrierIdentity,JOB_BARRIER_BODY,type BarrierPool} from '../scripts/qa-runtime-job-barrier';

const identity=jobBarrierIdentity('qa-sp-runtime-refresh-11111111-1111-4111-8111-111111111111','123','16384','16385');
function fake(counts:{functions:number;triggers:number},fail=false,failAt:string[]=[],tampered=false){
 const calls:string[]=[];let discarded=false;let inspectionValues:unknown[]|undefined;
 const pool:BarrierPool={connect:async()=>({query:async(sql,values)=>{calls.push(sql);if(fail||failAt.includes(sql))throw Error('private credential');
  if(sql.includes('current_database() AS database'))return {rows:[{database:'curriculos_qa',role:'curriculos_qa',cluster:'123',database_oid:'16384',jobs_oid:'16385'}]};
  if(sql.includes('AS functions')){inspectionValues=values;return {rows:[counts]};}
  if(sql.includes('p.prosrc'))return {rows:[{prosrc:"BEGIN RAISE EXCEPTION 'QA runtime refresh in progress; job mutations are temporarily unavailable' USING ERRCODE = '55000'; END;",return_type:'trigger',lanname:'plpgsql',marker:tampered?'wrong':identity.marker,trigger_type:62,tgenabled:'A',tgisinternal:false,same_function:true,unconditional:true,tgnargs:0,constraint_oid:'0',prosecdef:false,default_config:true,provolatile:'v',prokind:'f',owned_by_current_role:true}]};
  return {rows:[]};},release:(value)=>{discarded=!!value;if(failAt.includes('release'))throw Error('release failed');}})};
 return {pool,calls,inspectionValues:()=>inspectionValues,discarded:()=>discarded};
}
test('read-only snapshot reports only absence of matching signals',async()=>{
 const f=fake({functions:0,triggers:0});assert.equal(await readBarrierState(f.pool,identity),'no-matching-objects');
 assert.equal(f.calls[0],'BEGIN READ ONLY');assert.equal(f.calls.at(-1),'COMMIT');
 assert.equal(f.calls[1],'SET LOCAL search_path = pg_catalog, pg_temp');
 assert.ok(f.calls.every(sql=>/^(BEGIN READ ONLY|SET LOCAL|SELECT|LOCK TABLE|COMMIT)/.test(sql)));
 const inspection=f.calls.find(sql=>sql.includes('AS functions'))!;
 assert.match(inspection,/obj_description\(p\.oid,'pg_proc'\)=\$1/);
 assert.match(inspection,/p\.prosrc=\$2/);
 assert.match(inspection,/FROM pg_catalog\.pg_proc/);
 assert.match(inspection,/FROM pg_catalog\.pg_trigger/);
 assert.match(inspection,/t\.tgrelid=\$3::pg_catalog\.oid AND NOT t\.tgisinternal/);
 assert.deepEqual(f.inspectionValues(),[identity.marker,JOB_BARRIER_BODY,identity.jobsOid]);
});
test('exact present barrier is recognized, changed object remains uncertain',async()=>{
 const exact=fake({functions:1,triggers:1});assert.equal(await readBarrierState(exact.pool,identity),'present-exact');
 const changed=fake({functions:1,triggers:1},false,[],true);assert.equal(await readBarrierState(changed.pool,identity),'uncertain');assert.ok(changed.calls.includes('ROLLBACK'));assert.equal(changed.discarded(),true);
});
test('commit, rollback, and release failures cannot produce a successful observation',async()=>{
 for(const failures of [['SET LOCAL search_path = pg_catalog, pg_temp'],['COMMIT'],['COMMIT','ROLLBACK'],['release']]){
  const f=fake({functions:0,triggers:0},false,failures);assert.equal(await readBarrierState(f.pool,identity),'uncertain');
 }
});
test('partial state, rejected identity and connection failures remain uncertain',async()=>{
 const partial=fake({functions:1,triggers:0});assert.equal(await readBarrierState(partial.pool,identity),'uncertain');
 // A renamed marker/body function, or any user trigger on jobs, prevents an
 // absence claim even when its original name is no longer present.
 const renamedFunction=fake({functions:1,triggers:0});assert.equal(await readBarrierState(renamedFunction.pool,identity),'uncertain');
 const renamedTrigger=fake({functions:0,triggers:1});assert.equal(await readBarrierState(renamedTrigger.pool,identity),'uncertain');
 const unavailable=fake({functions:0,triggers:0},true);assert.equal(await readBarrierState(unavailable.pool,identity),'uncertain');assert.equal(unavailable.discarded(),true);
 const invalid=fake({functions:0,triggers:0});assert.equal(await readBarrierState(invalid.pool,{...identity,marker:'wrong'}),'uncertain');assert.equal(invalid.calls.length,0);
});
