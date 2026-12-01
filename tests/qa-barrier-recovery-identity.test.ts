import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {validateRecoveryIdentity} from '../scripts/qa-barrier-recovery-identity';
import {jobBarrierIdentity} from '../scripts/qa-runtime-job-barrier';

test('recovery identity requires an exact reviewed ledger and fixture binding',()=>{
 const runId='qa-tests-11111111-1111-1111-1111-111111111111',containerId='a'.repeat(64),imageId='sha256:'+'b'.repeat(64),volumeName='ca-tests-data-123456abcdef',volumeCreated='2026-01-01T00:00:00Z',containerCreated='2026-01-01T00:00:01Z',port=12345;
 const identity=jobBarrierIdentity(`qa-sp-runtime-refresh-${runId.slice(-36)}`,'123','456','789');
 const record={schema:'curriculos/qa-run-v1',id:runId,status:'failed',kind:'tests',inputs:{qa_fixture_scope:'job-barrier-fixture',project:`fixture/${runId}`,database_container_id:containerId,fixture_image_id:imageId,database_port:port,db_cluster_id:'123'},resources:[{kind:'container',id:'ca-tests-123456abcdef',owned:true,status:'retained',metadata:{container_id:containerId,ownership_marker:runId,image_id:imageId,data_volume:volumeName}},{kind:'volume',id:volumeName,owned:true,status:'retained',metadata:{ownership_marker:runId,created_at:volumeCreated}},{kind:'qa-runtime-quiescence',id:`transport/${runId}`,owned:true,status:'planned',project:`fixture/${runId}`,disposition:'retain',metadata:{cluster_id:'123',database_oid:'456',jobs_oid:'789',barrier_identity:identity.marker,function_name:identity.functionName,trigger_name:identity.triggerName}}]};
 const bytes=Buffer.from(JSON.stringify(record)),pins={runId,ledgerSha256:createHash('sha256').update(bytes).digest('hex'),containerId,imageId,volumeName,volumeCreated,containerCreated,port};
 const container={Id:containerId,Name:'/ca-tests-123456abcdef',Image:imageId,Created:containerCreated,State:{Running:true},Config:{Labels:{'org.curriculos-abertos.qa-run':runId}},NetworkSettings:{Ports:{'5432/tcp':[{HostIp:'127.0.0.1',HostPort:String(port)}]}},Mounts:[{Type:'volume',Name:volumeName,Destination:'/var/lib/postgresql/data'}]};
 const volume={Name:volumeName,Driver:'local',CreatedAt:volumeCreated,Labels:{'org.curriculos-abertos.qa-run':runId}};
 assert.deepEqual(validateRecoveryIdentity(bytes,pins,container,volume),identity);
 assert.throws(()=>validateRecoveryIdentity(Buffer.from(bytes.toString()+' '),pins,container,volume));
 assert.throws(()=>validateRecoveryIdentity(bytes,pins,{...container,Image:'sha256:'+'c'.repeat(64)},volume));
 assert.throws(()=>validateRecoveryIdentity(bytes,pins,container,{...volume,Labels:{}}));
 assert.throws(()=>validateRecoveryIdentity(bytes,pins,{...container,NetworkSettings:{Ports:{'5432/tcp':[{HostIp:'0.0.0.0',HostPort:String(port)}]}}},volume));
 const changed=structuredClone(record);changed.resources[2].metadata.jobs_oid='999';const altered=Buffer.from(JSON.stringify(changed));assert.throws(()=>validateRecoveryIdentity(altered,{...pins,ledgerSha256:createHash('sha256').update(altered).digest('hex')},container,volume));
 const rejectLedger=(mutate:(r:any)=>void)=>{const row=structuredClone(record);mutate(row);const encoded=Buffer.from(JSON.stringify(row));assert.throws(()=>validateRecoveryIdentity(encoded,{...pins,ledgerSha256:createHash('sha256').update(encoded).digest('hex')},container,volume));};
 for(const mutate of [
  (r:any)=>r.resources.push(structuredClone(r.resources[0])),
  (r:any)=>r.resources.push(structuredClone(r.resources[1])),
  (r:any)=>r.resources.push({...structuredClone(r.resources[2]),owned:false}),
  (r:any)=>{r.resources[0].status='planned';},
  (r:any)=>{r.resources[0].metadata.ownership_marker='other';},
  (r:any)=>{r.resources[1].metadata.created_at='2025-01-01T00:00:00Z';},
  (r:any)=>{r.resources[2].status='retained';},
  (r:any)=>{r.resources[2].metadata.barrier_identity='forged';},
  (r:any)=>{r.inputs.database_port=port+1;},
 ])rejectLedger(mutate);
 for(const change of [
  {State:{Running:false}},
  {Created:'2025-01-01T00:00:00Z'},
  {Config:{Labels:{'org.curriculos-abertos.qa-run':'other'}}},
  {Mounts:[]},
  {Mounts:[{Type:'bind',Name:volumeName,Destination:'/var/lib/postgresql/data'}]},
  {Mounts:[...container.Mounts,...container.Mounts]},
  {NetworkSettings:{Ports:{'5432/tcp':[{HostIp:'127.0.0.1',HostPort:String(port+1)}]}}},
  {NetworkSettings:{Ports:{'5432/tcp':[{HostIp:'127.0.0.1',HostPort:String(port)},{HostIp:'127.0.0.1',HostPort:String(port)}]}}},
 ])assert.throws(()=>validateRecoveryIdentity(bytes,pins,{...container,...change},volume));
 for(const change of [{CreatedAt:'2025-01-01T00:00:00Z'},{Name:'ca-tests-data-ffffffffffff'},{Driver:'other'},{Labels:{'org.curriculos-abertos.qa-run':'other'}}])
  assert.throws(()=>validateRecoveryIdentity(bytes,pins,container,{...volume,...change}));
});
