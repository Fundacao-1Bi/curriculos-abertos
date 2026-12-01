/** Plan a source receipt's documentary inputs without writing to the QA.
 * The resulting directory is a reviewer root only, not a complete gate root.
 */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {lstatSync,readFileSync,realpathSync} from 'node:fs';
import {isAbsolute,join,relative,resolve,sep} from 'node:path';

export type DocumentaryFile={path:string;sha256:string;bytes:number};
const hash=(value:Buffer|string)=>createHash('sha256').update(value).digest('hex');
const validHash=(x:unknown):x is string=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
function safeFile(root:string,name:string){
 assert.ok(name&&!isAbsolute(name)&&name.split('/').every(part=>part&&part!=='.'&&part!=='..'),'Unsafe documentary path');
 const path=resolve(root,name),rel=relative(root,path);
 assert.ok(rel&&rel!=='..'&&!rel.startsWith('..'+sep)&&realpathSync(path)===path,'Documentary source is not canonical');
 const stat=lstatSync(path);assert.ok(stat.isFile()&&!stat.isSymbolicLink()&&stat.size<=64*1024**2,'Documentary source is not a bounded regular file');
 return path;
}
/** Derive, rather than trust, the inventory from a pinned receipt and compare
 * it to the completed receipt run's predeclared retained input resources. */
export function reviewedProofPlan(root:string,workspace:string,publication:string,receiptSha256:string){
 root=realpathSync(root);workspace=realpathSync(workspace);
 assert.match(publication,/^ca-[a-f0-9]{20}$/);assert.ok(validHash(receiptSha256));
 const runDir=resolve(workspace,'..'),runId=runDir.split(sep).at(-1);
 assert.ok(runId&&/^qa-reviewed-to-[a-f0-9-]+$/.test(runId)&&workspace===join(root,'var/jobs',runId,'receipt-workspace'),'Unregistered receipt workspace');
 const ledger=JSON.parse(readFileSync(join(runDir,'retention.json'),'utf8')) as {id?:string;root?:string;status?:string;resources?:Array<Record<string,unknown>>;inputs?:Record<string,unknown>};
 assert.equal(ledger.id,runId);assert.equal(ledger.root,root);assert.equal(ledger.status,'passed');assert.ok(Array.isArray(ledger.resources));
 const workspaceRows=ledger.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===workspace);
 const st=lstatSync(workspace,{bigint:true});const w=workspaceRows[0];
 assert.ok(workspaceRows.length===1&&w.owned===true&&w.status==='created'&&w.disposition==='retain'&&st.isDirectory()&&!st.isSymbolicLink()&&
  String(st.dev)===(w.metadata as Record<string,unknown>)?.device&&String(st.ino)===(w.metadata as Record<string,unknown>)?.inode,'Receipt workspace identity mismatch');
 const manifestPath=`data/bundles/${publication}.manifest.json`, manifestFile=safeFile(workspace,manifestPath),bytes=readFileSync(manifestFile);
 assert.equal(hash(bytes),receiptSha256,'Receipt manifest changed');
 const receiptRows=ledger.resources.filter(r=>r.kind==='receipt-intent-output'&&r.path===manifestFile&&r.status==='retained');
 assert.ok(receiptRows.length===1&&(receiptRows[0].metadata as Record<string,unknown>)?.observed_sha256===receiptSha256,'Receipt was not retained by completed run');
 const receipt=JSON.parse(bytes.toString('utf8')) as {id?:string;publication_kind?:string;base_publication_sha256?:string;target_source_ids?:unknown;sources?:Array<Record<string,unknown>>;verification?:{samples?:unknown[]}};
 assert.equal(receipt.id,publication);assert.equal(receipt.publication_kind,'source_update_receipt');assert.deepEqual(receipt.target_source_ids,['to-dct-ei']);
 assert.ok(validHash(receipt.base_publication_sha256),'Receipt base identity missing');
 const source=(receipt.sources??[]).filter(s=>s.id==='to-dct-ei');assert.equal(source.length,1);assert.ok(Array.isArray(receipt.verification?.samples)&&receipt.verification.samples.length===15);
 const pins=new Map<string,string>();
 function add(name:unknown,sha:unknown){assert.ok(typeof name==='string'&&validHash(sha),'Invalid documentary pin');assert.ok(!pins.has(name)||pins.get(name)===sha,'Conflicting documentary pin');pins.set(name,sha);}
 function visit(value:unknown):void{
  if(Array.isArray(value)){value.forEach(visit);return;}if(!value||typeof value!=='object')return;
  const row=value as Record<string,unknown>;
  if('path' in row||'sha256' in row){assert.deepEqual(Object.keys(row).sort(),['path','sha256']);add(row.path,row.sha256);return;}
  Object.values(row).forEach(visit);
 }
 add(source[0].local_path,source[0].sha256);
 for(const sample of receipt.verification!.samples!){assert.ok(sample&&typeof sample==='object');const row=sample as Record<string,unknown>;assert.ok(row.position_attestation);visit(row.position_attestation);if(row.typographic_equivalence)visit(row.typographic_equivalence);}
 const entries=[...pins].sort(([a],[b])=>a<b?-1:a>b?1:0);
 assert.equal(JSON.stringify(entries),ledger.inputs?.reviewed_to_proof_pins,'Receipt proofs differ from run inventory');
 const files:DocumentaryFile[]=entries.map(([name,expected])=>{
  const path=safeFile(workspace,name),data=readFileSync(path);assert.equal(hash(data),expected,`Documentary source changed: ${name}`);
  const resources=ledger.resources!.filter(r=>r.kind==='reviewed-input-file'&&r.path===path&&r.owned===true&&r.status==='retained'&&r.disposition==='retain');
  assert.ok(resources.length===1&&(resources[0].metadata as Record<string,unknown>)?.sha256===expected&&(resources[0].metadata as Record<string,unknown>)?.bytes===data.length,'Documentary source not retained by run');
  return {path:name,sha256:expected,bytes:data.length};
 });
 return {kind:'reviewer-inputs-only' as const,publication,receipt_sha256:receiptSha256,base_sha256:receipt.base_publication_sha256,source_run:runId,files,bytes:files.reduce((n,f)=>n+f.bytes,0)};
}

import {constants,closeSync,fsyncSync,mkdirSync,openSync,writeFileSync} from 'node:fs';
import type {QaRun} from './qa-executor';
import {dirname,basename} from 'node:path';

/** Materialize only the document inputs in a fresh QA bind subdirectory.
 * The output is suitable for TO document reviewers which accept a root; it is
 * not a complete release-check workspace, does not install data, and never
 * implies that a national gate ran. Call only within an admitted QaRun after
 * assertQaDatabase; every output is retained for explicit reconciliation. */
export function stageReviewedProofs(qa:QaRun,bindRoot:string,workspace:string,publication:string,receiptSha256:string){
 const root=qa.executor.root,target=realpathSync(bindRoot),rel=relative(root,target);
 assert.ok(rel&&rel!=='..'&&!rel.startsWith('..'+sep)&&!isAbsolute(rel)&&basename(target)==='acceptance-bundles','Invalid QA bundle bind');
 const inputs=qa.record.inputs,project=inputs.project,budget=qa.record.budget,baseline=qa.record.baseline;
 assert.ok(typeof project==='string'&&/^curriculos-abertos-clean-[a-z0-9-]+$/.test(project)&&inputs.database==='curriculos_qa'&&budget&&baseline,'QA not verified or no budget');
 assert.equal(inputs.reviewed_receipt_sha256,receiptSha256,'Receipt not pinned at admission');
 const plan=reviewedProofPlan(root,workspace,publication,receiptSha256);
 assert.equal(inputs.reviewed_receipt_base_sha256,plan.base_sha256,'Receipt base not pinned at admission');
 qa.checkpoint();const snap=qa.executor.probes.snapshot(true),reserve=budget.reserve_bytes??0;
 const available=Math.min(snap.host_free_bytes,snap.docker_free_bytes??Infinity);
 const used=Math.max(0,baseline.host_free_bytes-snap.host_free_bytes,(baseline.docker_free_bytes??Infinity)-(snap.docker_free_bytes??Infinity)||0);
 assert.ok(available-plan.bytes>=reserve&&budget.required_free_bytes-reserve-used>=plan.bytes,'Remaining capacity cannot cover proofs');
 const containers=qa.executor.probes.containers();
 const apps=containers.filter(c=>c.State.Running&&c.Config.Labels?.['com.docker.compose.project']===project&&c.Config.Labels?.['com.docker.compose.service']==='app');
 const workers=containers.filter(c=>c.State.Running&&c.Config.Labels?.['com.docker.compose.project']===project&&c.Config.Labels?.['com.docker.compose.service']==='worker');
 assert.equal(apps.length,1);assert.equal(workers.length,1);
 const current=qa.executor.probes.sourceFingerprint(root),a=qa.executor.probes.runtimeFingerprint(apps[0].Id),w=qa.executor.probes.runtimeFingerprint(workers[0].Id);
 assert.ok(current===inputs.runtime_source_tree_sha256&&a.source_tree_sha256===current&&w.source_tree_sha256===current&&a.image_id===inputs.runtime_image_id&&w.image_id===a.image_id,'QA runtime differs');
 const mounts=workers[0].Mounts.filter(m=>m.Type==='bind'&&m.Destination==='/app/data/bundles'&&m.RW===true);
 assert.equal(mounts.length,1,'QA proof bind must be uniquely writable');assert.equal(realpathSync(mounts[0].Source.replace(/^\/host_mnt(?=\/)/,'')),target,'QA proof bind differs');
 const output=join(target,`to-proof-${publication}`);assert.equal(dirname(output),target);
 try{lstatSync(output);throw Error('Proof destination exists');}catch(error){if((error as NodeJS.ErrnoException).code!=='ENOENT')throw error;}
 const directories=new Set<string>(['']);
 for(const f of plan.files){let dir=dirname(f.path);while(dir!=='.'){directories.add(dir);dir=dirname(dir);}}
 const ordered=[...directories].sort((x,y)=>x.split('/').length-y.split('/').length||x.localeCompare(y));
 const dirRows=ordered.map((name,i)=>({name,id:qa.registerResource({kind:'reviewed-input-directory',id:`proof-${publication}-dir-${i}`,path:join(output,name),project,owned:true,disposition:'retain'})}));
 const fileRows=plan.files.map((file,i)=>({file,id:qa.registerResource({kind:'reviewed-input-file',id:`proof-${publication}-file-${i}`,path:join(output,file.path),project,owned:true,disposition:'retain',metadata:{source:join(workspace,file.path),sha256:file.sha256,bytes:file.bytes}})}));
 qa.setInputs({reviewed_proof_receipt_sha256:receiptSha256,reviewed_proof_plan_sha256:hash(JSON.stringify(plan.files)),reviewed_proof_bytes:plan.bytes});
 for(const row of dirRows){qa.checkpoint();mkdirSync(join(output,row.name),{mode:0o700});qa.markResource(row.id,'retained');}
 for(const row of fileRows){
  qa.checkpoint();const src=safeFile(workspace,row.file.path),bytes=readFileSync(src);assert.equal(bytes.length,row.file.bytes);assert.equal(hash(bytes),row.file.sha256,'Proof input changed');
  const path=join(output,row.file.path),fd=openSync(path,constants.O_WRONLY|constants.O_CREAT|constants.O_EXCL|constants.O_NOFOLLOW,0o600);
  try{qa.markResource(row.id,'created');writeFileSync(fd,bytes);fsyncSync(fd);}finally{closeSync(fd);}
  assert.equal(hash(readFileSync(path)),row.file.sha256,'Staged proof differs');qa.markResource(row.id,'retained',{copied_bytes:bytes.length});
 }
 const runtimeCheck=`const fs=require('fs'),crypto=require('crypto'),path=require('path');const [base,rows]=JSON.parse(process.argv[1]),root=fs.realpathSync('/app/data/bundles'),dir=fs.realpathSync(path.join(root,base));if(!dir.startsWith(root+path.sep))throw Error('proof root escaped');for(const r of rows){const p=fs.realpathSync(path.join(dir,r.path));if(!p.startsWith(dir+path.sep))throw Error('proof path escaped');const b=fs.readFileSync(p);if(b.length!==r.bytes||crypto.createHash('sha256').update(b).digest('hex')!==r.sha256)throw Error('proof bytes differ');}process.stdout.write(JSON.stringify({verified:rows.length}));`;
 const result=JSON.parse(String(qa.commandSync('docker',['exec',workers[0].Id,'node','-e',runtimeCheck,JSON.stringify([basename(output),plan.files])],{timeout:60000})));
 assert.equal(result.verified,plan.files.length,'QA worker could not read proofs');
 return {kind:plan.kind,publication,root:`/app/data/bundles/${basename(output)}`,files:plan.files.length,bytes:plan.bytes,worker_readback:result};
}
