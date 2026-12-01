import test from 'node:test';
import assert from 'node:assert/strict';
import {fixtureClientObservation,fixtureRuntimeObservation} from '../scripts/qa-fixture-observation';
import {jobBarrierIdentity} from '../scripts/qa-runtime-job-barrier';

test('runtime observation contains only restart state and exact volume references',()=>{
 const id='a'.repeat(64),other='b'.repeat(64),volume='ca-tests-data-123456abcdef';
 const target={Id:id,HostConfig:{RestartPolicy:{Name:'no',MaximumRetryCount:0}},State:{Running:true,Restarting:false,StartedAt:'2026-01-01T00:00:00Z'},Mounts:[{Type:'volume',Name:volume}]};
 const consumer={Id:other,State:{Running:false},Mounts:[{Type:'volume',Name:volume}],Config:{Env:['secret=never-return']}};
 const observed=fixtureRuntimeObservation(target,[target,consumer],volume);
 assert.deepEqual(observed.volume_consumers,[{container_id:id,running:true},{container_id:other,running:false}]);
 assert.equal(observed.restart_policy,'no');assert.ok(!JSON.stringify(observed).includes('secret'));
 assert.throws(()=>fixtureRuntimeObservation(target,[target,{...consumer,Id:id}],volume));
 assert.throws(()=>fixtureRuntimeObservation(target,[{...target,State:{...target.State,Running:false}}],volume));
 assert.throws(()=>fixtureRuntimeObservation(target,[consumer],volume));
});

test('client observation requires identity and full visibility and returns no session details',async()=>{
 const identity=jobBarrierIdentity('qa-sp-runtime-refresh-11111111-1111-4111-8111-111111111111','123','456','789');
 let visible=true,cluster='123',count=2;const sql:string[]=[];
 const pool={connect:async()=>({query:async(q:string)=>{sql.push(q);
  if(q.startsWith('SELECT pg_catalog.current_database()'))return {rows:[{database:'curriculos_qa',role:'curriculos_qa',cluster,database_oid:'456',jobs_oid:'789'}]};
  if(q.startsWith('SELECT r.rolsuper'))return {rows:[{visible,other_clients:count,application_name:'private'}]};return {rows:[]};},release:()=>{}})};
 assert.deepEqual(await fixtureClientObservation(pool,identity),{visibility:'superuser',other_client_backends:2});
 assert.ok(sql.every(q=>!/terminate|cancel|ALTER|UPDATE|DELETE|INSERT/i.test(q)));
 visible=false;assert.deepEqual(await fixtureClientObservation(pool,identity),{visibility:'unknown'});
 visible=true;cluster='wrong';assert.deepEqual(await fixtureClientObservation(pool,identity),{visibility:'unknown'});
 cluster='123';count=-1;assert.deepEqual(await fixtureClientObservation(pool,identity),{visibility:'unknown'});
});
