/** Pure identity gate for a future supervised recovery. This module neither
 * admits a run nor reads Docker, credentials, or a database. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {jobBarrierIdentity} from './qa-runtime-job-barrier';

export interface RecoveryPins {
 runId:string; ledgerSha256:string; containerId:string; containerCreated:string;
 imageId:string; volumeName:string; volumeCreated:string; port:number;
}
export function validateRecoveryIdentity(ledgerBytes:Buffer,pins:RecoveryPins,container:any,volume:any){
 assert.match(pins.runId,/^qa-tests-[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/);
 assert.match(pins.ledgerSha256,/^[a-f0-9]{64}$/);assert.equal(createHash('sha256').update(ledgerBytes).digest('hex'),pins.ledgerSha256,'Ledger differs from reviewed pin');
 assert.match(pins.containerId,/^[a-f0-9]{64}$/);assert.match(pins.imageId,/^sha256:[a-f0-9]{64}$/);
 assert.match(pins.volumeName,/^ca-tests-data-[a-f0-9]{12}$/);assert.ok(Number.isFinite(Date.parse(pins.volumeCreated))&&Number.isFinite(Date.parse(pins.containerCreated)));
 assert.ok(Number.isInteger(pins.port)&&pins.port>0&&pins.port<=65535);
 const record=JSON.parse(ledgerBytes.toString('utf8'));assert.equal(record.schema,'curriculos/qa-run-v1');assert.equal(record.id,pins.runId);
 assert.ok(['failed','interrupted'].includes(record.status));assert.equal(record.kind,'tests');assert.equal(record.inputs.qa_fixture_scope,'job-barrier-fixture');
 assert.equal(record.inputs.project,`fixture/${pins.runId}`);assert.equal(record.inputs.database_container_id,pins.containerId);
 assert.equal(record.inputs.fixture_image_id,pins.imageId);assert.equal(record.inputs.database_port,pins.port);
 assert.ok(Array.isArray(record.resources));
 const owned=record.resources.filter((r:any)=>r.kind==='container'&&r.owned===true);
 assert.equal(owned.length,1);const cr=owned[0];assert.match(cr.id,/^ca-tests-[a-f0-9]{12}$/);assert.equal(cr.status,'retained');assert.equal(cr.metadata.container_id,pins.containerId);assert.equal(cr.metadata.ownership_marker,pins.runId);assert.equal(cr.metadata.image_id,pins.imageId);assert.equal(cr.metadata.data_volume,pins.volumeName);
 const vr=record.resources.filter((r:any)=>r.kind==='volume'&&r.owned===true);assert.equal(vr.length,1);assert.equal(vr[0].id,pins.volumeName);assert.equal(vr[0].status,'retained');assert.equal(vr[0].metadata.ownership_marker,pins.runId);assert.equal(vr[0].metadata.created_at,pins.volumeCreated);
 assert.equal(pins.volumeName,cr.id.replace(/^ca-tests-/, 'ca-tests-data-'),'Fixture container and volume names must share an identity');
 assert.equal(record.resources.filter((r:any)=>r.id===cr.id||r.id===pins.volumeName).length,2,'Duplicate resource identity');
 assert.equal(container.Id,pins.containerId);assert.equal(container.Name,`/${cr.id}`);assert.equal(container.Image,pins.imageId);assert.equal(container.Created,pins.containerCreated);assert.equal(container.State.Running,true);assert.equal(container.Config.Labels['org.curriculos-abertos.qa-run'],pins.runId);
 assert.deepEqual(container.NetworkSettings.Ports['5432/tcp'],[{HostIp:'127.0.0.1',HostPort:String(pins.port)}]);
 const mounts=container.Mounts.filter((m:any)=>m.Destination==='/var/lib/postgresql/data');assert.equal(mounts.length,1);assert.equal(mounts[0].Type,'volume');assert.equal(mounts[0].Name,pins.volumeName);
 assert.equal(volume.Name,pins.volumeName);assert.equal(volume.Driver,'local');assert.equal(volume.CreatedAt,pins.volumeCreated);assert.equal(volume.Labels['org.curriculos-abertos.qa-run'],pins.runId);
 const barriers=record.resources.filter((r:any)=>r.id===`transport/${pins.runId}`);assert.equal(barriers.length,1);const barrier=barriers[0];assert.equal(barrier.kind,'qa-runtime-quiescence');assert.equal(barrier.owned,true);assert.equal(barrier.status,'planned');assert.equal(barrier.project,record.inputs.project);assert.equal(barrier.disposition,'retain');
 const m=barrier.metadata;assert.equal(m.cluster_id,record.inputs.db_cluster_id);const identity=jobBarrierIdentity(`qa-sp-runtime-refresh-${pins.runId.slice(-36)}`,m.cluster_id,m.database_oid,m.jobs_oid);
 assert.equal(m.barrier_identity,identity.marker);assert.equal(m.function_name,identity.functionName);assert.equal(m.trigger_name,identity.triggerName);
 return identity;
}
