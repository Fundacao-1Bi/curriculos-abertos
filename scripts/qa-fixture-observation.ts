/** Sanitized point-in-time inspection only. Neither output proves isolation. */
import assert from 'node:assert/strict';
import {assertBarrierDatabase,type BarrierPool,type JobBarrierIdentity} from './qa-runtime-job-barrier';

export type FixtureRuntimeObservation={restart_policy:string;restart_maximum_retry_count:number;running:boolean;restarting:boolean;started_at:string;volume_consumers:{container_id:string;running:boolean}[]};
export function fixtureRuntimeObservation(target:any,containers:any[],volumeName:string):FixtureRuntimeObservation{
 assert.ok(target&&typeof target.Id==='string'&&/^[a-f0-9]{64}$/.test(target.Id));
 const policy=target.HostConfig?.RestartPolicy,state=target.State;
 assert.ok(policy&&['no','always','unless-stopped','on-failure'].includes(policy.Name));
 assert.ok(Number.isSafeInteger(policy.MaximumRetryCount)&&policy.MaximumRetryCount>=0);
 assert.ok(state&&typeof state.Running==='boolean'&&typeof state.Restarting==='boolean'&&typeof state.StartedAt==='string'&&Number.isFinite(Date.parse(state.StartedAt)));
 assert.ok(Array.isArray(containers)&&containers.length<=500);
 const ids=new Set<string>(),consumers:{container_id:string;running:boolean}[]=[];
 for(const c of containers){
  assert.ok(c&&typeof c.Id==='string'&&/^[a-f0-9]{64}$/.test(c.Id)&&!ids.has(c.Id)&&Array.isArray(c.Mounts)&&typeof c.State?.Running==='boolean');ids.add(c.Id);
  for(const m of c.Mounts)assert.ok(m&&typeof m.Type==='string'&&(m.Type!=='volume'||typeof m.Name==='string'));
  if(c.Mounts.some((m:any)=>m.Type==='volume'&&m.Name===volumeName))consumers.push({container_id:c.Id,running:c.State.Running});
 }
 assert.ok(ids.has(target.Id),'Target absent from all-container inspection');
 const current=containers.find(c=>c.Id===target.Id);
 assert.deepEqual(current.State,target.State,'Target state changed during inspection');
 assert.deepEqual(current.HostConfig?.RestartPolicy,policy,'Restart policy changed during inspection');
 assert.deepEqual(current.Mounts,target.Mounts,'Target mounts changed during inspection');
 return {restart_policy:policy.Name,restart_maximum_retry_count:policy.MaximumRetryCount,running:state.Running,restarting:state.Restarting,started_at:state.StartedAt,volume_consumers:consumers.sort((a,b)=>a.container_id.localeCompare(b.container_id))};
}

export type FixtureClientObservation={visibility:'superuser';other_client_backends:number}|{visibility:'unknown'};
/** pg_stat_activity can hide other sessions unless the querying role has enough
 * privilege. Require superuser rather than interpret partial visibility as zero. */
export async function fixtureClientObservation(pool:BarrierPool,identity:JobBarrierIdentity):Promise<FixtureClientObservation>{
 let client:Awaited<ReturnType<BarrierPool['connect']>>|undefined,begun=false,healthy=false;let observation:FixtureClientObservation={visibility:'unknown'};
 try{
  client=await pool.connect();await client.query('BEGIN READ ONLY');begun=true;
  await client.query('SET LOCAL search_path = pg_catalog, pg_temp');await client.query("SET LOCAL statement_timeout = '5s'");
  await assertBarrierDatabase(client,identity);
  const result=await client.query("SELECT r.rolsuper AS visible, (SELECT pg_catalog.count(*)::int FROM pg_catalog.pg_stat_activity a WHERE a.backend_type = 'client backend' AND a.pid <> pg_catalog.pg_backend_pid()) AS other_clients FROM pg_catalog.pg_roles r WHERE r.rolname = CURRENT_USER");
  assert.equal(result.rows.length,1);const row=result.rows[0] as {visible:unknown;other_clients:unknown};
  assert.equal(row.visible,true);assert.ok(typeof row.other_clients==='number'&&Number.isSafeInteger(row.other_clients)&&row.other_clients>=0);
  await client.query('COMMIT');begun=false;healthy=true;observation={visibility:'superuser',other_client_backends:Number(row.other_clients)};
 }catch{observation={visibility:'unknown'};}
 finally{if(client){if(begun)try{await client.query('ROLLBACK');}catch{observation={visibility:'unknown'};}try{client.release(healthy?undefined:true);}catch{observation={visibility:'unknown'};}}}
 return observation;
}
