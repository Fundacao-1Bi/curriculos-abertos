/** Read-only classification primitive. No CLI, lease, credential lookup, ledger
 * mutation, resource release or recovery admission is provided here. A caller
 * must be an independently authenticated, watchdog-supervised recovery. */
import assert from 'node:assert/strict';
import {assertBarrierDatabase,assertExactBarrier,jobBarrierIdentity,readBarrierSignals,type BarrierPool,type JobBarrierIdentity} from './qa-runtime-job-barrier';

// Absence of these signals is not absence of a previously untracked object:
// the function may have been renamed and had both its marker and body changed.
// Keep the limited observation distinct from an absence or release proof.
export type BarrierReadResult='no-matching-objects'|'present-exact'|'uncertain';
export async function readBarrierState(pool:BarrierPool,identity:JobBarrierIdentity):Promise<BarrierReadResult>{
 let client:Awaited<ReturnType<BarrierPool['connect']>>|undefined;let begun=false,healthy=false;let classification:BarrierReadResult='uncertain';
 try{
  assert.deepEqual(identity,jobBarrierIdentity(identity.runId,identity.clusterId,identity.databaseOid,identity.jobsOid));
  client=await pool.connect();await client.query('BEGIN READ ONLY');begun=true;
  // Do not resolve catalog objects through a role-controlled search_path. The
  // application table is schema-qualified separately in every statement.
  await client.query('SET LOCAL search_path = pg_catalog, pg_temp');
  await client.query("SET LOCAL lock_timeout = '5s'");await client.query("SET LOCAL statement_timeout = '30s'");
  await assertBarrierDatabase(client,identity);await client.query('LOCK TABLE public.jobs IN ACCESS SHARE MODE');await assertBarrierDatabase(client,identity);
  // A function can be renamed or moved without losing its comment or body,
  // and a trigger can be renamed. Refuse to call a snapshot absent while any
  // matching function or any user-defined trigger on the reviewed jobs table
  // remains. Unrelated triggers conservatively make the result uncertain.
  const {functions,triggers}=await readBarrierSignals(client,identity);
  if(functions===0&&triggers===0)classification='no-matching-objects';
  else if(functions===1&&triggers===1){await assertExactBarrier(client,identity);classification='present-exact';}
  await client.query('COMMIT');begun=false;healthy=true;
 }catch{classification='uncertain';}
 finally{if(client){if(begun)try{await client.query('ROLLBACK');}catch{classification='uncertain';}try{client.release(healthy?undefined:true);}catch{classification='uncertain';}}}
 return classification;
}
