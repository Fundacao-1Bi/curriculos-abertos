/** Host-side QA admission, ownership and lifecycle. Never collects resources by age. */
import assert from 'node:assert/strict';
import {AsyncLocalStorage} from 'node:async_hooks';
import {createHash,randomUUID} from 'node:crypto';
import {spawnSync,type ChildProcess} from 'node:child_process';
import {existsSync,mkdirSync,openSync,closeSync,fsyncSync,writeFileSync,readFileSync,readSync,fstatSync,constants,renameSync,unlinkSync,readdirSync,lstatSync,realpathSync,statfsSync} from 'node:fs';
import {resolve,relative,dirname,basename,isAbsolute,join} from 'node:path';
import {hostname} from 'node:os';
import {fileURLToPath} from 'node:url';
import {sourceTreeHash} from './release-check';
import {discoverReceiptIntentResources,discoverReviewedToPreclaim} from './qa-receipt-reconcile';
import {safeBarrierStderr} from './qa-runtime-barrier-diagnostic';
import type {RecoveryPins} from './qa-barrier-recovery-identity';
import {barrierReadLeaseAuthority} from './qa-barrier-recovery-authority';
import {fixtureQuarantineLeaseAuthority} from './qa-fixture-quarantine-authority';

export interface QaProcessIdentity {pid:number;start:string;host:string;}
export interface QaResource {
 kind:string;id:string;owned:boolean;disposition:'retain'|'disposable';path?:string;project?:string;
 metadata?:Record<string,string|number|boolean>;status?:'planned'|'created'|'cleaned'|'retained';
}
/** The receipt verified at completion must be the same one reported by the
 * DF worker, not merely another valid journal in the same run. */
export function assertReviewedDfResultOutput(directory:string,inputs:Record<string,unknown>,outputs:readonly QaResource[]){
 const publication=inputs.reviewed_df_result_publication,digest=inputs.reviewed_df_result_manifest_sha256;
 assert.ok(typeof publication==='string'&&/^ca-[a-f0-9]{20}$/.test(publication)&&typeof digest==='string'&&/^[a-f0-9]{64}$/.test(digest),'DF result identity missing');
 const path=join(directory,'receipt-workspace','data/bundles',`${publication}.manifest.json`);
 const rows=outputs.filter(row=>row.path===path);
 assert.ok(rows.length===1&&rows[0].metadata?.observed_exists===true&&rows[0].metadata?.observed_type==='file'&&rows[0].metadata?.observed_sha256===digest,'DF result differs from the retained receipt');
}
export interface QaSnapshot {host_free_bytes:number;docker_free_bytes?:number;projects:{name:string;containers?:string[]}[];test_fixtures?:{kind:'container'|'volume';id:string;name:string}[];}
export interface QaProbes {
 snapshot(requiresDocker:boolean):QaSnapshot;
 inventory(root:string,requiresDocker:boolean):unknown;
 processIdentity(pid:number):QaProcessIdentity|null;
 cleanupGuards(resources:QaResource[]):void;
 resourceUsage(resources:QaResource[]):{resource_id:string;path?:string;open_paths:string[];filesystem_mounts:string[];bind_mounts:{container_id:string;source:string;destination:string}[];volume_references:{container_id:string;name:string}[]}[];
 containers():DockerContainer[];
 hostReceiptVolumes(projects:string[]):HostReceiptVolume[];
 databaseCluster(containerId:string):string;
 runtimeFingerprint(containerId:string):{image_id:string;source_tree_sha256:string};
 sourceFingerprint(root:string):string;
 activeJobs(project:string):{id:string;status:string}[];
}
export interface HostReceiptProject {name:string;identity_sha256:string;}
export interface HostReceiptVolume {name:string;project:string;driver:string;mountpoint:string;created_at:string;}
export interface QaRunOptions {kind:string;purpose:string;owner?:string;requiresDocker?:boolean;project?:string;acceptanceScope?:'ACE-01/SP'|'job-barrier-fixture';retainExistingProjects?:string[];hostReceiptProjects?:HostReceiptProject[];monitoredTestQaProjects?:HostReceiptProject[];inputs?:Record<string,string|number|boolean>;}
interface Budget {required_free_bytes:number;reserve_bytes?:number;stage?:string;}
export interface QaCommandOptions {input?:string|Buffer;env?:Record<string,string|undefined>;isolatedEnvironment?:boolean;binary?:boolean;timeout?:number;sensitiveStderr?:boolean;ownedContainerName?:string;dockerProbeService?:'app'|'db';ownedDatabaseOperation?:{container_id:string;project:string;database:string;application_name:string};}
interface RunRecord {
 schema:'curriculos/qa-run-v1';id:string;kind:string;purpose:string;owner:string;root:string;
 created_at:string;updated_at:string;process:QaProcessIdentity;token_sha256:string;
 status:'admitting'|'running'|'passed'|'failed'|'interrupted'|'retained';
 inputs:Record<string,string|number|boolean>;resources:QaResource[];
 budget?:Budget;baseline?:QaSnapshot;last_snapshot?:QaSnapshot;error?:string;
 retention?:{reason:string;review_event:string;resource_use_snapshot?:ReturnType<QaProbes['resourceUsage']>};reports:string[];children:QaProcessIdentity[];
}
const context=new AsyncLocalStorage<QaRun>();
const cleanupContext=new AsyncLocalStorage<boolean>();
const GiB=1024**3;
const lockName='var/qa-executor.lock.json';
// Only the fixed adjudication entry point below can carry this authority.
// It never exposes its QaRun or a callback to the caller.
const barrierReadAuthority=Symbol('barrier fixture read authority');
const fixtureQuarantineAuthority=Symbol('fixture quarantine authority');
const isolatedSeAuthority=Symbol('fixed SE filesystem receipt authority');
const sePreclaimReviewAuthority=Symbol('fixed SE failed preclaim retention authority');
const seKnownPreclaimFailures=[
 {id:'qa-se-source-receipt-08bd372e-411a-4564-89ff-fcff4ae97553',sha256:'9234b68ef1c7474c07c6294c389bd07509de921dfaa85bfbfa79585d6258908c',phase:'fingerprint',
  result:'command-70a178e8-8421-47be-a801-427f44ecdf16.result.json',resultSha256:'b7e0b08ed670e77d3a7cdc620b3a4a4d299c489dd74ea5868fb4f0871e4ebbd2',
  peerPath:'var/jobs/em-long-run-prep-20261116-r1/se-receipt-independent-review.json',peerSha256:'6613d2cceeefeb0bc3a061b2ecb38ebdee258da85a366117bdd00c61a658d12f'},
 {id:'qa-se-source-receipt-4afd1206-9e4c-4e0f-ba0a-65613baa84ae',sha256:'2a3b341e4aa776147afb459187acfc59cedc21f058ee23267f5de72249754eeb',phase:'portability',
  result:'command-cc6232a8-4b90-441c-a6ed-213921371c4a.result.json',resultSha256:'94a6004036c89211bed61190cba92898087ea2a1733d1fb1284b74219887c05b',
  peerPath:'var/jobs/em-long-run-prep-20261116-r1/se-receipt-independent-review-v3.json',peerSha256:'c2fc039c7ba91f3295ee7d23840f0ca746f9e5be5d6125e05b54191472dca8b2'}
] as const;
type SeKnownPreclaimFailure=typeof seKnownPreclaimFailures[number];
const seDeferredFixture={id:'qa-tests-9ffedad5-7eb3-4643-ac47-5e02f1ef8d62',sha256:'4cd408d5207d84d8bab979ebaf5521d1fb7533fbc42edaa51766027a60b22d84'} as const;
type InternalOptions=QaRunOptions&{[barrierReadAuthority]?:RecoveryPins;[fixtureQuarantineAuthority]?:RecoveryPins;[isolatedSeAuthority]?:true;[sePreclaimReviewAuthority]?:SeKnownPreclaimFailure};
const idPattern=/^qa-[a-z0-9-]+$/;
// Executor-generated run IDs always end in a v4 UUID. Other `qa-*`
// directories may be independent evidence jobs with their own schemas.
const executorRunIdPattern=/^qa-[a-z0-9-]+-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const now=()=>new Date().toISOString();
const hash=(value:string|Buffer)=>createHash('sha256').update(value).digest('hex');
/** An unresolved entry (including a dangling symlink) is still a lock.
 * Unlike existsSync, lstat does not follow the final link or hide I/O errors. */
function entryPresent(path:string):boolean{
 try{lstatSync(path);return true;}catch(error){if((error as NodeJS.ErrnoException).code==='ENOENT')return false;throw error;}
}
/** Read a bounded control file by descriptor, not by a path that can become a
 * symlink or FIFO after the initial walk. Ancestors still require isolation. */
function readControlFile(path:string):Buffer{
 const limit=2_000_000,fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{
  const before=fstatSync(fd,{bigint:true});assert.ok(before.isFile()&&before.size<BigInt(limit),'Invalid QA admission ledger');
  let total=0;const chunks:Buffer[]=[];
  for(;;){const b=Buffer.allocUnsafe(Math.min(64*1024,limit-total));const n=readSync(fd,b,0,b.length,null);if(!n)break;total+=n;assert.ok(total<limit,'QA admission ledger too large');chunks.push(b.subarray(0,n));}
  const after=fstatSync(fd,{bigint:true}),current=lstatSync(path,{bigint:true});
  assert.ok(after.isFile()&&current.isFile()&&before.dev===after.dev&&before.ino===after.ino&&before.size===after.size&&before.mtimeNs===after.mtimeNs&&before.ctimeNs===after.ctimeNs&&BigInt(total)===after.size&&current.dev===after.dev&&current.ino===after.ino&&current.size===after.size&&current.mtimeNs===after.mtimeNs&&current.ctimeNs===after.ctimeNs,'QA admission ledger changed while reading');
  return Buffer.concat(chunks,total);
 }finally{closeSync(fd);}
}
/** Fixture identity must be interpreted consistently by reconciliation and
 * admission, including older records with no explicit scope. */
function isUnclosedBarrierFixtureResource(resource:QaResource,inputs:Record<string,string|number|boolean>):boolean{
 return resource.owned&&['container','volume'].includes(resource.kind)&&resource.status!=='cleaned'&&
  (inputs.qa_fixture_scope==='job-barrier-fixture'||resource.metadata?.fixture===true||/^ca-tests-(?:data-)?[a-f0-9]{12}$/.test(resource.id));
}
/** Generic reconciliation cannot adjudicate a multi-file manifest rewrite. */
export function assertNoUnadjudicatedShardResources(resources:QaResource[]){
 assert.ok(!resources.some(resource=>['shard-candidate-output','shard-candidate-replacement','shard-candidate-final','managed-coverage-directory','managed-coverage-output','managed-coverage-temporary','managed-candidate-import'].includes(resource.kind)),
  'Managed shard candidate requires explicit adjudication before reconciliation');
}

/** Do not mark a managed writer successful on planned files or a partial pair. */
export function verifyManagedShardCompletion(root:string,resources:QaResource[]){
 const outputs=resources.filter(resource=>resource.kind==='shard-candidate-output');
 const replacements=resources.filter(resource=>resource.kind==='shard-candidate-replacement');
 const finals=resources.filter(resource=>resource.kind==='shard-candidate-final');
 if(!outputs.length&&!replacements.length&&!finals.length)return;
 assert.ok(outputs.every(resource=>resource.owned&&resource.disposition==='retain'&&resource.status==='retained'&&resource.path),'Managed shard output lacks retained closure');
 assert.equal(new Set(outputs.map(resource=>resource.path)).size,outputs.length,'Duplicate managed shard output');
 assert.ok(replacements.every(resource=>!resource.owned&&resource.disposition==='retain'&&resource.status==='retained'&&resource.path&&resource.metadata?.replacement_complete===true),'Managed shard replacement is incomplete');
 assert.ok(finals.length===1&&finals[0].status==='retained'&&!finals[0].owned&&finals[0].disposition==='retain'&&typeof finals[0].path==='string'&&typeof finals[0].metadata?.sha256==='string','Managed final manifest is missing or unconfirmed');
 assert.ok(replacements.length===0||replacements.length===2,'Managed shard replacement pair is incomplete');
 const replacementPaths=new Map(replacements.map(resource=>[resource.path!,resource]));
 assert.equal(replacementPaths.size,replacements.length,'Duplicate managed shard replacement');
 if(replacements.length){
  const manifest=replacements.find(resource=>resource.path!.endsWith('/snapshot.manifest.json'));
  assert.ok(manifest&&replacementPaths.has(manifest.path!+'.sha256'),'Managed manifest/checksum pair is missing');
 }
 for(const resource of outputs){
  const path=resource.path!;noSymlinkPath(root,path);
  if(typeof resource.metadata?.moved_to==='string'){
   assert.ok(resource.metadata.observed_absent_after_move===true&&!pathEntry(path)&&replacementPaths.has(resource.metadata.moved_to),'Managed temporary move is incomplete');
   continue;
  }
  const info=lstatSync(path,{bigint:true});assert.ok(!info.isSymbolicLink(),'Managed shard output became symlink');
  if(resource.metadata?.entry_kind==='directory')assert.ok(info.isDirectory()&&String(info.dev)===resource.metadata.device&&String(info.ino)===resource.metadata.inode,'Managed shard directory identity changed');
  else{
   assert.ok(info.isFile(),'Managed shard output changed type');
   const expected=replacementPaths.get(path)?.metadata?.next_sha256??resource.metadata?.sha256;
   assert.ok(typeof expected==='string'&&/^[a-f0-9]{64}$/.test(expected),'Managed shard hash missing');
   assert.equal(hash(readFileSync(path)),expected,'Managed shard output hash changed');
  }
 }
 for(const replacement of replacements){
  const path=replacement.path!;assert.ok(outputs.some(resource=>resource.path===path),'Replacement does not belong to this run');
  noSymlinkPath(root,path);const next=replacement.metadata?.next_sha256;
  assert.ok(typeof next==='string'&&/^[a-f0-9]{64}$/.test(next));assert.equal(hash(readFileSync(path)),next,'Managed replacement hash differs');
 }
 if(replacements.length){const manifest=replacements.find(resource=>resource.path!.endsWith('/snapshot.manifest.json'))!;assert.equal(readFileSync(manifest.path!+'.sha256','utf8').split(/\s+/)[0],hash(readFileSync(manifest.path!)),'Managed manifest/checksum pair differs');}
 const final=finals[0],manifestPath=final.path!,candidateDir=dirname(manifestPath);
 if(replacements.length)assert.ok(replacementPaths.has(manifestPath)&&replacementPaths.has(manifestPath+'.sha256'),'Managed replacement belongs to a different manifest');
 assert.ok(manifestPath.endsWith('/snapshot.manifest.json')&&outputs.some(resource=>resource.path===manifestPath)&&outputs.some(resource=>resource.path===manifestPath+'.sha256'),'Managed final manifest or checksum not created by this run');
 assert.equal(hash(readFileSync(manifestPath)),final.metadata!.sha256,'Managed final manifest changed');
 const manifest=JSON.parse(readFileSync(manifestPath,'utf8')) as Record<string,unknown>;
 assert.ok(manifest.format==='curriculos-abertos/sharded-v1'&&Array.isArray(manifest.parts)&&manifest.parts.length>0&&Number.isSafeInteger(manifest.item_count)&&Number(manifest.item_count)>0&&Number.isSafeInteger(manifest.relation_count)&&Number(manifest.relation_count)>=0,'Managed manifest is invalid');
 assert.equal(readFileSync(manifestPath+'.sha256','utf8').split(/\s+/)[0],final.metadata!.sha256,'Managed final checksum differs');
 const seen=new Set<string>(),counts={items:0,relations:0};
 for(const entry of manifest.parts){
  assert.ok(entry&&typeof entry==='object'&&!Array.isArray(entry),'Managed shard part is invalid');
  const part=entry as Record<string,unknown>;assert.ok((part.kind==='items'||part.kind==='relations')&&typeof part.path==='string'&&typeof part.sha256==='string'&&/^[a-f0-9]{64}$/.test(part.sha256)&&Number.isSafeInteger(part.records)&&Number(part.records)>=0&&Number.isSafeInteger(part.bytes)&&Number(part.bytes)>=0,'Managed shard part metadata is invalid');
  const path=resolve(root,part.path);assert.ok(within(candidateDir,path)&&dirname(path)===candidateDir&&!seen.has(path),'Managed shard part escaped or duplicated');seen.add(path);
  const row=outputs.find(resource=>resource.path===path);assert.ok(row?.status==='retained'&&row.metadata?.sha256===part.sha256,'Managed shard part was not retained by this run');
  assert.equal(lstatSync(path).size,part.bytes,'Managed shard size differs');
  const sidecar=path+'.sha256';assert.ok(outputs.some(resource=>resource.path===sidecar),'Managed shard checksum was not retained by this run');
  assert.equal(readFileSync(sidecar,'utf8').split(/\s+/)[0],part.sha256,'Managed shard checksum differs');
  counts[part.kind as 'items'|'relations']+=Number(part.records);
 }
 assert.equal(counts.items,manifest.item_count,'Managed item count differs');assert.equal(counts.relations,manifest.relation_count,'Managed relation count differs');
}
function cleanError(error:unknown){return String(error instanceof Error?error.message:error).replace(/postgres(?:ql)?:\/\/[^\s"'`]+/gi,'[private database]').replace(/(Bearer\s+)[^\s"']+/gi,'$1[redacted]').slice(0,2000);}
function safeRecord(values:Record<string,string|number|boolean>={}){
 const output:Record<string,string|number|boolean>={};
 for(const[key,value]of Object.entries(values)){
  assert.ok(!/(password|secret|cookie|credential|authorization|access_token|session_token|(^|_)session($|_)|(^|_)token($|_)|database_url|(^|_)env($|_))/i.test(key),'Private configuration cannot enter QA ledger');
  assert.ok(['string','number','boolean'].includes(typeof value),'QA metadata must be scalar');
  if(typeof value==='number')assert.ok(Number.isFinite(value));
  output[key]=typeof value==='string'?cleanError(value):value;
 }
 return output;
}
function command(command:string,args:string[],timeout=20000){
 const result=spawnSync(command,args,{encoding:'utf8',timeout,maxBuffer:16*1024**2});
 assert.equal(result.status,0,`${command} read/check failed: ${cleanError(result.stderr||result.error?.message||'no diagnosis')}`);
 return result.stdout.trim();
}
export function processIdentity(pid:number):QaProcessIdentity|null{
 assert.ok(Number.isSafeInteger(pid)&&pid>0);
 const p=spawnSync('ps',['-p',String(pid),'-o','lstart='],{encoding:'utf8',timeout:5000});
 if(p.status===1&&!p.stdout.trim()&&!p.stderr.trim())return null;
 assert.equal(p.status,0,'Cannot verify QA process identity');assert.ok(p.stdout.trim());
 return{pid,start:p.stdout.trim(),host:hostname()};
}
function sameProcess(a:QaProcessIdentity|null,b:QaProcessIdentity){return !!a&&a.pid===b.pid&&a.start===b.start&&a.host===b.host;}
function watchdogChildren(record:RunRecord,root:string,probe:(pid:number)=>QaProcessIdentity|null){
 const children:QaProcessIdentity[]=[];const directory=join(root,'var/jobs',record.id);
 for(const resource of record.resources)for(const key of ['watchdog_ready_path','watchdog_child_path']){
  const value=resource.metadata?.[key];if(typeof value!=='string')continue;const path=resolve(value);assert.ok(within(directory,path));noSymlinkPath(root,path);
  if(!existsSync(path))continue;const ready=JSON.parse(readFileSync(path,'utf8'));assert.equal(ready.run_id,record.id);
  if(!ready.process){assert.ok(Number.isSafeInteger(ready.child_pid)&&ready.child_pid>0);assert.equal(probe(ready.child_pid),null,'A child exited before identity capture but a live process still occupies its PID');continue;}
  assert.ok(ready.process.pid&&ready.process.start&&ready.process.host);children.push(ready.process);
 }
 return children;
}
function exclusive(path:string,value:unknown){
 const fd=openSync(path,'wx',0o600);try{writeFileSync(fd,JSON.stringify(value,null,2)+'\n');fsyncSync(fd);}finally{closeSync(fd);}
}
function atomic(path:string,value:unknown){
 const temp=path+'.'+randomUUID()+'.tmp';exclusive(temp,value);
 try{renameSync(temp,path);}finally{if(existsSync(temp))unlinkSync(temp);}
}
function within(root:string,path:string){const r=relative(root,path);return !!r&&!r.startsWith('..')&&!isAbsolute(r);}
function pathEntry(path:string){try{return lstatSync(path);}catch(error){if((error as NodeJS.ErrnoException).code==='ENOENT')return undefined;throw error;}}
function noSymlinkPath(root:string,path:string){
 assert.ok(within(root,path),'Resource must stay inside workspace');
 let current=root;for(const part of relative(root,path).split('/')){current=join(current,part);assert.ok(!pathEntry(current)?.isSymbolicLink(),'Symlink QA resource refused');}
}
function codeHash(root:string){
 const h=createHash('sha256');
 function walk(path:string){if(!existsSync(path))return;const s=lstatSync(path);if(s.isSymbolicLink())return;
  if(s.isDirectory()){for(const name of readdirSync(path).sort())if(!['node_modules','__pycache__','.git'].includes(name))walk(join(path,name));}
  else if(s.isFile()&&!path.endsWith('.pyc'))h.update(relative(root,path)).update('\0').update(readFileSync(path));
 }
 for(const path of ['src','scripts','pipeline','package.json','package-lock.json','Dockerfile','compose.yaml'])walk(join(root,path));return h.digest('hex');
}
export interface DockerContainer {Id:string;Name:string;Image?:string;Created?:string;State:{Running:boolean;StartedAt?:string};Config:{Labels?:Record<string,string>};Mounts:{Type:string;Name?:string;Source:string;Destination:string;RW?:boolean}[];NetworkSettings:{Ports?:Record<string,{HostIp:string;HostPort:string}[]|null>};}
/** Stable identities of every container and its volume/bind mounts in a QA project. */
export function hostReceiptProjectIdentities(containers:DockerContainer[],volumes:HostReceiptVolume[]=[]):HostReceiptProject[]{
 const projects=new Map<string,DockerContainer[]>();
 for(const c of containers){const name=c.Config.Labels?.['com.docker.compose.project'];if(name?.startsWith('curriculos-abertos-clean-'))projects.set(name,[...(projects.get(name)||[]),c]);}
 for(const volume of volumes)if(volume.project.startsWith('curriculos-abertos-clean-')&&!projects.has(volume.project))projects.set(volume.project,[]);
 return [...projects].map(([name,rows])=>{
  const details=rows.map(c=>({id:c.Id,name:c.Name,image:c.Image,created:c.Created,running:c.State.Running,started_at:c.State.StartedAt,mounts:c.Mounts.map(m=>({type:m.Type,name:m.Name??'',source:m.Source,destination:m.Destination})).sort((a,b)=>JSON.stringify(a).localeCompare(JSON.stringify(b)))})).sort((a,b)=>a.id.localeCompare(b.id));
  assert.ok(details.length&&details.every(c=>c.id&&c.image&&c.created&&Number.isFinite(Date.parse(c.created))&&c.started_at&&Number.isFinite(Date.parse(c.started_at))&&typeof c.running==='boolean'),'Incomplete retained QA identity');
  const attached=volumes.filter(v=>v.project===name).map(v=>({name:v.name,driver:v.driver,mountpoint:v.mountpoint,created_at:v.created_at})).sort((a,b)=>a.name.localeCompare(b.name));
  assert.ok(new Set(attached.map(v=>v.name)).size===attached.length&&attached.every(v=>v.name&&v.driver&&v.mountpoint&&v.created_at&&Number.isFinite(Date.parse(v.created_at))),'Incomplete retained QA volume identity');
  const volumeNames=new Set(attached.map(v=>v.name));
  assert.ok(details.every(c=>c.mounts.every(m=>m.type!=='volume'||volumeNames.has(m.name))),'Mounted QA volume not found in the project volume inventory');
  return {name,identity_sha256:hash(JSON.stringify({containers:details,volumes:attached}))};
 }).sort((a,b)=>a.name.localeCompare(b.name));
}
function dockerContainers():DockerContainer[]{const ids=command('docker',['ps','-aq']).split(/\s+/).filter(Boolean);assert.ok(ids.length<=500,'Too many containers for bounded QA inspection');return ids.length?JSON.parse(command('docker',['inspect',...ids])):[];}
function dockerHostReceiptVolumes(_projects:string[]):HostReceiptVolume[]{
 const result:HostReceiptVolume[]=[];
 const names=command('docker',['volume','ls','-q','--filter','label=com.docker.compose.project']).split(/\s+/).filter(Boolean);
 assert.ok(names.length<=500,'Too many volumes for bounded QA inspection');
 if(names.length){const volumes=JSON.parse(command('docker',['volume','inspect',...names])) as {Name:string;Driver:string;Mountpoint:string;CreatedAt:string;Labels?:Record<string,string>}[];
  assert.equal(volumes.length,names.length,'Incomplete QA volume inventory');
  for(const v of volumes){const project=v.Labels?.['com.docker.compose.project'];if(project?.startsWith('curriculos-abertos-clean-'))result.push({name:v.Name,project,driver:v.Driver,mountpoint:v.Mountpoint,created_at:v.CreatedAt});}
 }
 return result;
}
function defaultSnapshot(requiresDocker:boolean):QaSnapshot{
 const s=statfsSync('.'),result:QaSnapshot={host_free_bytes:s.bavail*s.bsize,projects:[]};
 if(!requiresDocker)return result;
 const containers=dockerContainers(),projects=new Map<string,string[]>();
 for(const c of containers){const name=c.Config.Labels?.['com.docker.compose.project'];if(name?.startsWith('curriculos-abertos-clean-'))projects.set(name,[...(projects.get(name)||[]),c.Id]);}
 result.projects=[...projects].map(([name,containers])=>({name,containers}));
 result.test_fixtures=containers.filter(c=>c.Name.startsWith('/ca-tests-')).map(c=>({kind:'container' as const,id:c.Id,name:c.Name.slice(1)}));
 const fixtureVolumes=command('docker',['volume','ls','-q','--filter','name=ca-tests-data-']).split(/\s+/).filter(Boolean);for(const name of fixtureVolumes)result.test_fixtures.push({kind:'volume',id:name,name});
 const app=containers.find(c=>c.State.Running&&c.Config.Labels?.['com.docker.compose.service']==='app'&&c.Config.Labels?.['com.docker.compose.project']?.startsWith('curriculos-abertos'));
 if(app){const disk=JSON.parse(command('docker',['exec',app.Id,'node','-e',"const fs=require('fs');const d=fs.statfsSync('/app/var');console.log(JSON.stringify({bytes:d.bavail*d.bsize}))"]));result.docker_free_bytes=disk.bytes;}
 else {
  const db=containers.find(c=>c.State.Running&&c.Config.Labels?.['com.docker.compose.service']==='db');
  assert.ok(db,'A running container is required for a read-only measurement of Docker disk; no container will be started');
  const lines=command('docker',['exec',db.Id,'df','-Pk','/var/lib/postgresql/data']).split('\n');result.docker_free_bytes=Number(lines.at(-1)!.trim().split(/\s+/)[3])*1024;
 }
 assert.ok(Number.isSafeInteger(result.docker_free_bytes)&&result.docker_free_bytes!>=0,'Invalid Docker free space measurement');return result;
}
function defaultCleanupGuards(resources:QaResource[]){
 command('ps',['-axo','pid,ppid,state,etime,comm']);const mounts=command('mount',[]),containers=dockerContainers();
 const opened=spawnSync('lsof',['-nP','-Fpn'],{encoding:'utf8',timeout:30000,maxBuffer:32*1024**2});
 assert.equal(opened.status,0,'lsof check failed');assert.equal(opened.stderr.trim(),'','Incomplete lsof check');
 const openPaths=opened.stdout.split('\n').filter(line=>line.startsWith('n')).map(line=>line.slice(1));
 for(const r of resources){
  if(r.path){const path=resolve(r.path);for(const p of openPaths)assert.ok(!(p===path||p.startsWith(path+'/')),'Resource is open; cleanup refused');
   for(const c of containers)for(const m of c.Mounts)if(m.Type==='bind'){const src=m.Source.replace(/^\/host_mnt(?=\/)/,'');assert.ok(!(src===path||within(path,src)||within(src,path)),'Resource is mounted; cleanup refused');}
   assert.ok(!mounts.split('\n').some(line=>line.includes(' on '+path+' ')||line.includes(' on '+path+'/')),'Resource has filesystem mount');
  }
  if(r.kind==='volume')for(const c of containers)assert.ok(!c.Mounts.some(m=>m.Name===r.id),'Volume is referenced by a container');
 }
}
function defaultResourceUsage(resources:QaResource[]):ReturnType<QaProbes['resourceUsage']>{
 command('ps',['-axo','pid,ppid,state,etime,comm']);const mounts=command('mount',[]).split('\n'),containers=dockerContainers();
 const opened=spawnSync('lsof',['-nP','-Fpn'],{encoding:'utf8',timeout:30000,maxBuffer:32*1024**2});assert.equal(opened.status,0,'lsof check failed');assert.equal(opened.stderr.trim(),'','Incomplete lsof check');
 const openPaths=opened.stdout.split('\n').filter(line=>line.startsWith('n')&&line.length>1).map(line=>line.slice(1));
 return resources.filter(r=>r.path||r.kind==='volume').map(r=>{
  const path=r.path?resolve(r.path):undefined,contains=(candidate:string)=>!!path&&(candidate===path||candidate.startsWith(path+'/')),mountIntersects=(candidate:string)=>contains(candidate)||!!path&&path.startsWith(candidate+'/');
  return{resource_id:r.id,...(path?{path}:{}),open_paths:openPaths.filter(contains),filesystem_mounts:mounts.filter(line=>mountIntersects(line.split(' on ')[1]?.split(' (')[0]??'')),
   bind_mounts:containers.flatMap(c=>c.Mounts.filter(m=>m.Type==='bind'&&mountIntersects(m.Source.replace(/^\/host_mnt(?=\/)/,''))).map(m=>({container_id:c.Id,source:m.Source,destination:m.Destination}))),
   volume_references:r.kind==='volume'?containers.flatMap(c=>c.Mounts.filter(m=>m.Type==='volume'&&m.Name===r.id).map(()=>({container_id:c.Id,name:r.id}))) : []};
 });
}
const defaultProbes:QaProbes={snapshot:defaultSnapshot,processIdentity,cleanupGuards:defaultCleanupGuards,resourceUsage:defaultResourceUsage,containers:dockerContainers,hostReceiptVolumes:dockerHostReceiptVolumes,sourceFingerprint:sourceTreeHash,activeJobs(project){
 assert.match(project,/^curriculos-abertos-clean-[a-z0-9-]+$/);const containers=dockerContainers().filter(c=>c.Config.Labels?.['com.docker.compose.project']===project);if(!containers.length)return[];
 const db=containers.find(c=>c.Config.Labels?.['com.docker.compose.service']==='db'&&c.State.Running);assert.ok(db,'Cannot reconcile jobs in an unavailable QA database');
 const text=command('docker',['exec',db.Id,'psql','-U','curriculos_qa','-d','curriculos_qa','-At','-v','ON_ERROR_STOP=1','-c',"SELECT coalesce(json_agg(row_to_json(j)),'[]'::json) FROM (SELECT id,status FROM jobs WHERE status IN ('queued','running'))j"]);return JSON.parse(text);
 },runtimeFingerprint(id){return{image_id:command('docker',['inspect',id,'--format','{{.Image}}']),source_tree_sha256:command('docker',['exec',id,'node','--import','tsx','scripts/release-check.ts','fingerprint'],60000)};},databaseCluster(id){return command('docker',['exec',id,'psql','-U','curriculos_qa','-d','curriculos_qa','-At','-v','ON_ERROR_STOP=1','-c','SELECT system_identifier::text FROM pg_control_system()']);},inventory(root,requiresDocker){
 const script=fileURLToPath(new URL('./ops-resource-inventory.py',import.meta.url));
 const report=JSON.parse(command('python3',[script,'--details'],120000));
 assert.equal(report.root,root,'QA inventory must inspect the same workspace');
 assert.equal(report.processes?.ok,true,'Process inventory failed');assert.equal(report.mounts?.ok,true,'Mount inventory failed');
 if(requiresDocker){assert.equal(report.docker_disk?.ok,true,'Docker inventory failed');assert.equal(report.docker_inventory?.ok,true,'Docker mount inventory failed');}
 return report;
}};

/** Observation only: this does not release, reconcile or authorize a fixture.
 * The sole runtime caller supplies the fixed reviewed tuple above. */
export function assertSeDeferredFixtureObservation(root:string,pin:{id:string;sha256:string},bytes:Buffer,
 probe:(pid:number)=>QaProcessIdentity|null,host:string){
 assert.equal(hash(bytes),pin.sha256,'Deferred fixture ledger changed');
 const target=JSON.parse(bytes.toString('utf8')) as RunRecord;
 assert.equal(target.schema,'curriculos/qa-run-v1');assert.equal(target.id,pin.id);assert.equal(target.root,root);
 assert.equal(target.kind,'tests');assert.equal(target.status,'failed');assert.equal(target.inputs.qa_fixture_scope,'job-barrier-fixture');
 assert.equal(target.process.host,host,'Deferred fixture belongs to another host');
 assert.ok(!sameProcess(probe(target.process.pid),target.process),'Deferred fixture owner is live');
 assert.ok(Array.isArray(target.children)&&Array.isArray(target.resources));
 for(const child of target.children)assert.ok(!sameProcess(probe(child.pid),child),'Deferred fixture child is live');
 assert.ok(target.resources.some(r=>r.kind==='qa-runtime-quiescence'&&r.status==='planned'),'Expected unresolved transport barrier missing');
 return target;
}

export function assertSePreclaimPhase(record:{kind:string;status:string;children:unknown[];resources:QaResource[];error?:string;id:string;process:QaProcessIdentity},result:Record<string,unknown>,journal:string,phase:'fingerprint'|'portability'='fingerprint'){
 assert.equal(record.kind,'se-source-receipt');assert.equal(record.status,'failed');assert.equal(record.children.length,0);
 assert.equal(record.resources.length,2);
 assert.ok(record.resources.some(r=>r.kind==='receipt-journal'&&r.path===journal&&r.status==='planned'));
 assert.ok(record.resources.some(r=>r.kind==='process'&&r.status==='cleaned'));
 if(phase==='fingerprint')assert.match(record.error??'',/raise ClaimError\('SE EM producer code differs from the admitted identity'\)/);
 else {assert.match(record.error??'',/payload=prepare_payload/);assert.match(record.error??'',/portability = verify_portability/);assert.match(record.error??'',/ValueError: Portability requires unchanged content_identity\s*$/);}
 assert.equal(result.run_id,record.id);assert.deepEqual(result.parent,record.process);assert.equal(result.exit_code,1);assert.equal(result.reason,'command_failed');
 assert.equal(result.data_removed,false);
 assert.deepEqual(result.owned_container_stop,{requested:false});assert.deepEqual(result.owned_database_operation_stop,{requested:false});
}

export function assertSeReceiptResource(resource:QaResource){
 assert.ok(resource.owned&&((resource.kind==='process'&&resource.disposition==='disposable'&&!resource.path)
  ||(resource.kind==='receipt-journal'&&resource.disposition==='retain')),'SE private receipt may claim only its watchdog process and retained receipt journal');
}

/** Fixed private filesystem SE receipt; no shell, Docker, SQL or alternate worker. */
export function isSeEmReceiptCommand(root:string,executable:string,args:string[],directory?:string):boolean {
 if(executable!==join(root,'var/venv-pipeline/bin/python')||args[0]!=='-B')return false;
 if(args.length===2&&args[1]===join(root,'pipeline/qa_se_em_delta_worker.py'))return true;
 const verifier=fileURLToPath(new URL('./qa-receipt-verify.py',import.meta.url));
 return !!directory&&args.length===4&&args[1]===verifier&&args[2]===root&&args[3]===join(directory,'receipt-intent.json');
}

/** Exact commands permitted during a host-only receipt for the admitted source. */
export function isHostReceiptCommand(root:string,directory:string,executable:string,args:string[],kind:string='reviewed-to'):boolean {
 const entries:Record<string,string>={'reviewed-to':'qa_reviewed_to_entry.py','reviewed-mt':'qa_reviewed_mt_entry.py','reviewed-pe':'qa_reviewed_pe_entry.py','reviewed-ro':'qa_reviewed_ro_entry.py','reviewed-df':'qa_reviewed_df_entry.py','reviewed-al':'qa_reviewed_al_entry.py'};
 if(!Object.hasOwn(entries,kind))return false;
 const child=join(directory,'receipt-workspace','pipeline',entries[kind]);
 const runtimeIdentity=join(directory,'receipt-workspace','pipeline','reviewed_to_runtime_identity.py');
 const verifier=fileURLToPath(new URL('./qa-receipt-verify.py',import.meta.url));
 const python=join(root,'var/venv-pipeline/bin/python');
 const mtPlanner=join(root,'scripts/qa-reviewed-mt-plan-child.ts');
 const pePlanner=join(root,'scripts/qa-reviewed-pe-plan-child.ts');
 const roPlanner=join(root,'scripts/qa-reviewed-ro-plan-child.ts');
 const dfPlanner=join(root,'scripts/qa-reviewed-df-plan-child.ts');
 const dfCopy=join(root,'scripts/qa-reviewed-copy-child.ts');
 const alPlanner=join(root,'scripts/qa-reviewed-al-plan-child.ts');
 return (executable===python&&args.length===2&&args[0]==='-B'&&args[1]===child)
  ||(kind==='reviewed-mt'&&executable===realpathSync(process.execPath)&&args.length===3&&args[0]==='--import'&&args[1]==='tsx'&&args[2]===mtPlanner)
  ||(kind==='reviewed-pe'&&executable===realpathSync(process.execPath)&&args.length===3&&args[0]==='--import'&&args[1]==='tsx'&&args[2]===pePlanner)
  ||(kind==='reviewed-ro'&&executable===realpathSync(process.execPath)&&args.length===3&&args[0]==='--import'&&args[1]==='tsx'&&args[2]===roPlanner)
  ||(kind==='reviewed-df'&&executable===realpathSync(process.execPath)&&args.length===3&&args[0]==='--import'&&args[1]==='tsx'&&args[2]===dfPlanner)
  ||(kind==='reviewed-df'&&executable===realpathSync(process.execPath)&&args.length===3&&args[0]==='--import'&&args[1]==='tsx'&&args[2]===dfCopy)
  ||(kind==='reviewed-al'&&executable===realpathSync(process.execPath)&&args.length===3&&args[0]==='--import'&&args[1]==='tsx'&&args[2]===alPlanner)
  ||(executable===python&&args.length===3&&args[0]==='-B'&&args[1]===runtimeIdentity&&args[2]===root)
  ||(executable==='python3'&&args.length===3&&args[0]===verifier&&args[1]===root&&args[2]===join(directory,'receipt-intent.json'));
}

/** Reviewed DF children and their Python watchdog must not inherit
 * runtime startup hooks, caller-supplied PATH, or environment credentials.
 * The lease values come only from this QaRun, never from command options. */
export function hostReceiptEnvironment(root:string,runId:string,token:string,parentPid:number,home:string|undefined):NodeJS.ProcessEnv {
 assert.ok(root&&runId&&token&&Number.isSafeInteger(parentPid)&&parentPid>0);
 return {PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',NODE_ENV:'production',...(home?{HOME:home}:{}),
  PYTHONPATH:'',PYTHONHOME:'',PYTHONNOUSERSITE:'1',PYTHONDONTWRITEBYTECODE:'1',
  QA_EXECUTOR_ROOT:root,QA_EXECUTOR_RUN_ID:runId,QA_EXECUTOR_TOKEN:token,QA_EXECUTOR_PARENT_PID:String(parentPid)};
}

/** Admission and the independently supervised monitor must resolve the same
 * Docker binary and default context. Explicit overrides are refused until
 * they can be bound to the inspected daemon across both processes. */
export function assertHostReceiptDockerEnvironment(env:NodeJS.ProcessEnv,lookup=(path:string)=>{
 const result=spawnSync('/usr/bin/which',['docker'],{env:{PATH:path,NODE_ENV:'production'},encoding:'utf8',timeout:5000});
 assert.equal(result.status,0,'Cannot resolve Docker executable');return realpathSync(String(result.stdout).trim());
}){
 for(const name of ['DOCKER_HOST','DOCKER_CONTEXT','DOCKER_CONFIG','DOCKER_TLS','DOCKER_TLS_VERIFY','DOCKER_CERT_PATH','DOCKER_API_VERSION','DOCKER_CUSTOM_HEADERS'])
  assert.equal(env[name],undefined,`Host receipt cannot bind explicit ${name} to its watchdog`);
 const safePath='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin';
 assert.equal(lookup(env.PATH??''),lookup(safePath),'Host receipt Docker executable differs from its watchdog');
}

export class QaExecutor {
 readonly root:string;readonly probes:QaProbes;
 constructor(options:{root?:string;probes?:Partial<QaProbes>}={}){this.root=realpathSync(options.root??process.cwd());this.probes={...defaultProbes,...options.probes};}
 private runPath(id:string){assert.match(id,idPattern);const path=join(this.root,'var/jobs',id,'retention.json');noSymlinkPath(this.root,path);return path;}
 private lock(){return join(this.root,lockName);}
 /** Fixed producer only; caller cannot inject a callback or pending-run pins. */
 async createIsolatedSeReceipt(owner:string){
  assert.ok(owner.trim());const {executeSeEmDeltaReceipt}=await import('./qa-se-em-receipt-run');
  const options:InternalOptions={kind:'se-source-receipt',purpose:'Generate private SE EM source-update receipt from pinned reviewed deltas',owner,requiresDocker:false,inputs:{se_em_delta_request:'v1'},[isolatedSeAuthority]:true};
  return this.run(options,executeSeEmDeltaReceipt);
 }
 verifySeDeferredFixture(except:string){
  assert.deepEqual(this.pendingRuns(except),[seDeferredFixture.id],'SE isolation permits only the single pinned unresolved fixture');
  return this.observeSeDeferredFixture();
 }
 private observeSeDeferredFixture(){
  const path=this.runPath(seDeferredFixture.id);
  assert.ok(!entryPresent(join(dirname(path),'reconciliation.lock.json')),'Deferred fixture reconciliation is active');
  const owner=this.probes.processIdentity(process.pid);assert.ok(owner,'Current owner identity missing');
  const target=assertSeDeferredFixtureObservation(this.root,seDeferredFixture,readControlFile(path),this.probes.processIdentity,owner.host);
  for(const child of watchdogChildren(target,this.root,this.probes.processIdentity))assert.ok(!sameProcess(this.probes.processIdentity(child.pid),child),'Deferred fixture watchdog/child is live');
  return {id:seDeferredFixture.id,ledger_sha256:seDeferredFixture.sha256,scope:'Only independent private SE filesystem receipt. Fixture remains unresolved and blocks all other QA.',resources_touched:false,docker_inspected:false};
 }
 private inspectSeFailedPreclaim(failure:SeKnownPreclaimFailure){
  const path=this.runPath(failure.id),bytes=readControlFile(path);
  assert.equal(hash(bytes),failure.sha256,'Fixed SE failed ledger changed');
  const target=JSON.parse(bytes.toString('utf8')) as RunRecord;
  assert.equal(target.schema,'curriculos/qa-run-v1');assert.equal(target.root,this.root);assert.equal(target.id,failure.id);
  assert.equal(target.kind,'se-source-receipt');assert.equal(target.status,'failed');assert.equal(target.children.length,0);
  assert.equal(target.process.host,this.probes.processIdentity(process.pid)?.host);assert.ok(!sameProcess(this.probes.processIdentity(target.process.pid),target.process),'SE preclaim owner is active');
  for(const child of watchdogChildren(target,this.root,this.probes.processIdentity))assert.ok(!sameProcess(this.probes.processIdentity(child.pid),child),'SE preclaim watchdog/child is active');
  const directory=dirname(path),journal=join(directory,'receipt-intent.json');
  assert.equal(target.resources.length,2);assert.ok(target.resources.some(r=>r.kind==='receipt-journal'&&r.path===journal&&r.status==='planned'));
  assert.ok(target.resources.some(r=>r.kind==='process'&&r.status==='cleaned'));
  assert.ok(!entryPresent(journal),'SE preclaim journal exists; intent recovery is required');
  assert.ok(!readdirSync(directory).some(name=>name.startsWith('receipt-template-')),'SE preclaim template exists');
  const resultBytes=readControlFile(join(directory,failure.result));assert.equal(hash(resultBytes),failure.resultSha256);
  const result=JSON.parse(resultBytes.toString('utf8'));assertSePreclaimPhase(target,result,journal,failure.phase);
  const worker='pipeline/qa_se_em_delta_worker.py',workerSha='894f78a3ef516ac92b8c57f02513e8636953fc25626beabb2845920eef32960f';
  assert.equal(hash(readFileSync(join(this.root,worker))),workerSha,'Reviewed preclaim worker changed');
  const peerPath=failure.peerPath,peerBytes=readFileSync(join(this.root,peerPath));
  assert.equal(hash(peerBytes),failure.peerSha256);
  const peer=JSON.parse(peerBytes.toString('utf8'));assert.ok(peer.code_pins.some((pin:{path:string;sha256:string})=>pin.path===worker&&pin.sha256===workerSha));
  if(failure.phase==='portability'){
   const proofPath='var/jobs/em-long-run-prep-20261116-r1/receipt-route/se-preclaim4afd-executed-code.json',proofBytes=readFileSync(join(this.root,proofPath));
   assert.equal(hash(proofBytes),'4132116f9019d5b0b9bc29f3b1149fae55439842a4ff7d1418eba0953c5d4f50');
   const proof=JSON.parse(proofBytes.toString('utf8'));assert.equal(proof.run_id,target.id);assert.equal(proof.aggregate_sha256,target.inputs.se_em_producer_code_sha256);
   const rows:string[]=[];for(const pin of proof.files as {path:string;physical_path:string;sha256:string}[]){
    const physical=join(this.root,pin.physical_path);noSymlinkPath(this.root,physical);assert.equal(hash(readFileSync(physical)),pin.sha256,'Executed preclaim dependency changed');rows.push(`${basename(pin.path)}:${pin.sha256}\n`);
   }
   assert.equal(hash(rows.join('')),proof.aggregate_sha256);assert.ok(peer.code_pins.some((pin:{path:string;sha256:string})=>pin.path==='pipeline/se_em_delta_receipt_producer.py'&&pin.sha256==='d01b0ed5c6f4de5bda6724af55e8e739ecbc4a9a343a335f35013970d9a44b72'));
  }

  return {path,bytes,target,journal,proof:{failed_run:target.id,failed_ledger_sha256:failure.sha256,worker,worker_sha256:workerSha,peer_path:peerPath,watchdog_result_sha256:failure.resultSha256,journal_absent:true,template_absent:true,phase:failure.phase==='fingerprint'?'fingerprint refusal before prepare_payload or ReceiptClaim; no content-addressed outputs were allocated':'portability refusal in read-only prepare_payload before validation, ReceiptClaim or writing; executed producer bytes are archived and bound to peer review'}};
 }
 /** Retain only the fixed, proven before-claim SE failure. Never recovers a
  * barrier or accepts caller-supplied IDs, hashes, scopes or callbacks. */
 async retainFailedSePreclaim(owner:string,reason:string){
  assert.ok(owner.trim()&&reason.trim().length>=10);
  const matches=this.pendingRuns().filter(id=>seKnownPreclaimFailures.some(pin=>pin.id===id));assert.equal(matches.length,1,'Exactly one known terminal SE preclaim failure must require retention');
  const failure=seKnownPreclaimFailures.find(pin=>pin.id===matches[0])!;
  const options:InternalOptions={kind:'se-preclaim-review',purpose:'Retain a fixed, proven SE refusal before any receipt allocation',owner,requiresDocker:false,[sePreclaimReviewAuthority]:failure};
  return this.run(options,qa=>{
   qa.reserve({required_free_bytes:20*GiB+128*1024**2,reserve_bytes:20*GiB,stage:'Fixed before-claim review; bounded evidence plus 128 MiB host growth allowance'});
   const observed=this.inspectSeFailedPreclaim(failure);this.observeSeDeferredFixture();
   const reviewPath=join(dirname(observed.path),'reconciliation.lock.json'),reviewOwner=randomUUID();
   const reviewResource=qa.registerResource({kind:'preclaim-review-lock',id:'preclaim-review-lock',path:reviewPath,owned:true,disposition:'disposable'});
   exclusive(reviewPath,{owner:reviewOwner,process:this.probes.processIdentity(process.pid),at:now()});qa.markResource(reviewResource,'created');
   let writeAttempted=false,completed=false;
   try{
    this.inspectSeFailedPreclaim(failure);
    const backup=join(qa.directory,'original-failed-ledger.json'),backupResource=qa.registerResource({kind:'preclaim-original-ledger',id:'preclaim-original-ledger',path:backup,owned:true,disposition:'retain'});
    const fd=openSync(backup,'wx',0o600);try{writeFileSync(fd,observed.bytes);fsyncSync(fd);}finally{closeSync(fd);}qa.markResource(backupResource,'retained',{sha256:hash(observed.bytes)});
    const proof={schema:'curriculos/se-preclaim-retention-review/1',at:now(),owner,reason,...observed.proof,fixture_ledger_unchanged:seDeferredFixture.sha256,no_data_deleted:true,no_receipt_or_acceptance_created:true,original_ledger_backup:relative(this.root,backup)};
    const receiptPath=join(dirname(observed.path),'se-preclaim-retention-'+qa.record.id+'.json'),receiptResource=qa.registerResource({kind:'preclaim-retention-receipt',id:'preclaim-retention-receipt',path:receiptPath,owned:true,disposition:'retain'});
    exclusive(receiptPath,proof);qa.markResource(receiptResource,'retained',{sha256:hash(readFileSync(receiptPath))});
    const target=observed.target;target.status='retained';target.updated_at=now();target.retention={reason,review_event:'Preserve failed fingerprint evidence; do not reuse this failed run'};
    target.resources=target.resources.map(r=>r.kind==='receipt-journal'?{...r,status:'retained' as const,metadata:{...r.metadata,observed_exists:false,phase_proof:failure.phase==='fingerprint'?'se-fingerprint-refusal-before-prepare-v1':'se-portability-refusal-before-claim-v1'}}:r);
    target.reports.push(basename(receiptPath));
    assert.ok(readFileSync(observed.path).equals(observed.bytes),'SE failed ledger changed during review');assert.ok(!entryPresent(observed.journal));this.observeSeDeferredFixture();
    writeAttempted=true;atomic(observed.path,target);assert.deepEqual(JSON.parse(readFileSync(observed.path,'utf8')),target);
    qa.recordReport('se-preclaim-retention-result',{...proof,new_retained_ledger_sha256:hash(readFileSync(observed.path))});
    completed=true;return {run_id:qa.record.id,retained_run:target.id,fixture_changed:false,receipt_created:false};
   }finally{
    if(!writeAttempted||completed){const lock=JSON.parse(readControlFile(reviewPath).toString('utf8'));assert.equal(lock.owner,reviewOwner);unlinkSync(reviewPath);qa.markResource(reviewResource,'cleaned');}
   }
  });
 }
 async readRetainedBarrierFixture(pins:RecoveryPins,projects:HostReceiptProject[],owner:string){
  assert.ok(owner.trim());
  const {runRetainedBarrierRead}=await import('./qa-barrier-recovery-run');
  const reviewed=Object.freeze({...pins}), reviewedProjects=projects.map(p=>({...p}));
  const options:InternalOptions={kind:'tests',purpose:'Read-only adjudication of a retained synthetic barrier fixture',owner,requiresDocker:true,acceptanceScope:'job-barrier-fixture',retainExistingProjects:reviewedProjects.map(p=>p.name),monitoredTestQaProjects:reviewedProjects,[barrierReadAuthority]:reviewed};
  return this.run(options,run=>runRetainedBarrierRead(run,reviewed));
 }
 async quarantineRetainedBarrierFixture(pins:RecoveryPins,projects:HostReceiptProject[],owner:string){
  assert.ok(owner.trim());
  // Keep disabled until authenticated child/watchdog crash and containment
  // tests pass and a fixed, reviewed consumer can revalidate the quarantine.
  assert.fail('Fixture quarantine admission is not yet enabled');
  const {runFixtureQuarantine}=await import('./qa-fixture-quarantine-run');
  const reviewed=Object.freeze({...pins}),reviewedProjects=projects.map(p=>({...p}));
  const options:InternalOptions={kind:'tests',purpose:'Contain retained synthetic fixture without adjudicating its barrier',owner,requiresDocker:true,acceptanceScope:'job-barrier-fixture',retainExistingProjects:reviewedProjects.map(p=>p.name),monitoredTestQaProjects:reviewedProjects,[fixtureQuarantineAuthority]:reviewed};
  return this.run(options,run=>runFixtureQuarantine(run,reviewed));
 }
 async run<T>(options:QaRunOptions,body:(run:QaRun)=>Promise<T>|T):Promise<T>{
  const readRecovery=(options as InternalOptions)[barrierReadAuthority],quarantine=(options as InternalOptions)[fixtureQuarantineAuthority],isolatedSe=(options as InternalOptions)[isolatedSeAuthority],sePreclaimReview=(options as InternalOptions)[sePreclaimReviewAuthority];
  assert.ok(!(readRecovery&&quarantine),'Recovery authorities cannot be combined');const recovery=readRecovery??quarantine;
  assert.ok(!context.getStore(),'Nested heavy QA must use the existing context, not acquire a second lock');
  assert.match(options.kind,/^[a-z][a-z0-9-]*$/);assert.ok(options.purpose.trim());
  if(options.kind==='se-preclaim-review')assert.ok(seKnownPreclaimFailures.some(pin=>pin===sePreclaimReview)&&options.requiresDocker===false&&!options.project&&!options.acceptanceScope,'SE preclaim review requires the fixed retention authority');
  if(options.kind==='se-source-receipt')assert.ok(isolatedSe===true&&options.requiresDocker===false&&!options.hostReceiptProjects&&!options.project&&!options.acceptanceScope&&!options.retainExistingProjects,'SE private receipt requires only the fixed filesystem scope');
  assert.ok(!['reviewed-mt','reviewed-pe','reviewed-ro','reviewed-df','reviewed-al'].includes(options.kind)||!!options.hostReceiptProjects,'Reviewed MT/PE/RO/DF/AL requires the host-only project classification');
  if(options.acceptanceScope==='job-barrier-fixture'){
   assert.equal(options.kind,'tests','Job barrier fixture scope is restricted to tests');
   assert.ok(options.monitoredTestQaProjects&&options.retainExistingProjects?.length===2,'Job barrier fixture requires both classified and monitored QAs');
  }
  if(options.hostReceiptProjects){
   if(options.kind==='reviewed-df')assertHostReceiptDockerEnvironment(process.env);
   assert.ok(['reviewed-to','reviewed-mt','reviewed-pe','reviewed-ro','reviewed-df','reviewed-al'].includes(options.kind),'Host-only project classification is restricted to reviewed receipt kinds');
   assert.equal(options.requiresDocker,true,'Host-only receipts require Docker capacity and identity inspection');
   assert.ok(!options.retainExistingProjects&&!options.acceptanceScope&&!options.project,'Host-only classification cannot be combined with a QA project or acceptance');
   const expected=options.hostReceiptProjects;
   assert.ok(expected.length===2&&new Set(expected.map(p=>p.name)).size===2,'Exactly two distinct, explicitly reviewed projects are required');
   assert.ok(expected.every(p=>/^curriculos-abertos-clean-[a-z0-9-]+$/.test(p.name)&&/^[a-f0-9]{64}$/.test(p.identity_sha256)),'Invalid preexisting QA project identity');
   options={...options,hostReceiptProjects:expected.map(p=>({...p}))};
  }
  if(options.monitoredTestQaProjects){
   assert.equal(options.kind,'tests','Monitored fixture classification is restricted to tests');
   assert.ok(options.acceptanceScope==='ACE-01/SP'||options.acceptanceScope==='job-barrier-fixture','Monitored fixture requires an explicit supported scope');
   assert.equal(options.requiresDocker,true,'Monitored fixture requires Docker');
   assert.ok(!options.hostReceiptProjects&&!options.project,'Monitored fixture cannot use another scope');
   const expected=options.monitoredTestQaProjects;
   assert.equal(expected.length,2,'Exactly two reviewed preexisting QAs are required');
   assert.equal(new Set(expected.map(p=>p.name)).size,2,'Reviewed QA project names must be unique');
   assert.ok(expected.every(p=>/^curriculos-abertos-clean-[a-z0-9-]+$/.test(p.name)&&/^[a-f0-9]{64}$/.test(p.identity_sha256)),'Invalid reviewed QA identity');
   assert.deepEqual([...expected.map(p=>p.name)].sort(),[...(options.retainExistingProjects??[])].sort(),'Reviewed QA identities must match classified projects');
   options={...options,monitoredTestQaProjects:expected.map(p=>({...p}))};
  }
  if(!this.probes.inventory||!this.probes.snapshot)throw Error('QA admission probes missing');
  // A container-local copy of var cannot serialize other host sessions.
  if(existsSync('/.dockerenv')&&this.probes.inventory===defaultProbes.inventory)throw Error('Run heavy QA on the host; a container-local lock cannot protect the workspace');
  noSymlinkPath(this.root,join(this.root,'var/jobs'));mkdirSync(join(this.root,'var/jobs'),{recursive:true,mode:0o700});
  if(entryPresent(this.lock())){
   const lease=JSON.parse(readControlFile(this.lock()).toString('utf8')) as {run_id:string;process:QaProcessIdentity};
   const live=this.probes.processIdentity(lease.process.pid);
   if(!sameProcess(live,lease.process))this.noteInterrupted(lease.run_id,'Owner no longer matches; explicit reconciliation required');
   throw Error(`QA lock held by ${lease.run_id}; ${sameProcess(live,lease.process)?'owner active':'interrupted; reconcile explicitly'}`);
  }
  const id='qa-'+options.kind+'-'+randomUUID(),token=randomUUID(),identity=this.probes.processIdentity(process.pid);assert.ok(identity);
  exclusive(this.lock(),{schema:'curriculos/qa-lock-v1',run_id:id,root:this.root,process:identity,token_sha256:hash(token),...(readRecovery?{barrier_read:barrierReadLeaseAuthority(token,this.root,id,JSON.stringify(readRecovery))}:{}),...(quarantine?{fixture_quarantine:fixtureQuarantineLeaseAuthority(token,this.root,id,JSON.stringify(quarantine))}:{})});
  let run:QaRun|undefined;
  try{
   const directory=dirname(this.runPath(id));mkdirSync(directory,{mode:0o700});
   const record:RunRecord={schema:'curriculos/qa-run-v1',id,kind:options.kind,purpose:options.purpose,owner:options.owner??'workspace QA operator',root:this.root,created_at:now(),updated_at:now(),process:identity,token_sha256:hash(token),status:'admitting',inputs:{...safeRecord(options.inputs),code_sha256:codeHash(this.root),...(options.acceptanceScope==='job-barrier-fixture'?{qa_fixture_scope:'job-barrier-fixture'}:{})},resources:[],reports:[],children:[]};
   run=new QaRun(this,record,token,options);run.persist();run.event('registered_before_admission');
   return await context.run(run,async()=>{
    const inventory=this.probes.inventory(this.root,options.requiresDocker!==false);run!.recordReport('inventory',inventory);
    const pending=this.pendingRuns(id);
    if(recovery){
     assert.deepEqual(pending,[recovery.runId],'Recovery requires exactly its own pending run');
     const targetPath=this.runPath(recovery.runId),bytes=readFileSync(targetPath);
     assert.ok(!entryPresent(join(dirname(targetPath),'reconciliation.lock.json')),'Target reconciliation review is unfinished');
     assert.equal(hash(bytes),recovery.ledgerSha256,'Reviewed target ledger changed');
     const target=JSON.parse(bytes.toString('utf8')) as RunRecord;
     assert.equal(target.id,recovery.runId);assert.equal(target.root,this.root);assert.equal(target.kind,'tests');assert.equal(target.inputs.qa_fixture_scope,'job-barrier-fixture');
     assert.ok(['failed','interrupted'].includes(target.status));
     assert.equal(target.process.host,this.probes.processIdentity(process.pid)?.host);assert.ok(!sameProcess(this.probes.processIdentity(target.process.pid),target.process),'Target owner is alive');
     for(const child of [...target.children,...watchdogChildren(target,this.root,this.probes.processIdentity)])assert.ok(!sameProcess(this.probes.processIdentity(child.pid),child),'Target child is alive');
     assert.ok(!entryPresent(join(dirname(targetPath),'reconciliation.lock.json')),'Target reconciliation review began during admission');
     run!.setInputs({target_run_id:recovery.runId,target_ledger_sha256:recovery.ledgerSha256});
    }else if(sePreclaimReview){
     assert.deepEqual([...pending].sort(),[seDeferredFixture.id,sePreclaimReview.id].sort(),'SE preclaim review requires only its fixed failure and the pinned unresolved fixture');
     this.observeSeDeferredFixture();this.inspectSeFailedPreclaim(sePreclaimReview);
    }else if(isolatedSe&&pending.length){
     const isolation=this.verifySeDeferredFixture(id);run!.setInputs({se_deferred_fixture_id:isolation.id,se_deferred_fixture_sha256:isolation.ledger_sha256});run!.recordReport('se-deferred-fixture-isolation',isolation);
    }else assert.equal(pending.length,0,`Unreconciled QA runs: ${pending.join(', ')}`);
    if(options.hostReceiptProjects){
     const observed=this.probes.containers(),volumes=this.probes.hostReceiptVolumes(options.hostReceiptProjects.map(p=>p.name)),actual=hostReceiptProjectIdentities(observed,volumes);
     const expected=[...options.hostReceiptProjects].sort((a,b)=>a.name.localeCompare(b.name));
     assert.deepEqual(actual,expected,'Preexisting QA identities changed before host-only admission');
     const snap=this.probes.snapshot(true);
     assert.deepEqual(snap.projects.map(p=>({name:p.name,containers:[...(p.containers??[])].sort()})).sort((a,b)=>a.name.localeCompare(b.name)),
      actual.map(p=>({name:p.name,containers:observed.filter(c=>c.Config.Labels?.['com.docker.compose.project']===p.name).map(c=>c.Id).sort()})),
      'QA projects changed during identity inspection');
     for(const project of actual)assert.equal(this.probes.activeJobs(project.name).length,0,'A retained QA has queued or running jobs; host-only receipt refused');
     for(const project of actual){
      run!.record.resources.push({kind:'compose-project',id:project.name,project:project.name,owned:false,disposition:'retain',status:'retained',metadata:{role:'preexisting QA retained during host-only receipt',identity_sha256:project.identity_sha256}});
      for(const c of observed.filter(row=>row.Config.Labels?.['com.docker.compose.project']===project.name)){
       run!.record.resources.push({kind:'container',id:c.Id,project:project.name,owned:false,disposition:'retain',status:'retained',metadata:{role:'preexisting QA container'}});
      }
      for(const volume of volumes.filter(row=>row.project===project.name))run!.record.resources.push({kind:'volume',id:volume.name,project:project.name,owned:false,disposition:'retain',status:'retained',metadata:{role:'preexisting QA volume',driver:volume.driver,mountpoint:volume.mountpoint,created_at:volume.created_at}});
     }
     run!.setInputs({host_receipt_project_identities:JSON.stringify(actual)});run!.event('host_receipt_qa_projects_classified',{projects:actual});
    }
    if(options.monitoredTestQaProjects){
     const expected=[...options.monitoredTestQaProjects].sort((a,b)=>a.name.localeCompare(b.name));
     const actual=hostReceiptProjectIdentities(this.probes.containers(),this.probes.hostReceiptVolumes(expected.map(p=>p.name)));
     assert.deepEqual(actual,expected,'Preexisting QA identities changed before fixture admission');
     for(const project of expected)assert.equal(this.probes.activeJobs(project.name).length,0,'A retained QA has queued or running jobs; fixture refused');
     run!.setInputs({monitored_test_qa_identities:JSON.stringify(actual)});
    }
    if(options.retainExistingProjects?.length){
     assert.ok(options.acceptanceScope==='ACE-01/SP'||(options.acceptanceScope==='job-barrier-fixture'&&options.kind==='tests'&&!!options.monitoredTestQaProjects),'Retaining integration projects requires an explicit supported scope');
     assert.notEqual(options.requiresDocker,false,'Retained QA projects require Docker identity checks');
     const expected=[...new Set(options.retainExistingProjects)].sort();assert.equal(expected.length,options.retainExistingProjects.length,'Retained QA project names must be unique');
     assert.ok(expected.length<=2,'At most two preexisting QA projects may be classified');
     for(const project of expected)assert.match(project,/^curriculos-abertos-clean-[a-z0-9-]+$/,'Retained project must use the isolated QA namespace');
     const snapshot=this.probes.snapshot(true),observed=snapshot.projects.map(project=>project.name).sort();assert.deepEqual(observed,expected,'The exact preexisting QA project set changed before acceptance admission');
     for(const project of snapshot.projects){
      const role=options.acceptanceScope==='job-barrier-fixture'?'preexisting QA project retained during isolated barrier fixture':'preexisting integration QA project retained during ACE-01 installation';
      run!.record.resources.push({kind:'compose-project',id:project.name,project:project.name,owned:false,disposition:'retain',status:'retained',metadata:{role}});
      for(const containerId of project.containers??[])run!.record.resources.push({kind:'container',id:containerId,project:project.name,owned:false,disposition:'retain',status:'retained',metadata:{role:'container belonging to preexisting integration QA project'}});
     }
     run!.setInputs({preexisting_qa_projects:expected.join(',')});run!.event('preexisting_qa_projects_classified',{projects:observed,resources_registered:true});
    }
    if(options.kind==='recovery'){
     const backups=this.list().filter(r=>r.id!==id&&r.status==='passed').filter(r=>{
      const previous=JSON.parse(readFileSync(this.runPath(r.id),'utf8')) as RunRecord;
      return previous.resources.some(resource=>resource.kind==='backup'&&resource.status!=='cleaned');
     });assert.equal(backups.length,0,`Review retained QA backups before another full backup: ${backups.map(r=>r.id).join(', ')}`);
    }
    run!.start();
    run!.installSignals();
    try{const result=await body(run!);run!.throwIfAborted();assert.ok(!process.exitCode,'QA reported a nonzero process.exitCode');run!.finish('passed');assert.equal(run!.record.status,'passed','QA did not close its disposable resources');return result;}
    catch(error){await run!.waitForGuardHandlers();if(!['failed','interrupted'].includes(run!.record.status))run!.finish(run!.interrupted?'interrupted':'failed',error);throw error;}
    finally{run!.removeSignals();run!.stopMonitor();}
   });
  }catch(error){if(run&&!['failed','interrupted','passed'].includes(run.record.status))run.finish('failed',error);throw error;}
  finally{
   // Never release the lock while a recorded child is still running.
   if(!run||!run.liveChildren().length){const lease=JSON.parse(readControlFile(this.lock()).toString('utf8'));if(lease.run_id===id&&lease.token_sha256===hash(token))unlinkSync(this.lock());}
  }
 }
 private pendingRuns(except?:string){
  const root=join(this.root,'var/jobs');return readdirSync(root).filter(id=>idPattern.test(id)&&id!==except).filter(id=>{
   const p=this.runPath(id);
   // Reconciliation may have persisted `retained` and then crashed before
   // completing its receipt or releasing this lock. A terminal ledger alone
   // cannot prove that review finished; require explicit recovery of the lock.
   if(entryPresent(join(dirname(p),'reconciliation.lock.json')))return true;
   // An executor-shaped directory with an absent or incompatible ledger may
   // be an interrupted admission. It cannot prove safe closure. Independent
   // evidence directories without generated IDs retain their own schemas.
   if(!entryPresent(p))return executorRunIdPattern.test(id);
   const row=JSON.parse(readControlFile(p).toString('utf8')) as RunRecord;
   if(row.schema!=='curriculos/qa-run-v1')return executorRunIdPattern.test(id);
   if(row.id!==id||row.root!==this.root||!['admitting','running','passed','retained','failed','interrupted'].includes(row.status))return true;
   // `finish('passed')` requires verified closure of every owned disposable
   // resource. A terminal word alone must not override that invariant after
   // an interrupted, corrupt, or externally edited ledger. Retained records
   // may keep resources, but malformed entries or recorded children cannot
   // establish a completed review either.
   if(!Array.isArray(row.resources)||!Array.isArray(row.children))return true;
   // A failed admission is also terminal when every resource is marked
   // cleaned. Malformed entries or inputs cannot establish that conclusion.
   if(row.resources.some(r=>!r||typeof r!=='object'||Array.isArray(r)||typeof r.kind!=='string'||!r.kind||typeof r.id!=='string'||!r.id||typeof r.owned!=='boolean'||!['retain','disposable'].includes(r.disposition)||typeof r.status!=='string'||!['planned','created','retained','cleaned'].includes(r.status)))return true;
   if(!row.inputs||typeof row.inputs!=='object'||Array.isArray(row.inputs))return true;
   if(Object.hasOwn(row.inputs,'qa_fixture_scope')&&row.inputs.qa_fixture_scope!=='job-barrier-fixture')return true;
   // A failed run can otherwise be admitted when every resource says
   // `cleaned`. That status alone is not proof that a quiescence barrier
   // was released; apply the same release rule to every ledger status.
   if(row.resources.some(r=>r&&typeof r==='object'&&r.kind==='qa-runtime-quiescence'&&!(r.status==='retained'&&r.metadata?.released===true)))return true;
   if(row.status==='passed'||row.status==='retained'){
    if(row.children.length!==0)return true;
    if(row.status==='passed'&&row.resources.some(r=>r.owned&&r.disposition==='disposable'&&r.status!=='cleaned'))return true;
    // A terminal status cannot bypass the independent release and fixture
    // closure checks required by reconcile. In particular, an acquisition
    // recorded as planned may have committed before a crash.
    if(row.resources.some(r=>isUnclosedBarrierFixtureResource(r,row.inputs)))return true;
   }
   return !['passed','retained'].includes(row.status)&&(row.status!=='failed'||row.children.length>0||row.resources.some(r=>r.status!=='cleaned'));
  });
 }
 private noteInterrupted(id:string,reason:string){
  const p=this.runPath(id);
  // An interrupted lease is the authority for this repair. Never rewrite an
  // unrelated or substituted ledger merely because it occupies the expected
  // path; bind the lease, ledger, owner identity and token before any write.
  noSymlinkPath(this.root,this.lock());
  const lease=JSON.parse(readControlFile(this.lock()).toString('utf8')) as {schema:string;run_id:string;root:string;process:QaProcessIdentity;token_sha256:string};
  assert.equal(lease.schema,'curriculos/qa-lock-v1');assert.equal(lease.run_id,id);assert.equal(lease.root,this.root);assert.match(lease.token_sha256,/^[a-f0-9]{64}$/);
  assert.equal(lease.process.host,this.probes.processIdentity(process.pid)?.host,'Cannot verify a lease from another host');
  assert.ok(!sameProcess(this.probes.processIdentity(lease.process.pid),lease.process),'Admission owner is active');
  if(!existsSync(p)){
   mkdirSync(dirname(p),{recursive:true,mode:0o700});
   exclusive(p,{schema:'curriculos/qa-run-v1',id,kind:'interrupted-admission',purpose:'Admission interrupted before the initial ledger was persisted; no data disposal authorized',owner:'Recorded lease owner',root:this.root,created_at:now(),updated_at:now(),process:lease.process,token_sha256:lease.token_sha256,status:'interrupted',inputs:{},resources:[],reports:[],children:[],error:reason} satisfies RunRecord);
   exclusive(join(dirname(p),'admission-recovery-'+randomUUID()+'.json'),{at:now(),reason,lease_recovered:true,data_removed:false});
  }
  const record=JSON.parse(readFileSync(p,'utf8')) as RunRecord;
  if(record.schema!=='curriculos/qa-run-v1')throw Error('Unknown lock owner record');
  assert.equal(record.id,id,'QA ledger identity differs from interrupted lease');assert.equal(record.root,this.root);
  assert.equal(record.token_sha256,lease.token_sha256,'QA ledger token differs from interrupted lease');
  assert.deepEqual(record.process,lease.process,'QA ledger owner differs from interrupted lease');
  if(['admitting','running'].includes(record.status)){record.status='interrupted';record.updated_at=now();record.error=reason;atomic(p,record);exclusive(join(dirname(p),'interruption-'+randomUUID()+'.json'),{at:now(),reason});}
 }
 reconcile(input:{runId:string;decision:'retain';reason:string;reviewedToPreclaim?:boolean}){
  assert.ok(input.reason.trim().length>=10,'An explicit retention reason is required');assert.equal(input.decision,'retain');
  const p=this.runPath(input.runId);if(!existsSync(p))this.noteInterrupted(input.runId,'Explicit reconciliation of interrupted admission');
  const reviewedLedger=readFileSync(p);
  const record=JSON.parse(reviewedLedger.toString('utf8')) as RunRecord;
  assert.equal(record.schema,'curriculos/qa-run-v1');assert.equal(record.id,input.runId,'QA ledger identity differs from requested run');assert.equal(record.root,this.root);
  assert.equal(record.process.host,this.probes.processIdentity(process.pid)?.host,'Cannot reconcile a run owned by another host');
  assert.ok(!sameProcess(this.probes.processIdentity(record.process.pid),record.process),'Owner is still active');
  const checkChildrenStopped=()=>{
   for(const child of [...record.children,...watchdogChildren(record,this.root,this.probes.processIdentity)]){
    assert.ok(child&&Number.isSafeInteger(child.pid)&&child.pid>0&&typeof child.start==='string'&&child.start.trim()&&child.host===record.process.host,'Cannot verify recorded child identity');
    assert.ok(!sameProcess(this.probes.processIdentity(child.pid),child),'Owned child is still active');
   }
  };
  checkChildrenStopped();
  // A quiescence barrier may outlive the process that acquired it.  A generic
  // retain decision cannot establish that it was released safely: in
  // particular, `planned` can mean the process died during acquisition.
  // No generic adjudication or cleanup of this resource is authorized here.
  for(const barrier of record.resources.filter(resource=>resource.kind==='qa-runtime-quiescence'))
   assert.ok(barrier.status==='retained'&&barrier.metadata?.released===true,
    'QA runtime quiescence release is unproven; explicit barrier recovery is required before reconciliation');
  assert.ok(record.inputs&&typeof record.inputs==='object'&&!Array.isArray(record.inputs),'Invalid QA inputs');
  assert.ok(!Object.hasOwn(record.inputs,'qa_fixture_scope')||record.inputs.qa_fixture_scope==='job-barrier-fixture','Invalid QA fixture scope');
  // A crash can leave the fixture scope missing even when a registered
  // resource carries the fixture marker or canonical name. Reconciliation
  // must not mark it retained while admission would still consider it open.
  const unresolved=record.resources.filter(resource=>isUnclosedBarrierFixtureResource(resource,record.inputs));
  assert.equal(unresolved.length,0,'Barrier fixture resources require explicit adjudication before reconciliation');
  assertNoUnadjudicatedShardResources(record.resources);
  if(typeof record.inputs.project==='string'&&record.inputs.project.startsWith('curriculos-abertos-clean-'))assert.equal(this.probes.activeJobs(record.inputs.project).length,0,'QA jobs are queued/running; reconcile their work before releasing the lease');
  // Serialize two operators reviewing the same dead lease. A crash during this
  // short review leaves evidence and blocks another review; it never deletes data.
  const reviewLock=join(dirname(p),'reconciliation.lock.json'),reviewOwner=randomUUID();
  exclusive(reviewLock,{owner:reviewOwner,process:this.probes.processIdentity(process.pid),at:now()});
  // Once the ledger write is attempted, a failure may leave `retained`
  // without its receipt. Keep the review lock so admission remains blocked
  // until a separate recovery can establish what was committed.
  let ledgerWriteAttempted=false,reviewCompleted=false;
  try{
  assert.ok(readFileSync(p).equals(reviewedLedger),'QA ledger changed before reconciliation lock; review again');
  const reviewedLease=entryPresent(this.lock())?readControlFile(this.lock()):undefined;
  const lease=reviewedLease?JSON.parse(reviewedLease.toString('utf8')):undefined;
  if(lease)assert.equal(lease.run_id,record.id,'Another run owns the workspace lock');
  // A killed receipt writer may have created content-addressed paths after
  // the parent registered only its journal. Reconcile the durable intent
  // before releasing the lease; it is not proof those paths are ours to delete.
  const inspectReceipt=()=>input.reviewedToPreclaim
   ? discoverReviewedToPreclaim(this.root,record.id,record.resources,record.status,record.inputs.reviewed_pipeline_sha256)
   : discoverReceiptIntentResources(this.root,record.id,record.resources,record.process);
  const receiptResources=inspectReceipt();
  const prior=record.resources.filter(r=>r.kind==='receipt-intent-output'),ordinary=record.resources.filter(r=>r.kind!=='receipt-intent-output');
  assert.equal(new Set(prior.map(r=>r.id)).size,prior.length,'Duplicate receipt output ledger IDs');
  for(const previous of prior){const current=receiptResources.find(r=>r.id===previous.id);assert.ok(current&&JSON.stringify(current)===JSON.stringify(previous),'Previously observed receipt resource changed; explicit adjudication required');}
  const ordinaryIds=new Set(ordinary.map(r=>r.id));assert.ok(receiptResources.every(r=>!ordinaryIds.has(r.id)),'Receipt intent conflicts with existing resource ledger');
  // Materialized inputs and the child workspace are retained state too. A
  // failed copy may leave open files or mounts even when no receipt journal
  // exists; do not release the lease on an incomplete inspection.
  const materialized=ordinary.filter(r=>r.path&&['reviewed-input-file','reviewed-input-directory','receipt-workspace'].includes(r.kind));
  const materializedIdentity=()=>materialized.map(resource=>{
   const path=resource.path!;noSymlinkPath(this.root,path);
   try{
    const stat=lstatSync(path,{bigint:true});
    assert.ok(!stat.isSymbolicLink(),'Materialized input changed type');
    assert.ok(resource.status!=='planned','A planned materialized resource exists without proven identity; explicit adjudication required');
    if(resource.kind==='reviewed-input-file')assert.ok(stat.isFile(),'Materialized input must remain a file');
    else assert.ok(stat.isDirectory(),'Materialized workspace or input directory changed type');
    if(resource.kind==='receipt-workspace')assert.ok(
     String(stat.dev)===resource.metadata?.device&&String(stat.ino)===resource.metadata?.inode,
     'Materialized workspace identity differs from the ledger');
    return [resource.id,String(stat.dev),String(stat.ino),String(stat.mode),String(stat.size),String(stat.mtimeNs),String(stat.ctimeNs)];
   }catch(error){if((error as NodeJS.ErrnoException).code==='ENOENT'){
    assert.notEqual(resource.kind,'receipt-workspace','A workspace without ledger identity requires explicit adjudication');
    assert.equal(resource.status,'planned','A previously created materialized resource is missing');return [resource.id,'absent'];
   }throw error;}
  });
  const beforeMaterialized=materializedIdentity();
  const resourceUse=this.probes.resourceUsage([...ordinary.filter(r=>r.path||r.kind==='volume'),...receiptResources.filter(r=>r.metadata?.observed_exists===true)]);
  const receiptIds=new Set(receiptResources.map(r=>r.id));
  const checked=[...receiptResources.filter(r=>r.metadata?.observed_exists===true),...materialized];
  for(const resource of checked){
   const matches=resourceUse.filter(use=>use.resource_id===resource.id);
   assert.ok(matches.length===1&&matches[0].path===resource.path&&Array.isArray(matches[0].open_paths)&&Array.isArray(matches[0].filesystem_mounts)&&Array.isArray(matches[0].bind_mounts)&&Array.isArray(matches[0].volume_references),'Receipt usage inspection is incomplete or ambiguous');
  }
  const receiptMountUse=(use:ReturnType<QaProbes['resourceUsage']>[number])=>use.filesystem_mounts.some(line=>{
   const mount=line.split(' on ')[1]?.split(' (')[0];assert.ok(mount&&isAbsolute(mount)&&use.path,'Cannot verify receipt filesystem mount');
   const path=resolve(use.path),target=resolve(mount);return target===path||within(path,target);
  });
  const guardedIds=new Set([...receiptIds,...materialized.map(r=>r.id)]);
  assert.ok(!resourceUse.some(use=>guardedIds.has(use.resource_id)&&
   (use.open_paths.length>0||receiptMountUse(use)||use.bind_mounts.length>0||use.volume_references.length>0)),
   'Receipt resource is open or mounted; its use must be resolved before releasing the lease');
  assert.deepEqual(materializedIdentity(),beforeMaterialized,'Materialized inputs changed during usage inspection');
  const confirmedReceiptResources=input.reviewedToPreclaim
   ? discoverReviewedToPreclaim(this.root,record.id,ordinary,record.status,record.inputs.reviewed_pipeline_sha256)
   : discoverReceiptIntentResources(this.root,record.id,ordinary,record.process);
  assert.deepEqual(confirmedReceiptResources,receiptResources,'Receipt resources changed during usage inspection');
  // Do not overwrite changes observed while inspecting resource use. The
  // review lock serializes cooperating reviewers, but is not an OS-level CAS
  // against an arbitrary external writer; isolation remains required.
  assert.ok(!sameProcess(this.probes.processIdentity(record.process.pid),record.process),'Owner became active during reconciliation');
  checkChildrenStopped();
  assert.ok(readFileSync(p).equals(reviewedLedger),'QA ledger changed during reconciliation; review again');
  assert.ok(reviewedLease?entryPresent(this.lock())&&readControlFile(this.lock()).equals(reviewedLease):!entryPresent(this.lock()),'QA workspace lock changed during reconciliation; review again');
  record.resources=[...ordinary,...receiptResources];
  const stoppedChildren=record.children;
  record.children=[];
  record.status='retained';record.retention={reason:input.reason,review_event:'Before reuse or disposal of retained resources',resource_use_snapshot:resourceUse};record.updated_at=now();
  ledgerWriteAttempted=true;
  atomic(p,record);exclusive(join(dirname(p),'reconciliation-'+randomUUID()+'.json'),{at:now(),decision:input.decision,reason:input.reason,resources_preserved:true,stopped_children:stoppedChildren});
  if(lease){const current=JSON.parse(readControlFile(this.lock()).toString('utf8'));assert.equal(current.run_id,record.id);assert.equal(current.token_sha256,record.token_sha256);unlinkSync(this.lock());}
  reviewCompleted=true;
  }finally{if(!ledgerWriteAttempted||reviewCompleted){const review=JSON.parse(readFileSync(reviewLock,'utf8'));if(review.owner===reviewOwner)unlinkSync(reviewLock);}}
 }
 list(){const root=join(this.root,'var/jobs');if(!existsSync(root))return[];const rows=readdirSync(root).filter(id=>idPattern.test(id)&&existsSync(this.runPath(id))).map(id=>JSON.parse(readFileSync(this.runPath(id),'utf8')) as RunRecord).filter(r=>r.schema==='curriculos/qa-run-v1').map(r=>({id:r.id,status:r.status as string,kind:r.kind,resources:r.resources.length,retention:r.retention}));if(entryPresent(this.lock())){const lease=JSON.parse(readControlFile(this.lock()).toString('utf8'));if(!rows.some(r=>r.id===lease.run_id))rows.push({id:lease.run_id,status:'orphaned-admission',kind:'interrupted-admission',resources:0,retention:undefined});}return rows;}
}

export class QaRun {
 private readonly hostReceiptHome=process.env.HOME;
 readonly directory:string;interrupted=false;private violation?:Error;private monitor?:NodeJS.Timeout;private checking=false;private guardHandlers:(()=>Promise<void>|void)[]=[];private guardWork:Promise<void>[]=[];
 private readonly abortController=new AbortController();
 private signalHandlers?:{SIGINT:()=>void;SIGTERM:()=>void};
 constructor(readonly executor:QaExecutor,readonly record:RunRecord,private token:string,private options:QaRunOptions){this.directory=dirname(join(executor.root,'var/jobs',record.id,'retention.json'));}
 persist(){this.record.updated_at=now();atomic(join(this.directory,'retention.json'),this.record);}
 event(name:string,detail:unknown={}){exclusive(join(this.directory,'event-'+Date.now()+'-'+randomUUID()+'.json'),{at:now(),event:name,detail});}
 start(){this.record.status='running';this.persist();}
 installSignals(){this.signalHandlers={SIGINT:()=>this.interrupt('SIGINT'),SIGTERM:()=>this.interrupt('SIGTERM')};for(const signal of ['SIGINT','SIGTERM'] as const)process.on(signal,this.signalHandlers[signal]);}
 removeSignals(){if(this.signalHandlers)for(const signal of ['SIGINT','SIGTERM'] as const)process.off(signal,this.signalHandlers[signal]);}
 setInputs(values:Record<string,string|number|boolean>){Object.assign(this.record.inputs,safeRecord(values));this.persist();}
 reserve(plan:Budget,dockerAvailableBytes?:number){
  assert.ok(Number.isSafeInteger(plan.required_free_bytes)&&plan.required_free_bytes>=0);const reserve=plan.reserve_bytes??Math.min(plan.required_free_bytes,2*GiB);
  assert.ok(Number.isSafeInteger(reserve)&&reserve>=0&&reserve<=plan.required_free_bytes);
  assert.ok(!this.record.resources.some(r=>r.status==='created'),'Set budget before allocating resources');
  const snap=this.executor.probes.snapshot(this.options.requiresDocker!==false);
  this.validateSnapshot(snap);
  const available=Math.min(snap.host_free_bytes,snap.docker_free_bytes??Infinity,dockerAvailableBytes??Infinity);
  assert.ok(available>=plan.required_free_bytes,`QA capacity insufficient: requires ${plan.required_free_bytes}, available ${available}`);
  this.record.budget={...plan,reserve_bytes:reserve};this.record.baseline=snap;this.record.last_snapshot=snap;this.persist();this.event('capacity_reserved',{plan:this.record.budget,available});
  if(!this.monitor){this.monitor=setInterval(()=>{try{this.checkpoint();}catch(error){this.tripGuard(error);}},5000);this.monitor.unref();}
 }
 checkpoint(){
  this.throwIfAborted();assert.ok(this.record.budget,'Reserve capacity before allocating QA resources');
  if(this.checking)return;this.checking=true;
  try{
   const snap=this.executor.probes.snapshot(this.options.requiresDocker!==false),budget=this.record.budget,baseline=this.record.baseline!;this.validateSnapshot(snap);
   const free=Math.min(snap.host_free_bytes,snap.docker_free_bytes??Infinity);assert.ok(free>=budget.reserve_bytes!,'QA safety reserve reached');
   const growth=Math.max(0,baseline.host_free_bytes-snap.host_free_bytes,(baseline.docker_free_bytes??Infinity)-(snap.docker_free_bytes??Infinity)||0);
   assert.ok(growth<=budget.required_free_bytes-budget.reserve_bytes!,'QA growth budget exceeded');
   const retainedProjects=new Set(this.options.retainExistingProjects??[]);
   if(this.options.hostReceiptProjects){
    const expected=[...this.options.hostReceiptProjects].sort((a,b)=>a.name.localeCompare(b.name));
    const actual=hostReceiptProjectIdentities(this.executor.probes.containers(),this.executor.probes.hostReceiptVolumes(expected.map(p=>p.name)));
    assert.deepEqual(actual,expected,'Preexisting QA identities changed during host-only receipt');
    assert.deepEqual(snap.projects.map(p=>p.name).sort(),expected.map(p=>p.name),'QA project set changed during host-only receipt');
    for(const project of expected)assert.equal(this.executor.probes.activeJobs(project.name).length,0,'A retained QA has queued or running jobs; host-only receipt refused');
    assert.ok(!this.record.resources.some(r=>r.owned&&['compose-project','container','volume','database'].includes(r.kind)),'Host-only receipt cannot allocate Docker or database resources');
   }else if(retainedProjects.size){
    assert.ok(this.options.acceptanceScope==='ACE-01/SP'||(this.options.acceptanceScope==='job-barrier-fixture'&&this.record.kind==='tests'&&!!this.options.monitoredTestQaProjects),'Existing-project allowance requires an explicit supported scope');
    assert.ok([...retainedProjects].every(name=>snap.projects.some(project=>project.name===name)),'A classified preexisting QA project disappeared during the run');
    const ownedProjects=new Set(this.record.resources.filter(resource=>resource.kind==='compose-project'&&resource.owned).map(resource=>resource.id));
    if(this.options.acceptanceScope==='job-barrier-fixture')assert.equal(ownedProjects.size,0,'Job barrier fixture must not create a Compose project');
    assert.ok(ownedProjects.size<=1,'At most one owned QA project may be created');
    assert.ok(retainedProjects.size+ownedProjects.size<=2,'At most two QA projects may be retained or created');
    assert.ok(snap.projects.every(project=>retainedProjects.has(project.name)||ownedProjects.has(project.name)),'An unclassified QA project appeared during the run');
    assert.ok(snap.projects.filter(project=>!retainedProjects.has(project.name)).length<=1,'At most one additional clean QA project may be created');
   }else if(this.record.kind==='production')assert.ok(snap.projects.every(p=>p.name===this.options.project||this.record.resources.some(r=>r.kind==='compose-project'&&r.id===p.name)),'An integration QA already exists; retire/classify it before creating another');
   else assert.ok(snap.projects.length<=1,'Too many QA projects; consolidate before allocating');
   if(this.options.monitoredTestQaProjects){
    const expected=[...this.options.monitoredTestQaProjects].sort((a,b)=>a.name.localeCompare(b.name));
    const actual=hostReceiptProjectIdentities(this.executor.probes.containers(),this.executor.probes.hostReceiptVolumes(expected.map(p=>p.name)));
    assert.deepEqual(actual,expected,'Preexisting QA identities changed during fixture');
    for(const project of expected)assert.equal(this.executor.probes.activeJobs(project.name).length,0,'A retained QA has queued or running jobs; fixture refused');
   }
   if(this.record.kind==='tests'){
    const recovery=(this.options as InternalOptions)[barrierReadAuthority]??(this.options as InternalOptions)[fixtureQuarantineAuthority];
    if(recovery){
     const expected=[`container:${recovery.containerId}`,`volume:${recovery.volumeName}`].sort();
     assert.deepEqual((snap.test_fixtures??[]).map(f=>`${f.kind}:${f.id}`).sort(),expected,'Fixture set differs from the reviewed recovery target');
    }else assert.ok((snap.test_fixtures??[]).every(f=>this.record.resources.some(r=>r.kind===f.kind&&r.owned&&(r.id===f.name||r.id===f.id))),'A retained test fixture already exists; resolve it before creating another');
   }
   if(this.record.kind==='se-source-receipt'&&this.record.inputs.se_deferred_fixture_id)this.executor.verifySeDeferredFixture(this.record.id);
   this.record.last_snapshot=snap;
  }catch(error){this.tripGuard(error);throw error;}finally{this.checking=false;}
 }
 private validateSnapshot(snap:QaSnapshot){
  assert.ok(Number.isSafeInteger(snap.host_free_bytes)&&snap.host_free_bytes>=0,'Invalid host free space');
  if(this.options.requiresDocker!==false)assert.ok(Number.isSafeInteger(snap.docker_free_bytes)&&snap.docker_free_bytes!>=0,'Docker capacity was not measured');
  if(snap.docker_free_bytes!==undefined)assert.ok(Number.isSafeInteger(snap.docker_free_bytes)&&snap.docker_free_bytes>=0,'Invalid Docker free space');
 }
 throwIfAborted(){if(this.violation)throw this.violation;if(this.interrupted)throw Error('QA interrupted; owned resources retained for review');}
 get signal(){return this.abortController.signal;}
 onGuardFailure(handler:()=>Promise<void>|void){this.guardHandlers.push(handler);if(this.violation)this.guardWork.push(this.runGuardHandler(handler));}
 private runGuardHandler(handler:()=>Promise<void>|void){return cleanupContext.run(true,async()=>{try{await handler();this.event('guard_handler_completed');}catch(cause){this.event('guard_handler_failed',{error:cleanError(cause)});}});}
 private tripGuard(error:unknown){
  if(this.violation)return;this.violation=error instanceof Error?error:new Error(String(error));this.abortController.abort(this.violation);this.event('capacity_guard_failed',{error:cleanError(error)});this.stopMonitor();
  for(const child of this.record.children)if(sameProcess(this.executor.probes.processIdentity(child.pid),child))process.kill(child.pid,'SIGTERM');
  for(const handler of this.guardHandlers)this.guardWork.push(this.runGuardHandler(handler));
 }
 async waitForGuardHandlers(){await Promise.all(this.guardWork);}
 registerResource(resource:QaResource){
  if(!cleanupContext.getStore())this.checkpoint();
  if(this.record.kind==='se-source-receipt')assertSeReceiptResource(resource);
  if((this.options as InternalOptions)[barrierReadAuthority])assert.equal(resource.kind,'process','Barrier read cannot claim other resources');
  if((this.options as InternalOptions)[fixtureQuarantineAuthority])assert.ok(['process','quarantine-intent','quarantine-receipt'].includes(resource.kind),'Quarantine cannot claim other resources');
  if(this.options.hostReceiptProjects)assert.ok(!resource.owned||!['compose-project','container','volume','database'].includes(resource.kind),'Host-only receipt cannot allocate Docker or database resources');
  if(this.options.acceptanceScope==='job-barrier-fixture'&&resource.owned){
   assert.ok(!['compose-project','database'].includes(resource.kind),'Barrier fixture cannot allocate a Compose project or external database');
   if(resource.kind==='container'||resource.kind==='volume'){
    assert.match(resource.id,resource.kind==='container'?/^ca-tests-[a-f0-9]{12}$/:/^ca-tests-data-[a-f0-9]{12}$/,'Barrier fixture resource name is not isolated');
    assert.ok(!this.record.resources.some(r=>r.owned&&r.kind===resource.kind),'Only one fixture container and volume may be registered');
   }
  }
  assert.match(resource.kind,/^[a-z][a-z0-9-]*$/);assert.ok(resource.id&&resource.id.length<=500);assert.ok(!this.record.resources.some(r=>r.id===resource.id),'QA resource ID already registered');
  assert.ok(resource.owned||resource.disposition==='retain','Preexisting resources must be retained');
  const row:QaResource={...resource,metadata:safeRecord(resource.metadata),status:'planned'};
  if(row.path){row.path=resolve(this.executor.root,row.path);noSymlinkPath(this.executor.root,row.path);
   if(row.disposition==='disposable'){
    assert.ok(within(join(this.executor.root,'var'),row.path),'Only private var paths can be disposable');
    for(const protectedRoot of ['var/backups','var/runtime-images','var/private-evidence'])assert.ok(!(row.path===join(this.executor.root,protectedRoot)||within(join(this.executor.root,protectedRoot),row.path)),'Protected path cannot be disposable');
   }
   if(row.owned)assert.ok(!pathEntry(row.path),'Existing path cannot be claimed by this run');
  }
  this.record.resources.push(row);this.persist();this.event('resource_intent',{id:row.id,kind:row.kind});return row.id;
 }
 markResource(id:string,status:'created'|'cleaned'|'retained',metadata?:Record<string,string|number|boolean>){const r=this.record.resources.find(r=>r.id===id);assert.ok(r,'QA resource not registered');r.status=status;Object.assign(r.metadata??={},safeRecord(metadata));this.persist();this.event('resource_'+status,{id});}
 updateResource(id:string,update:{metadata?:Record<string,string|number|boolean>;disposition?:'retain'|'disposable'}){const r=this.record.resources.find(r=>r.id===id);assert.ok(r);if(update.disposition){assert.ok(r.owned||update.disposition==='retain');assert.ok(update.disposition!=='disposable'||r.disposition==='disposable','Cannot make retained resources disposable');r.disposition=update.disposition;}Object.assign(r.metadata??={},safeRecord(update.metadata));this.persist();}
 recordReport(name:string,value:unknown){assert.match(name,/^[a-zA-Z0-9_.-]+$/);const filename=name.endsWith('.json')?name:name+'.json';exclusive(join(this.directory,filename),value);this.record.reports.push(filename);this.persist();return join(this.directory,filename);}
 async guardCleanup<T>(ids:string[],action:()=>Promise<T>|T):Promise<T>{
  assert.ok(ids.length);const resources=ids.map(id=>{const r=this.record.resources.find(r=>r.id===id);assert.ok(r&&r.owned&&r.disposition==='disposable'&&r.status==='created','Cleanup requires a created, owned, disposable resource');if(r.path)noSymlinkPath(this.executor.root,r.path);return r;});
  this.executor.probes.cleanupGuards(resources);this.event('cleanup_verified',{ids});
  try{const result=await cleanupContext.run(true,action);for(const r of resources)this.markResource(r.id,'cleaned');return result;}
  catch(error){this.event('cleanup_failed',{ids,error:cleanError(error)});throw error;}
 }
 childEnvironment():NodeJS.ProcessEnv{return{...process.env,QA_EXECUTOR_RUN_ID:this.record.id,QA_EXECUTOR_TOKEN:this.token,QA_EXECUTOR_ROOT:this.executor.root,QA_EXECUTOR_PARENT_PID:String(process.pid)};}
 commandSync(executable:string,args:string[],options:QaCommandOptions={}):string|Buffer{
  if((this.options as InternalOptions)[barrierReadAuthority])assert.ok(executable===this.record.inputs.node_executable&&JSON.stringify(args)===JSON.stringify(['--import','tsx','scripts/qa-barrier-recovery-child.ts'])&&options.isolatedEnvironment===true&&options.sensitiveStderr===true&&!options.ownedContainerName&&!options.ownedDatabaseOperation,'Only the fixed barrier read child is permitted');
  if((this.options as InternalOptions)[fixtureQuarantineAuthority])assert.ok(executable===this.record.inputs.node_executable&&JSON.stringify(args)===JSON.stringify(['--import','tsx','scripts/qa-fixture-quarantine-child.ts'])&&options.isolatedEnvironment===true&&options.sensitiveStderr===true&&!options.ownedContainerName&&!options.ownedDatabaseOperation,'Only the fixed quarantine child is permitted');
  if(options.isolatedEnvironment)assert.ok(options.env,'Isolated command requires an explicit environment');
  if(this.record.kind==='se-source-receipt')assert.ok(isSeEmReceiptCommand(this.executor.root,executable,args,this.directory)&&options.isolatedEnvironment&&!options.ownedContainerName&&!options.ownedDatabaseOperation,'SE private receipt may execute only its reviewed filesystem worker with an isolated environment');
  if(this.options.hostReceiptProjects){
   assert.ok(isHostReceiptCommand(this.executor.root,this.directory,executable,args,this.record.kind)&&!options.ownedContainerName&&!options.ownedDatabaseOperation,'Host-only receipt may execute only its reviewed worker, runtime identity and receipt verifier');
   if(this.record.kind==='reviewed-df'){
    assert.equal(process.env.HOME,this.hostReceiptHome,'Host receipt Docker home changed after admission');
    assertHostReceiptDockerEnvironment(process.env);
   }
  }
  this.checkpoint();const id='command-'+randomUUID(),control=join(this.directory,id+'.control.json'),event=join(this.directory,id+'.result.json'),ready=join(this.directory,id+'.ready.json'),child=join(this.directory,id+'.child.json');
  const processResource=this.registerResource({kind:'process',id,owned:true,disposition:'disposable',metadata:{watchdog_ready_path:ready,watchdog_child_path:child}});
  const budget=this.record.budget!,baseline=this.record.baseline!,containers=this.options.requiresDocker===false?[]:this.executor.probes.containers();
  const requestedProbe=options.dockerProbeService??'app',probe=containers.find(c=>c.State.Running&&c.Config.Labels?.['com.docker.compose.service']===requestedProbe);
  if(this.options.requiresDocker!==false)assert.ok(probe,`A running ${requestedProbe} container is required for the independent Docker capacity monitor`);
  if(options.ownedContainerName)assert.ok(this.record.resources.some(r=>r.kind==='container'&&r.id===options.ownedContainerName&&r.owned&&r.disposition==='disposable'),'One-off container must be registered before monitored launch');
  if(options.ownedDatabaseOperation)assert.ok(this.record.resources.some(r=>r.kind==='database'&&r.id===options.ownedDatabaseOperation!.database&&r.owned&&r.status==='created'&&r.project===options.ownedDatabaseOperation!.project),'Backend cancellation requires a created owned database');
  const monitoredDatabases=(this.options.hostReceiptProjects??this.options.monitoredTestQaProjects)?.map(project=>{
   const matches=containers.filter(c=>c.Config.Labels?.['com.docker.compose.project']===project.name&&c.Config.Labels?.['com.docker.compose.service']==='db'&&c.State.Running);
   assert.equal(matches.length,1,'Each retained QA must have exactly one running DB to monitor');assert.match(matches[0].Id,/^[a-f0-9]{64}$/,'QA DB monitor requires immutable container IDs');
   return {project:project.name,container_id:matches[0].Id};
  });
  const commandControl={root:this.executor.root,run_id:this.record.id,parent:this.record.process,required_free_bytes:budget.required_free_bytes,reserve_bytes:budget.reserve_bytes,baseline_host_bytes:baseline.host_free_bytes,...(probe?{baseline_docker_bytes:baseline.docker_free_bytes,docker_probe_container:probe.Id,docker_probe_kind:requestedProbe}:{}),...(monitoredDatabases?{host_receipt_qa_databases:monitoredDatabases}:{}),timeout_ms:options.timeout??300000,event_path:event,ready_path:ready,child_path:child,...(options.ownedContainerName?{owned_container:{name:options.ownedContainerName,label_key:'org.curriculos-abertos.qa-run',label_value:this.record.id}}:{}),...(options.ownedDatabaseOperation?{owned_database_operation:options.ownedDatabaseOperation}:{})};
  exclusive(control,commandControl);this.event('command_intent',{id,control,ready,child});
  const script=fileURLToPath(new URL('./qa-command-watchdog.py',import.meta.url));
  // The independent supervisor monitors disk while this Node thread is blocked.
  // Its two PID receipts were registered above, so reconciliation can find it.
  // JS signal callbacks cannot run during spawnSync. Let the default signal
  // terminate this owner instead: the independent watchdog detects its death,
  // contains the owned work, and leaves a lease for explicit reconciliation.
  this.removeSignals();
  let result:ReturnType<typeof spawnSync>;
  const env=this.options.hostReceiptProjects&&this.record.kind==='reviewed-df'?hostReceiptEnvironment(this.executor.root,this.record.id,this.token,process.pid,this.hostReceiptHome):(options.isolatedEnvironment?options.env:{...process.env,...options.env}) as NodeJS.ProcessEnv;
  try{result=spawnSync('python3',[script,'--control',control,'--',executable,...args],{cwd:this.executor.root,env,input:options.input,encoding:options.binary?undefined:'utf8',maxBuffer:32*1024**2});}
  finally{if(this.signalHandlers)for(const signal of ['SIGINT','SIGTERM'] as const)process.on(signal,this.signalHandlers[signal]);}
  const proof=existsSync(event)?JSON.parse(readFileSync(event,'utf8')):undefined;
  if(proof){this.record.reports.push(relative(this.directory,event));this.persist();}
  if(proof&&proof.exit_code!==124&&!this.liveChildren().some(p=>p.pid===proof.watchdog?.pid||p.pid===proof.child_pid))this.markResource(processResource,'cleaned');
  else if(proof&&proof.exit_code===124)this.markResource(processResource,'retained',{guard_failed:true});
  if(result.status!==0||!proof||proof.exit_code!==0){const detail=options.sensitiveStderr?safeBarrierStderr(String(result.stderr??'')):cleanError(String(result.stderr||result.error?.message||'no diagnosis'));const reason=options.sensitiveStderr?'review required':proof?.reason??'missing watchdog receipt';const error=new Error(`QA command failed/contained (${reason}): ${detail}`);this.tripGuard(error);throw error;}
  this.checkpoint();return options.binary?Buffer.from(result.stdout):String(result.stdout);
 }
 trackChild(child:ChildProcess){
  assert.ok(child.pid);const identity=this.executor.probes.processIdentity(child.pid);assert.ok(identity,'Child process identity unavailable');this.record.children.push(identity);this.persist();
  child.once('exit',()=>{this.record.children=this.record.children.filter(p=>!sameProcess(p,identity));this.persist();});
 }
 liveChildren(){return [...this.record.children,...watchdogChildren(this.record,this.executor.root,this.executor.probes.processIdentity)].filter(p=>sameProcess(this.executor.probes.processIdentity(p.pid),p));}
 interrupt(signal:string){this.interrupted=true;this.record.status='interrupted';this.record.error=signal;this.persist();this.event('interrupted',{signal});this.tripGuard(new Error(signal));}
 stopMonitor(){if(this.monitor)clearInterval(this.monitor);this.monitor=undefined;}
 finish(status:'passed'|'failed'|'interrupted',error?:unknown){
  this.stopMonitor();if(this.liveChildren().length){status='interrupted';error='Tracked children remain active; lock retained';}
  if(status==='passed'&&this.record.resources.some(r=>r.owned&&r.disposition==='disposable'&&r.status!=='cleaned')){status='failed';error='Disposable QA resources lack verified closure';}
  if(status==='passed')verifyManagedShardCompletion(this.executor.root,this.record.resources);
  if(status==='passed'&&this.record.kind==='managed-ingestion'){
   const one=(kind:string)=>{const rows=this.record.resources.filter(r=>r.kind===kind);assert.equal(rows.length,1,`Managed ingestion requires one ${kind}`);return rows[0];};
   const report=one('managed-coverage-output'),temporary=one('managed-coverage-temporary'),imported=one('managed-candidate-import');
   assert.ok(report.owned&&report.disposition==='retain'&&report.status==='retained'&&report.path&&typeof report.metadata?.sha256==='string','Managed coverage report was not retained');
   noSymlinkPath(this.executor.root,report.path);const stat=lstatSync(report.path);assert.ok(stat.isFile()&&!stat.isSymbolicLink()&&stat.size===report.metadata?.bytes);assert.equal(hash(readFileSync(report.path)),report.metadata.sha256,'Managed coverage report changed');
   assert.ok(temporary.owned&&temporary.status==='retained'&&temporary.metadata?.observed_absent===true&&temporary.path&&!pathEntry(temporary.path),'Managed coverage temporary remains');
   const final=one('shard-candidate-final');
   assert.ok(!imported.owned&&imported.status==='retained'&&imported.metadata?.inserted_by_transaction===true&&imported.metadata?.artifact_sha256===final.metadata?.sha256&&typeof imported.metadata?.preservation_sha256==='string'&&imported.metadata?.default_before===this.record.inputs.managed_default_before&&imported.metadata?.default_after===this.record.inputs.managed_default_before,'Managed private import/preservation was not completed');
  }
  if(status==='passed'&&this.record.resources.some(r=>r.kind==='receipt-job-output')){
   const jobOutputs=this.record.resources.filter(r=>r.kind==='receipt-job-output');
   const child=this.record.inputs.receipt_child_workspace??false;assert.equal(typeof child,'boolean','Invalid receipt workspace selector');
   let receiptRoot=this.executor.root;
   if(child){
    receiptRoot=join(this.directory,'receipt-workspace');noSymlinkPath(this.executor.root,receiptRoot);
    const rows=this.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===receiptRoot),info=lstatSync(receiptRoot,{bigint:true});
    assert.ok(rows.length===1&&rows[0].owned&&rows[0].disposition==='retain'&&rows[0].status==='created'&&info.isDirectory()&&
     (info.mode&0o777n)===0o700n&&(process.getuid===undefined||info.uid===BigInt(process.getuid()))&&String(info.dev)===rows[0].metadata?.device&&String(info.ino)===rows[0].metadata?.inode,
     'Receipt child workspace differs from ledger');
   }
   const expected=['.json','-coverage.json','-samples.json','-summary.json','-coverage.md'].map(suffix=>join(receiptRoot,'var/jobs',this.record.id+suffix));
   const temporaries=expected.filter(path=>path.endsWith('.json')).map(path=>path+'.tmp');
   assert.equal(jobOutputs.length,expected.length+temporaries.length,'Incomplete receipt job output ledger');
   for(const path of expected){
    const matches=jobOutputs.filter(r=>r.path===path),row=matches[0];
    assert.ok(matches.length===1&&row.owned&&row.disposition==='retain'&&row.status==='retained'&&typeof row.metadata?.sha256==='string','Receipt job output not retained with hash');
    noSymlinkPath(this.executor.root,path);const info=lstatSync(path);assert.ok(info.isFile(),'Receipt job output is not a regular file');
    assert.equal(hash(readFileSync(path)),row.metadata.sha256,'Receipt job output changed after retention');
   }
   for(const path of temporaries){
    const matches=jobOutputs.filter(r=>r.path===path),row=matches[0];
    assert.ok(matches.length===1&&row.owned&&row.disposition==='retain'&&row.status==='retained'&&row.metadata?.observed_exists===false&&!pathEntry(path),'Receipt temporary output was not retained absent');
   }
  }
  if(status==='passed'&&this.record.resources.some(r=>r.kind==='receipt-journal')){
   // The journal is durable before allocation, but its content-addressed paths
   // become known only after the child computes the plan. Record them before
   // declaring success or releasing the lease, even when no crash occurred.
   const outputs=discoverReceiptIntentResources(this.executor.root,this.record.id,this.record.resources,this.record.process);
   if(this.record.kind==='reviewed-df')assertReviewedDfResultOutput(this.directory,this.record.inputs,outputs);
   // Shard .gz.tmp paths are reserved for compatibility with the planner;
   // this writer creates shards directly and leaves those paths absent.
   assert.ok(outputs.length>0&&outputs.every(r=>r.metadata?.observed_exists===true||/\/(?:items|relations)-\d{4}\.jsonl\.gz\.tmp$/.test(r.path??'')),'Receipt intent has missing outputs');
   for(const output of outputs.filter(r=>r.metadata?.observed_exists===true)){
    const path=output.path!,directory=/\/receipt-template-[a-f0-9]{32}$/.test(path)||/\/data\/bundles\/ca-[a-f0-9]{20}$/.test(path);
    assert.equal(output.metadata?.observed_type,directory?'directory':'file','Receipt output has unexpected type');
    if(path.endsWith('.sha256')){
     const target=outputs.find(r=>r.path===path.slice(0,-'.sha256'.length));
     assert.ok(target?.metadata?.observed_exists&&target.metadata.observed_type==='file','Receipt checksum target missing');
     assert.equal(output.metadata?.observed_sha256,hash(`${target.metadata.observed_sha256}  ${basename(target.path!)}\n`),'Receipt checksum differs from output');
    }
    if(path.endsWith('.manifest.json')){
     const temporary=outputs.find(r=>r.path===path+'.tmp');
     assert.equal(temporary?.metadata?.observed_sha256,output.metadata?.observed_sha256,'Receipt manifest differs from staged manifest');
    }
   }
   const verifier=fileURLToPath(new URL('./qa-receipt-verify.py',import.meta.url)),verifierHash=hash(readFileSync(verifier));
   for(const journal of this.record.resources.filter(r=>r.kind==='receipt-journal')){
    try{
     if(this.record.kind==='se-source-receipt')this.commandSync(join(this.executor.root,'var/venv-pipeline/bin/python'),['-B',verifier,this.executor.root,journal.path!],{
      env:hostReceiptEnvironment(this.executor.root,this.record.id,this.token,process.pid,this.hostReceiptHome),isolatedEnvironment:true,timeout:300000});
     else this.commandSync('python3',[verifier,this.executor.root,journal.path!],{timeout:300000});
    }
    catch(cause){throw new Error(`Receipt does not match its plan: ${cleanError(cause)}`);}
   }
   assert.equal(hash(readFileSync(verifier)),verifierHash,'Receipt verifier changed during completion');
   const ids=new Set(this.record.resources.map(r=>r.id));
   assert.ok(outputs.every(r=>!ids.has(r.id))&&new Set(outputs.map(r=>r.id)).size===outputs.length,'Receipt output ledger ID conflict');
   assert.deepEqual(discoverReceiptIntentResources(this.executor.root,this.record.id,this.record.resources,this.record.process),outputs,'Receipt resources changed during completion');
   this.record.resources.push(...outputs);
   for(const journal of this.record.resources.filter(r=>r.kind==='receipt-journal'))journal.status='retained';
  }
  this.record.status=status;if(error)this.record.error=cleanError(error);
  const retained=this.record.resources.filter(r=>r.status!=='cleaned');
  if(retained.length)this.record.retention={reason:status==='passed'?'Explicitly retained evidence/resources; review before another allocation':'Failure/interruption diagnostics; review before another allocation',review_event:'Before next heavy QA or disposal'};
  this.persist();this.recordReport('completion-'+randomUUID(),{at:now(),id:this.record.id,status:this.record.status,error:this.record.error,resources:this.record.resources,retention:this.record.retention});
 }
 async assertPublicationLimit(query:(sql:string)=>Promise<{rows:Record<string,unknown>[]}>,additional:number){this.checkpoint();assert.ok(Number.isSafeInteger(additional)&&additional>=0);const n=Number((await query('SELECT count(*)::int AS n FROM publications')).rows[0]?.n);assert.ok(Number.isSafeInteger(n)&&n+additional<=3,'QA publication limit (3) reached; consolidate/retire instead of adding another full corpus');this.setInputs({publication_limit:3,publications_before:n});}
 async assertQaDatabase(query:(sql:string)=>Promise<{rows:Record<string,unknown>[]}>,project?:string,baseUrl?:string){
  this.throwIfAborted();const db=(await query('SELECT current_database() AS name')).rows[0];assert.equal(db?.name,'curriculos_qa','Mutating QA must use the isolated curriculos_qa database');
  const containers=this.executor.probes.containers(),base=baseUrl?new URL(baseUrl):undefined;
  if(base){assert.ok(!base.username&&!base.password,'Credentials cannot be embedded in QA endpoint');assert.ok(['http:','https:'].includes(base.protocol)&&['localhost','127.0.0.1','[::1]'].includes(base.hostname),'QA endpoint must be a local isolated app');}
  const apps=containers.filter(c=>c.State.Running&&c.Config.Labels?.['com.docker.compose.service']==='app'&&c.Config.Labels?.['com.docker.compose.project']?.startsWith('curriculos-abertos-clean-'));
  const app=apps.find(c=>(!project||c.Config.Labels?.['com.docker.compose.project']===project)&&(!base||Object.values(c.NetworkSettings.Ports??{}).flat().some(p=>p&&p.HostPort===(base.port||'80')&&['127.0.0.1','::1'].includes(p.HostIp))));assert.ok(app,'No isolated QA app matches project/endpoint');
  const name=app.Config.Labels!['com.docker.compose.project'];assert.match(name,/^curriculos-abertos-clean-[a-z0-9-]+$/);
  const database=containers.find(c=>c.State.Running&&c.Config.Labels?.['com.docker.compose.service']==='db'&&c.Config.Labels?.['com.docker.compose.project']===name);assert.ok(database);
  const actual=String((await query('SELECT system_identifier::text AS id FROM pg_control_system()')).rows[0]?.id);
  const expected=this.executor.probes.databaseCluster(database.Id);assert.match(actual,/^\d+$/,'Invalid database cluster identifier');assert.equal(actual,expected,'SQL connection and QA endpoint target different PostgreSQL clusters');
  const active=Number((await query("SELECT count(*)::int AS n FROM jobs WHERE status IN ('queued','running')")).rows[0]?.n);assert.ok(Number.isSafeInteger(active)&&active===0,'QA has queued/running jobs; reconcile existing work before another mutation');
  const expectedFingerprint=this.executor.probes.sourceFingerprint(this.executor.root),appProof=this.executor.probes.runtimeFingerprint(app.Id);
  assert.equal(appProof.source_tree_sha256,expectedFingerprint,'QA app fingerprint differs from current checkout; do not attribute old runtime evidence to new code');
  const worker=containers.find(c=>c.State.Running&&c.Config.Labels?.['com.docker.compose.service']==='worker'&&c.Config.Labels?.['com.docker.compose.project']===name);assert.ok(worker,'QA worker must be running');
  const workerProof=this.executor.probes.runtimeFingerprint(worker.Id);assert.equal(workerProof.source_tree_sha256,expectedFingerprint,'QA worker fingerprint differs from current checkout');assert.equal(workerProof.image_id,appProof.image_id,'QA app/worker use different image IDs');
  const migrations=join(this.executor.root,'src/db/migrations');if(existsSync(migrations)){
   const files=readdirSync(migrations).filter(n=>n.endsWith('.sql')).sort(),rows=(await query('SELECT name,sha256 FROM schema_migrations ORDER BY name')).rows;
   assert.deepEqual(rows.map(r=>({name:r.name,sha256:r.sha256})),files.map(name=>({name,sha256:hash(readFileSync(join(migrations,name)))})),'QA migrations differ from current checkout');
  }
  this.setInputs({project:name,database:'curriculos_qa',runtime_image_id:appProof.image_id,runtime_source_tree_sha256:expectedFingerprint});return name;
 }
}

export function currentQaRun(){const run=context.getStore();assert.ok(run,'Heavy QA mutation requires the common executor');return run;}
export function withQaRun<T>(options:QaRunOptions,body:(run:QaRun)=>Promise<T>|T){return new QaExecutor().run(options,body);}
export function spAcceptanceRunScope():Pick<QaRunOptions,'acceptanceScope'|'retainExistingProjects'>{
 const names=(process.env.QA_RETAIN_EXISTING_PROJECTS??'').split(',').map(name=>name.trim()).filter(Boolean);
 return names.length?{acceptanceScope:'ACE-01/SP',retainExistingProjects:[...new Set(names)].sort()}:{};
}
export function assertQaChildContext(){
 const root=realpathSync(process.env.QA_EXECUTOR_ROOT??process.cwd()),id=process.env.QA_EXECUTOR_RUN_ID,token=process.env.QA_EXECUTOR_TOKEN,parent=Number(process.env.QA_EXECUTOR_PARENT_PID);
 assert.ok(id&&idPattern.test(id)&&token&&parent===process.ppid,'Missing authenticated QA parent context');
 const record=JSON.parse(readFileSync(join(root,'var/jobs',id,'retention.json'),'utf8')) as RunRecord,lease=JSON.parse(readControlFile(join(root,lockName)).toString('utf8'));
 assert.equal(record.root,root);assert.equal(record.id,lease.run_id);assert.equal(record.token_sha256,hash(token));assert.equal(lease.token_sha256,hash(token));assert.equal(record.status,'running');assert.equal(record.process.pid,parent);assert.ok(sameProcess(processIdentity(parent),record.process),'QA parent is no longer active');assert.ok(record.children.some(child=>sameProcess(processIdentity(process.pid),child)),'Worker is not registered by its QA parent');
 return{root,run_id:id,resources:record.resources,inputs:record.inputs};
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const executor=new QaExecutor(),[action,id,...reason]=process.argv.slice(2);
 if(action==='list')console.log(JSON.stringify(executor.list(),null,2));
 else if(action==='reconcile'&&id&&reason.length){executor.reconcile({runId:id,decision:'retain',reason:reason.join(' ')});console.log(JSON.stringify({id,decision:'retain',resources_removed:false}));}
 else {console.log('Usage: node --import tsx scripts/qa-executor.ts list | reconcile <run-id> <retention reason>');if(action&&action!=='--help')process.exitCode=1;}
}
