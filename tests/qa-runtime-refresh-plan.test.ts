import test from 'node:test';
import assert from 'node:assert/strict';
import {planRuntimeRefresh,type RuntimeRefreshInput} from '../scripts/qa-runtime-refresh-plan';

const G=1024**3;
const mounts=[
 {type:'bind',source:'/work/data',destination:'/app/data',rw:false},
 {type:'bind',source:'/work/acceptance-bundles',destination:'/app/data/bundles',rw:true},
 {type:'volume',source:'/docker/storage',destination:'/app/var',rw:true},
 {type:'bind',source:'/work/overlay',destination:'/app/var/candidate-reconciliation',rw:false},
];
function fixture():RuntimeRefreshInput {
 const image='sha256:'+'a'.repeat(64),fingerprint='b'.repeat(64);
 return {project:'curriculos-abertos-clean-20261101183837-3cdaa4',db_cluster_id:'123456',expected_db_cluster_id:'123456',database_oid:'16384',jobs_oid:'16385',database_container_id:'3'.repeat(64),database_port:55437,runtime_dependencies_sha256:'f'.repeat(64),node_executable:'/reviewed/node',node_executable_sha256:'9'.repeat(64),queued_or_running:0,
  app:{id:'1'.repeat(64),image_id:image,fingerprint,mounts:structuredClone(mounts)},
  worker:{id:'2'.repeat(64),image_id:image,fingerprint,mounts:structuredClone(mounts)},
  expected_mounts:structuredClone(mounts),expected_rollback_image_id:image,expected_app_id:'1'.repeat(64),expected_worker_id:'2'.repeat(64),checkout_fingerprint:'c'.repeat(64),migration_fingerprint_matches:true,
  default_publication:'ca-41c0553542d47d558786',database_state_sha256:'e'.repeat(64),publications:[
   {id:'ca-41c0553542d47d558786',sha256:'23e96c1871d109c424a1f279ad30ad465bce82a6bcf0d9e1ae85d3e77ffff850'},
   {id:'ca-update-eca79f490623fc39addc954989d5e83f',sha256:'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'}],
  build_growth_bytes:12*G,reservation_bytes:20*G,host_free_bytes:40*G,docker_free_bytes:40*G};
}

test('pins existing QA, rollback image, mounts and capacity in a read-only plan',()=>{
 const input=fixture(),before=structuredClone(input),plan=planRuntimeRefresh(input);
 assert.deepEqual(input,before);assert.equal(plan.rollback.image_id,input.app.image_id);
 assert.equal(plan.base_sha256,'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952');
 assert.equal(plan.build.target,'qa-cache-runtime');assert.equal(plan.build.reserve_bytes,20*G);
});

test('rejects changed service identities, mounts, publications and insufficient capacity',()=>{
 const variants:Array<(v:RuntimeRefreshInput)=>void>=[
  v=>{v.queued_or_running=1;},v=>{v.migration_fingerprint_matches=false;},
  v=>{v.default_publication=v.publications[1].id;},v=>{v.publications.push({id:'unexpected',sha256:'a'.repeat(64)});},
  v=>{v.publications[1].sha256='d'.repeat(64);},v=>{v.worker.image_id='sha256:'+'d'.repeat(64);},
  v=>{v.expected_rollback_image_id='sha256:'+'d'.repeat(64);},v=>{v.worker.mounts[1].source='/other';},
  v=>{v.expected_db_cluster_id='654321';},v=>{v.expected_app_id='3'.repeat(64);},v=>{v.expected_worker_id='4'.repeat(64);},
  v=>{v.database_state_sha256='bad';},v=>{v.database_container_id='invalid';},v=>{v.database_port=0;},
  v=>{v.app.mounts[3].rw=true;v.worker.mounts[3].rw=true;},v=>{v.host_free_bytes=31*G;},
  v=>{v.docker_free_bytes=31*G;},v=>{v.reservation_bytes=19*G;},v=>{v.build_growth_bytes=11*G;},
 ];
 for(const alter of variants){const value=fixture();alter(value);assert.throws(()=>planRuntimeRefresh(value));}
});
