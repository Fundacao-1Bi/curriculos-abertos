/** Read-only inspection of the pinned isolated SP QA's publication history. */
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import pg from 'pg';
import {withQaRun} from './qa-executor';

const project='curriculos-abertos-clean-20261101183837-3cdaa4';
const integration='curriculos-abertos-clean-20261101045455-a3f8cd';
const candidate='ca-update-eca79f490623fc39addc954989d5e83f';
const base='ca-41c0553542d47d558786';
const path='var/qa-sp-acceptance-state-5498feb6.json';
const state=JSON.parse(readFileSync(path,'utf8')) as {project:string;env_file:string;base_url:string;database_port:number;image_id:string;source_tree_sha256:string};
assert.equal(state.project,project);assert.equal(state.base_url,'http://localhost:3111');assert.equal(state.database_port,55440);
assert.match(state.env_file,/^var\/qa-clean-[a-zA-Z0-9-]+\.env$/);
const env=new Map(readFileSync(state.env_file,'utf8').split(/\r?\n/).filter(Boolean).map(line=>{const i=line.indexOf('=');assert.ok(i>0);return [line.slice(0,i),line.slice(i+1)] as const;}));
assert.equal(env.get('POSTGRES_USER'),'curriculos_qa');assert.equal(env.get('POSTGRES_DB'),'curriculos_qa');assert.ok(env.get('POSTGRES_PASSWORD'));
await withQaRun({kind:'sp-history',purpose:'Read-only audit of pinned SP publication and rollback history',requiresDocker:true,acceptanceScope:'ACE-01/SP',retainExistingProjects:[integration,project],inputs:{project,state_path:path,candidate,base,artifact_sha256:'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',base_sha256:'23e96c1871d109c424a1f279ad30ad465bce82a6bcf0d9e1ae85d3e77ffff850'}},async qa=>{
 qa.reserve({stage:'read-only-history-inspection',required_free_bytes:20*1024**3+256*1024**2,reserve_bytes:20*1024**3});
 const containers=qa.executor.probes.containers();
 const find=(service:string)=>{const c=containers.find(x=>x.State.Running&&x.Config.Labels?.['com.docker.compose.project']===project&&x.Config.Labels?.['com.docker.compose.service']===service);assert.ok(c,`QA ${service} unavailable`);return c;};
 const app=find('app'),worker=find('worker'),db=find('db');
 assert.ok(Object.values(app.NetworkSettings.Ports??{}).flat().some(p=>p?.HostPort==='3111'&&['127.0.0.1','::1'].includes(p.HostIp)),'QA app port mismatch');
 assert.ok(Object.values(db.NetworkSettings.Ports??{}).flat().some(p=>p?.HostPort===String(state.database_port)&&['127.0.0.1','::1'].includes(p.HostIp)),'QA database port mismatch');
 const appImage=qa.executor.probes.runtimeFingerprint(app.Id),workerImage=qa.executor.probes.runtimeFingerprint(worker.Id);
 assert.equal(appImage.image_id,state.image_id);assert.deepEqual(workerImage,appImage);assert.equal(appImage.source_tree_sha256,state.source_tree_sha256,'retained runtime differs from its recorded state');
 const client=new pg.Client({host:'127.0.0.1',port:state.database_port,user:'curriculos_qa',database:'curriculos_qa',password:env.get('POSTGRES_PASSWORD'),connectionTimeoutMillis:10000,statement_timeout:30000,application_name:'sp_history_readonly_audit'});
 await client.connect();
 try{
  await client.query('BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');
  const identity=await client.query('SELECT current_database() AS name, current_setting(\'transaction_read_only\') AS read_only, system_identifier::text AS cluster FROM pg_control_system()');
  assert.equal(identity.rows[0].name,'curriculos_qa');assert.equal(identity.rows[0].read_only,'on');assert.equal(identity.rows[0].cluster,qa.executor.probes.databaseCluster(db.Id));
  const active=await client.query("SELECT count(*)::int AS n FROM jobs WHERE status IN ('queued','running')");assert.equal(active.rows[0].n,0,'active jobs prevent QA history inspection');
  const pubs=await client.query('SELECT p.id,p.sha256,p.artifact_manifest_sha256,v.status,(c.publication_id=p.id) AS is_default FROM publications p JOIN publication_visibility v ON v.publication_id=p.id CROSS JOIN current_publication c WHERE c.singleton=true AND p.id=ANY($1::text[]) ORDER BY p.id',[[base,candidate]]);
  const cand=pubs.rows.find(x=>x.id===candidate),prev=pubs.rows.find(x=>x.id===base);assert.ok(cand&&prev);assert.equal(cand.status,'published');assert.equal(cand.artifact_manifest_sha256,'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952');assert.equal(prev.is_default,true);
  const events=await client.query('SELECT id::text,publication_id,previous_id,actor_type,created_at FROM publication_events WHERE (publication_id=$1 AND previous_id=$2) OR (publication_id=$2 AND previous_id=$1) ORDER BY id',[candidate,base]);
  const published=events.rows.find(x=>x.publication_id===candidate&&x.previous_id===base);const back=events.rows.find(x=>x.publication_id===base&&x.previous_id===candidate&&Number(x.id)>Number(published?.id));assert.ok(published,'ECA publication event missing');assert.ok(back,'return to base event missing');
  // A later audit row alone cannot uniquely establish which operation produced
  // this event. Report the transition, not an inferred administrative action.
  const audit=null;
  await client.query('COMMIT');qa.checkpoint();
  const report={passed:true,scope:'historical read-only; no new transition',run_id:qa.record.id,project,base_url:state.base_url,database:'curriculos_qa',runtime_image_id:appImage.image_id,runtime_source_tree_sha256:appImage.source_tree_sha256,working_tree_source_sha256:qa.executor.probes.sourceFingerprint(process.cwd()),state_path:path,state_sha256:createHash('sha256').update(readFileSync(path)).digest('hex'),snapshot:{candidate:{id:cand.id,status:cand.status,sha256:cand.artifact_manifest_sha256,is_default:cand.is_default},base:{id:prev.id,status:prev.status,is_default:prev.is_default},published_event:published,return_event:back,rollback_audit:audit??null},rollback_action_verified:!!audit,read_only_transaction:true};
  qa.recordReport('sp-publication-history',report);console.log(JSON.stringify(report,null,2));
 }catch(error){await client.query('ROLLBACK').catch(()=>{});throw error;}finally{await client.end();}
});
