/** J09: real HTTP downloads, streaming conversion and complete reimport into an owned disposable QA database. */
import assert from 'node:assert/strict';
import {randomBytes,randomUUID} from 'node:crypto';
import {mkdir,readFile,writeFile,statfs,stat,realpath} from 'node:fs/promises';
import {resolve} from 'node:path';
import {spawn} from 'node:child_process';
import pg from 'pg';
import {loadCleanState,isolatedEnvironment,sql,snapshotSql,waitReady,verifyRuntimeImage} from './qa-production';
import {sourceTreeHash} from './release-check';
import {downloadAndHash,validatePublishedJsonFile,validatePublishedCsvFile,csvRows} from './api-export-stream';
import {assertCsvReimportRowWidth,createCsvReimportVerifier,verifyUfItemMembership} from './qa-reimport-validation';
import {canonical,digestValue,openAuditArtifact,inspectAuditArtifact} from './audit-artifact';
import {artifactFootprint,measureDatabaseFootprint,reimportBudget,assertCapacityAvailable,type CapacityBudget} from './qa-capacity';
import {cleanupVerifiedReimport,type QaFileReceipt} from './qa-own-cleanup';
import {withQaRun,currentQaRun,assertQaChildContext,spAcceptanceRunScope} from './qa-executor';
import {watchQaParent} from './qa-parent-guard';
import type {CleanState} from './qa-production';
import type {ShardedManifest} from '../src/domain/shards';
import type {Learning,Relation,Source} from '../src/shared/contracts';

type Download={path:string;bytes:number;sha256:string;publication:string;items:number;relations:number;sources:number;job_id:string;created_by_this_run:boolean;files:QaFileReceipt[]};
type Task={publication:string;database:string;root:string;scope_mode?:'national-plus-uf'|'uf-only';uf?:string;downloads:{national?:Download;slice:Download;csv?:Download};source_tree_sha256:string;application_name:string};
const object=(value:unknown):Record<string,unknown>=>value&&typeof value==='object'&&!Array.isArray(value)?value as Record<string,unknown>:{};
const physical=new Set(['items','relations','sources','parts','format','storage_format','content_identity','source_content_identity','export_source_content_identity','transcode_provenance','item_count','relation_count','source_count']);
function metadata(value:Record<string,unknown>){return Object.fromEntries(Object.entries(value).filter(([key])=>!physical.has(key)));}
async function measureUfExportFootprint(publication:string,uf:string,query:(statement:string,values:unknown[])=>Promise<{rows:Record<string,unknown>[]} >){
 const result=(await query(`WITH RECURSIVE
 matched AS MATERIALIZED (SELECT id FROM items WHERE publication_id=$1 AND uf=$2),
 selected_relations AS MATERIALIZED (SELECT DISTINCT m.relation_id FROM relation_members m JOIN matched x ON x.id=m.item_id WHERE m.publication_id=$1),
 seeds AS MATERIALIZED (SELECT id FROM matched UNION SELECT m.item_id FROM relation_members m JOIN selected_relations r ON r.relation_id=m.relation_id WHERE m.publication_id=$1),
 selected_items(id) AS (SELECT id FROM seeds UNION SELECT parent.id FROM selected_items child JOIN items current ON current.publication_id=$1 AND current.id=child.id JOIN items parent ON parent.publication_id=$1 AND parent.id=current.payload->>'parent_id'),
 selected_sources(id) AS (
  SELECT i.source_id FROM items i JOIN selected_items e ON e.id=i.id WHERE i.publication_id=$1
  UNION SELECT entry->>'source_id' FROM items i JOIN selected_items e ON e.id=i.id CROSS JOIN LATERAL jsonb_array_elements(i.evidence) AS evidence(entry) WHERE i.publication_id=$1
  UNION SELECT entry->>'source_id' FROM relations r JOIN selected_relations e ON e.relation_id=r.id CROSS JOIN LATERAL jsonb_array_elements(r.payload->'evidence') AS evidence(entry) WHERE r.publication_id=$1
 )
 SELECT json_build_object(
  'matched_items',(SELECT count(*)::int FROM matched),
  'items',(SELECT count(*)::int FROM selected_items),
  'relations',(SELECT count(*)::int FROM selected_relations),
  'sources',(SELECT count(*)::int FROM selected_sources WHERE id IS NOT NULL),
  'item_bytes',(SELECT coalesce(sum(octet_length(i.payload::text)),0) FROM items i JOIN selected_items e ON e.id=i.id WHERE i.publication_id=$1),
  'relation_bytes',(SELECT coalesce(sum(octet_length(r.payload::text)),0) FROM relations r JOIN selected_relations e ON e.relation_id=r.id WHERE r.publication_id=$1),
  'source_bytes',(SELECT coalesce(sum(octet_length(s.payload::text)),0) FROM sources s JOIN selected_sources e ON e.id=s.id WHERE s.publication_id=$1),
  'coverage_bytes',(SELECT coalesce(sum(octet_length(payload::text)),0) FROM publication_coverage WHERE publication_id=$1 AND uf=$2),
  'metadata_bytes',(SELECT octet_length((payload-'items'-'relations')::text) FROM publications WHERE id=$1),
  'id_bytes',(SELECT coalesce(sum(octet_length(i.id)+4),0) FROM items i JOIN selected_items e ON e.id=i.id WHERE i.publication_id=$1)
 ) AS value`,[publication,uf])).rows[0].value as Record<string,number>;
 for(const [key,value] of Object.entries(result))assert.ok(Number.isSafeInteger(value)&&value>=0,`Invalid SP export footprint ${key}`);
 assert.ok(result.matched_items>0,'UF alvo precisa conter registros primários.');
 const serialized=result.item_bytes+result.relation_bytes+result.source_bytes+result.coverage_bytes+result.metadata_bytes+result.id_bytes;
 const jsonUpper=2*serialized+16*(result.items+result.relations+result.sources+result.matched_items)+1024**2;
 const csvUpper=2*jsonUpper,estimatedDb=Math.max(256*1024**2,Math.ceil(jsonUpper*1.5));
 const components=[
  {name:'server and client SP JSON plus CSV exports',bytes:2*(jsonUpper+csvUpper),basis:'selected SP primary items, relation members and ancestors, cited sources, metadata and SP coverage; one server and one client copy'},
  {name:'streaming JSON-to-shard conversion',bytes:2*jsonUpper,basis:'verified JSON slice plus bounded shard/conversion workspace'},
  {name:'owned isolated SP reimport database',bytes:2*estimatedDb,basis:'selected-scope payload estimate with PostgreSQL indexes'},
  {name:'reimport WAL and index workspace',bytes:estimatedDb+Math.ceil(estimatedDb*.25),basis:'one estimated selected-scope database plus 25 percent index workspace'}
 ];
 const subtotal=components.reduce((sum,row)=>sum+row.bytes,0),reserve=Math.max(2*1024**3,Math.ceil(subtotal*.2));
 return{footprint:{...result,json_upper_bytes:jsonUpper,csv_upper_bytes:csvUpper,selected_scope:uf},capacity:{stage:'reimport' as const,components,subtotal_bytes:subtotal,reserve_bytes:reserve,required_free_bytes:subtotal+reserve,notes:['UF-only mode issues no national export and imports no national database.','SP JSON and CSV coexist through verification; owned temporaries are removed only after hashes and record equality pass.']},matched_items:result.matched_items};
}
function databaseName(value:string){assert.match(value,/^curriculum_reimport_[a-f0-9]{12}$/,'Nome de banco fora do isolamento J09');return value;}
async function worker(taskPath:string){
 const parent=assertQaChildContext(),absoluteTask=resolve(taskPath);assert.equal(await realpath(absoluteTask),absoluteTask,'Worker task must not redirect through symlinks');
 const task=JSON.parse(await readFile(absoluteTask,'utf8')) as Task;databaseName(task.database);
 assert.equal(resolve(task.root),task.root,'Worker root must be absolute and normalized');assert.equal(await realpath(task.root),task.root,'Worker root must not redirect through symlinks');assert.equal(absoluteTask,resolve(task.root,'task.json'));
 assert.ok(task.root.startsWith(resolve(parent.root,'var/qa-reimport')+'/'),'Worker root outside QA namespace');
 const owns=(kind:string,id:string,path?:string)=>parent.resources.some(resource=>resource.kind===kind&&resource.id===id&&resource.owned&&resource.disposition==='disposable'&&resource.status==='created'&&(path===undefined||resource.path===path));
 assert.ok(owns('database',task.database),'Worker database was not created by its authenticated parent');assert.ok(owns('directory',task.root,task.root),'Worker directory was not created by its authenticated parent');assert.ok(owns('file',absoluteTask,absoluteTask),'Worker task file was not created by its authenticated parent');
 assert.match(task.application_name,/^qa-reimport-[a-f0-9-]{36}$/);assert.equal(new URL(process.env.DATABASE_URL!).searchParams.get('application_name'),task.application_name);assert.equal(parent.resources.find(resource=>resource.kind==='database'&&resource.id===task.database)?.metadata?.application_name,task.application_name);
 assert.equal(task.source_tree_sha256,parent.inputs.source_tree_sha256,'Worker task input fingerprint differs from its parent');assert.equal(task.source_tree_sha256,sourceTreeHash());assert.equal(decodeURIComponent(new URL(process.env.DATABASE_URL!).pathname.slice(1)),task.database);
 const {pool}=await import('../src/db/client');const {migrate}=await import('./migrate');
 const {convertSnapshotFileToShards}=await import('../src/domain/json-snapshot-file');const {importArtifactFile,shardRecords}=await import('../src/domain/shards');
 let poolEnd:Promise<void>|undefined;const endPool=()=>poolEnd??=(pool.end());
 const parentGuard=watchQaParent({assertParent:()=>{assertQaChildContext();},containOwnedWork:async()=>{
  const ending=endPool();const controlUrl=new URL(process.env.DATABASE_URL!);controlUrl.searchParams.set('application_name','qa-reimport-control-'+randomUUID());const control=new pg.Client({connectionString:controlUrl.toString(),connectionTimeoutMillis:5000,query_timeout:5000});
  try{await control.connect();assert.equal((await control.query('SELECT current_database() AS name')).rows[0].name,task.database);await control.query({text:"SELECT pg_terminate_backend(pid) AS terminated FROM pg_stat_activity WHERE datname=$1 AND application_name=$2 AND usename='curriculos_qa' AND pid<>pg_backend_pid()",values:[task.database,task.application_name]});}finally{await control.end().catch(()=>{});}await ending;
 },onFailure:()=>{process.exitCode=125;process.exit(125);}});
 try{parentGuard.check();assert.ok(!parentGuard.failed(),'Authenticated QA parent is unavailable');
  assert.equal((await pool.query('SELECT current_database() AS name')).rows[0].name,task.database);await migrate();
  assert.equal((await pool.query('SELECT count(*)::int n FROM publications')).rows[0].n,0,'Reimportação começa com banco vazio');
  const results:Record<string,unknown>={};let nationalManifest:ShardedManifest|undefined,sliceManifest:ShardedManifest|undefined,deliveredProof:Record<string,unknown>|undefined;
  const scopes=task.scope_mode==='uf-only'?['slice'] as const:['national','slice'] as const;
  for(const scope of scopes){
   const download=task.downloads[scope];assert.ok(download,`Download ${scope} ausente.`);const converted=await convertSnapshotFileToShards(download.path,{root:task.root,cacheRoot:resolve(task.root,'shards')});
   const manifest=converted.manifest;assert.equal(manifest.id,download.publication);if(scope==='national'){assert.equal(manifest.id,task.publication);nationalManifest=manifest;}else{assert.notEqual(manifest.id,task.publication);assert.equal(manifest.parent_publication,task.publication);assert.equal(manifest.publication_kind,'filtered_export');assert.equal(manifest.national_release_ready,false);}
   if(scope==='slice')sliceManifest=manifest;
   const imported=await importArtifactFile(download.path,{root:task.root,cacheRoot:resolve(task.root,'shards'),streamSnapshot:true,makeDefault:false});assert.equal(imported.already_imported,false);assert.equal(imported.id,manifest.id);
   const stored=(await pool.query('SELECT item_count,source_count,relation_count,payload,storage_format FROM publications WHERE id=$1',[manifest.id])).rows[0];
   assert.equal(stored.storage_format,'relational-v1');assert.equal(stored.item_count,manifest.item_count);assert.equal(stored.source_count,manifest.sources.length);assert.equal(stored.relation_count,manifest.relation_count);assert.equal(digestValue(metadata(stored.payload)),digestValue(metadata(manifest)),'Metadados curriculares/versionais alterados na reimportação');
   const counts={items:0,relations:0,sources:0};
   async function compareRows(table:'items'|'relations'|'sources',batch:(Learning|Relation|Source)[]){
    const rows=(await pool.query(`SELECT id,payload FROM ${table} WHERE publication_id=$1 AND id=ANY($2::text[])`,[manifest.id,batch.map(row=>row.id)])).rows;assert.equal(rows.length,batch.length);const byId=new Map(rows.map(row=>[row.id,row.payload]));for(const row of batch)assert.equal(digestValue(byId.get(row.id)),digestValue(row),`${scope}/${table}/${row.id}: JSONB diverge do download`);counts[table]+=batch.length;
    if(scope==='slice'&&task.scope_mode!=='uf-only'){const national=(await pool.query(`SELECT id,payload FROM ${table} WHERE publication_id=$1 AND id=ANY($2::text[])`,[task.publication,batch.map(row=>row.id)])).rows;assert.equal(national.length,batch.length,'Todo registro do recorte deve existir na publicação de origem');const originals=new Map(national.map(row=>[row.id,row.payload]));for(const row of batch)assert.equal(digestValue(originals.get(row.id)),digestValue(row),`Recorte alterou ${table}/${row.id}`);}
   }
   for(let offset=0;offset<manifest.sources.length;offset+=100)await compareRows('sources',manifest.sources.slice(offset,offset+100));
   for(const part of manifest.parts){let batch:(Learning|Relation)[]=[];for await(const row of shardRecords(part,converted.root)){batch.push(row);if(batch.length>=50){await compareRows(part.kind,batch);batch=[];}}if(batch.length)await compareRows(part.kind,batch);}
   assert.equal(counts.items,download.items);assert.equal(counts.relations,download.relations);assert.equal(counts.sources,download.sources);
   const coverage=(await pool.query('SELECT payload FROM publication_coverage WHERE publication_id=$1 ORDER BY row_index',[manifest.id])).rows.map(row=>row.payload);assert.equal(digestValue(coverage),digestValue(manifest.coverage),'Cobertura mudou na reimportação');
   const again=await importArtifactFile(download.path,{root:task.root,cacheRoot:resolve(task.root,'shards'),streamSnapshot:true,makeDefault:false});assert.equal(again.already_imported,true);assert.equal((await pool.query('SELECT count(*)::int n FROM current_publication')).rows[0].n,0,'Importação de QA não promove publicação');
   results[scope]={publication:manifest.id,...counts,download_sha256:download.sha256,download_bytes:download.bytes,parts_verified:manifest.parts.length,metadata_verified:true,records_verified:true,reimported:true,idempotent:true,passed:true};
  }
  if(task.scope_mode==='uf-only'){
   assert.ok(sliceManifest&&task.uf&&task.downloads.csv,'UF-only exige manifesto JSON e CSV.');
   assert.equal(sliceManifest.parent_publication,task.publication);assert.equal(sliceManifest.publication_kind,'filtered_export');
   const exportManifest=object(sliceManifest.export_manifest),filters=object(exportManifest.filters),supportIds=exportManifest.support_item_ids;
   assert.equal(filters.uf,task.uf);assert.equal(filters.publication,task.publication);assert.ok(Array.isArray(supportIds));assert.equal(new Set(supportIds).size,supportIds.length);
   const primary=Number(exportManifest.matched_item_count);assert.ok(primary>0);const localItems=Number((await pool.query("SELECT count(*)::int n FROM items WHERE publication_id=$1 AND uf=$2",[sliceManifest.id,task.uf])).rows[0].n);assert.equal(localItems,primary,'Itens SP primários não correspondem ao manifesto do recorte.');
   const allItemRows=(await pool.query("SELECT id,payload->>'uf' AS uf FROM items WHERE publication_id=$1",[sliceManifest.id])).rows;assert.equal(allItemRows.length,sliceManifest.item_count);const membership=verifyUfItemMembership(allItemRows,task.uf,supportIds);assert.equal(membership.primary,primary,'Itens SP primários não correspondem ao manifesto do recorte.');
   const csvCounts={sources:0,items:0,relations:0,coverage:0},csvVerifier=createCsvReimportVerifier(sliceManifest.coverage.length);let csvManifest:Record<string,unknown>|undefined,headerSeen=false;
   const csvBatches:{sources:Source[];items:Learning[];relations:Relation[]}={sources:[],items:[],relations:[]};
   const flushCsv=async(kind:'sources'|'items'|'relations')=>{const rows=csvBatches[kind];if(!rows.length)return;const stored=(await pool.query(`SELECT id,payload FROM ${kind} WHERE publication_id=$1 AND id=ANY($2::text[])`,[sliceManifest!.id,rows.map(row=>row.id)])).rows;assert.equal(stored.length,rows.length,`CSV ${kind}: IDs ausentes no JSON reimportado.`);const byId=new Map(stored.map(row=>[row.id,row.payload]));for(const row of rows)assert.equal(digestValue(byId.get(row.id)),digestValue(row),`JSON/CSV divergem em ${kind}/${row.id}`);csvBatches[kind]=[];};
   const coverage=(await pool.query('SELECT payload FROM publication_coverage WHERE publication_id=$1 ORDER BY row_index',[sliceManifest.id])).rows.map(row=>row.payload);
   for await(const row of csvRows(task.downloads.csv.path)){
    assertCsvReimportRowWidth(row);
    if(!headerSeen){assert.deepEqual(row,['record_type','id','payload_json']);headerSeen=true;continue;}
    if(row[0]==='manifest'){assert.equal(csvManifest,undefined,'Manifesto CSV duplicado.');csvManifest=JSON.parse(row[2]) as Record<string,unknown>;assert.equal(csvManifest.publication,task.publication);assert.equal(object(csvManifest.filters).uf,task.uf);assert.equal(object(csvManifest.filters).publication,task.publication);assert.equal(csvManifest.matched_item_count,primary);assert.deepEqual(csvManifest.support_item_ids,supportIds);continue;}
    const value=JSON.parse(row[2]) as Record<string,unknown>;
    if(row[0]==='source'){assert.equal(row[1],value.id);csvVerifier.acceptRecord('source',row[1]);csvBatches.sources.push(value as unknown as Source);csvCounts.sources++;if(csvBatches.sources.length>=50)await flushCsv('sources');}
    else if(row[0]==='item'){assert.equal(row[1],value.id);csvVerifier.acceptRecord('item',row[1]);csvBatches.items.push(value as unknown as Learning);csvCounts.items++;if(csvBatches.items.length>=50)await flushCsv('items');}
    else if(row[0]==='relation'){assert.equal(row[1],value.id);csvVerifier.acceptRecord('relation',row[1]);csvBatches.relations.push(value as unknown as Relation);csvCounts.relations++;if(csvBatches.relations.length>=50)await flushCsv('relations');}
    else if(row[0]==='coverage'){const index=Number(row[1]);csvVerifier.acceptCoverage(row[1]);assert.equal(digestValue(value),digestValue(coverage[index]),`CSV/JSON cobertura diverge na linha ${index}`);csvCounts.coverage++;}
    else assert.fail(`Tipo CSV inesperado: ${row[0]}`);
   }
   assert.ok(headerSeen&&csvManifest,'CSV sem cabeçalho ou manifesto.');assert.equal(csvManifest.schema_version,sliceManifest.schema_version);assert.equal(csvManifest.item_count,sliceManifest.item_count);assert.equal(csvManifest.source_count,sliceManifest.source_count);assert.equal(csvManifest.relation_count,sliceManifest.relation_count);csvVerifier.finish();await flushCsv('sources');await flushCsv('items');await flushCsv('relations');
   assert.deepEqual(csvCounts,{sources:sliceManifest.sources.length,items:sliceManifest.item_count,relations:sliceManifest.relation_count,coverage:sliceManifest.coverage.length});
   results.csv={download_sha256:task.downloads.csv.sha256,bytes:task.downloads.csv.bytes,...csvCounts,manifest_matches_json_scope:true,records_match_reimported_json:true,passed:true};
   const publicationCount=Number((await pool.query('SELECT count(*)::int n FROM publications')).rows[0].n);assert.equal(publicationCount,1,'Modo UF-only não deve instalar a publicação nacional.');
  }else{
  assert.ok(nationalManifest);
  // Compare national download with the delivered artifact, independently of the export/import implementation.
  const delivered=await openAuditArtifact(task.publication),inspection=await inspectAuditArtifact(delivered);assert.equal(inspection.passed,true);assert.equal(inspection.items,nationalManifest.item_count);assert.equal(inspection.relations,nationalManifest.relation_count);assert.equal(inspection.sources,nationalManifest.sources.length);deliveredProof={manifest_sha256:inspection.manifest_sha256,parts_verified:inspection.parts_verified};
  assert.equal(canonical(metadata(delivered.header)),canonical(metadata(nationalManifest)),'Download nacional alterou metadados curriculares/versionais da distribuição');
  for(const source of delivered.header.sources){const actual=(await pool.query('SELECT payload FROM sources WHERE publication_id=$1 AND id=$2',[task.publication,source.id])).rows[0];assert.equal(digestValue(actual?.payload),digestValue(source));}
  for(const kind of ['items','relations'] as const){let batch:(Learning|Relation)[]=[];const compare=async()=>{const rows=(await pool.query(`SELECT id,payload FROM ${kind} WHERE publication_id=$1 AND id=ANY($2::text[])`,[task.publication,batch.map(row=>row.id)])).rows;assert.equal(rows.length,batch.length);const byId=new Map(rows.map(row=>[row.id,row.payload]));for(const row of batch)assert.equal(digestValue(byId.get(row.id)),digestValue(row),`Distribuição/download/reimportação divergem: ${row.id}`);batch=[];};for await(const row of delivered.records(kind)){batch.push(row);if(batch.length>=50)await compare();}if(batch.length)await compare();}
  }
  await writeFile(resolve(task.root,'worker-result.json'),JSON.stringify({...results,...(deliveredProof?{delivered:deliveredProof}:{}),passed:true},null,2)+'\n',{mode:0o600});
 }finally{await parentGuard.stop();await endPool();}
}
async function runWorker(taskPath:string,databaseUrl:string){return new Promise<void>((done,reject)=>{const child=spawn(process.execPath,['--import','tsx','scripts/qa-reimport.ts','--import-worker',taskPath],{env:{...process.env,...currentQaRun().childEnvironment(),DATABASE_URL:databaseUrl,DATABASE_POOL_SIZE:'3'},stdio:['ignore','pipe','pipe']});currentQaRun().trackChild(child);let tail='';const consume=(chunk:Buffer)=>{tail=(tail+chunk.toString()).slice(-3000);};child.stdout.on('data',consume);child.stderr.on('data',consume);child.once('error',reject);child.once('close',code=>code===0?done():reject(new Error(`Reimport worker exit ${code}: ${tail.replaceAll(databaseUrl,'[private database]')}`)));});}
async function main(){
 const qa=currentQaRun(),onlyUf=process.argv.includes('--only-uf')||process.env.QA_REIMPORT_SCOPE==='uf-only';
 const flagIndex=process.argv.indexOf('--only-uf'),uf=onlyUf?(flagIndex>=0?process.argv[flagIndex+1]:process.env.QA_REIMPORT_UF):undefined;
 if(onlyUf)assert.equal(uf,'SP','Este ACE-01 harness é deliberadamente limitado à UF SP.');
 const reportPath=resolve('docs/evidence',`reimport-${qa.record.id}.json`);let reportResource:string|undefined,rootResource:string|undefined,databaseResource:string|undefined,databaseCleaned=false;const applicationName='qa-reimport-'+randomUUID();const rootFiles:QaFileReceipt[]=[];
 const started_at=new Date().toISOString(),code=sourceTreeHash(),checks:{name:string;passed:boolean;detail?:unknown}[]=[];let admin:pg.Client|undefined,created=false,database:string|undefined;let report:Record<string,unknown>={actor_type:'automated',producer:'scripts/qa-reimport.ts',started_at,scope_mode:onlyUf?'uf-only':'national-plus-uf',target_uf:uf??null,source_tree_sha256:code,checks,passed:false};let error:Error|undefined;let cleanupState:CleanState|undefined,cleanupRoot:string|undefined,cleanupDownloads:Download[]=[];
 const containBackends=async()=>{if(!admin||!created||!database||databaseCleaned)return;databaseName(database);const result=await admin.query({text:"SELECT pg_terminate_backend(pid) AS terminated FROM pg_stat_activity WHERE datname=$1 AND application_name=$2 AND usename='curriculos_qa' AND pid<>pg_backend_pid()",values:[database,applicationName]});qa.recordReport('reimport-backend-containment-'+randomUUID(),{database,application_name:applicationName,sessions_matched:result.rowCount,passed:result.rows.every(row=>row.terminated===true)});};qa.onGuardFailure(containBackends);
 try{
  const state=loadCleanState();assert.equal(state.source_tree_sha256,code,'Instalação QA precisa corresponder ao código atual');await waitReady(state.base_url);const before=JSON.parse(sql(state,snapshotSql));assert.deepEqual(before,state.snapshot);
  const env=isolatedEnvironment(state),connection=new URL(`postgresql://curriculos_qa:${env.POSTGRES_PASSWORD}@127.0.0.1:${state.database_port}/curriculos_qa`);admin=new pg.Client({connectionString:connection.toString(),connectionTimeoutMillis:10000,query_timeout:10000});await admin.connect();await qa.assertQaDatabase(statement=>admin!.query(statement),state.project,state.base_url);
  // Reimport writes only to its owned, separately created disposable database.
  // The shared QA publication count must remain within the cap, but the isolated
  // import does not need a fourth slot in curriculos_qa.
  // Measure the bounded target and reserve before the executor's capacity
  // checkpoint in assertPublicationLimit; the count query itself is read-only.
  const databaseFootprint=onlyUf?await measureUfExportFootprint(state.publication,uf!,async(statement,values)=>admin!.query(statement,values as unknown[])):measureDatabaseFootprint(state.publication,statement=>sql(state,statement));
  let artifact:Awaited<ReturnType<typeof openAuditArtifact>>|undefined,footprint:unknown,capacity:CapacityBudget;
  if(onlyUf){capacity=(databaseFootprint as Awaited<ReturnType<typeof measureUfExportFootprint>>).capacity;footprint=(databaseFootprint as Awaited<ReturnType<typeof measureUfExportFootprint>>).footprint;}
  else{artifact=await openAuditArtifact(state.publication);const auditFootprint=state.capacity?.artifact||await artifactFootprint(artifact);footprint=auditFootprint;capacity=reimportBudget(databaseFootprint as ReturnType<typeof measureDatabaseFootprint>,auditFootprint);}
  qa.reserve(capacity);
  await qa.assertPublicationLimit(statement=>admin!.query(statement),0);
  reportResource=qa.registerResource({kind:'file',id:reportPath,path:reportPath,owned:true,disposition:'retain',metadata:{purpose:'immutable SP reimport evidence'}});
  const imageProofRelative=`var/jobs/${qa.record.id}/runtime-image-verification-detail.json`,imageProofPath=resolve(imageProofRelative),imageResource=qa.registerResource({kind:'file',id:imageProofPath,path:imageProofPath,owned:true,disposition:'retain'});qa.checkpoint();const imageProof=verifyRuntimeImage(state.image,imageProofRelative);qa.markResource(imageResource,'created');
  const disk=await statfs('.'),available=assertCapacityAvailable(capacity,{host:disk.bavail*disk.bsize,docker:imageProof.image_files.filesystem_free_bytes});
  report={...report,runtime_image_evidence:imageProofPath,capacity:{footprint,database:databaseFootprint,budget:capacity,available}};checks.push({name:'orçamento J09 medido antes de criar downloads, exportações ou banco',passed:true,detail:report.capacity});
  const publicationHash=String((await admin.query('SELECT sha256 FROM publications WHERE id=$1',[state.publication])).rows[0]?.sha256||'');assert.match(publicationHash,/^[a-f0-9]{64}$/,'Publicação fixada precisa ter SHA-256 atual');
  qa.setInputs({project:state.project,publication:state.publication,publication_sha256:publicationHash,...(artifact?{manifest_sha256:artifact.sha256}:{}),source_tree_sha256:code});
  const retainedProject=qa.record.resources.find(resource=>resource.kind==='compose-project'&&resource.id===state.project);
  if(retainedProject){assert.equal(retainedProject.owned,false);assert.equal(retainedProject.disposition,'retain');assert.equal(retainedProject.status,'retained');}
  else qa.registerResource({kind:'compose-project',id:state.project,project:state.project,owned:false,disposition:'retain'});
  const root=resolve('var/qa-reimport',randomBytes(6).toString('hex'));rootResource=qa.registerResource({kind:'directory',id:root,path:root,project:state.project,owned:true,disposition:'disposable'});qa.checkpoint();await mkdir(root,{recursive:true,mode:0o700});qa.markResource(rootResource,'created');report={...report,publication:state.publication,project:state.project,base:state.base_url,workdir:root};cleanupState=state;cleanupRoot=root;
  const base=state.base_url.replace(/\/$/,'');
  async function request(path:string,init?:RequestInit){qa.checkpoint();const response=await fetch(base+'/api/v1/'+path,{...init,signal:AbortSignal.any([AbortSignal.timeout(120000),qa.signal])});assert.ok(response.ok,`HTTP ${response.status} ${path}`);return response;}
  const ufs=object(await(await request('ufs?publication='+encodeURIComponent(state.publication))).json()).data;assert.ok(Array.isArray(ufs));const targetUf=onlyUf?'SP':(databaseFootprint as ReturnType<typeof measureDatabaseFootprint>).largest_uf;assert.ok(ufs.map(object).some(row=>row.uf===targetUf&&Number(row.item_count)>0),`${targetUf} precisa existir na publicação fixada`);
  async function download(scope:'national'|'slice',format:'json'|'csv'='json'):Promise<Download>{
   const exports=Number((await admin!.query("SELECT count(*)::int AS n FROM jobs WHERE type='export'")).rows[0]?.n);assert.ok(Number.isSafeInteger(exports)&&exports<15,'QA export job limit (15) reached; classify retained public exports before another request');
   const intent=qa.registerResource({kind:'job',id:`export-request:${root}:${scope}:${format}`,project:state.project,owned:false,disposition:'retain',metadata:{phase:'before_api_enqueue',scope,format,ownership:'public_idempotent_unknown'}});
   const body={publication:state.publication,format,...(scope==='slice'?{uf:targetUf}:{})};const queued=object(await(await request('exportacoes',{method:'POST',headers:{'Content-Type':'application/json',Origin:new URL(base).origin},body:JSON.stringify(body)})).json());assert.equal(queued.publication,state.publication);assert.equal(typeof queued.id,'string');
   const ownJob=false;qa.setInputs({export_job_limit:15});qa.markResource(intent,'cleaned',{intent_only:true,resolved_job_id:String(queued.id),created_by_this_run:ownJob});qa.registerResource({kind:'job',id:String(queued.id),project:state.project,owned:ownJob,disposition:'retain',metadata:{publication:state.publication,request_scope:scope,format,ownership:'public_idempotent_unknown'}});qa.markResource(String(queued.id),'retained');
   let job:Record<string,unknown>={};for(let attempt=0;attempt<1200;attempt++){job=object(await(await request('exportacoes/'+queued.id)).json());assert.equal(job.publication,state.publication);if(job.status==='succeeded')break;assert.notEqual(job.status,'failed','Exportação real falhou');await new Promise(resolveWait=>setTimeout(resolveWait,500));}assert.equal(job.status,'succeeded','Worker precisa concluir download');
   const response=await request('exportacoes/'+queued.id+'/arquivo');assert.equal(response.headers.get('x-data-publication'),state.publication);const path=resolve(root,`${scope}-${format}.${format}`);qa.registerResource({kind:'file',id:path,path,project:state.project,owned:true,disposition:'disposable'});qa.registerResource({kind:'file',id:path+'.sha256',path:path+'.sha256',project:state.project,owned:true,disposition:'disposable'});const saved=await downloadAndHash(response,path);qa.markResource(path,'created');assert.equal(saved.sha256,job.sha256);assert.equal(saved.bytes,job.size);await writeFile(path+'.sha256',saved.sha256+'\n',{mode:0o600,flag:'wx'});qa.markResource(path+'.sha256','created');
   let manifest:ShardedManifest|undefined,summary;
   if(format==='json'){
    const {convertSnapshotFileToShards}=await import('../src/domain/json-snapshot-file');qa.checkpoint();const converted=await convertSnapshotFileToShards(path,{root,cacheRoot:resolve(root,'shards')});manifest=converted.manifest;
    summary=await validatePublishedJsonFile(path,{publication:manifest.id,...(scope==='national'?{record_count:Number(job.record_count)}:{})});assert.equal(manifest.id,scope==='national'?state.publication:manifest.id);assert.equal(summary.items,manifest.item_count);assert.equal(summary.relations,manifest.relation_count);
    if(scope==='slice'){assert.equal(manifest.parent_publication,state.publication);assert.equal(manifest.publication_kind,'filtered_export');assert.equal(object(object(manifest.export_manifest).filters).uf,targetUf);assert.ok(Number(object(manifest.export_manifest).matched_item_count)>0);}
    const filePaths=[path,path+'.sha256',converted.path,converted.path+'.sha256',resolve(converted.root,'source.json'),...manifest.parts.map(part=>resolve(part.path))];for(const file of filePaths)rootFiles.push({path:file,bytes:(await stat(file)).size,sha256:await (await import('./audit-artifact')).hashArtifactFile(file)});
   }else{summary=await validatePublishedCsvFile(path,{publication:state.publication});assert.equal(summary.id,state.publication);for(const file of [path,path+'.sha256'])rootFiles.push({path:file,bytes:(await stat(file)).size,sha256:await (await import('./audit-artifact')).hashArtifactFile(file)});}
   assert.ok(summary.items>0&&summary.sources>0);checks.push({name:`real_http_download_${scope}_${format}`,passed:true,detail:{job_id:queued.id,publication:manifest?.id??state.publication,sha256:saved.sha256,bytes:saved.bytes,items:summary.items,relations:summary.relations,sources:summary.sources}});
   return{...saved,publication:manifest?.id??state.publication,items:summary.items,relations:summary.relations,sources:summary.sources,job_id:queued.id as string,created_by_this_run:ownJob,files:[]};
  }
  const downloads:Task['downloads']=onlyUf?{slice:await download('slice','json'),csv:await download('slice','csv')}:{national:await download('national','json'),slice:await download('slice','json')};cleanupDownloads=Object.values(downloads).filter((value):value is Download=>!!value);
  if(onlyUf){assert.ok(downloads.slice&&downloads.csv);assert.equal(downloads.slice.items,downloads.csv.items);assert.equal(downloads.slice.relations,downloads.csv.relations);assert.equal(downloads.slice.sources,downloads.csv.sources);}
  database=databaseName('curriculum_reimport_'+randomBytes(6).toString('hex'));
  databaseResource=qa.registerResource({kind:'database',id:database,project:state.project,owned:true,disposition:'disposable',metadata:{application_name:applicationName}});qa.checkpoint();await admin.query(`CREATE DATABASE "${database}"`);created=true;qa.markResource(databaseResource,'created');connection.pathname='/'+database;connection.searchParams.set('application_name',applicationName);
  const task:Task={publication:state.publication,database,root,scope_mode:onlyUf?'uf-only':'national-plus-uf',...(onlyUf?{uf:targetUf}:{}),downloads,source_tree_sha256:code,application_name:applicationName},taskPath=resolve(root,'task.json');qa.registerResource({kind:'file',id:taskPath,path:taskPath,project:state.project,owned:true,disposition:'disposable'});qa.registerResource({kind:'file',id:resolve(root,'worker-result.json'),path:resolve(root,'worker-result.json'),project:state.project,owned:true,disposition:'disposable'});await writeFile(taskPath,JSON.stringify(task),{mode:0o600,flag:'wx'});qa.markResource(taskPath,'created');await runWorker(taskPath,connection.toString());
  qa.markResource(resolve(root,'worker-result.json'),'created');for(const path of [taskPath,resolve(root,'worker-result.json')])rootFiles.push({path,bytes:(await stat(path)).size,sha256:await (await import('./audit-artifact')).hashArtifactFile(path)});const result=object(JSON.parse(await readFile(resolve(root,'worker-result.json'),'utf8')));assert.equal(result.passed,true);assert.equal(sourceTreeHash(),code,'Código mudou durante J09');assert.deepEqual(JSON.parse(sql(state,snapshotSql)),before,'Reimportação não pode alterar instalação QA em execução');checks.push({name:'complete_records_metadata_relations_and_idempotence_verified_in_owned_disposable_database',passed:true},{name:'running_clean_installation_unchanged',passed:true});report={...report,...result,database,publication_sha256:publicationHash,slice_uf:targetUf,method:onlyUf?'Real HTTP SP JSON+CSV exports; streaming JSON-to-shards; canonical sources/items/relations/coverage parity, isolated SP-only reimport and idempotence; no national export or promotion':'Real HTTP national+UF downloads; streaming parser+shards; all canonical records and curricular/version metadata compared to SQL and delivered artifact; isolated disposable database; no default promotion',passed:true};
 }catch(cause){error=cause instanceof Error?cause:new Error(String(cause));report.error=error.message;report.passed=false;}
 finally{if(report.passed!==true){try{await containBackends();}catch{report.backend_containment_failed=true;}}await qa.waitForGuardHandlers();if(report.passed===true&&created&&admin&&database&&databaseResource){try{databaseName(database);await qa.guardCleanup([databaseResource],async()=>{assert.equal((await admin!.query('SELECT count(*)::int AS n FROM pg_stat_activity WHERE datname=$1',[database])).rows[0].n,0,'Reimport DB still has clients');await admin!.query(`DROP DATABASE "${database}"`);});databaseCleaned=true;checks.push({name:'only_owned_disposable_database_removed',passed:true});}catch{report.cleanup_error='Não foi possível remover o banco descartável próprio';report.passed=false;}}await admin?.end().catch(()=>{});if(report.passed===true&&cleanupState&&cleanupRoot){try{report.cleanup=await cleanupVerifiedReimport(cleanupState,cleanupRoot,cleanupDownloads,rootFiles);for(const download of cleanupDownloads){qa.markResource(download.path,'cleaned');qa.markResource(download.path+'.sha256','cleaned');}for(const path of [resolve(cleanupRoot,'task.json'),resolve(cleanupRoot,'worker-result.json')])qa.markResource(path,'cleaned');checks.push({name:'temporários locais próprios removidos após prova; exports públicos retidos por ownership não demonstrado',passed:true});}catch(cause){report.cleanup_error=cause instanceof Error?cause.message:String(cause);report.passed=false;}}else report.failure_artifacts_preserved=true;if(report.passed!==true&&databaseResource&&!databaseCleaned)qa.markResource(databaseResource,'retained');report.completed_at=new Date().toISOString();if(reportResource){report.evidence_path=reportPath;try{await mkdir('docs/evidence',{recursive:true});await writeFile(reportPath,JSON.stringify(report,null,2)+'\n',{flag:'wx'});qa.markResource(reportResource,'created');}catch(cause){report.evidence_write_error=cause instanceof Error?cause.message:String(cause);qa.markResource(reportResource,'retained');}}else{report.evidence_path=null;report.failure_artifacts_preserved=true;}qa.recordReport('reimport',report);console.log(JSON.stringify(report,null,2));if(error||report.passed!==true)process.exitCode=1;}
}
if(process.argv[2]==='--import-worker'){worker(process.argv[3]).catch(error=>{console.error(error instanceof Error?error.message:String(error));process.exitCode=process.exitCode||1;});}else await withQaRun({kind:'reimport',purpose:process.argv.includes('--only-uf')?'Download JSON/CSV e reimportação isolada SP':'Downloads e reimportação integral em banco QA próprio',requiresDocker:true,...spAcceptanceRunScope()},main);
