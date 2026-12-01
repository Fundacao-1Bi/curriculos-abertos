/** Refresh the retained isolated integration runtime and install the exact SP base bundle. */
import assert from 'node:assert/strict';
import {createHash,randomBytes} from 'node:crypto';
import {copyFileSync,existsSync,mkdirSync,readdirSync,readFileSync,writeFileSync} from 'node:fs';
import {basename,dirname,relative,resolve,sep} from 'node:path';
import pg from 'pg';
import {sourceTreeHash} from './release-check';
import {openAuditArtifact,inspectAuditArtifact} from './audit-artifact';
import {artifactFootprint,GiB} from './qa-capacity';
import {verifyQaReceiptOverlayMount} from './qa-overlay-copy';
import {withQaRun,spAcceptanceRunScope,type QaResource,type QaRun} from './qa-executor';
import {loadCleanState,compose,run,waitReady,verifyRuntimeImage,type CleanState} from './qa-production';

const BASE_PUBLICATION='ca-41c0553542d47d558786';
const BASE_SHA256='23e96c1871d109c424a1f279ad30ad465bce82a6bcf0d9e1ae85d3e77ffff850';
const SOURCE_OVERLAY='var/jobs/sp-ace01-current-receipt-overlay-20261101T1656Z/reconciliation';
const SOURCE_OVERLAY_SHA256='7fdca98f535adda1164759de7324297eab19880e099c9e14fbff9b65139f45fa';
const OVERLAY='var/jobs/qa-sp-overlay-normalized-20261101t1752z/reconciliation';
const OVERLAY_SHA256='a937d0e13c587bd5fe18edbe1535e2332f2d0c028e69c7f1ec8b39f6bca5827c';
const OVERLAY_NORMALIZATION_PROOF='var/jobs/qa-sp-overlay-normalized-20261101t1752z/overlay-normalization.json';
const SOURCES=['sp-curriculo-eief-isbn','sp-curriculo-em-isbn','sp-educacao-digital-midiatica-2026','sp-seduc156-corpo-2026','sp-seduc156-anexos-matrizes-2026'].sort();
const digest=(value:string|Buffer)=>createHash('sha256').update(value).digest('hex');
function envMap(path:string){const entries=readFileSync(path,'utf8').split(/\r?\n/).filter(Boolean).map(line=>{const i=line.indexOf('=');assert.ok(i>0,'Malformed isolated QA environment');return[line.slice(0,i),line.slice(i+1)] as const;});return new Map(entries);}
function renderEnv(values:Map<string,string>){return[...values].map(([key,value])=>`${key}=${value}`).join('\n')+'\n';}
function inside(root:string,path:string){const rel=relative(root,path);return rel!==''&&rel!=='..'&&!rel.startsWith('..'+sep);}
function copyBaseBundle(bundleRoot:string,manifestPath:string,manifest:Record<string,unknown>){
 const bundleSourceRoot=resolve('data/bundles'),parts=manifest.parts as {path:string;sha256:string}[];
 assert.ok(Array.isArray(parts)&&parts.length>0,'Base bundle precisa conter shards.');
 assert.ok(inside(bundleSourceRoot,manifestPath),'Manifesto-base deve estar em data/bundles.');
 const entries=[{source:manifestPath,destination:basename(manifestPath),expected:BASE_SHA256},...parts.map(part=>{const source=resolve(part.path);assert.ok(inside(bundleSourceRoot,source),'Shard-base deve estar em data/bundles.');return{source,destination:relative(bundleSourceRoot,source),expected:part.sha256};})];
 const sidecar=manifestPath+'.sha256';assert.ok(existsSync(sidecar),'Checksum sidecar do manifesto-base ausente.');
 const sidecarHash=readFileSync(sidecar,'utf8').trim().split(/\s+/)[0];assert.equal(sidecarHash,BASE_SHA256,'Sidecar do manifesto-base diverge da publicação designada.');
 entries.push({source:sidecar,destination:basename(sidecar),expected:digest(readFileSync(sidecar))});
 const copied:{path:string;bytes:number;sha256:string}[]=[];
 for(const entry of entries){const source=resolve(entry.source),destination=resolve(bundleRoot,entry.destination);assert.ok(inside(resolve(bundleRoot),destination),'Bundle copiado escapou do diretório da execução.');assert.equal(digest(readFileSync(source)),entry.expected,`Checksum do bundle diverge: ${entry.destination}`);mkdirSync(dirname(destination),{recursive:true,mode:0o700});copyFileSync(source,destination);const bytes=readFileSync(destination);assert.equal(digest(bytes),entry.expected);copied.push({path:relative(process.cwd(),destination),bytes:bytes.length,sha256:entry.expected});}
 return copied;
}
function inspectDocker(args:string[]){return JSON.parse(String(run('docker',args)).trim()) as Record<string,unknown>[];}
function registerOnce(qa:QaRun,resource:QaResource){
 const existing=qa.record.resources.find(row=>row.id===resource.id);
 if(existing){assert.equal(existing.kind,resource.kind,'Preclassified ACE-01 resource identity changed kind.');assert.equal(existing.project,resource.project,'Preclassified ACE-01 resource identity changed project.');return existing.id;}
 return qa.registerResource(resource);
}
function retainedService(state:CleanState,service:'app'|'worker'|'db',allowedStates:string[]){
 const ids=String(compose(state,['ps','-a','-q',service])).trim().split(/\s+/).filter(Boolean);assert.equal(ids.length,1,`Expected one retained ${service} container in the isolated project.`);
 const proof=inspectDocker(['inspect',ids[0]])[0] as {Id:string;Image:string;State:{Status:string};Config:{Labels:Record<string,string>};Mounts:{Type:string;Source:string;Destination:string;RW:boolean}[]};
 assert.equal(proof.Config.Labels['com.docker.compose.project'],state.project);assert.equal(proof.Config.Labels['com.docker.compose.service'],service);assert.ok(allowedStates.includes(proof.State.Status),`Unexpected retained ${service} state: ${proof.State.Status}`);
 return proof;
}

const activeState=loadCleanState(),integrationState=loadCleanState('var/qa-clean-state.json');process.env.QA_RETAIN_EXISTING_PROJECTS=[...new Set([activeState.project,integrationState.project])].sort().join(',');
await withQaRun({kind:'sp-acceptance',purpose:'Refresh isolated ACE-01 runtime and prepare the pinned SP candidate',requiresDocker:true,...spAcceptanceRunScope()},async qa=>{
 const startedAt=new Date().toISOString(),oldState=loadCleanState(),code=sourceTreeHash(),token=randomBytes(4).toString('hex');
 const image=`curriculos-abertos:sp-ace01-${code.slice(0,12)}`,env_file=`var/qa-clean-sp-ace01-${qa.record.id.slice(-32)}.env`;
 const compose_override=`var/jobs/${qa.record.id}/sp-acceptance-compose.yaml`,bundleRoot=`var/jobs/${qa.record.id}/acceptance-bundles`;
 const imageReport=`var/jobs/${qa.record.id}/image-verification.json`,statePath=`var/qa-sp-acceptance-state-${token}.json`;
 const evidencePath=`docs/evidence/sp-acceptance-runtime-${qa.record.id}.json`;
 const artifact=await openAuditArtifact(BASE_PUBLICATION),verified=await inspectAuditArtifact(artifact);
 assert.equal(artifact.sha256,BASE_SHA256);assert.equal(verified.passed,true,JSON.stringify(verified.errors));assert.equal(verified.publication,BASE_PUBLICATION);
 const footprint=await artifactFootprint(artifact),estimatedDb=Math.max(512*1024**2,2*footprint.national_json_upper_bytes,Number(oldState.capacity?.database?.database_bytes??0));
 const futureCandidateComponents=[
  {name:'new SP candidate publication',bytes:estimatedDb,basis:'maximum of twice the verified artifact JSON bound and the measured installed base database'},
  {name:'composition WAL',bytes:estimatedDb,basis:'one estimated candidate publication'},
  {name:'candidate index workspace',bytes:Math.ceil(estimatedDb*.25),basis:'25 percent of estimated candidate database footprint'}
 ];
 const components=[
  {name:'private base bundle copy',bytes:footprint.compressed_bytes+footprint.metadata_bytes,basis:'verified bundle copied to the run-owned writable bundle mount'},
  {name:'Docker build staging',bytes:16*GiB,basis:'16 GiB staging allowance above the latest 11,032,047,616-byte Docker growth observation; zeroed only when the exact runtime image is reused'}
 ];
 const migrationFiles=readdirSync(resolve('src/db/migrations')).filter(name=>name.endsWith('.sql')).sort(),migrationFingerprints=migrationFiles.map(name=>({name,sha256:digest(readFileSync(resolve('src/db/migrations',name)))}));
 const initial=JSON.parse(String(run('docker',['compose','--env-file',oldState.env_file,'-p',oldState.project,'exec','-T','db','psql','-U','curriculos_qa','-d','curriculos_qa','-At','-v','ON_ERROR_STOP=1','-c',"SELECT json_build_object('publication',(SELECT publication_id FROM current_publication WHERE singleton=true),'publications',(SELECT count(*) FROM publications),'items',(SELECT count(*) FROM items),'sources',(SELECT count(*) FROM sources),'relations',(SELECT count(*) FROM relations),'migrations',(SELECT COALESCE(json_agg(json_build_object('name',name,'sha256',sha256) ORDER BY name),'[]'::json) FROM schema_migrations))"]))) as Record<string,unknown>;
 assert.equal(initial.publication,oldState.publication,'Retained QA default changed before this run.');
 assert.equal(Number(initial.publications),Number(oldState.snapshot?.publications),'Retained QA publication count differs from its recorded state.');
 assert.deepEqual(initial.migrations,migrationFingerprints,'Retained QA migration ledger differs from this checkout before refresh.');
 const oldEnv=envMap(oldState.env_file),port=Number(oldEnv.get('PORT')),databasePort=Number(oldEnv.get('DATABASE_PORT'));
 assert.equal(`http://localhost:${port}`,oldState.base_url);assert.equal(databasePort,oldState.database_port);
 const appBefore=retainedService(oldState,'app',['running','created']),workerBefore=retainedService(oldState,'worker',['running','created']),dbBefore=retainedService(oldState,'db',['running']);
 const oldApp=appBefore.Id,oldWorker=workerBefore.Id,oldDb=dbBefore.Id;
 const runtimeFresh=oldState.image===image&&oldState.image_id===appBefore.Image&&workerBefore.Image===appBefore.Image&&oldState.source_tree_sha256===code&&appBefore.State.Status==='running'&&workerBefore.State.Status==='running'&&qa.executor.probes.runtimeFingerprint(oldApp).source_tree_sha256===code&&qa.executor.probes.runtimeFingerprint(oldWorker).source_tree_sha256===code;
 components[1].bytes=runtimeFresh?0:16*GiB;components[1].basis=runtimeFresh?'existing running app/worker image ID and source fingerprints match this immutable code tree; build skipped':'bounded 16 GiB staging for the required app/worker image build, above the latest 11,032,047,616-byte observed growth; previously built layers remain reusable';
 const previousMounts:Record<string,unknown>={};
 for(const [service,proof] of [['app',appBefore],['worker',workerBefore]] as const){
  const dataMount=proof.Mounts.find(mount=>mount.Destination==='/app/data'),overlayMount=proof.Mounts.find(mount=>mount.Destination==='/app/var/candidate-reconciliation');
  assert(dataMount&&dataMount.RW===false,`Retained ${service} data mount is not read-only.`);
  assert.equal(resolve(dataMount.Source.replace(/^\/host_mnt(?=\/)/,'')),resolve('data'));
  const overlayProof=verifyQaReceiptOverlayMount({mount:overlayMount,root:process.cwd(),expectedSource:OVERLAY,expectedManifestSha256:OVERLAY_SHA256,expectedProject:oldState.project,expectedContainerIds:[oldApp,oldWorker]});
  if((oldState as CleanState&{sp_acceptance?:{overlay_manifest_sha256?:string}}).sp_acceptance?.overlay_manifest_sha256===OVERLAY_SHA256)assert.equal(overlayProof.present,true,`State declares the ${service} receipt overlay but the container does not mount it.`);
  previousMounts[service]={data:{source:resolve(dataMount.Source.replace(/^\/host_mnt(?=\/)/,'')),read_only:true},receipt_overlay:overlayProof};
 }
 const activeJobs=Number(String(compose(oldState,['exec','-T','db','psql','-U','curriculos_qa','-d','curriculos_qa','-At','-v','ON_ERROR_STOP=1','-c',"SELECT count(*) FROM jobs WHERE status IN ('queued','running')"])).trim());assert.equal(activeJobs,0,'Reconcile active QA jobs before refreshing services.');
 const subtotal=components.reduce((sum,row)=>sum+row.bytes,0),reserve=Math.max(2*GiB,Math.ceil(subtotal*.2));
 const budget={stage:'sp-ace01-runtime-refresh-and-base-verification',components,subtotal_bytes:subtotal,reserve_bytes:reserve,required_free_bytes:subtotal+reserve,notes:['This operation refreshes the isolated app/worker runtime and verifies the already installed ca-41 default; it does not create a candidate publication or database.','The installed ca-41 database is already present in the current free-space baseline and is not counted again.','Any later candidate composition has a separate, unreserved estimate and must pass a fresh capacity gate before it starts.']};
 const futureCandidateSubtotal=futureCandidateComponents.reduce((sum,row)=>sum+row.bytes,0),futureCandidateBudget={stage:'separate-future-candidate-composition-not-reserved',components:futureCandidateComponents,subtotal_bytes:futureCandidateSubtotal,reserve_bytes:Math.max(2*GiB,Math.ceil(futureCandidateSubtotal*.2)),required_free_bytes:futureCandidateSubtotal+Math.max(2*GiB,Math.ceil(futureCandidateSubtotal*.2))};
 const sourceOverlayManifestPath=resolve(SOURCE_OVERLAY,'manifest.json'),sourceOverlayBytes=readFileSync(sourceOverlayManifestPath),sourceOverlayManifest=JSON.parse(sourceOverlayBytes.toString('utf8')) as {receipts:{source_id:string;path:string;sha256:string}[];target_source_ids:string[]};
 assert.equal(digest(sourceOverlayBytes),SOURCE_OVERLAY_SHA256);
 const normalizationProof=JSON.parse(readFileSync(OVERLAY_NORMALIZATION_PROOF,'utf8')) as {source_overlay_manifest_sha256:string;normalized_manifest_sha256:string;target_set_unchanged:boolean;receipts_byte_identical:boolean;source_target_source_ids:string[];normalized_target_source_ids:string[]};
 assert.equal(normalizationProof.source_overlay_manifest_sha256,SOURCE_OVERLAY_SHA256);assert.equal(normalizationProof.normalized_manifest_sha256,OVERLAY_SHA256);assert.equal(normalizationProof.target_set_unchanged,true);assert.equal(normalizationProof.receipts_byte_identical,true);assert.deepEqual(sourceOverlayManifest.target_source_ids,normalizationProof.source_target_source_ids);assert.deepEqual([...sourceOverlayManifest.target_source_ids].sort(),SOURCES);assert.deepEqual(normalizationProof.normalized_target_source_ids,SOURCES);
 const overlayManifestPath=resolve(OVERLAY,'manifest.json'),overlayBytes=readFileSync(overlayManifestPath),overlayManifest=JSON.parse(overlayBytes.toString('utf8')) as {base_publication:string;base_artifact_sha256:string;target_source_ids:string[];active_reconciliation_modified:boolean;root:string;receipts:{source_id:string;path:string;sha256:string}[]};
 assert.equal(digest(overlayBytes),OVERLAY_SHA256);assert.equal(overlayManifest.base_publication,BASE_PUBLICATION);assert.equal(overlayManifest.base_artifact_sha256,BASE_SHA256);assert.deepEqual(overlayManifest.target_source_ids,SOURCES);assert.equal(overlayManifest.active_reconciliation_modified,false);assert.equal(overlayManifest.root,'var/candidate-reconciliation');
 assert.deepEqual(overlayManifest.receipts.map(receipt=>receipt.source_id).sort(),SOURCES);assert.deepEqual(sourceOverlayManifest.receipts.map(receipt=>receipt.source_id).sort(),overlayManifest.receipts.map(receipt=>receipt.source_id).sort());
 for(const receipt of sourceOverlayManifest.receipts){const original=readFileSync(resolve(SOURCE_OVERLAY,receipt.path));const normalized=readFileSync(resolve(OVERLAY,`${receipt.source_id}.json`));assert.equal(digest(original),receipt.sha256);assert.deepEqual(normalized,original,`Receipt bytes changed during order normalization: ${receipt.source_id}`);}
 const beforeSnapshot=qa.executor.probes.snapshot(true);assert(beforeSnapshot.projects.some(project=>project.name===oldState.project));
 qa.reserve(budget);
 const baseline=qa.record.baseline!;
  registerOnce(qa,{kind:'directory',id:SOURCE_OVERLAY,path:SOURCE_OVERLAY,project:oldState.project,owned:false,disposition:'retain',metadata:{role:'original SP receipt overlay preserved',manifest_sha256:SOURCE_OVERLAY_SHA256}});
  registerOnce(qa,{kind:'directory',id:OVERLAY,path:OVERLAY,project:oldState.project,owned:false,disposition:'retain',metadata:{role:'normalized SP receipt overlay mounted read-only',manifest_sha256:OVERLAY_SHA256}});
 const registrations=[
  registerOnce(qa,{kind:'compose-project',id:oldState.project,project:oldState.project,owned:false,disposition:'retain',metadata:{role:'preexisting integration project'}}),
  registerOnce(qa,{kind:'volume',id:oldState.project+'_database',project:oldState.project,owned:false,disposition:'retain',metadata:{role:'preexisting PostgreSQL volume'}}),
  registerOnce(qa,{kind:'volume',id:oldState.project+'_storage',project:oldState.project,owned:false,disposition:'retain',metadata:{role:'preexisting app storage volume'}}),
  registerOnce(qa,{kind:'container',id:oldApp,project:oldState.project,owned:false,disposition:'retain',metadata:{role:'preexisting app container'}}),
  registerOnce(qa,{kind:'container',id:oldWorker,project:oldState.project,owned:false,disposition:'retain',metadata:{role:'preexisting worker container'}}),
  registerOnce(qa,{kind:'container',id:oldDb,project:oldState.project,owned:false,disposition:'retain',metadata:{role:'preexisting database container'}}),
  registerOnce(qa,{kind:'file',id:oldState.env_file,path:oldState.env_file,project:oldState.project,owned:false,disposition:'retain',metadata:{role:'preexisting environment preserved'}}),
  registerOnce(qa,{kind:'directory',id:bundleRoot,path:bundleRoot,project:oldState.project,owned:true,disposition:'retain'}),
  registerOnce(qa,{kind:'file',id:env_file,path:env_file,project:oldState.project,owned:true,disposition:'retain'}),
  registerOnce(qa,{kind:'file',id:compose_override,path:compose_override,project:oldState.project,owned:true,disposition:'retain'}),
  registerOnce(qa,{kind:'image',id:image,owned:!runtimeFresh,disposition:'retain',metadata:{source_tree_sha256:code}}),
  registerOnce(qa,{kind:'file',id:imageReport,path:imageReport,project:oldState.project,owned:true,disposition:'retain'}),
  registerOnce(qa,{kind:'file',id:statePath,path:statePath,project:oldState.project,owned:true,disposition:'retain'}),
  registerOnce(qa,{kind:'file',id:evidencePath,path:evidencePath,project:oldState.project,owned:true,disposition:'retain'}),
  registerOnce(qa,{kind:'compose-service',id:oldState.project+'/app/'+image,project:oldState.project,owned:true,disposition:'retain'}),
  registerOnce(qa,{kind:'compose-service',id:oldState.project+'/worker/'+image,project:oldState.project,owned:true,disposition:'retain'})
 ];
 const resourceIds=registrations;
 mkdirSync(bundleRoot,{recursive:true,mode:0o700});qa.markResource(resourceIds[7],'created');
 const copied=copyBaseBundle(bundleRoot,artifact.path,artifact.header as unknown as Record<string,unknown>);
 const environment=new Map(oldEnv);environment.set('RELEASE_TAG',image.split(':')[1]);environment.set('QA_COMPOSE_OVERRIDE',compose_override);environment.set('CANDIDATE_RECONCILIATION_ROOT','var/candidate-reconciliation');
 qa.checkpoint();writeFileSync(env_file,renderEnv(environment),{mode:0o600,flag:'wx'});qa.markResource(resourceIds[8],'created',{sha256:digest(readFileSync(env_file))});
 assert.ok(resolve(OVERLAY).startsWith(resolve('var/jobs')+sep));
 const override=`services:\n  app:\n    build:\n      target: qa-cache-runtime\n    volumes:\n      - ./data:/app/data:ro\n      - ./${bundleRoot}:/app/data/bundles:rw\n      - ./${OVERLAY}:/app/var/candidate-reconciliation:ro\n  worker:\n    build:\n      target: qa-cache-runtime\n    volumes:\n      - ./data:/app/data:ro\n      - ./${bundleRoot}:/app/data/bundles:rw\n      - ./${OVERLAY}:/app/var/candidate-reconciliation:ro\n`;
 qa.checkpoint();writeFileSync(compose_override,override,{mode:0o600,flag:'wx'});qa.markResource(resourceIds[9],'created',{overlay_manifest_sha256:OVERLAY_SHA256});
 qa.setInputs({project:oldState.project,runtime_image:image,base_publication:BASE_PUBLICATION,base_manifest_sha256:BASE_SHA256,overlay_manifest_sha256:OVERLAY_SHA256,source_overlay_manifest_sha256:SOURCE_OVERLAY_SHA256,target_sources:SOURCES.join(','),source_tree_sha256:code,base_bundle_items:footprint.items,base_bundle_bytes:footprint.compressed_bytes,host_capacity_bytes:baseline.host_free_bytes,docker_capacity_bytes:baseline.docker_free_bytes??0,publication_count_before:Number(initial.publications)});
 const runtimeState={project:oldState.project,env_file};
 const config=JSON.parse(String(compose(runtimeState,['config','--format','json']))) as {services:Record<string,{build?:{target?:string};volumes:{source:string;target:string;read_only?:boolean;type?:string}[]}>;volumes:Record<string,{name?:string;external?:boolean}>};
 const composeMounts:Record<string,unknown>={};
 for(const service of ['app','worker']){
  assert.equal(config.services[service]?.build?.target,'qa-cache-runtime',`ACE-01/${service} must use the cache-compatible isolated runtime target.`);
  const mounts=config.services[service]?.volumes??[],dataMount=mounts.find(m=>m.target==='/app/data'),bundleMount=mounts.find(m=>m.target==='/app/data/bundles'),overlayMount=mounts.find(m=>m.target==='/app/var/candidate-reconciliation'),varVolume=mounts.find(m=>m.target==='/app/var'),bundleWritable=bundleMount?.read_only!==true;
  assert(dataMount&&dataMount.type==='bind'&&dataMount.read_only===true);assert(bundleMount&&bundleMount.type==='bind'&&bundleWritable,'Compose omits read_only for :rw mounts; assert writable by absence while requiring an explicit bind mount.');assert(overlayMount&&overlayMount.type==='bind'&&overlayMount.read_only===true);assert(varVolume&&varVolume.type==='volume');
  assert.equal(resolve(dataMount.source),resolve('data'));assert.equal(resolve(bundleMount.source),resolve(bundleRoot));assert.equal(resolve(overlayMount.source),resolve(OVERLAY));
  composeMounts[service]={data:{source:dataMount.source,read_only:dataMount.read_only},bundles:{source:bundleMount.source,read_only:bundleMount.read_only===true,writable:bundleWritable},reconciliation_overlay:{source:overlayMount.source,read_only:overlayMount.read_only},var_volume:{source:varVolume.source,type:varVolume.type}};
 }
 assert.equal(config.volumes.database.name,oldState.project+'_database');assert.equal(config.volumes.storage.name,oldState.project+'_storage');
 const dbVolumeBefore=inspectDocker(['volume','inspect',oldState.project+'_database'])[0],storageVolumeBefore=inspectDocker(['volume','inspect',oldState.project+'_storage'])[0];
 const codeBeforeBuild=sourceTreeHash();assert.equal(codeBeforeBuild,code,'Source tree changed before build.');
 if(!runtimeFresh)compose(runtimeState,['build','app','worker'],{supervised:true,timeout:90*60*1000,dockerProbeService:'db'});
 const imageId=String(run('docker',['image','inspect',image,'--format','{{.Id}}'])).trim();assert.match(imageId,/^sha256:[a-f0-9]{64}$/);
 qa.markResource(resourceIds[10],runtimeFresh?'retained':'created',{image_id:imageId,reused_verified_image:runtimeFresh});qa.setInputs({runtime_image_id:imageId,reused_verified_image:runtimeFresh});
 const imageProof=verifyRuntimeImage(image,relative(process.cwd(),imageReport));qa.markResource(resourceIds[11],'created',{image_id:imageProof.image_id,source_tree_sha256:imageProof.image_files.source_tree_sha256});assert.equal(imageProof.image_id,imageId);
 assert.equal(sourceTreeHash(),code,'Code changed during image build.');
 compose(runtimeState,['up','-d','--wait','--no-build','app','worker'],{timeout:10*60*1000,dockerProbeService:'db'});
 const appContainer=String(compose(runtimeState,['ps','-q','app'])).trim(),workerContainer=String(compose(runtimeState,['ps','-q','worker'])).trim(),dbContainer=String(compose(runtimeState,['ps','-q','db'])).trim();
 qa.markResource(resourceIds[14],'created',{container_id:appContainer,image_id:imageId});qa.markResource(resourceIds[15],'created',{container_id:workerContainer,image_id:imageId});
 assert.equal(dbContainer,oldDb,'Refresh replaced the retained QA database container.');
 const dbVolumeAfter=inspectDocker(['volume','inspect',oldState.project+'_database'])[0],storageVolumeAfter=inspectDocker(['volume','inspect',oldState.project+'_storage'])[0];assert.equal(dbVolumeAfter.Name,dbVolumeBefore.Name);assert.equal(dbVolumeAfter.Mountpoint,dbVolumeBefore.Mountpoint);assert.equal(storageVolumeAfter.Name,storageVolumeBefore.Name);assert.equal(storageVolumeAfter.Mountpoint,storageVolumeBefore.Mountpoint);
 const base=oldState.base_url;await waitReady(base);
 const appFingerprint=qa.executor.probes.runtimeFingerprint(appContainer),workerFingerprint=qa.executor.probes.runtimeFingerprint(workerContainer);assert.equal(appFingerprint.source_tree_sha256,code);assert.equal(workerFingerprint.source_tree_sha256,code);assert.equal(appFingerprint.image_id,imageProof.image_id);assert.equal(workerFingerprint.image_id,imageProof.image_id);
 const envValues=envMap(env_file),password=envValues.get('POSTGRES_PASSWORD');assert(password);
 const dbUrl=new URL(`postgresql://curriculos_qa:${encodeURIComponent(password)}@127.0.0.1:${databasePort}/curriculos_qa`),client=new pg.Client({connectionString:dbUrl.toString(),connectionTimeoutMillis:10000,query_timeout:120000});await client.connect();
 try{
  const current=async()=>String((await client.query('SELECT publication_id FROM current_publication WHERE singleton=true')).rows[0]?.publication_id??'');
  const existing=(await client.query('SELECT id,sha256 FROM publications WHERE id=$1',[BASE_PUBLICATION])).rows[0],addBase=existing?0:1;
  // This runtime refresh only reinstalls the pinned base if it is absent; a
  // future candidate has a separate capacity gate and must not consume a slot
  // during this no-candidate operation.
  await qa.assertPublicationLimit(statement=>client.query(statement),addBase);if(existing)assert.equal(existing.sha256,BASE_SHA256,'Existing ca-41 installation has a different manifest hash.');
  const beforeBase=await current();assert(beforeBase,'QA database has no default publication before installing ca-41.');
  compose(runtimeState,['run','--rm','--no-deps','-e',`DATA_BUNDLE=data/bundles/${BASE_PUBLICATION}.manifest.json`,'app','npx','tsx','scripts/import-data.ts',`data/bundles/${BASE_PUBLICATION}.manifest.json`],{timeout:60*60*1000});
  const installed=(await client.query('SELECT p.id,p.sha256,p.item_count,p.source_count,p.relation_count,v.status FROM publications p JOIN publication_visibility v ON v.publication_id=p.id WHERE p.id=$1',[BASE_PUBLICATION])).rows[0];assert(installed);assert.equal(installed.sha256,BASE_SHA256);assert.equal(Number(installed.item_count),footprint.items);assert.equal(installed.status,'published');assert.equal(await current(),BASE_PUBLICATION);
  const snapshot=(await client.query('SELECT json_build_object(\'publication\',(SELECT publication_id FROM current_publication WHERE singleton=true),\'publications\',(SELECT count(*) FROM publications),\'items\',(SELECT count(*) FROM items WHERE publication_id=$1),\'sources\',(SELECT count(*) FROM sources WHERE publication_id=$1),\'relations\',(SELECT count(*) FROM relations WHERE publication_id=$1),\'migrations\',(SELECT COALESCE(json_agg(json_build_object(\'name\',name,\'sha256\',sha256) ORDER BY name),\'[]\'::json) FROM schema_migrations)) AS value',[BASE_PUBLICATION])).rows[0].value as Record<string,unknown>;
  assert.equal(Number(snapshot.publications),Number(initial.publications),'Runtime refresh must preserve the exact QA publication count.');
  assert.deepEqual(snapshot.migrations,migrationFingerprints,'Runtime refresh changed the QA migration ledger.');
  assert.equal(Number(snapshot.items),footprint.items);assert.equal(Number(snapshot.sources),verified.sources);assert.equal(Number(snapshot.relations),verified.relations);
  const state:CleanState&{sp_acceptance?:Record<string,unknown>}={...oldState,env_file,publication:BASE_PUBLICATION,image,image_id:imageProof.image_id,source_tree_sha256:code,created_at:new Date().toISOString(),snapshot,artifact:{publication:BASE_PUBLICATION,format:artifact.format,manifest_sha256:BASE_SHA256,items:footprint.items,relations:verified.relations,sources:verified.sources,parts_verified:verified.parts_verified,schema_verified:verified.schema_verified,schema_path:verified.schema_path,schema_sha256:verified.schema_sha256},sp_acceptance:{schema_version:1,base_manifest_sha256:BASE_SHA256,overlay_manifest_sha256:OVERLAY_SHA256,source_overlay_manifest_sha256:SOURCE_OVERLAY_SHA256,overlay_path:OVERLAY,source_overlay_path:SOURCE_OVERLAY,overlay_normalization_proof:OVERLAY_NORMALIZATION_PROOF,receipt_sha256:Object.fromEntries(overlayManifest.receipts.map(receipt=>[receipt.source_id,receipt.sha256])),target_source_ids:SOURCES,code_sha256:code}};
  qa.checkpoint();writeFileSync(statePath,JSON.stringify(state,null,2)+'\n',{mode:0o600,flag:'wx'});qa.markResource(resourceIds[12],'created');
  const report={schema_version:1,actor_type:'automated',started_at:startedAt,completed_at:new Date().toISOString(),project:oldState.project,base_url:base,env_file,image,image_id:imageProof.image_id,source_tree_sha256:code,preexisting_qa_project_preserved:true,preexisting_runtime_containers:{app:{id:oldApp,state:appBefore.State.Status,image_id:appBefore.Image},worker:{id:oldWorker,state:workerBefore.State.Status,image_id:appBefore.Image},database:{id:oldDb,state:dbBefore.State.Status,image_id:dbBefore.Image}},preexisting_runtime_mounts:previousMounts,receipt_overlay_mounted_by_this_run:true,preexisting_database_container_preserved:dbContainer===oldDb,database_volume:dbVolumeAfter.Name,storage_volume:storageVolumeAfter.Name,retained_default_before:beforeBase,installed_default:BASE_PUBLICATION,base_manifest_sha256:BASE_SHA256,receipt_overlay:{path:OVERLAY,manifest_sha256:OVERLAY_SHA256,source_overlay_path:SOURCE_OVERLAY,source_overlay_manifest_sha256:SOURCE_OVERLAY_SHA256,normalization_proof:OVERLAY_NORMALIZATION_PROOF,target_source_ids:SOURCES,receipt_sha256:Object.fromEntries(overlayManifest.receipts.map(receipt=>[receipt.source_id,receipt.sha256]))},compose_mounts:composeMounts,copied_bundle_files:copied,budget,future_candidate_budget:futureCandidateBudget,host_free_before:baseline.host_free_bytes,docker_free_before:baseline.docker_free_bytes,app_fingerprint:appFingerprint,worker_fingerprint:workerFingerprint,publication_snapshot:snapshot,state_path:statePath,image_report:imageReport,passed:true,remote_deployment:false,national_launch_asserted:false};
  qa.recordReport('sp-acceptance-runtime',report);mkdirSync(dirname(evidencePath),{recursive:true});writeFileSync(evidencePath,JSON.stringify(report,null,2)+'\n',{mode:0o600,flag:'wx'});qa.markResource(resourceIds[13],'created');console.log(JSON.stringify(report));
 }finally{await client.end();}
});
