/** Read-only identity and capacity contract for reusing the existing SP QA.
 * This module does not build, restart, connect to a database or change a default.
 */
import assert from 'node:assert/strict';

const GIB = 1024 ** 3;
const SHA = /^[a-f0-9]{64}$/;
const IMAGE = /^sha256:[a-f0-9]{64}$/;
const PROJECT = 'curriculos-abertos-clean-20261101183837-3cdaa4';
const DEFAULT = 'ca-41c0553542d47d558786';
const ECA = 'ca-update-eca79f490623fc39addc954989d5e83f';
const ECA_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952';
const DEFAULT_SHA = '23e96c1871d109c424a1f279ad30ad465bce82a6bcf0d9e1ae85d3e77ffff850';

export type RuntimeMount = { type:string; source:string; destination:string; rw:boolean };
export type RuntimeService = { id:string; image_id:string; fingerprint:string; mounts:RuntimeMount[] };
export type RuntimeRefreshInput = {
 project:string; db_cluster_id:string; expected_db_cluster_id:string; database_oid:string; jobs_oid:string; database_container_id:string; database_port:number; runtime_dependencies_sha256:string; node_executable:string; node_executable_sha256:string; queued_or_running:number;
 app:RuntimeService; worker:RuntimeService; checkout_fingerprint:string;
 expected_mounts:RuntimeMount[]; expected_rollback_image_id:string; expected_app_id:string; expected_worker_id:string;
 migration_fingerprint_matches:boolean; publications:{id:string;sha256:string}[];
 default_publication:string; database_state_sha256:string; build_growth_bytes:number; host_free_bytes:number;
 docker_free_bytes:number; reservation_bytes:number;
};

/** Order-independent, exact mount signature; duplicates must not be hidden. */
function mountSignature(mounts:RuntimeMount[]) {
 assert.ok(Array.isArray(mounts)&&mounts.length>0,'Mount inventory is required');
 for(const mount of mounts) assert.ok(mount.type&&mount.source&&mount.destination&&typeof mount.rw==='boolean','Invalid mount');
 assert.equal(new Set(mounts.map(m=>m.destination)).size,mounts.length,'Duplicate mount destination');
 return [...mounts].sort((a,b)=>a.destination.localeCompare(b.destination));
}

/** Validate a point-in-time inventory; caller must re-read under the QA lease. */
export function planRuntimeRefresh(input:RuntimeRefreshInput) {
 assert.equal(input.project,PROJECT,'Unexpected QA project');
 assert.match(input.db_cluster_id,/^\d+$/,'QA cluster identity is required');
 assert.equal(input.db_cluster_id,input.expected_db_cluster_id,'QA cluster differs from reviewed identity');
 for(const oid of [input.database_oid,input.jobs_oid])assert.match(oid,/^[1-9][0-9]{0,9}$/,'QA database and jobs OIDs are required');
 assert.match(input.database_container_id,/^[a-f0-9]{64}$/,'Immutable QA database container ID required');
 assert.ok(Number.isInteger(input.database_port)&&input.database_port>0&&input.database_port<=65535,'Valid QA loopback database port required');
 assert.match(input.runtime_dependencies_sha256,SHA,'Reviewed runtime dependencies hash required');
 assert.ok(input.node_executable.startsWith('/')&&!input.node_executable.includes('\0'),'Absolute Node executable identity required');assert.match(input.node_executable_sha256,SHA,'Reviewed Node executable hash required');
 assert.equal(input.queued_or_running,0,'QA has active or queued jobs');
 assert.equal(input.default_publication,DEFAULT,'QA default changed');
 assert.equal(input.migration_fingerprint_matches,true,'Migrations differ');
 assert.match(input.database_state_sha256,SHA,'A database snapshot digest is required');
 const expected=[{id:DEFAULT,sha256:DEFAULT_SHA},{id:ECA,sha256:ECA_SHA}].sort((a,b)=>a.id.localeCompare(b.id));
 assert.deepEqual([...input.publications].sort((a,b)=>a.id.localeCompare(b.id)),expected,'QA publication set changed');
 assert.match(input.checkout_fingerprint,SHA,'Invalid current source fingerprint');
 for(const service of [input.app,input.worker]) {
  assert.match(service.id,/^[a-f0-9]{12,64}$/,'Invalid container identity');
  assert.match(service.image_id,IMAGE,'Invalid image identity');
  assert.match(service.fingerprint,SHA,'Invalid runtime fingerprint');
 }
 assert.notEqual(input.app.id,input.worker.id,'App and worker must be distinct');
 assert.equal(input.app.id,input.expected_app_id,'App container differs from reviewed identity');
 assert.equal(input.worker.id,input.expected_worker_id,'Worker container differs from reviewed identity');
 assert.equal(input.app.image_id,input.worker.image_id,'App and worker use different rollback images');
 assert.equal(input.app.image_id,input.expected_rollback_image_id,'Rollback image differs from reviewed identity');
 assert.equal(input.app.fingerprint,input.worker.fingerprint,'App and worker use different runtime code');
 const appMounts=mountSignature(input.app.mounts),workerMounts=mountSignature(input.worker.mounts);
 assert.deepEqual(appMounts,workerMounts,'App and worker mounts differ');
 assert.deepEqual(appMounts,mountSignature(input.expected_mounts),'Runtime mounts differ from reviewed inventory');
 const bundles=appMounts.filter(m=>m.destination==='/app/data/bundles');
 assert.equal(bundles.length,1);assert.equal(bundles[0].type,'bind');assert.equal(bundles[0].rw,true,'QA bundle mount must be writable');
 const data=appMounts.filter(m=>m.destination==='/app/data');assert.equal(data.length,1);assert.equal(data[0].rw,false,'QA source mount must be read-only');
 const storage=appMounts.filter(m=>m.destination==='/app/var');assert.equal(storage.length,1);assert.equal(storage[0].type,'volume');
 const overlay=appMounts.filter(m=>m.destination==='/app/var/candidate-reconciliation');assert.equal(overlay.length,1);assert.equal(overlay[0].type,'bind');assert.equal(overlay[0].rw,false,'Reconciliation overlay must stay read-only');
 for(const [key,value] of Object.entries({build_growth_bytes:input.build_growth_bytes,host_free_bytes:input.host_free_bytes,docker_free_bytes:input.docker_free_bytes,reservation_bytes:input.reservation_bytes}))
  assert.ok(Number.isSafeInteger(value)&&value>=0,`Invalid ${key}`);
 assert.ok(input.build_growth_bytes>=12*GIB,'Image build requires at least the established 12 GiB growth allowance');
 assert.ok(input.reservation_bytes>=20*GIB,'The project disk reserve cannot be reduced');
 assert.ok(Math.min(input.host_free_bytes,input.docker_free_bytes)>=input.build_growth_bytes+input.reservation_bytes,'Insufficient capacity for build and reserve');
 return {
  project:PROJECT,base_publication:ECA,base_sha256:ECA_SHA,default_publication:DEFAULT,
  db_cluster_id:input.db_cluster_id,source_tree_sha256:input.checkout_fingerprint,
  rollback:{image_id:input.app.image_id,source_tree_sha256:input.app.fingerprint,app_id:input.app.id,worker_id:input.worker.id,mounts:appMounts},
  build:{target:'qa-cache-runtime',tag:`curriculos-abertos:qa-refresh-${input.checkout_fingerprint.slice(0,12)}`,growth_bytes:input.build_growth_bytes,reserve_bytes:input.reservation_bytes},
  required_verification:['same cluster and publications before and after','zero queued/running jobs','same mounts and volumes','new image and app/worker fingerprints match frozen checkout','default remains ca41','ECA pin remains readable','rollback image and original service configuration retained'],
  limitations:['Planning only; no resources allocated or runtime changed','Capacity is an estimate, not a measured peak','A recheck under the executor lease is required before any change'],
 };
}
