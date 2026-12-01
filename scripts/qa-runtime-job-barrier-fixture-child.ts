/** Watchdog-owned child for the dedicated synthetic PostgreSQL barrier fixture.
 * It refuses to connect unless an active executor ledger, the watchdog PID
 * proofs and the freshly owned ca-tests container/volume all agree.
 */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {realpathSync} from 'node:fs';
import {join,dirname,resolve} from 'node:path';
import {execFileSync} from 'node:child_process';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import pg from 'pg';
import {processIdentity} from './qa-executor';
import {acquireJobBarrier,verifyJobBarrier,releaseJobBarrier,jobBarrierIdentity,type BarrierPool} from './qa-runtime-job-barrier';
import {readPrivateProof} from './qa-private-proof';

type Identity={pid:number;start:string;host:string};
function same(a:Identity|null,b:Identity|undefined){return !!a&&!!b&&a.pid===b.pid&&a.start===b.start&&a.host===b.host;}
function privateJson(path:string){return JSON.parse(readPrivateProof(path).toString('utf8'));}
function parentPid(pid:number){return Number(execFileSync('ps',['-p',String(pid),'-o','ppid='],{encoding:'utf8',timeout:5000}).trim());}
async function verifiedContext(crashChild=false){
 const root=realpathSync(process.env.QA_EXECUTOR_ROOT??''),runId=process.env.QA_EXECUTOR_RUN_ID??'',token=process.env.QA_EXECUTOR_TOKEN??'';
 assert.match(runId,/^qa-tests-[a-f0-9-]{36}$/);assert.ok(token);const directory=join(root,'var/jobs',runId);
 assert.equal(realpathSync(directory),directory,'QA run path changed');
 const lease=privateJson(join(root,'var/qa-executor.lock.json')),record=privateJson(join(directory,'retention.json'));
 const digest=createHash('sha256').update(token).digest('hex');assert.equal(record.kind,'tests');assert.equal(record.status,'running');
 assert.equal(record.id,runId);assert.equal(lease.run_id,runId);assert.equal(record.root,root);assert.equal(lease.root,root);
 assert.equal(record.token_sha256,digest);assert.equal(lease.token_sha256,digest);assert.deepEqual(record.process,lease.process);
 assert.ok(same(processIdentity(record.process.pid),record.process),'QA owner is not live');
 const fixturePid=crashChild?process.ppid:process.pid;
 const watchdogPid=crashChild?parentPid(fixturePid):process.ppid;
 assert.equal(parentPid(watchdogPid),record.process.pid,'Watchdog parent differs from QA owner');
 const group=Number(execFileSync('ps',['-p',String(process.pid),'-o','pgid='],{encoding:'utf8',timeout:5000}).trim());assert.equal(group,fixturePid,'Fixture child must remain in the watchdog-owned process group');
 let authenticated=false;
 for(let attempt=0;attempt<60&&!authenticated;attempt++){
  for(const resource of record.resources??[]){
   const ready=resource.metadata?.watchdog_ready_path,child=resource.metadata?.watchdog_child_path;
   if(resource.kind!=='process'||resource.owned!==true||typeof ready!=='string'||typeof child!=='string')continue;
   if(dirname(resolve(ready))!==directory||dirname(resolve(child))!==directory)continue;
   try{
    const a=privateJson(ready),b=privateJson(child);
    if(a.schema==='curriculos/qa-command-watchdog-v1'&&b.schema===a.schema&&a.run_id===runId&&b.run_id===runId&&
     same(processIdentity(watchdogPid),a.process)&&same(processIdentity(fixturePid),b.process)&&
     JSON.stringify(a.process)===JSON.stringify(b.parent)&&JSON.stringify(a.parent)===JSON.stringify(record.process)&&b.process_group===fixturePid){authenticated=true;break;}
   }catch{/* watchdog may still be writing its child proof */}
  }
  if(!authenticated)await new Promise(r=>setTimeout(r,50));
 }
 assert.ok(authenticated,'Registered watchdog child proof unavailable');
 const container=process.env.QA_BARRIER_FIXTURE_CONTAINER??'',volume=process.env.QA_BARRIER_FIXTURE_VOLUME??'',resourceId=process.env.QA_BARRIER_FIXTURE_RESOURCE??'';
 assert.match(container,/^[a-f0-9]{64}$/);assert.match(volume,/^ca-tests-data-[a-f0-9]{12}$/);
 const containers=(record.resources??[]).filter((r:{kind:string;owned:boolean;status:string;metadata?:Record<string,unknown>})=>r.kind==='container'&&r.owned===true&&r.status==='created'&&r.metadata?.container_id===container);
 const volumes=(record.resources??[]).filter((r:{kind:string;id:string;owned:boolean;status:string})=>r.kind==='volume'&&r.id===volume&&r.owned===true&&r.status==='created');
 const barriers=(record.resources??[]).filter((r:{kind:string;id:string;owned:boolean;status:string;metadata?:Record<string,unknown>})=>r.kind==='qa-runtime-quiescence'&&r.id===resourceId&&r.owned===true&&r.status==='planned'&&r.metadata?.container_id===container);
 assert.equal(containers.length,1);assert.equal(volumes.length,1);assert.equal(barriers.length,1);
 const details=JSON.parse(execFileSync('docker',['inspect',container],{encoding:'utf8',timeout:10000})) as Array<{Id:string;Name:string;Config:{Labels:Record<string,string>};Mounts:Array<{Type:string;Name?:string;Destination:string}>;NetworkSettings:{Ports:Record<string,Array<{HostIp:string;HostPort:string}>|null>}}>;
 assert.equal(details.length,1);assert.equal(details[0].Id,container);assert.match(details[0].Name,/^\/ca-tests-[a-f0-9]{12}$/);
 assert.equal(details[0].Config.Labels['org.curriculos-abertos.qa-run'],runId);
 assert.ok(details[0].Mounts.some(m=>m.Type==='volume'&&m.Name===volume&&m.Destination==='/var/lib/postgresql/data'));
 const port=process.env.QA_BARRIER_FIXTURE_PORT??'';assert.match(port,/^[0-9]{1,5}$/);assert.ok(Number(port)>0&&Number(port)<=65535);
 assert.deepEqual(details[0].NetworkSettings.Ports['5432/tcp'],[{HostIp:'127.0.0.1',HostPort:port}]);
 return {runId,cluster:process.env.QA_BARRIER_FIXTURE_CLUSTER??'',port:Number(port),password:process.env.QA_BARRIER_FIXTURE_PASSWORD??''};
}
function adapter(pool:pg.Pool):BarrierPool{return{connect:async()=>{const c=await pool.connect();return{query:async(text,values)=>({rows:(await c.query(text,values)).rows}),release:error=>c.release(error)};}};}
/** Synthetic loss of COMMIT acknowledgement, before or after PostgreSQL executes it. */
function uncertainCommitAdapter(pool:pg.Pool,when:'before'|'after'):BarrierPool{return{connect:async()=>{
 const c=await pool.connect();return{
  query:async(text,values)=>{
   if(text==='COMMIT'&&when==='before')throw Error('synthetic commit acknowledgement lost before execution');
   const result=await c.query(text,values);
   if(text==='COMMIT'&&when==='after')throw Error('synthetic commit acknowledgement lost after execution');
   return {rows:result.rows};
  },release:error=>c.release(error),
 };
}};}
function expectedError(error:unknown,code:string){assert.equal((error as {code?:string}).code,code,'Unexpected PostgreSQL error');}
async function crashAcquirer(){
 const context=await verifiedContext(true);
 const pool=new pg.Pool({host:'127.0.0.1',port:context.port,user:'curriculos_qa',database:'curriculos_qa',password:context.password,connectionTimeoutMillis:1000});
 const info=await pool.query("SELECT (pg_control_system()).system_identifier::text AS cluster,(SELECT oid::text FROM pg_database WHERE datname=current_database()) AS db_oid,'public.jobs'::regclass::oid::text AS jobs_oid");
 assert.equal(info.rows[0].cluster,context.cluster);
 const identity=jobBarrierIdentity(`qa-sp-runtime-refresh-${context.runId.slice(-36)}`,context.cluster,String(info.rows[0].db_oid),String(info.rows[0].jobs_oid));
 await acquireJobBarrier(adapter(pool),identity);
 console.log('barrier-committed');
 await new Promise<void>(()=>{setInterval(()=>{},1000);});
}
async function killAcquirerAfterCommit(){
 const child=spawn(process.execPath,['--import','tsx',fileURLToPath(import.meta.url),'--crash-acquirer'],{stdio:['ignore','pipe','pipe'],env:process.env});
 let stderr='';child.stderr.on('data',(chunk:Buffer)=>{stderr+=chunk.toString();});
 const closed=new Promise<{code:number|null;signal:NodeJS.Signals|null}>((resolve,reject)=>{child.once('error',reject);child.once('close',(code,signal)=>resolve({code,signal}));});
 let timer:ReturnType<typeof setTimeout>|undefined;
 try{
  await Promise.race([
   new Promise<void>((resolve,reject)=>{let data='';child.stdout.on('data',(chunk:Buffer)=>{data+=chunk.toString();if(data.includes('barrier-committed'))resolve();});child.once('error',reject);child.once('close',()=>reject(Error('Acquirer exited before commit: '+stderr)));}),
   new Promise<never>((_,reject)=>{timer=setTimeout(()=>reject(Error('Acquirer timed out')),15000);}),
  ]);
  assert.equal(child.kill('SIGKILL'),true,'Unable to terminate fixture acquirer');
  const exit=await closed;assert.equal(exit.signal,'SIGKILL','Fixture acquirer did not terminate by SIGKILL');
 }finally{if(timer)clearTimeout(timer);if(child.exitCode===null&&child.signalCode===null)child.kill('SIGKILL');await closed;}
}
async function run(){
 const context=await verifiedContext();assert.match(context.cluster,/^[0-9]+$/);assert.match(context.password,/^[a-f0-9]{64}$/);
 const config={host:'127.0.0.1',port:context.port,user:'curriculos_qa',database:'curriculos_qa',password:context.password,connectionTimeoutMillis:1000};
 let pool=new pg.Pool(config);
 try{
  const info=await pool.query("SELECT current_database() AS db,current_user AS role,(pg_control_system()).system_identifier::text AS cluster,(SELECT oid::text FROM pg_database WHERE datname=current_database()) AS db_oid,to_regclass('public.jobs') AS jobs");
  assert.equal(info.rows[0].db,'curriculos_qa');assert.equal(info.rows[0].role,'curriculos_qa');assert.equal(info.rows[0].cluster,context.cluster);assert.equal(info.rows[0].jobs,null,'Fixture database is not empty');
  await pool.query('CREATE TABLE public.jobs(id integer PRIMARY KEY,status text NOT NULL)');
  const jobsOid=String((await pool.query("SELECT 'public.jobs'::regclass::oid::text AS oid")).rows[0].oid);
  const identity=jobBarrierIdentity(`qa-sp-runtime-refresh-${context.runId.slice(-36)}`,context.cluster,String(info.rows[0].db_oid),jobsOid);
  await pool.query("INSERT INTO public.jobs VALUES (1,'queued')");await assert.rejects(acquireJobBarrier(adapter(pool),identity),/queued or running/);await pool.query('DELETE FROM public.jobs');
  // An uncommitted enqueue holds a table lock; acquisition must wait, then
  // reject the now-committed queued job instead of observing a stale zero.
  const enqueuer=await pool.connect();let settled=false;
  try{
   await enqueuer.query('BEGIN');await enqueuer.query("INSERT INTO public.jobs VALUES (4,'queued')");
   const pending=acquireJobBarrier(adapter(pool),identity).then(()=>{settled=true;return null;},error=>{settled=true;return error as Error;});
   await new Promise(r=>setTimeout(r,150));assert.equal(settled,false,'Barrier did not wait for concurrent enqueue');
   await enqueuer.query('COMMIT');const error=await pending;assert.ok(error);assert.match(error.message,/queued or running/);
  }finally{await enqueuer.query('ROLLBACK').catch(()=>{});enqueuer.release();}
  await pool.query('DELETE FROM public.jobs');
  // An uncertain COMMIT must not be treated as either success or absence.
  // Simulate a lost acknowledgement both before execution and immediately
  // after the server commits; inspect and recover through a fresh session.
  await assert.rejects(acquireJobBarrier(uncertainCommitAdapter(pool,'before'),identity),/synthetic commit acknowledgement lost/);
  await assert.rejects(verifyJobBarrier(adapter(pool),identity),/missing or ambiguous/);
  await assert.rejects(acquireJobBarrier(uncertainCommitAdapter(pool,'after'),identity),/synthetic commit acknowledgement lost/);
  await verifyJobBarrier(adapter(pool),identity);await releaseJobBarrier(adapter(pool),identity);
  await assert.rejects(verifyJobBarrier(adapter(pool),identity),/missing or ambiguous/);
  // A separate authenticated client commits the barrier and is killed.  A
  // fresh connection must still see and be able to verify the persistent DDL.
  await killAcquirerAfterCommit();await verifyJobBarrier(adapter(pool),identity);
  for(const sql of ["INSERT INTO public.jobs VALUES (2,'paused')","UPDATE public.jobs SET status='paused' WHERE false","DELETE FROM public.jobs WHERE false",'TRUNCATE public.jobs']){
   try{await pool.query(sql);assert.fail('Barrier admitted a job mutation');}catch(error){expectedError(error,'55000');}
  }
  await pool.end();pool=new pg.Pool(config);await verifyJobBarrier(adapter(pool),identity);await releaseJobBarrier(adapter(pool),identity);
  const after=await pool.query("SELECT (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.proname=$1)::int AS functions,(SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relname='jobs' AND t.tgname=$2)::int AS triggers",[identity.functionName,identity.triggerName]);
  assert.equal(after.rows[0].functions,0);assert.equal(after.rows[0].triggers,0);await pool.query("INSERT INTO public.jobs VALUES (3,'paused')");await pool.query('DELETE FROM public.jobs');
  return {passed:true,released:true,cluster_id:context.cluster,database_oid:String(info.rows[0].db_oid),jobs_oid:jobsOid,
   checks:['active job refused','concurrent enqueue serialized','synthetic lost commit acknowledgement before and after execution reconciled by fresh session','four statement mutations refused','trigger survives client SIGKILL','release allows writes'],
   limitations:['Synthetic isolated database','Commit acknowledgement loss injected in client, not a real network failure','Does not freeze non-jobs tables','Not national QA acceptance']};
 }finally{await pool.end().catch(()=>{});}
}
(process.argv.includes('--crash-acquirer')?crashAcquirer():run()).then(result=>{if(result)console.log(JSON.stringify(result));}).catch(error=>{console.error(String(error instanceof Error?error.message:error).replace(/postgres(?:ql)?:\/\/[^\s"']+/gi,'[private database]'));process.exitCode=1;});
