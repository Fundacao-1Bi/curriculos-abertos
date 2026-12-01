/** Integrated control-flow test in a disposable workspace. The copied child
 * substitutes Docker and pg I/O; the copied watchdog substitutes its Docker
 * capacity and QA jobs probes; executor inventory/identity inputs are fake.
 * It does not exercise real Docker, PostgreSQL, or the retained fixture. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {statfsSync} from 'node:fs';
import {cp,mkdtemp,mkdir,readFile,readdir,realpath,symlink,writeFile} from 'node:fs/promises';
import {hostname,tmpdir} from 'node:os';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {jobBarrierIdentity} from '../scripts/qa-runtime-job-barrier';

for(const scenario of ['success','crash_after_intent','crash_after_stop'] as const)test(`fixed quarantine entry handles ${scenario} with synthetic external boundaries`,async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'qa-quarantine-integrated-synthetic-')));
 const retention=join(root,'fixture-retention.json');let passed=false;let temporaryHashes:Record<string,string>={};
 const sourceHashes=Object.fromEntries(await Promise.all(['tests/qa-fixture-quarantine-integrated-synthetic.test.ts','scripts/qa-fixture-quarantine-child.ts','scripts/qa-fixture-observation.ts'].map(async path=>[path,createHash('sha256').update(await readFile(join(process.cwd(),path))).digest('hex')])));
 await writeFile(retention,JSON.stringify({owner:'qa-fixture-quarantine-integrated-synthetic.test.ts',purpose:`synthetic ${scenario} quarantine test`,state:'running',inputs:'synthetic fixtures and current scripts',source_hashes:sourceHashes,resources:[root],peak_budget_bytes:64*1024**2,disposition:'retain',review:'after quarantine test review'}),{flag:'wx',mode:0o600});
 try{
  await cp(join(process.cwd(),'scripts'),join(root,'scripts'),{recursive:true});
  await cp(join(process.cwd(),'package.json'),join(root,'package.json'));
  await symlink(join(process.cwd(),'node_modules'),join(root,'node_modules'),'dir');
  // Instrument the throwaway copy; the production sources are never changed.
  const childPath=join(root,'scripts/qa-fixture-quarantine-child.ts');let child=await readFile(childPath,'utf8');
  const pgImport="import pg from 'pg';",dockerCall="execFileSync('docker',args,";
  assert.equal(child.split(pgImport).length,2);assert.equal(child.split(dockerCall).length,2);
  
  child=child.replace(pgImport,"import pg from './qa-quarantine-test-pg';")
   .replace(dockerCall,"execFileSync(process.execPath,[join(process.env.QA_EXECUTOR_ROOT!,'fake-docker.cjs'),...args],");
  const processImport="import {processIdentity} from './qa-executor';";assert.equal(child.split(processImport).length,2);child=child.replace(processImport,"import {processIdentity as actualProcessIdentity} from './qa-executor'; const processIdentity=(pid:number)=>pid===2147483647?null:actualProcessIdentity(pid);");
  if(scenario==='crash_after_intent'){assert.equal(child.split("persistIntent:value=>persistQuarantineRecord(dir,'quarantine-intent.json',{...value,run_id:runId}),").length,2);child=child.replace("persistIntent:value=>persistQuarantineRecord(dir,'quarantine-intent.json',{...value,run_id:runId}),", "persistIntent:value=>{persistQuarantineRecord(dir,'quarantine-intent.json',{...value,run_id:runId});process.kill(process.pid,'SIGKILL');},");}
  if(scenario==='crash_after_stop'){assert.equal(child.split("docker(['stop','--time','10',id]);stopped=true;").length,2);child=child.replace("docker(['stop','--time','10',id]);stopped=true;", "docker(['stop','--time','10',id]);process.kill(process.pid,'SIGKILL');");}
  await writeFile(childPath,child);
  const executorPath=join(root,'scripts/qa-executor.ts');let executorSource=await readFile(executorPath,'utf8');const disabled="assert.fail('Fixture quarantine admission is not yet enabled');";assert.equal(executorSource.split(disabled).length,2);executorSource=executorSource.replace(disabled,"/* removed in isolated synthetic workspace only */");await writeFile(executorPath,executorSource);
  const watchdogPath=join(root,'scripts/qa-command-watchdog.py');let watchdog=await readFile(watchdogPath,'utf8');
  const entry="if __name__ == '__main__':";assert.equal(watchdog.split(entry).length,2);
  // Keep real control validation, process identity, lease and supervision; only
  // Docker capacity and external QA jobs probes return synthetic values.
  watchdog=watchdog.replace(entry,"docker_free = lambda *args: 100 * 1024**3\nhost_receipt_jobs_idle = lambda *args: True\n\n"+entry);
  await writeFile(watchdogPath,watchdog);
  const target='qa-tests-11111111-1111-1111-1111-111111111111',containerId='a'.repeat(64),imageId='sha256:'+'b'.repeat(64),volumeName='ca-tests-data-123456abcdef',created='2026-01-01T00:00:00Z',port=12345;
  const identity=jobBarrierIdentity(`qa-sp-runtime-refresh-${target.slice(-36)}`,'123','456','789');
  const record={schema:'curriculos/qa-run-v1',id:target,root,status:'failed',kind:'tests',process:{pid:2147483647,start:'dead',host:hostname()},children:[],reports:[],inputs:{qa_fixture_scope:'job-barrier-fixture',project:`fixture/${target}`,database_container_id:containerId,fixture_image_id:imageId,database_port:port,db_cluster_id:'123'},resources:[{kind:'container',id:'ca-tests-123456abcdef',owned:true,status:'retained',metadata:{container_id:containerId,ownership_marker:target,image_id:imageId,data_volume:volumeName}},{kind:'volume',id:volumeName,owned:true,status:'retained',metadata:{ownership_marker:target,created_at:created}},{kind:'qa-runtime-quiescence',id:`transport/${target}`,owned:true,status:'planned',project:`fixture/${target}`,disposition:'retain',metadata:{cluster_id:'123',database_oid:'456',jobs_oid:'789',barrier_identity:identity.marker,function_name:identity.functionName,trigger_name:identity.triggerName}}]};
  const original=Buffer.from(JSON.stringify(record)),pins={runId:target,ledgerSha256:createHash('sha256').update(original).digest('hex'),containerId,containerCreated:created,imageId,volumeName,volumeCreated:created,port};
  await mkdir(join(root,'var/jobs',target),{recursive:true});await writeFile(join(root,'var/jobs',target,'retention.json'),original,{mode:0o600});
  const password='d'.repeat(64),container={Id:containerId,Name:'/ca-tests-123456abcdef',Image:imageId,Created:created,HostConfig:{RestartPolicy:{Name:'no',MaximumRetryCount:0}},State:{Running:true,Restarting:false,StartedAt:created},Config:{Labels:{'org.curriculos-abertos.qa-run':target},Env:['POSTGRES_PASSWORD='+password]},NetworkSettings:{Ports:{'5432/tcp':[{HostIp:'127.0.0.1',HostPort:String(port)}]}},Mounts:[{Type:'volume',Name:volumeName,Destination:'/var/lib/postgresql/data'}]},volume={Name:volumeName,Driver:'local',CreatedAt:created,Labels:{'org.curriculos-abertos.qa-run':target}};
  // Docker state is an ordinary file under the synthetic root; stop never
  // reaches the daemon and the target fixture remains untouched.
  await writeFile(join(root,'fake-docker.cjs'),`const fs=require('fs'),p=require('path');const c=${JSON.stringify(container)},v=${JSON.stringify(volume)};const a=process.argv.slice(2),state=p.join(${JSON.stringify(root)},'fake-stopped');c.State.Running=!fs.existsSync(state);if(a.join(' ')==='ps -aq --no-trunc')process.stdout.write(c.Id);else if(a.length===2&&a[0]==='inspect'&&a[1]===c.Id)process.stdout.write(JSON.stringify([c]));else if(a.length===3&&a[0]==='volume'&&a[1]==='inspect'&&a[2]===v.Name)process.stdout.write(JSON.stringify([v]));else if(a.join(' ')===('stop --time 10 '+c.Id)){fs.writeFileSync(state,'stopped',{flag:'wx'});process.stdout.write(c.Id)}else process.exit(9);`);
  // This fake rejects every SQL statement outside the read-only protocol.
  await writeFile(join(root,'scripts/qa-quarantine-test-pg.ts'),`const allowed=new Set(['BEGIN READ ONLY','SET LOCAL search_path = pg_catalog, pg_temp',"SET LOCAL lock_timeout = '5s'","SET LOCAL statement_timeout = '30s'","SET LOCAL statement_timeout = '5s'",'LOCK TABLE public.jobs IN ACCESS SHARE MODE','COMMIT','ROLLBACK']);class Pool {constructor(o:any){if(o.host!=='127.0.0.1'||o.port!==${port}||o.password!==${JSON.stringify(password)})throw Error('bad config')}async connect(){return {query:async(q:string)=>{if(allowed.has(q))return {rows:[]};if(q.startsWith('SELECT pg_catalog.current_database()'))return {rows:[{database:'curriculos_qa',role:'curriculos_qa',cluster:'123',database_oid:'456',jobs_oid:'789'}]};if(q.startsWith('SELECT (SELECT pg_catalog.count(*) FROM pg_catalog.pg_proc'))return {rows:[{functions:0,triggers:0}]};if(q.startsWith('SELECT r.rolsuper'))return {rows:[{visible:true,other_clients:0}]};throw Error('unexpected SQL')},release:()=>{}}}async end(){}}export default {Pool};`);
  temporaryHashes=Object.fromEntries(await Promise.all(['scripts/qa-executor.ts','scripts/qa-fixture-quarantine-child.ts','scripts/qa-command-watchdog.py','scripts/qa-quarantine-test-pg.ts','fake-docker.cjs'].map(async path=>[path,createHash('sha256').update(await readFile(join(root,path))).digest('hex')])));
  await writeFile(retention,JSON.stringify({owner:'qa-fixture-quarantine-integrated-synthetic.test.ts',purpose:`synthetic ${scenario} quarantine test`,state:'running',inputs:'synthetic fixtures and current scripts',source_hashes:sourceHashes,temporary_hashes:temporaryHashes,resources:[root],peak_budget_bytes:64*1024**2,disposition:'retain',review:'after quarantine test review'}),{mode:0o600});
  const {QaExecutor,hostReceiptProjectIdentities,processIdentity}=await import(pathToFileURL(join(root,'scripts/qa-executor.ts')).href);
  const names=['curriculos-abertos-clean-a','curriculos-abertos-clean-b'];
  const containers=names.flatMap((name,i)=>['db','app'].map((service,j)=>({Id:String(1+i*2+j).repeat(64),Name:`/qa-${i}-${service}`,Image:'sha256:'+'e'.repeat(64),Created:created,State:{Running:true,StartedAt:created},Config:{Labels:{'com.docker.compose.project':name,'com.docker.compose.service':service}},Mounts:[],NetworkSettings:{Ports:{}}})));
  const reviewed=hostReceiptProjectIdentities(containers,[]),fs=statfsSync(root),snap={host_free_bytes:fs.bavail*fs.bsize,docker_free_bytes:100*1024**3,projects:names.map(name=>({name,containers:containers.filter(c=>c.Config.Labels['com.docker.compose.project']===name).map(c=>c.Id)})),test_fixtures:[{kind:'container' as const,id:containerId,name:'ca-tests-123456abcdef'},{kind:'volume' as const,id:volumeName,name:volumeName}]};
  const executor=new QaExecutor({root,probes:{inventory:()=>({synthetic:true}),processIdentity:(pid:number)=>pid===2147483647?null:processIdentity(pid),snapshot:()=>snap,containers:()=>containers,hostReceiptVolumes:()=>[],activeJobs:()=>[]}});
  if(scenario==='success'){
   const result=await executor.quarantineRetainedBarrierFixture(pins,reviewed,'synthetic test');assert.equal(result.container_stopped,true);assert.equal(result.reconciled,false);assert.equal(result.barrier_released,false);
  }else await assert.rejects(()=>executor.quarantineRetainedBarrierFixture(pins,reviewed,'synthetic test'));
  const jobs=await readdir(join(root,'var/jobs'));const run=jobs.find(name=>name!==target);assert.ok(run);
  const runDir=join(root,'var/jobs',run),namesInRun=await readdir(runDir);
  assert.ok(namesInRun.includes('quarantine-intent.json'));
  assert.equal(namesInRun.includes('quarantine-receipt.json'),scenario==='success');
  const fakeStopped=await readdir(root);assert.equal(fakeStopped.includes('fake-stopped'),scenario!=='crash_after_intent');
  const intent=JSON.parse(await readFile(join(runDir,'quarantine-intent.json'),'utf8'));assert.equal(intent.barrier,'unknown');
  if(scenario==='success'){const receipt=JSON.parse(await readFile(join(runDir,'quarantine-receipt.json'),'utf8'));assert.equal(receipt.reconciled,false);assert.equal(receipt.barrier_released,false);}
  const current=JSON.parse(await readFile(join(runDir,'retention.json'),'utf8'));assert.equal(current.status,scenario==='success'?'passed':'failed');
  assert.deepEqual(await readFile(join(root,'var/jobs',target,'retention.json')),original);
  assert.equal(executor.list().find((r:any)=>r.id===target)?.status,'failed');
  const pending=(executor as any).pendingRuns() as string[];assert.ok(pending.includes(target));if(scenario!=='success')assert.ok(pending.includes(run),'Interrupted quarantine must block new admission');
  for(const name of await readdir(join(root,'var/jobs',run))){const bytes=await readFile(join(root,'var/jobs',run,name),'utf8');assert.ok(!bytes.includes(password),'fixture credential leaked into receipt');}
  passed=true;
 }finally{await writeFile(retention,JSON.stringify({owner:'qa-fixture-quarantine-integrated-synthetic.test.ts',purpose:`synthetic ${scenario} quarantine test`,state:'retained',outcome:passed?'passed':'failed',inputs:'synthetic fixtures and current scripts',source_hashes:sourceHashes,temporary_hashes:temporaryHashes,resources:[root],peak_budget_bytes:64*1024**2,disposition:'retain',review:'after quarantine test review'}),{mode:0o600});}
});
