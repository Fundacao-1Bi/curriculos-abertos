/** Durable PostgreSQL jobs-write barrier for a reviewed QA refresh.
 *
 * This primitive does not connect to a database or acquire a QaExecutor lease.
 * Its caller must first register the barrier resource, authenticate the QA
 * container/database/cluster and execute these operations under that lease.
 * A trigger is durable across loss of the client: a failed or interrupted
 * refresh must leave it in place until a separately supervised recovery.
 */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';

export interface BarrierClient {
 query(text:string, values?:unknown[]):Promise<{rows:Record<string,unknown>[]}>;
 release(error?:Error|boolean):void;
}
/** `connect()` must return a dedicated pg PoolClient until release(). Never pass Pool.query as a client. */
export interface BarrierPool { connect():Promise<BarrierClient>; }
export type JobBarrierIdentity={runId:string;clusterId:string;databaseOid:string;jobsOid:string;functionName:string;triggerName:string;marker:string};

export const JOB_BARRIER_BODY="BEGIN RAISE EXCEPTION 'QA runtime refresh in progress; job mutations are temporarily unavailable' USING ERRCODE = '55000'; END;";
const BODY=JOB_BARRIER_BODY;
const PROJECT_RUN=/^qa-sp-runtime-refresh-[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;

/** Names are deterministic and derive from a registered run and cluster, not caller SQL. */
export function jobBarrierIdentity(runId:string,clusterId:string,databaseOid:string,jobsOid:string):JobBarrierIdentity {
 assert.match(runId,PROJECT_RUN,'Invalid refresh run identity');
 assert.match(clusterId,/^[0-9]{1,32}$/,'Invalid PostgreSQL cluster identity');
 for(const oid of [databaseOid,jobsOid])assert.match(oid,/^[1-9][0-9]{0,9}$/,'Invalid PostgreSQL object identity');
 const digest=createHash('sha256').update(`${runId}\0${clusterId}\0${databaseOid}\0${jobsOid}`).digest('hex');
 return {runId,clusterId,databaseOid,jobsOid,functionName:`qa_refresh_${digest.slice(0,24)}`,triggerName:`qa_refresh_${digest.slice(0,24)}`,
  marker:`curriculos/qa-runtime-quiescence-v1:${runId}:${clusterId}:${digest}`};
}
function validated(identity:JobBarrierIdentity) {
 assert.deepEqual(identity,jobBarrierIdentity(identity.runId,identity.clusterId,identity.databaseOid,identity.jobsOid),'Barrier identity was changed');
 return identity;
}
function sqlIdentifier(value:string) {
 assert.match(value,/^qa_refresh_[a-f0-9]{24}$/,'Unsafe barrier identifier');
 return `"${value}"`;
}
export async function assertBarrierDatabase(client:BarrierClient,identity:JobBarrierIdentity) {
 const q=await client.query("SELECT pg_catalog.current_database() AS database, current_user AS role, (pg_catalog.pg_control_system()).system_identifier::text AS cluster, (SELECT oid::text FROM pg_catalog.pg_database WHERE datname=pg_catalog.current_database()) AS database_oid, pg_catalog.to_regclass('public.jobs')::oid::text AS jobs_oid");
 assert.equal(q.rows.length,1);const row=q.rows[0];
 assert.equal(row.database,'curriculos_qa','Barrier refuses non-QA database');
 assert.equal(row.role,'curriculos_qa','Barrier refuses non-QA role');
 assert.equal(row.cluster,identity.clusterId,'Barrier cluster identity changed');
 assert.equal(row.database_oid,identity.databaseOid,'Barrier database identity changed');
 assert.equal(row.jobs_oid,identity.jobsOid,'Barrier jobs table identity changed');
}
export async function assertExactBarrier(client:BarrierClient,identity:JobBarrierIdentity) {
 const result=await client.query(`SELECT p.prosrc, p.prorettype::regtype::text AS return_type, l.lanname,
  pg_catalog.obj_description(p.oid,'pg_proc') AS marker, t.tgtype::int AS trigger_type, t.tgenabled,
  t.tgisinternal, t.tgfoid=p.oid AS same_function, t.tgqual IS NULL AS unconditional,
  t.tgnargs, t.tgconstraint::text AS constraint_oid, p.prosecdef, p.proconfig IS NULL AS default_config,
  p.provolatile, p.prokind, p.proowner=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=current_user) AS owned_by_current_role
  FROM pg_catalog.pg_trigger t JOIN pg_catalog.pg_class c ON c.oid=t.tgrelid JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
  JOIN pg_catalog.pg_proc p ON p.oid=t.tgfoid JOIN pg_catalog.pg_namespace pn ON pn.oid=p.pronamespace
  JOIN pg_catalog.pg_language l ON l.oid=p.prolang
  WHERE n.nspname='public' AND c.relname='jobs' AND t.tgname=$1
    AND pn.nspname='public' AND p.proname=$2 AND p.pronargs=0`,[identity.triggerName,identity.functionName]);
 assert.equal(result.rows.length,1,'QA jobs barrier is missing or ambiguous');
 const row=result.rows[0];assert.equal(row.prosrc,BODY,'QA jobs barrier body changed');
 assert.equal(row.return_type,'trigger');assert.equal(row.lanname,'plpgsql');assert.equal(row.marker,identity.marker);
 assert.equal(row.trigger_type,62,'QA jobs barrier events changed');assert.equal(row.tgenabled,'A','QA jobs barrier is not ALWAYS enabled');
 assert.equal(row.tgisinternal,false);assert.equal(row.same_function,true);
 assert.equal(row.unconditional,true,'QA jobs barrier has a conditional trigger');assert.equal(row.tgnargs,0);
 assert.equal(row.constraint_oid,'0');assert.equal(row.prosecdef,false);assert.equal(row.default_config,true);
 assert.equal(row.provolatile,'v');assert.equal(row.prokind,'f');assert.equal(row.owned_by_current_role,true);
}
/** Conservative catalog signals only: modified unmarked orphan functions are
 * not identifiable, and a snapshot cannot fence clients after the read. */
export async function readBarrierSignals(client:BarrierClient,identity:JobBarrierIdentity) {
 const result=await client.query("SELECT (SELECT pg_catalog.count(*) FROM pg_catalog.pg_proc p WHERE p.proname OPERATOR(pg_catalog.~) '^qa_refresh_[a-f0-9]{24}$' OR pg_catalog.obj_description(p.oid,'pg_proc')=$1 OR p.prosrc=$2)::int AS functions, (SELECT pg_catalog.count(*) FROM pg_catalog.pg_trigger t WHERE t.tgrelid=$3::pg_catalog.oid AND NOT t.tgisinternal)::int AS triggers",[identity.marker,JOB_BARRIER_BODY,identity.jobsOid]);
 assert.equal(result.rows.length,1);
 const {functions,triggers}=result.rows[0];
 assert.ok(Number.isSafeInteger(functions)&&Number(functions)>=0);
 assert.ok(Number.isSafeInteger(triggers)&&Number(triggers)>=0);
 return {functions:Number(functions),triggers:Number(triggers)};
}
const assertDatabase=assertBarrierDatabase;
const assertBarrier=assertExactBarrier;
async function assertNoActive(client:BarrierClient) {
 const result=await client.query("SELECT count(*)::text AS count FROM public.jobs WHERE status IN ('queued','running')");
 assert.equal(result.rows.length,1);assert.equal(result.rows[0].count,'0','QA has queued or running jobs');
}
async function transaction<T>(pool:BarrierPool,action:(client:BarrierClient)=>Promise<T>):Promise<T> {
 const client=await pool.connect();let began=false,failed=false;
 try {await client.query('BEGIN');began=true;await client.query('SET LOCAL search_path = pg_catalog, pg_temp');await client.query("SET LOCAL lock_timeout = '5s'");await client.query("SET LOCAL statement_timeout = '30s'");const result=await action(client);await client.query('COMMIT');return result;}
 catch(error){failed=true;if(began)try{await client.query('ROLLBACK');}catch{/* unknown state is retained for adjudication */}throw error;}
 finally {client.release(failed ? true : undefined);}
}
/** Atomically lock jobs, reject active work, then install a persistent fail-closed trigger. */
export async function acquireJobBarrier(pool:BarrierPool,identity:JobBarrierIdentity):Promise<void> {
 validated(identity);const fn=sqlIdentifier(identity.functionName),trigger=sqlIdentifier(identity.triggerName);
 await transaction(pool,async(client)=>{
  await assertDatabase(client,identity);
  await client.query('LOCK TABLE public.jobs IN ACCESS EXCLUSIVE MODE');await assertDatabase(client,identity);
  await assertNoActive(client);
  // Any user trigger on jobs causes a deliberate conservative refusal; this
  // also detects renamed triggers and marker/body-preserving functions moved
  // outside public. It is not an isolation boundary against external DDL.
  const existing=await readBarrierSignals(client,identity);
  assert.equal(existing.functions,0,'Matching barrier function already exists');assert.equal(existing.triggers,0,'User trigger already exists on jobs');
  // Marker is derived exclusively from the validated run/cluster and contains no quotes.
  await client.query(`CREATE FUNCTION public.${fn}() RETURNS trigger LANGUAGE plpgsql AS $qa$${BODY}$qa$`);
  await client.query(`COMMENT ON FUNCTION public.${fn}() IS '${identity.marker}'`);
  await client.query(`CREATE TRIGGER ${trigger} BEFORE INSERT OR UPDATE OR DELETE OR TRUNCATE ON public.jobs FOR EACH STATEMENT EXECUTE FUNCTION public.${fn}()`);
  await client.query(`ALTER TABLE public.jobs ENABLE ALWAYS TRIGGER ${trigger}`);
  await assertBarrier(client,identity);
 });
}
/** Inspect under lock; absence or any changed trigger/function fails closed. */
export async function verifyJobBarrier(pool:BarrierPool,identity:JobBarrierIdentity):Promise<void> {
 validated(identity);
 await transaction(pool,async(client)=>{await assertDatabase(client,identity);await client.query('LOCK TABLE public.jobs IN ACCESS SHARE MODE');await assertDatabase(client,identity);await assertBarrier(client,identity);await assertNoActive(client);});
}
/** Only call after explicit verified refresh or rollback; uncertain COMMIT requires adjudication. */
export async function releaseJobBarrier(pool:BarrierPool,identity:JobBarrierIdentity):Promise<void> {
 validated(identity);const fn=sqlIdentifier(identity.functionName),trigger=sqlIdentifier(identity.triggerName);
 await transaction(pool,async(client)=>{await assertDatabase(client,identity);await client.query('LOCK TABLE public.jobs IN ACCESS EXCLUSIVE MODE');await assertDatabase(client,identity);await assertBarrier(client,identity);await assertNoActive(client);
  await client.query(`DROP TRIGGER ${trigger} ON public.jobs`);await client.query(`DROP FUNCTION public.${fn}()`);
 });
}

/** Read back conservative catalog signals on the reviewed cluster and table.
 * This does not establish fencing or absence of fully modified orphan objects. */
export async function verifyJobBarrierAbsent(pool:BarrierPool,identity:JobBarrierIdentity):Promise<void> {
 validated(identity);
 await transaction(pool,async(client)=>{
  await assertDatabase(client,identity);await client.query('LOCK TABLE public.jobs IN ACCESS SHARE MODE');await assertDatabase(client,identity);
  const signals=await readBarrierSignals(client,identity);
  assert.equal(signals.functions,0,'Matching barrier function remains');assert.equal(signals.triggers,0,'User trigger remains on jobs');
 });
}
