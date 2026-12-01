import test from 'node:test';
import assert from 'node:assert/strict';
import {acquireJobBarrier,verifyJobBarrier,releaseJobBarrier,verifyJobBarrierAbsent,jobBarrierIdentity,JOB_BARRIER_BODY,type BarrierClient,type BarrierPool} from '../scripts/qa-runtime-job-barrier';

const run='qa-sp-runtime-refresh-11111111-1111-4111-8111-111111111111', identity=jobBarrierIdentity(run,'123','16384','16385');
const body="BEGIN RAISE EXCEPTION 'QA runtime refresh in progress; job mutations are temporarily unavailable' USING ERRCODE = '55000'; END;";
class FakeClient implements BarrierClient {
 statements:string[]=[]; parameters:unknown[][]=[]; released=0; destroyed=false; cluster='123'; databaseOid='16384'; jobsOid='16385'; swapAfterLock=false; active='0'; existing=0; signalCounts:{functions:unknown;triggers:unknown}|undefined; changed=false; createError=false; failSearchPath=false; failCommit=false; failRollback=false; altered:Record<string,unknown>={};
 release(error?:Error|boolean){this.released++;this.destroyed=error===true||error instanceof Error;}
 async query(sql:string,values?:unknown[]):Promise<{rows:Record<string,unknown>[]}>{
  this.statements.push(sql);
  this.parameters.push(values??[]);
  if(sql.startsWith('LOCK TABLE')&&this.swapAfterLock)this.jobsOid='99999';
  if(sql==='SET LOCAL search_path = pg_catalog, pg_temp'&&this.failSearchPath)throw Error('cannot set search path');
  if(sql==='ROLLBACK'&&this.failRollback)throw Error('rollback unavailable');
  if(sql==='COMMIT'&&this.failCommit)throw Error('connection lost during commit');
  if(sql.startsWith('CREATE TRIGGER')&&this.createError)throw Error('trigger create failed');
  if(sql.startsWith('SELECT pg_catalog.current_database()'))return {rows:[{database:'curriculos_qa',role:'curriculos_qa',cluster:this.cluster,database_oid:this.databaseOid,jobs_oid:this.jobsOid}]};
  if(sql.startsWith('SELECT count(*)::text'))return {rows:[{count:this.active}]};
  if(sql.startsWith('SELECT (SELECT pg_catalog.count(*)'))return {rows:[this.signalCounts??{functions:this.existing,triggers:this.existing}]};
  if(sql.startsWith('SELECT p.prosrc'))return {rows:[{prosrc:this.changed?'tampered':body,return_type:'trigger',lanname:'plpgsql',marker:identity.marker,trigger_type:62,tgenabled:'A',tgisinternal:false,same_function:true,unconditional:true,tgnargs:0,constraint_oid:'0',prosecdef:false,default_config:true,provolatile:'v',prokind:'f',owned_by_current_role:true,...this.altered}]};
  return {rows:[]};
 }
}
function pool(client:FakeClient):BarrierPool {return {connect:async()=>client};}
test('acquisition locks the correct cluster before checking jobs and installing the durable trigger',async()=>{
 const c=new FakeClient();await acquireJobBarrier(pool(c),identity);
 const i=(s:string)=>c.statements.findIndex(v=>v.startsWith(s));
 assert.ok(i('SET LOCAL search_path = pg_catalog, pg_temp')<i('SELECT pg_catalog.current_database()'));
 const catalogCount=c.statements.find(s=>s.startsWith('SELECT (SELECT pg_catalog.count(*)'))!;
 assert.match(catalogCount,/FROM pg_catalog\.pg_proc/);assert.match(catalogCount,/FROM pg_catalog\.pg_trigger/);
 assert.match(catalogCount,/obj_description\(p\.oid,'pg_proc'\)=\$1/);assert.match(catalogCount,/p\.prosrc=\$2/);
 assert.match(catalogCount,/t\.tgrelid=\$3::pg_catalog\.oid AND NOT t\.tgisinternal/);
 assert.deepEqual(c.parameters[c.statements.indexOf(catalogCount)],[identity.marker,JOB_BARRIER_BODY,identity.jobsOid]);
 assert.doesNotMatch(catalogCount,/(?:FROM|JOIN) pg_(?:proc|namespace|trigger|class)\b/);
 assert.ok(i('LOCK TABLE public.jobs IN ACCESS EXCLUSIVE')<i('SELECT count(*)::text'));
 assert.ok(i('SELECT count(*)::text')<i('CREATE FUNCTION'));
 assert.ok(c.statements.some(s=>s.includes('ENABLE ALWAYS TRIGGER')));
 assert.ok(i('SELECT p.prosrc')<i('COMMIT'));assert.equal(c.released,1);
});
test('failure to fix catalog search path aborts before barrier SQL',async()=>{
 const c=new FakeClient();c.failSearchPath=true;await assert.rejects(acquireJobBarrier(pool(c),identity),/search path/);
 assert.ok(c.statements.includes('ROLLBACK'));assert.ok(!c.statements.some(s=>s.startsWith('SELECT ')||s.startsWith('CREATE ')));assert.equal(c.destroyed,true);
});
test('active jobs, wrong cluster and prior barrier fail without installing anything',async()=>{
 for(const change of ['active','cluster','existing'] as const){const c=new FakeClient();if(change==='active')c.active='1';if(change==='cluster')c.cluster='999';if(change==='existing')c.existing=1;
  await assert.rejects(acquireJobBarrier(pool(c),identity));assert.ok(c.statements.includes('ROLLBACK'));assert.ok(!c.statements.some(s=>s.startsWith('CREATE FUNCTION')));}
});
test('acquisition refuses a matching renamed function or any user trigger on jobs',async()=>{
 for(const signals of [{functions:1,triggers:0},{functions:0,triggers:1}]){
  const c=new FakeClient();c.signalCounts=signals;await assert.rejects(acquireJobBarrier(pool(c),identity));
  assert.ok(c.statements.includes('LOCK TABLE public.jobs IN ACCESS EXCLUSIVE MODE'));
  assert.ok(c.statements.includes('ROLLBACK'));assert.ok(!c.statements.some(s=>s.startsWith('CREATE FUNCTION')));
 }
});
test('partial acquisition and uncertain commit do not report success',async()=>{
 for(const key of ['createError','failCommit'] as const){const c=new FakeClient();c[key]=true;await assert.rejects(acquireJobBarrier(pool(c),identity));assert.ok(c.statements.includes('ROLLBACK'));assert.equal(c.destroyed,true);}
});
test('verification rejects tampered function and release refuses to drop it',async()=>{
 const c=new FakeClient();c.changed=true;await assert.rejects(verifyJobBarrier(pool(c),identity));await assert.rejects(releaseJobBarrier(pool(c),identity));
 assert.ok(!c.statements.some(s=>s.startsWith('DROP TRIGGER')));
});
test('verification and release reject changed trigger conditions and function properties',async()=>{
 for(const [key,value] of Object.entries({unconditional:false,tgnargs:1,constraint_oid:'1',prosecdef:true,default_config:false,provolatile:'s',prokind:'p',owned_by_current_role:false})){
  const c=new FakeClient();c.altered[key]=value;
  await assert.rejects(verifyJobBarrier(pool(c),identity));await assert.rejects(releaseJobBarrier(pool(c),identity));
  assert.ok(!c.statements.some(s=>s.startsWith('DROP TRIGGER')),key);
 }
});
test('release checks identity and active jobs under exclusive lock before dropping',async()=>{
 const c=new FakeClient();await releaseJobBarrier(pool(c),identity);
 assert.ok(c.statements.indexOf('LOCK TABLE public.jobs IN ACCESS EXCLUSIVE MODE')<c.statements.findIndex(s=>s.startsWith('SELECT p.prosrc')));
 assert.ok(c.statements.findIndex(s=>s.startsWith('SELECT p.prosrc'))<c.statements.findIndex(s=>s.startsWith('DROP TRIGGER')));
 await assert.rejects(releaseJobBarrier(pool(c),{...identity,triggerName:'qa_refresh_000000000000000000000000'}));
});

test('table or database recreation is rejected, including changes during acquisition',async()=>{
 for(const mode of ['database','before','after'] as const){const c=new FakeClient();if(mode==='database')c.databaseOid='9';if(mode==='before')c.jobsOid='9';if(mode==='after')c.swapAfterLock=true;await assert.rejects(acquireJobBarrier(pool(c),identity),/identity changed/);assert.ok(!c.statements.some(s=>s.startsWith('CREATE FUNCTION')));}
});

test('failed rollback discards its session rather than returning uncertain transaction to pool',async()=>{
 const c=new FakeClient();c.createError=true;c.failRollback=true;await assert.rejects(acquireJobBarrier(pool(c),identity),/trigger create failed/);assert.equal(c.destroyed,true);assert.equal(c.released,1);
});

test('absence readback checks reviewed identity and rejects remaining objects',async()=>{
 const empty=new FakeClient();await verifyJobBarrierAbsent(pool(empty),identity);
 assert.ok(empty.statements.includes('LOCK TABLE public.jobs IN ACCESS SHARE MODE'));
 const catalogCount=empty.statements.find(s=>s.startsWith('SELECT (SELECT pg_catalog.count(*)'))!;
 assert.match(catalogCount,/FROM pg_catalog\.pg_proc/);assert.match(catalogCount,/FROM pg_catalog\.pg_trigger/);
 assert.match(catalogCount,/obj_description\(p\.oid,'pg_proc'\)=\$1/);assert.match(catalogCount,/p\.prosrc=\$2/);
 assert.match(catalogCount,/t\.tgrelid=\$3::pg_catalog\.oid AND NOT t\.tgisinternal/);
 assert.deepEqual(empty.parameters[empty.statements.indexOf(catalogCount)],[identity.marker,JOB_BARRIER_BODY,identity.jobsOid]);
 const leftover=new FakeClient();leftover.existing=1;await assert.rejects(verifyJobBarrierAbsent(pool(leftover),identity),/remains/);
 for(const signals of [{functions:1,triggers:0},{functions:0,triggers:1},{functions:null,triggers:0},{functions:-1,triggers:0}]){
  const c=new FakeClient();c.signalCounts=signals;await assert.rejects(verifyJobBarrierAbsent(pool(c),identity));assert.ok(c.statements.includes('ROLLBACK'));assert.equal(c.destroyed,true);
 }
 const wrong=new FakeClient();wrong.databaseOid='9';await assert.rejects(verifyJobBarrierAbsent(pool(wrong),identity),/identity changed/);
});
