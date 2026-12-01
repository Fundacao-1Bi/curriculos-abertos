/** Pure, read-only validation for a supervised fixture recovery target.
 * This module grants no executor authority and performs no I/O beyond the
 * supplied ledger bytes. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {jobBarrierIdentity} from './qa-runtime-job-barrier';

export interface FixtureRecoveryPins {
 runId:string;
 ledgerSha256:string;
 containerId:string;
 imageId:string;
 volumeName:string;
 volumeCreated:string;
 port:number;
}

const runPattern=/^qa-tests-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const shaPattern=/^[a-f0-9]{64}$/;
type LedgerObject=Record<string,unknown>;
function isLedgerObject(value:unknown):value is LedgerObject{return typeof value==='object'&&value!==null&&!Array.isArray(value);}

/** Validate the immutable target ledger binding before any recovery work.
 * Docker/database identity is deliberately handled by separate read-only
 * probes; this function only validates values supplied by its caller. */
export function validateFixtureRecoveryTarget(ledgerBytes:Buffer,pins:Readonly<FixtureRecoveryPins>){
 assert.match(pins.runId,runPattern,'Invalid target run id');
 assert.match(pins.ledgerSha256,shaPattern,'Invalid target ledger hash');
 assert.equal(createHash('sha256').update(ledgerBytes).digest('hex'),pins.ledgerSha256,'Target ledger differs from reviewed pin');
 assert.match(pins.containerId,/^[a-f0-9]{64}$/,'Invalid target container id');
 assert.match(pins.imageId,/^sha256:[a-f0-9]{64}$/,'Invalid target image id');
 assert.match(pins.volumeName,/^ca-tests-data-[a-f0-9]{12}$/,'Invalid target volume name');
 // Container creation time comes from a live Docker inspect and cannot be
 // established from these ledger bytes. The orchestrator must compare that
 // observation with its independently reviewed pin before any side effect.
 assert.ok(Number.isFinite(Date.parse(pins.volumeCreated)),'Invalid target volume creation timestamp');
 assert.ok(Number.isInteger(pins.port)&&pins.port>0&&pins.port<=65535,'Invalid target port');

 const parsed:unknown=JSON.parse(ledgerBytes.toString('utf8'));
 assert.ok(isLedgerObject(parsed),'Target ledger must be a JSON object');
 const row=parsed;
 assert.equal(row.schema,'curriculos/qa-run-v1');
 assert.equal(row.id,pins.runId);
 assert.ok(row.status==='failed'||row.status==='interrupted','Target must remain a failed or interrupted run');
 assert.equal(row.kind,'tests');
 assert.ok(isLedgerObject(row.inputs),'Target ledger inputs are missing');
 const inputs=row.inputs;
 assert.equal(inputs.qa_fixture_scope,'job-barrier-fixture');
 assert.equal(inputs.project,`fixture/${pins.runId}`);
 assert.equal(inputs.database_container_id,pins.containerId);
 assert.equal(inputs.fixture_image_id,pins.imageId);
 assert.equal(inputs.database_port,pins.port);
 assert.ok(Array.isArray(row.resources),'Target resources are missing');

 const resources=row.resources.filter(isLedgerObject);
 assert.equal(resources.length,row.resources.length,'Invalid target resource record');
 const ids=resources.map(resource=>resource.id);
 assert.ok(ids.every((id:unknown)=>typeof id==='string'&&id.length>0),'Invalid target resource id');
 assert.equal(new Set(ids).size,ids.length,'Duplicate target resource identity');
 const containers=resources.filter(resource=>resource.kind==='container'&&resource.owned===true);
 const volumes=resources.filter(resource=>resource.kind==='volume'&&resource.owned===true);
 const barriers=resources.filter(resource=>resource.id===`transport/${pins.runId}`);
 assert.equal(containers.length,1,'Expected exactly one owned fixture container');
 assert.equal(volumes.length,1,'Expected exactly one owned fixture volume');
 assert.equal(barriers.length,1,'Expected exactly one pinned transport barrier');

 const container=containers[0];
 assert.ok(container,'Fixture container resource is missing');
 assert.ok(typeof container.id==='string','Fixture container resource id must be a string');
 assert.match(container.id,/^ca-tests-[a-f0-9]{12}$/);
 assert.equal(container.status,'retained');
 assert.ok(isLedgerObject(container.metadata),'Fixture container metadata is missing');
 assert.equal(container.metadata.container_id,pins.containerId);
 assert.equal(container.metadata.ownership_marker,pins.runId);
 assert.equal(container.metadata.image_id,pins.imageId);
 assert.equal(container.metadata.data_volume,pins.volumeName);
 assert.equal(pins.volumeName,container.id.replace(/^ca-tests-/,'ca-tests-data-'));

 const volume=volumes[0];
 assert.ok(volume,'Fixture volume resource is missing');
 assert.equal(volume.id,pins.volumeName);
 assert.equal(volume.status,'retained');
 assert.ok(isLedgerObject(volume.metadata),'Fixture volume metadata is missing');
 assert.equal(volume.metadata.ownership_marker,pins.runId);
 assert.equal(volume.metadata.created_at,pins.volumeCreated);

 const barrier=barriers[0];
 assert.ok(barrier,'Pinned transport barrier is missing');
 assert.equal(barrier.kind,'qa-runtime-quiescence');
 assert.equal(barrier.owned,true);
 assert.equal(barrier.status,'planned');
 assert.equal(barrier.project,inputs.project);
 assert.equal(barrier.disposition,'retain');
 const metadata=barrier.metadata;
 assert.ok(isLedgerObject(metadata)&&typeof metadata.cluster_id==='string'&&typeof metadata.database_oid==='string'&&typeof metadata.jobs_oid==='string','Pinned barrier identity is incomplete');
 assert.equal(metadata.cluster_id,inputs.db_cluster_id,'Barrier cluster differs from target ledger');
 const expected=jobBarrierIdentity(`qa-sp-runtime-refresh-${pins.runId.slice(-36)}`,metadata.cluster_id,metadata.database_oid,metadata.jobs_oid);
 assert.equal(metadata.barrier_identity,expected.marker);
 assert.equal(metadata.function_name,expected.functionName);
 assert.equal(metadata.trigger_name,expected.triggerName);
 return row;
}
