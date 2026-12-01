import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import type {QaExecutor,QaRun} from '../scripts/qa-executor';
import {runRuntimeRefresh,runtimeRefreshIdentity,type RuntimeRefreshHooks} from '../scripts/qa-runtime-refresh';
import type {RuntimeRefreshInput} from '../scripts/qa-runtime-refresh-plan';
import {jobBarrierRefreshHook} from '../scripts/qa-runtime-job-barrier-adapter';

const G=1024**3,old='sha256:'+'a'.repeat(64),next='sha256:'+'d'.repeat(64),project='curriculos-abertos-clean-20261101183837-3cdaa4';
const mounts=[{type:'bind',source:'/data',destination:'/app/data',rw:false},{type:'bind',source:'/bundles',destination:'/app/data/bundles',rw:true},
 {type:'volume',source:'/storage',destination:'/app/var',rw:true},{type:'bind',source:'/overlay',destination:'/app/var/candidate-reconciliation',rw:false}];
function fixture():RuntimeRefreshInput{return {project,db_cluster_id:'123',expected_db_cluster_id:'123',database_oid:'16384',jobs_oid:'16385',database_container_id:'3'.repeat(64),database_port:55437,runtime_dependencies_sha256:'f'.repeat(64),node_executable:'/reviewed/node',node_executable_sha256:'9'.repeat(64),queued_or_running:0,
 app:{id:'1'.repeat(64),image_id:old,fingerprint:'b'.repeat(64),mounts:structuredClone(mounts)},
 worker:{id:'2'.repeat(64),image_id:old,fingerprint:'b'.repeat(64),mounts:structuredClone(mounts)},
 expected_mounts:structuredClone(mounts),expected_rollback_image_id:old,expected_app_id:'1'.repeat(64),expected_worker_id:'2'.repeat(64),
 checkout_fingerprint:'c'.repeat(64),migration_fingerprint_matches:true,database_state_sha256:'e'.repeat(64),default_publication:'ca-41c0553542d47d558786',
 publications:[{id:'ca-41c0553542d47d558786',sha256:'23e96c1871d109c424a1f279ad30ad465bce82a6bcf0d9e1ae85d3e77ffff850'},
 {id:'ca-update-eca79f490623fc39addc954989d5e83f',sha256:'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'}],
 build_growth_bytes:12*G,reservation_bytes:20*G,host_free_bytes:40*G,docker_free_bytes:40*G};}

function scenario(fail:'none'|'after-switch'|'barrier-lost'|'other-writes-lost'|'db-drift'|'review-drift'|'acquire-fails'|'executor-aborted'|'silent-abort'='none',realAdapter=false) {
 let current=fixture(),switched=false;const events:string[]=[];
 const controller=new AbortController();
 const record={id:'qa-sp-runtime-refresh-11111111-1111-4111-8111-111111111111',kind:'sp-runtime-refresh',inputs:{} as Record<string,unknown>,resources:[] as Array<{id:string;status:string;metadata:Record<string,unknown>}>};
 const qa={record,reserve:()=>events.push('reserve'),setInputs:(values:Record<string,unknown>)=>Object.assign(record.inputs,values),registerResource:(r:{id:string;metadata?:Record<string,unknown>})=>{events.push('register:'+r.id);record.resources.push({...r,status:'planned',metadata:r.metadata??{}});return r.id;},
  recordReport:(name:string)=>events.push('report:'+name),checkpoint:()=>events.push('checkpoint'),markResource:(id:string,status:string,metadata?:Record<string,unknown>)=>{const r=record.resources.find(row=>row.id===id)!;r.status=status;Object.assign(r.metadata,metadata);},
  updateResource:(id:string,update:{metadata:Record<string,unknown>})=>Object.assign(record.resources.find(row=>row.id===id)!.metadata,update.metadata),
  signal:controller.signal,throwIfAborted:()=>{if(controller.signal.aborted)throw Error('executor aborted');},commandSync:()=>{events.push('preflight');return '';}} as unknown as QaRun;
 const executor={run:async(opts:{acceptanceScope:string},body:(q:QaRun)=>Promise<unknown>)=>{assert.equal(opts.acceptanceScope,'ACE-01/SP');return body(qa);}} as unknown as QaExecutor;
 const hooks:RuntimeRefreshHooks={verifyOtherWritesProtected:async()=>{events.push('other-writes-protected');if(fail==='other-writes-lost'&&switched)throw Error('Other writes are not protected');},inspect:async()=>structuredClone(current),assertNewTagAvailable:async()=>{events.push('tag-check');},
  acquireQuiescence:async()=>{events.push('acquire');if(fail==='acquire-fails')throw Error('partial acquisition');return {identity:'fixture-barrier',verify:async()=>{events.push('barrier');if(fail==='barrier-lost'&&switched)throw Error('barrier lost');},release:async()=>{events.push('release');},retain:async()=>{events.push('retain-barrier');}};},
  build:async()=>{events.push('build');return {image_id:next,source_tree_sha256:'c'.repeat(64)};},
  switchServices:async()=>{events.push('switch');switched=true;current.app.image_id=next;current.worker.image_id=next;current.app.fingerprint='c'.repeat(64);current.worker.fingerprint='c'.repeat(64);if(fail==='db-drift')current.database_state_sha256='f'.repeat(64);if(fail==='executor-aborted'){controller.abort();throw Error('watchdog failure');}if(fail==='silent-abort')controller.abort();},
  verifyRuntime:async()=>{events.push('verify');if(fail==='after-switch'&&switched)throw Error('readiness failed');},
  rollback:async(_qa,id)=>{events.push('rollback');assert.equal(id,old);current=fixture();switched=false;}};
 if(realAdapter)hooks.acquireQuiescence=jobBarrierRefreshHook(async(_qa,operation,identity)=>{
  events.push('transport:'+operation);assert.equal(identity.clusterId,'123');assert.equal(identity.databaseOid,'16384');assert.equal(identity.jobsOid,'16385');
 });
 const reviewedEvidenceJson=JSON.stringify({format:'curriculos/qa-runtime-refresh-review-v1',reviewer:'independent fixture reviewer',reviewed_at:'2026-01-01T00:00:00Z',identity:runtimeRefreshIdentity(current,true),source_tree_sha256:current.checkout_fingerprint});
 const reviewedEvidenceSha256=createHash('sha256').update(reviewedEvidenceJson).digest('hex');
 if(fail==='review-drift'){current.db_cluster_id='999';current.expected_db_cluster_id='999';}
 return {events,run:()=>runRuntimeRefresh({owner:'fixture',retainExistingProjects:[project,'curriculos-abertos-clean-other'],reviewedEvidenceJson,reviewedEvidenceSha256},hooks,executor)};
}

test('refresh protocol reserves and registers before build and verifies unchanged database',async()=>{
 const s=scenario();const result=await s.run();assert.equal(result.new_image,next);
 assert.ok(s.events.indexOf('reserve')<s.events.indexOf('build'));
 assert.ok(s.events.indexOf('tag-check')<s.events.indexOf('build'));
 assert.ok(s.events.indexOf('preflight')<s.events.indexOf('build'));
 assert.ok(s.events.indexOf('switch')>s.events.indexOf('build'));assert.ok(!s.events.includes('rollback'));
});

test('refresh preregistration binds the reviewed database identities to the concrete hook',async()=>{
 const s=scenario('none',true);await s.run();
 assert.ok(s.events.findIndex(x=>x.includes('/quiescence/'))<s.events.indexOf('transport:acquire'));
 assert.ok(s.events.includes('transport:verify'));assert.ok(s.events.includes('transport:release'));
 assert.ok(s.events.indexOf('transport:release')<s.events.indexOf('transport:verify-absent'));
});

test('runtime or database failure triggers checked rollback while quiescence remains valid',async()=>{
 for(const failure of ['after-switch','db-drift'] as const){const s=scenario(failure);await assert.rejects(s.run());assert.ok(s.events.includes('rollback'));assert.ok(s.events.includes('report:runtime-refresh-rollback'));assert.equal(s.events.at(-1),'release');}
});

test('lost quiescence prevents an unsafe rollback and propagates failure',async()=>{
 const s=scenario('barrier-lost');await assert.rejects(s.run(),/barrier lost/);assert.ok(!s.events.includes('rollback'));assert.ok(!s.events.includes('release'));assert.equal(s.events.at(-1),'retain-barrier');
});

test('loss of protection for other writes retains the barrier and prevents rollback',async()=>{
 const s=scenario('other-writes-lost');await assert.rejects(s.run(),/Other writes are not protected/);
 assert.ok(!s.events.includes('rollback'));assert.ok(!s.events.includes('release'));assert.equal(s.events.at(-1),'retain-barrier');
});

test('refuses identity drift against separately pinned review before allocating',async()=>{
 const s=scenario('review-drift');await assert.rejects(s.run(),/independently reviewed evidence/);assert.ok(!s.events.includes('reserve'));assert.ok(!s.events.includes('build'));
});

test('preregisters a durable barrier and retains evidence on partial acquisition',async()=>{
 const s=scenario('acquire-fails');await assert.rejects(s.run(),/partial acquisition/);
 assert.ok(s.events.findIndex(x=>x.includes('/quiescence/'))<s.events.indexOf('acquire'));
 assert.ok(s.events.includes('report:runtime-refresh-quiescence-incomplete'));assert.ok(!s.events.includes('build'));
});

test('aborted executor never attempts rollback through the same failed run',async()=>{
 const s=scenario('executor-aborted');await assert.rejects(s.run(),/watchdog failure/);
 assert.ok(!s.events.includes('rollback'));assert.ok(!s.events.includes('release'));
 assert.ok(s.events.includes('report:runtime-refresh-recovery-required'));assert.equal(s.events.at(-1),'retain-barrier');
});

test('abort signal without a thrown hook error never releases the barrier',async()=>{
 const s=scenario('silent-abort');await assert.rejects(s.run(),/executor aborted/);
 assert.ok(!s.events.includes('rollback'));assert.ok(!s.events.includes('release'));
 assert.ok(s.events.includes('report:runtime-refresh-recovery-required'));assert.equal(s.events.at(-1),'retain-barrier');
});
