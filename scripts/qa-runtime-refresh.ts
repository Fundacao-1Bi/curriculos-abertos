/** Supervised refresh protocol. No CLI and no production Docker adapter is supplied.
 * The caller must provide an adapter that proves a quiescence barrier, executes
 * commands through QaRun and obtains database snapshots from the same QA cluster.
 */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {QaExecutor,type QaRun} from './qa-executor';
import {planRuntimeRefresh,type RuntimeRefreshInput} from './qa-runtime-refresh-plan';

export type RuntimeRefreshHooks = {
 /** Read current database/runtime/space; must not mutate anything. */
 inspect:()=>Promise<RuntimeRefreshInput>;
 /** Acquire a durable barrier; partial acquisition must remain discoverable by
  * the pre-registered resource even if this call throws or the process dies.
  * Retention must remain possible after QaRun has entered its aborted state. */
 acquireQuiescence:(qa:QaRun,resourceId:string)=>Promise<{identity:string;verify:()=>Promise<void>;release:()=>Promise<void>;retain:(reason:string)=>Promise<void>}>;
 /** Independently enforce and repeatedly prove preservation of non-jobs writes.
  * A point-in-time hash alone is not sufficient. */
 verifyOtherWritesProtected:(qa:QaRun)=>Promise<void>;
 /** Confirm the new image tag is absent before it is registered or built. */
 assertNewTagAvailable:(qa:QaRun,tag:string)=>Promise<void>;
 /** Build under QaRun watchdog, returning the image identity actually inspected. */
 build:(qa:QaRun,tag:string)=>Promise<{image_id:string;source_tree_sha256:string}>;
 /** Replace only app/worker in the preidentified QA project. */
 switchServices:(qa:QaRun,imageId:string)=>Promise<void>;
 /** Verify operational readiness without changing default or database. */
 verifyRuntime:(qa:QaRun)=>Promise<void>;
 /** Restore app/worker to the old image/config only while barrier still holds. */
 rollback:(qa:QaRun,oldImageId:string)=>Promise<void>;
};

export function runtimeRefreshIdentity(input:RuntimeRefreshInput,includeContainers:boolean) {
 const service=(s:RuntimeRefreshInput['app'])=>({...(includeContainers?{id:s.id}:{}),image_id:s.image_id,fingerprint:s.fingerprint,
  mounts:[...s.mounts].sort((a,b)=>a.destination.localeCompare(b.destination))});
 return {project:input.project,db_cluster_id:input.db_cluster_id,database_oid:input.database_oid,jobs_oid:input.jobs_oid,database_container_id:input.database_container_id,database_port:input.database_port,runtime_dependencies_sha256:input.runtime_dependencies_sha256,node_executable:input.node_executable,node_executable_sha256:input.node_executable_sha256,queued_or_running:input.queued_or_running,
  default_publication:input.default_publication,publications:[...input.publications].sort((a,b)=>a.id.localeCompare(b.id)),
  database_state_sha256:input.database_state_sha256,migration_fingerprint_matches:input.migration_fingerprint_matches,app:service(input.app),worker:service(input.worker)};
}

/** The hooks are deliberately mandatory: missing a real quiescence mechanism
 * is a blocker and must never fall back to stopping a shared worker.
 */
export async function runRuntimeRefresh(options:{owner:string;retainExistingProjects:string[];reviewedEvidenceJson:string;reviewedEvidenceSha256:string},hooks:RuntimeRefreshHooks,executor=new QaExecutor()) {
 assert.ok(options.owner.trim(),'A retention owner is required');
 assert.equal(options.retainExistingProjects.length,2,'Both preexisting QA projects must be classified');
 assert.match(options.reviewedEvidenceSha256,/^[a-f0-9]{64}$/,'Reviewed evidence hash is required');
 assert.equal(createHash('sha256').update(options.reviewedEvidenceJson).digest('hex'),options.reviewedEvidenceSha256,'Reviewed evidence hash differs');
 const reviewed=JSON.parse(options.reviewedEvidenceJson) as {format?:string;reviewer?:string;reviewed_at?:string;identity?:unknown;source_tree_sha256?:string};
 assert.equal(reviewed.format,'curriculos/qa-runtime-refresh-review-v1');
 assert.ok(typeof reviewed.reviewer==='string'&&reviewed.reviewer.trim()&&reviewed.reviewer!==options.owner,'A separate reviewer is required');
 assert.ok(typeof reviewed.reviewed_at==='string'&&Number.isFinite(Date.parse(reviewed.reviewed_at))&&Date.parse(reviewed.reviewed_at)<=Date.now(),'Invalid review time');
 return executor.run({kind:'sp-runtime-refresh',purpose:'Refresh existing QA app and worker without changing database/default',owner:options.owner,
  requiresDocker:true,acceptanceScope:'ACE-01/SP',retainExistingProjects:options.retainExistingProjects},async qa=>{
  const initial=await hooks.inspect(),plan=planRuntimeRefresh(initial);
  assert.deepEqual(runtimeRefreshIdentity(initial,true),reviewed.identity,'QA differs from independently reviewed evidence');
  assert.equal(plan.source_tree_sha256,reviewed.source_tree_sha256,'Checkout differs from independently reviewed evidence');
  assert.ok(options.retainExistingProjects.includes(plan.project),'The target QA is not classified');
  qa.reserve({required_free_bytes:plan.build.growth_bytes+plan.build.reserve_bytes,reserve_bytes:plan.build.reserve_bytes,stage:'QA runtime image build'});
  qa.setInputs({project:plan.project,base_publication:plan.base_publication,base_manifest_sha256:plan.base_sha256,
   reviewed_source_tree_sha256:plan.source_tree_sha256,rollback_image_id:plan.rollback.image_id,db_cluster_id:plan.db_cluster_id,
   database_container_id:initial.database_container_id,database_port:initial.database_port,runtime_dependencies_sha256:initial.runtime_dependencies_sha256,node_executable:initial.node_executable,node_executable_sha256:initial.node_executable_sha256,pre_refresh_database_state_sha256:initial.database_state_sha256,reviewed_identity_sha256:options.reviewedEvidenceSha256,
   reviewed_by:reviewed.reviewer!,reviewed_at:reviewed.reviewed_at!});
  await hooks.assertNewTagAvailable(qa,plan.build.tag);
  qa.registerResource({kind:'image',id:plan.rollback.image_id,project:plan.project,owned:false,disposition:'retain',metadata:{role:'rollback image'}});
  qa.registerResource({kind:'container',id:plan.rollback.app_id,project:plan.project,owned:false,disposition:'retain',metadata:{role:'previous QA app'}});
  qa.registerResource({kind:'container',id:plan.rollback.worker_id,project:plan.project,owned:false,disposition:'retain',metadata:{role:'previous QA worker'}});
  const newImage=qa.registerResource({kind:'image',id:plan.build.tag,project:plan.project,owned:true,disposition:'retain',metadata:{role:'new QA runtime image'}});
  const appResource=qa.registerResource({kind:'compose-service',id:`${plan.project}/app/${plan.build.tag}`,project:plan.project,owned:true,disposition:'retain',metadata:{role:'new QA app'}});
  const workerResource=qa.registerResource({kind:'compose-service',id:`${plan.project}/worker/${plan.build.tag}`,project:plan.project,owned:true,disposition:'retain',metadata:{role:'new QA worker'}});
  qa.recordReport('runtime-refresh-plan',plan);
  const barrierResource=qa.registerResource({kind:'qa-runtime-quiescence',id:`${plan.project}/quiescence/${plan.source_tree_sha256}`,
   project:plan.project,owned:true,disposition:'retain',metadata:{role:'durable no-new-jobs barrier',cluster_id:initial.db_cluster_id,database_oid:initial.database_oid,jobs_oid:initial.jobs_oid}});
  let barrier:Awaited<ReturnType<RuntimeRefreshHooks['acquireQuiescence']>>;
  try{
   barrier=await hooks.acquireQuiescence(qa,barrierResource);
   assert.ok(typeof barrier.identity==='string'&&barrier.identity.trim(),'Durable barrier identity is required');
   qa.markResource(barrierResource,'created',{barrier_identity:barrier.identity});
  }catch(error){
   qa.recordReport('runtime-refresh-quiescence-incomplete',{passed:false,project:plan.project,resource_id:barrierResource,
    action:'Retain and reconcile the preregistered barrier; do not infer absence from a failed acquisition'});
   throw error;
  }
  let switchStarted=false,safeToRelease=false,recoveryRecorded=false;
  try {
   await barrier.verify();await hooks.verifyOtherWritesProtected(qa);qa.throwIfAborted();safeToRelease=true;qa.checkpoint();
   qa.commandSync(process.execPath,['--import','tsx','scripts/ops-preflight.ts','--disk-only'],{timeout:60000});
   const image=await hooks.build(qa,plan.build.tag);
   qa.throwIfAborted();
   assert.match(image.image_id,/^sha256:[a-f0-9]{64}$/);assert.equal(image.source_tree_sha256,plan.source_tree_sha256,'Built image differs from frozen code');
   assert.notEqual(image.image_id,plan.rollback.image_id,'New runtime must not replace the retained rollback identity');
   qa.markResource(newImage,'retained',{image_id:image.image_id});
   await barrier.verify();await hooks.verifyOtherWritesProtected(qa);qa.throwIfAborted();qa.checkpoint();const beforeSwitch=await hooks.inspect();qa.throwIfAborted();
   assert.deepEqual(runtimeRefreshIdentity(beforeSwitch,true),runtimeRefreshIdentity(initial,true),'QA changed during build');
   assert.equal(beforeSwitch.checkout_fingerprint,plan.source_tree_sha256,'Source changed during build');
   assert.ok(Math.min(beforeSwitch.host_free_bytes,beforeSwitch.docker_free_bytes)>=plan.build.reserve_bytes,'Disk reserve reached');
   switchStarted=true;safeToRelease=false;await hooks.switchServices(qa,image.image_id);qa.throwIfAborted();
   await barrier.verify();await hooks.verifyOtherWritesProtected(qa);qa.throwIfAborted();await hooks.verifyRuntime(qa);qa.throwIfAborted();const after=await hooks.inspect();qa.throwIfAborted();
   qa.markResource(appResource,'retained',{container_id:after.app.id,image_id:after.app.image_id});
   qa.markResource(workerResource,'retained',{container_id:after.worker.id,image_id:after.worker.image_id});
   assert.equal(after.app.image_id,image.image_id);assert.equal(after.worker.image_id,image.image_id);
   assert.equal(after.app.fingerprint,plan.source_tree_sha256);assert.equal(after.worker.fingerprint,plan.source_tree_sha256);
   assert.deepEqual(runtimeRefreshIdentity({...after,app:initial.app,worker:initial.worker},false),runtimeRefreshIdentity(initial,false),'Database/default changed during refresh');
   assert.deepEqual(after.app.mounts.slice().sort((a,b)=>a.destination.localeCompare(b.destination)),plan.rollback.mounts);
   assert.deepEqual(after.worker.mounts.slice().sort((a,b)=>a.destination.localeCompare(b.destination)),plan.rollback.mounts);
   qa.recordReport('runtime-refresh-result',{passed:true,project:plan.project,old_image:plan.rollback.image_id,new_image:image.image_id,source_tree_sha256:plan.source_tree_sha256,database_state_sha256:after.database_state_sha256});
   safeToRelease=true;
   return {project:plan.project,old_image:plan.rollback.image_id,new_image:image.image_id};
  } catch(error) {
   if(switchStarted) {
    if(qa.signal.aborted){
     qa.recordReport('runtime-refresh-recovery-required',{passed:false,project:plan.project,rollback_image_id:plan.rollback.image_id,
      action:'Keep barrier and evidence; reconcile this run before a separate supervised recovery'});
     recoveryRecorded=true;
     throw error;
    }
    // Do not interrupt QA jobs if the barrier can no longer be proven.
    await barrier.verify();await hooks.verifyOtherWritesProtected(qa);qa.throwIfAborted();await hooks.rollback(qa,plan.rollback.image_id);qa.throwIfAborted();await hooks.verifyRuntime(qa);qa.throwIfAborted();
    const restored=await hooks.inspect();qa.throwIfAborted();assert.deepEqual(runtimeRefreshIdentity(restored,false),runtimeRefreshIdentity(initial,false),'Rollback did not restore QA state');
    qa.recordReport('runtime-refresh-rollback',{passed:true,project:plan.project,image_id:plan.rollback.image_id});
    safeToRelease=true;
   }
   throw error;
  } finally {
   if(qa.signal.aborted){
    if(switchStarted&&!recoveryRecorded)qa.recordReport('runtime-refresh-recovery-required',{passed:false,project:plan.project,rollback_image_id:plan.rollback.image_id,
     action:'Keep barrier and evidence; reconcile this run before a separate supervised recovery'});
    await barrier.retain('Executor aborted before verified release');qa.markResource(barrierResource,'retained',{released:false});
   }else if(safeToRelease){
    try{await barrier.verify();await hooks.verifyOtherWritesProtected(qa);qa.throwIfAborted();await barrier.release();qa.throwIfAborted();qa.markResource(barrierResource,'retained',{released:true});}
    catch(error){await barrier.retain('Unable to prove quiescence while releasing');throw error;}
   }else {await barrier.retain('Refresh or rollback state is uncertain');qa.markResource(barrierResource,'retained',{released:false});}
  }
 });
}
