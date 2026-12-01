/** Stage a pinned, already verified source receipt into one isolated QA mount.
 * This helper never imports, publishes or changes a database/default pointer.
 * Call it only inside an admitted QaExecutor run after assertQaDatabase and a
 * scenario-specific capacity reservation. Existing paths are never replaced.
 */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {constants,closeSync,fsyncSync,lstatSync,mkdirSync,openSync,readFileSync,realpathSync,writeFileSync} from 'node:fs';
import {basename,dirname,isAbsolute,join,relative,resolve,sep} from 'node:path';
import type {QaRun} from './qa-executor';

const digest=(bytes:Buffer)=>createHash('sha256').update(bytes).digest('hex');
const hashValid=(value:unknown):value is string=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
type StagedFile={name:string;source:string;bytes:number;sha256:string};
export type ReviewedReceiptStagePlan={publication:string;basePublication:string;baseSha256:string;receiptSha256:string;files:StagedFile[]};

function trustedFile(root:string,name:string){
 assert.ok(name&&!isAbsolute(name)&&name.split('/').every(part=>part&&part!=='.'&&part!=='..'),'Unsafe receipt path');
 const path=resolve(root,name),rel=relative(root,path);
 assert.ok(rel&&rel!=='..'&&!rel.startsWith('..'+sep)&&realpathSync(path)===path,'Receipt path is not canonical');
 const st=lstatSync(path);assert.ok(st.isFile()&&!st.isSymbolicLink()&&st.size<=32*1024**2,'Receipt input is not a bounded regular file');
 return path;
}

/** Read-only planning: bind the exact receipt and every compressed shard. */
export function reviewedReceiptStagePlan(workspace:string,options:{publication:string;receiptSha256:string;basePublication:string;baseSha256:string;targetSource:string}):ReviewedReceiptStagePlan {
 workspace=realpathSync(workspace);const {publication,receiptSha256,basePublication,baseSha256,targetSource}=options;
 assert.match(publication,/^ca-[a-f0-9]{20}$/);assert.ok(hashValid(receiptSha256)&&hashValid(baseSha256));
 assert.ok(basePublication&&targetSource);
 const rel=`data/bundles/${publication}.manifest.json`,path=trustedFile(workspace,rel),bytes=readFileSync(path);
 assert.equal(digest(bytes),receiptSha256,'Receipt manifest changed');
 const manifest=JSON.parse(bytes.toString('utf8')) as {id?:string;format?:string;publication_kind?:string;base_publication?:string;base_publication_sha256?:string;base_artifact_sha256?:string;target_source_ids?:unknown;parts?:Array<{path?:string;sha256?:string;bytes?:number}>};
 assert.equal(manifest.id,publication);assert.equal(manifest.format,'curriculos-abertos/sharded-v1');assert.equal(manifest.publication_kind,'source_update_receipt');
 assert.equal(manifest.base_publication,basePublication);assert.equal(manifest.base_publication_sha256,baseSha256);assert.equal(manifest.base_artifact_sha256,baseSha256);
 assert.deepEqual(manifest.target_source_ids,[targetSource]);assert.ok(Array.isArray(manifest.parts)&&manifest.parts.length>0);
 const files:StagedFile[]=[],seen=new Set<string>();
 function add(name:string,expected:string,expectedBytes?:number){
  assert.ok(!seen.has(name),'Duplicate staged receipt path');seen.add(name);
  const source=trustedFile(workspace,`data/bundles/${name}`),data=readFileSync(source);
  assert.equal(digest(data),expected,`Receipt input changed: ${name}`);if(expectedBytes!==undefined)assert.equal(data.length,expectedBytes);
  files.push({name,source,bytes:data.length,sha256:expected});
 }
 for(const part of manifest.parts){
  assert.ok(typeof part.path==='string'&&part.path.startsWith(`data/bundles/${publication}/`)&&hashValid(part.sha256)&&Number.isSafeInteger(part.bytes));
  const name=part.path.slice('data/bundles/'.length);assert.equal(dirname(name),publication);
  add(name,part.sha256,part.bytes);
  const sidecarName=name+'.sha256',sidecar=readFileSync(trustedFile(workspace,`data/bundles/${sidecarName}`));
  assert.equal(sidecar.toString('utf8').trim().split(/\s/)[0],part.sha256,'Shard sidecar mismatch');add(sidecarName,digest(sidecar));
 }
 // Publish the manifest and its sidecar last: no partial set appears complete.
 add(`${publication}.manifest.json`,receiptSha256);
 const sidecarName=`${publication}.manifest.json.sha256`,sidecar=readFileSync(trustedFile(workspace,`data/bundles/${sidecarName}`));
 assert.equal(sidecar.toString('utf8').trim().split(/\s/)[0],receiptSha256,'Manifest sidecar mismatch');add(sidecarName,digest(sidecar));
 return {publication,basePublication,baseSha256,receiptSha256,files};
}

/** Copy into the exact running QA worker's writable /app/data/bundles bind. */
export function stageReviewedReceipt(qa:QaRun,bindRoot:string,workspace:string,options:{publication:string;receiptSha256:string;basePublication:string;baseSha256:string;targetSource:string}){
 const root=qa.executor.root,target=realpathSync(bindRoot),relativeTarget=relative(root,target);
 assert.ok(relativeTarget&&relativeTarget!=='..'&&!relativeTarget.startsWith('..'+sep)&&!isAbsolute(relativeTarget),'QA bind must be inside the workspace');
 assert.equal(basename(target),'acceptance-bundles','Unexpected QA bundle mount');
 const budget=qa.record.budget;assert.ok(budget&&qa.record.baseline,'Reserve QA capacity before staging');
 const project=qa.record.inputs.project;
 assert.ok(typeof project==='string'&&/^curriculos-abertos-clean-[a-z0-9-]+$/.test(project)&&qa.record.inputs.database==='curriculos_qa'
  &&typeof qa.record.inputs.runtime_source_tree_sha256==='string'&&typeof qa.record.inputs.runtime_image_id==='string','QA database and runtime identity were not verified');
 assert.equal(qa.record.inputs.reviewed_receipt_sha256,options.receiptSha256,'Receipt was not pinned at admission');
 assert.equal(qa.record.inputs.reviewed_receipt_base_sha256,options.baseSha256,'Receipt base was not pinned at admission');
 const sourceRoot=realpathSync(workspace),runDir=dirname(sourceRoot),sourceRun=basename(runDir);
 assert.ok(/^qa-reviewed-to-[a-f0-9-]+$/.test(sourceRun)&&sourceRoot===join(root,'var/jobs',sourceRun,'receipt-workspace'),'Receipt source must be an executor-owned workspace');
 const sourceLedger=JSON.parse(readFileSync(join(runDir,'retention.json'),'utf8')) as {id?:string;root?:string;status?:string;resources?:Array<Record<string,unknown>>};
 assert.equal(sourceLedger.id,sourceRun);assert.equal(sourceLedger.root,root);assert.equal(sourceLedger.status,'passed');
 const sourceWorkspace=(sourceLedger.resources??[]).filter(r=>r.kind==='receipt-workspace'&&r.path===sourceRoot),sourceInfo=lstatSync(sourceRoot,{bigint:true});
 assert.ok(sourceWorkspace.length===1&&sourceWorkspace[0].owned===true&&sourceWorkspace[0].status==='created'&&sourceWorkspace[0].disposition==='retain'&&sourceInfo.isDirectory()&&!sourceInfo.isSymbolicLink()&&
  String(sourceInfo.dev)===(sourceWorkspace[0].metadata as Record<string,unknown>)?.device&&String(sourceInfo.ino)===(sourceWorkspace[0].metadata as Record<string,unknown>)?.inode,'Source workspace identity mismatch');
 const sourceManifest=join(sourceRoot,'data/bundles',`${options.publication}.manifest.json`);
 const recorded=(sourceLedger.resources??[]).filter(r=>r.kind==='receipt-intent-output'&&r.path===sourceManifest&&r.status==='retained');
 assert.ok(recorded.length===1&&(recorded[0].metadata as Record<string,unknown>)?.observed_sha256===options.receiptSha256,'Source receipt is not bound to its completed run');
 // Never trust a mutable caller-supplied plan: re-read its immutable source.
 const plan=reviewedReceiptStagePlan(sourceRoot,options);
 qa.checkpoint();const snapshot=qa.executor.probes.snapshot(true),reserve=budget.reserve_bytes??0;
 const available=Math.min(snapshot.host_free_bytes,snapshot.docker_free_bytes??Infinity);
 const used=Math.max(0,qa.record.baseline.host_free_bytes-snapshot.host_free_bytes,
  (qa.record.baseline.docker_free_bytes??Infinity)-(snapshot.docker_free_bytes??Infinity)||0);
 const copyBytes=plan.files.reduce((sum,file)=>sum+file.bytes,0);
 assert.ok(Number.isSafeInteger(copyBytes)&&available-copyBytes>=reserve&&budget.required_free_bytes-reserve-used>=copyBytes,'Remaining QA capacity cannot cover staging');
 const all=qa.executor.probes.containers();
 const apps=all.filter(c=>c.State.Running&&c.Config.Labels?.['com.docker.compose.project']===project&&c.Config.Labels?.['com.docker.compose.service']==='app');
 const workers=all.filter(c=>c.State.Running&&c.Config.Labels?.['com.docker.compose.project']===project&&c.Config.Labels?.['com.docker.compose.service']==='worker');
 assert.equal(apps.length,1,'A unique running QA app is required');
 assert.equal(workers.length,1,'A unique running QA worker is required');
 const fingerprint=qa.executor.probes.sourceFingerprint(root),appProof=qa.executor.probes.runtimeFingerprint(apps[0].Id),workerProof=qa.executor.probes.runtimeFingerprint(workers[0].Id);
 assert.equal(fingerprint,qa.record.inputs.runtime_source_tree_sha256,'Checkout fingerprint changed');
 assert.equal(appProof.source_tree_sha256,fingerprint,'QA app fingerprint changed');assert.equal(workerProof.source_tree_sha256,fingerprint,'QA worker fingerprint changed');
 assert.equal(appProof.image_id,qa.record.inputs.runtime_image_id,'QA app image changed');assert.equal(workerProof.image_id,appProof.image_id,'QA worker image changed');
 const mounts=workers[0].Mounts.filter(m=>m.Type==='bind'&&m.Destination==='/app/data/bundles'&&m.RW===true);
 assert.equal(mounts.length,1,'QA worker bundle bind must be uniquely writable');
 assert.equal(realpathSync(mounts[0].Source.replace(/^\/host_mnt(?=\/)/,'')),target,'QA worker bundle bind differs from staging target');
 const directory=join(target,plan.publication);assert.equal(dirname(directory),target);
 const paths=plan.files.map(f=>join(target,f.name));
 for(const file of paths){assert.ok(file.startsWith(target+sep));try{lstatSync(file);throw Error('Receipt staging target already exists');}catch(error){if((error as NodeJS.ErrnoException).code!=='ENOENT')throw error;}}
 try{lstatSync(directory);throw Error('Receipt staging directory already exists');}catch(error){if((error as NodeJS.ErrnoException).code!=='ENOENT')throw error;}
 const dir=qa.registerResource({kind:'reviewed-input-directory',id:`staged-${plan.publication}-directory`,path:directory,project,owned:true,disposition:'retain'});
 const resources=plan.files.map((file,index)=>qa.registerResource({kind:'reviewed-input-file',id:`staged-${plan.publication}-${index}`,path:paths[index],project,owned:true,disposition:'retain',metadata:{source:file.source,sha256:file.sha256,bytes:file.bytes}}));
 qa.setInputs({staged_receipt_publication:plan.publication,staged_receipt_sha256:plan.receiptSha256,staged_receipt_base:plan.basePublication,staged_receipt_base_sha256:plan.baseSha256});
 qa.checkpoint();mkdirSync(directory,{mode:0o700});qa.markResource(dir,'retained');
 for(let i=0;i<plan.files.length;i++){
  qa.checkpoint();const file=plan.files[i],st=lstatSync(file.source);
  assert.ok(st.isFile()&&!st.isSymbolicLink()&&realpathSync(file.source)===file.source,'Receipt source changed');
  const bytes=readFileSync(file.source);assert.equal(bytes.length,file.bytes);assert.equal(digest(bytes),file.sha256,'Receipt source changed during staging');
  const fd=openSync(paths[i],constants.O_WRONLY|constants.O_CREAT|constants.O_EXCL|constants.O_NOFOLLOW,0o600);
  try{qa.markResource(resources[i],'created');writeFileSync(fd,bytes);fsyncSync(fd);}finally{closeSync(fd);}
  assert.equal(digest(readFileSync(paths[i])),file.sha256,'Staged receipt differs');qa.markResource(resources[i],'retained',{copied_bytes:bytes.length});
 }
 const runtimeCheck=`const fs=require('fs'),crypto=require('crypto'),path=require('path');const rows=JSON.parse(process.argv[1]),root=fs.realpathSync('/app/data/bundles');for(const r of rows){const p=fs.realpathSync(path.join(root,r.name));if(!p.startsWith(root+path.sep))throw Error('staged path escaped');const b=fs.readFileSync(p);if(b.length!==r.bytes||crypto.createHash('sha256').update(b).digest('hex')!==r.sha256)throw Error('staged bytes differ');}process.stdout.write(JSON.stringify({verified:rows.length}));`;
 const visible=JSON.parse(String(qa.commandSync('docker',['exec',workers[0].Id,'node','-e',runtimeCheck,JSON.stringify(plan.files.map(({name,bytes,sha256})=>({name,bytes,sha256})))],{timeout:60000})));
 assert.equal(visible.verified,plan.files.length,'QA worker could not read each staged receipt file');
 return {publication:plan.publication,artifact:`/app/data/bundles/${plan.publication}.manifest.json`,sha256:plan.receiptSha256,files:paths.length,worker_readback:visible};
}
