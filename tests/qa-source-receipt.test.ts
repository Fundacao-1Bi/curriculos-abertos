/** Synthetic end-to-end bridge: no real corpus, network or database. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {mkdtemp,mkdir,readFile,writeFile,rm,realpath,copyFile,cp} from 'node:fs/promises';
import {statfsSync,mkdirSync,copyFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {QaExecutor} from '../scripts/qa-executor';
import {bindSourceReceiptInputs,createReceiptWorkspace,planSourceReceiptJob,retainSourceReceiptJob} from '../scripts/qa-source-receipt';
const worker=fileURLToPath(new URL('./fixtures/source_receipt_ingestion.py',import.meta.url));
const python=fileURLToPath(new URL('../var/venv-pipeline/bin/python',import.meta.url));
async function fixture(){
 const root=await realpath(await mkdtemp(join(tmpdir(),'source-receipt-')));
 await mkdir(join(root,'data/bundles'),{recursive:true});await mkdir(join(root,'data/schema'),{recursive:true});
 await mkdir(join(root,'data/extracted'),{recursive:true});await mkdir(join(root,'data/manifests'),{recursive:true});
 const source='synthetic source',digest=createHash('sha256').update(source).digest('hex'),cache=`data/extracted/${digest}-fixture-v1.json`;
 await writeFile(join(root,'source.pdf'),source);await writeFile(join(root,'fixture-base'),JSON.stringify({schema_version:'1.1.0',sources:[{id:'br',uf:'BR'}],parts:[]}));
 await writeFile(join(root,'fixture-base.sha256'),'fixture checksum');
 await writeFile(join(root,'data/manifests/sources.json'),JSON.stringify({sources:[{id:'s',local_path:'source.pdf',position_review_path:'review.json'}]}));
 await writeFile(join(root,'review.json'),'review original');
 await writeFile(join(root,cache),'{}');await writeFile(join(root,cache+'.sha256'),'fixture checksum');
 await copyFile(fileURLToPath(new URL('../data/schema/1.1.0.json',import.meta.url)),join(root,'data/schema/1.1.0.json'));
 const capture=fileURLToPath(new URL('../pipeline/receipt_input_snapshot.py',import.meta.url));
 const code="import importlib.util,json,sys; from pathlib import Path; s=importlib.util.spec_from_file_location('snapshot',sys.argv[1]); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); print(json.dumps(m.capture(Path(sys.argv[2]),'s','fixture-base','data/schema/1.1.0.json',{'fixture':True},sys.argv[3])))";
 await writeFile(join(root,'receipt-input-snapshot.json'),execFileSync(python,['-c',code,capture,root,cache]));
 const free=()=>{const s=statfsSync(root);return Number(s.bavail)*Number(s.bsize);};
 return {root,cache,executor:new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}})};
}
test('guarded ingestion bridge registers and retains fixed and content-addressed outputs',async()=>{
 const {root,executor,cache}=await fixture();let directory='';
 try{
  await executor.run({kind:'receipt-fixture',purpose:'Synthetic source bridge',requiresDocker:false},qa=>{
   directory=qa.directory;qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
   bindSourceReceiptInputs(qa,{source:'s',basePublication:'fixture-publication',baseArtifact:'fixture-base',sourceArtifact:'source.pdf',cache,cacheChecksum:cache+'.sha256',inputSnapshot:'receipt-input-snapshot.json'});const plan=planSourceReceiptJob(qa);
   qa.commandSync(python,[worker],{env:qa.childEnvironment(),timeout:30000});
   retainSourceReceiptJob(qa,plan);
  });
  const record=JSON.parse(await readFile(join(directory,'retention.json'),'utf8'));
  assert.equal(record.status,'passed');
  assert.equal(record.resources.filter((r:{kind:string})=>r.kind==='receipt-job-output').length,9);
  assert.ok(record.resources.filter((r:{kind:string;path:string})=>r.kind==='receipt-job-output'&&!r.path.endsWith('.tmp')).every((r:{status:string;metadata:{sha256:string}})=>r.status==='retained'&&/^[a-f0-9]{64}$/.test(r.metadata.sha256)));
  assert.ok(record.resources.some((r:{kind:string})=>r.kind==='receipt-intent-output'));
 }finally{await rm(root,{recursive:true,force:true});}
});
test('child workspace is registered before creation and records its filesystem identity',async()=>{
 const {root,executor}=await fixture();let directory='';
 try{
  await executor.run({kind:'receipt-fixture',purpose:'Register isolated child workspace',requiresDocker:false},qa=>{
   directory=qa.directory;qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
   const workspace=createReceiptWorkspace(qa);
   assert.equal(workspace.path,join(qa.directory,'receipt-workspace'));
  });
  const record=JSON.parse(await readFile(join(directory,'retention.json'),'utf8'));
  const workspace=record.resources.find((r:{kind:string})=>r.kind==='receipt-workspace');
  assert.equal(workspace.status,'created');assert.equal(workspace.disposition,'retain');
  assert.match(workspace.metadata.device,/^\d+$/);assert.match(workspace.metadata.inode,/^\d+$/);
 }finally{await rm(root,{recursive:true,force:true});}
});
test('interrupted bridge retains fixed output and blocks subsequent allocation',async()=>{
 const {root,executor,cache}=await fixture();let directory='';
 try{
  await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Synthetic source bridge interruption',requiresDocker:false},qa=>{
   directory=qa.directory;qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
   bindSourceReceiptInputs(qa,{source:'s',basePublication:'fixture-publication',baseArtifact:'fixture-base',sourceArtifact:'source.pdf',cache,cacheChecksum:cache+'.sha256',inputSnapshot:'receipt-input-snapshot.json'});planSourceReceiptJob(qa);qa.commandSync(python,[worker,'crash-before-writer'],{env:qa.childEnvironment(),timeout:30000});
  }),/failed|contained/);
  const record=JSON.parse(await readFile(join(directory,'retention.json'),'utf8'));
  assert.equal(record.status,'failed');assert.equal(record.resources.filter((r:{kind:string})=>r.kind==='receipt-job-output').length,9);
  assert.ok((await readFile(join(root,'var/jobs',record.id+'.json.tmp'),'utf8')).includes('partial'));
  assert.ok(record.resources.some((r:{kind:string;path:string})=>r.kind==='receipt-job-output'&&r.path.endsWith(record.id+'.json')));
  await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Reject unreconciled run',requiresDocker:false},()=>{}),/Unreconciled QA runs/);
 }finally{await rm(root,{recursive:true,force:true});}
});
test('interruption after claim retains the durable journal and planned fixed outputs',async()=>{
 const {root,executor,cache}=await fixture();let directory='';
 try{
  await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Synthetic claim interruption',requiresDocker:false},qa=>{
   directory=qa.directory;qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
   bindSourceReceiptInputs(qa,{source:'s',basePublication:'fixture-publication',baseArtifact:'fixture-base',sourceArtifact:'source.pdf',cache,cacheChecksum:cache+'.sha256',inputSnapshot:'receipt-input-snapshot.json'});planSourceReceiptJob(qa);qa.commandSync(python,[worker,'crash-after-claim'],{env:qa.childEnvironment(),timeout:30000});
  }),/failed|contained/);
  const intent=JSON.parse(await readFile(join(directory,'receipt-intent.json'),'utf8'));
  const record=JSON.parse(await readFile(join(directory,'retention.json'),'utf8'));
  assert.match(intent.publication,/^ca-[a-f0-9]{20}$/);assert.equal(record.status,'failed');
  assert.equal(record.resources.filter((r:{kind:string})=>r.kind==='receipt-job-output').length,9);
  await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Reject unreviewed claim',requiresDocker:false},()=>{}),/Unreconciled QA runs/);
 }finally{await rm(root,{recursive:true,force:true});}
});
test('success cannot omit retention of fixed outputs',async()=>{
 const {root,executor,cache}=await fixture();
 try{await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Reject omitted retention',requiresDocker:false},qa=>{
  qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});bindSourceReceiptInputs(qa,{source:'s',basePublication:'fixture-publication',baseArtifact:'fixture-base',sourceArtifact:'source.pdf',cache,cacheChecksum:cache+'.sha256',inputSnapshot:'receipt-input-snapshot.json'});planSourceReceiptJob(qa);
  qa.commandSync(python,[worker],{env:qa.childEnvironment(),timeout:30000});
 }),/not retained with hash/);}finally{await rm(root,{recursive:true,force:true});}
});
test('preexisting temporary output is refused before worker starts',async()=>{
 const {root,executor}=await fixture();
 try{await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Reject preexisting temp',requiresDocker:false},async qa=>{
  qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
  await writeFile(join(root,'var/jobs',qa.record.id+'.json.tmp'),'preserve');planSourceReceiptJob(qa);
 }),/Existing path cannot be claimed/);}finally{await rm(root,{recursive:true,force:true});}
});
test('changed pinned cache is rejected before checkpoint creation',async()=>{
 const {root,executor,cache}=await fixture();let checkpoint='';
 try{await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Reject altered cache',requiresDocker:false},async qa=>{
  qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
  bindSourceReceiptInputs(qa,{source:'s',basePublication:'fixture-publication',baseArtifact:'fixture-base',sourceArtifact:'source.pdf',cache,cacheChecksum:cache+'.sha256',inputSnapshot:'receipt-input-snapshot.json'});
  planSourceReceiptJob(qa);checkpoint=join(root,'var/jobs',qa.record.id+'.json');await writeFile(join(root,cache),'changed');
  qa.commandSync(python,[worker],{env:qa.childEnvironment(),timeout:30000});
 }),/failed|contained/);
 await assert.rejects(()=>readFile(checkpoint),{code:'ENOENT'});
 }finally{await rm(root,{recursive:true,force:true});}
});
test('changed source manifest is rejected before checkpoint creation',async()=>{
 const {root,executor,cache}=await fixture();let checkpoint='';
 try{await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Reject altered manifest',requiresDocker:false},async qa=>{
  qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
  bindSourceReceiptInputs(qa,{source:'s',basePublication:'fixture-publication',baseArtifact:'fixture-base',sourceArtifact:'source.pdf',cache,cacheChecksum:cache+'.sha256',inputSnapshot:'receipt-input-snapshot.json'});
  planSourceReceiptJob(qa);checkpoint=join(root,'var/jobs',qa.record.id+'.json');
  await writeFile(join(root,'fixture-base.sha256'),'fixture checksum');
 await writeFile(join(root,'data/manifests/sources.json'),JSON.stringify({sources:[{id:'s',local_path:'source.pdf',changed:true}]}));
  qa.commandSync(python,[worker],{env:qa.childEnvironment(),timeout:30000});
 }),/failed|contained/);
 await assert.rejects(()=>readFile(checkpoint),{code:'ENOENT'});
 }finally{await rm(root,{recursive:true,force:true});}
});
test('changed position review is rejected before checkpoint creation',async()=>{
 const {root,executor,cache}=await fixture();let checkpoint='';
 try{await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Reject altered position review',requiresDocker:false},async qa=>{
  qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
  bindSourceReceiptInputs(qa,{source:'s',basePublication:'fixture-publication',baseArtifact:'fixture-base',sourceArtifact:'source.pdf',cache,cacheChecksum:cache+'.sha256',inputSnapshot:'receipt-input-snapshot.json'});
  planSourceReceiptJob(qa);checkpoint=join(root,'var/jobs',qa.record.id+'.json');
  await writeFile(join(root,'review.json'),'review altered');
  qa.commandSync(python,[worker],{env:qa.childEnvironment(),timeout:30000});
 }),/failed|contained/);
 await assert.rejects(()=>readFile(checkpoint),{code:'ENOENT'});
 }finally{await rm(root,{recursive:true,force:true});}
});

for(const alter of ['none','cache','code'])test(alter==='none'?'child bridge binds inputs and checkpoints under parent lease':`child bridge refuses altered child ${alter} before checkpoint`,async()=>{
 const {root,executor,cache}=await fixture();let directory='',checkpoint='';
 try{
  const run=()=>executor.run({kind:'receipt-fixture',purpose:'Synthetic child ingestion bridge',requiresDocker:false},async qa=>{
   directory=qa.directory;qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
   const workspace=createReceiptWorkspace(qa),child=workspace.path;
   await cp(join(root,'data'),join(child,'data'),{recursive:true});
   await cp(fileURLToPath(new URL('../pipeline',import.meta.url)),join(child,'pipeline'),{recursive:true});
   for(const name of ['source.pdf','fixture-base','fixture-base.sha256','review.json','receipt-input-snapshot.json'])await copyFile(join(root,name),join(child,name));
   await mkdir(join(child,'var/jobs'),{recursive:true});
   bindSourceReceiptInputs(qa,{source:'s',basePublication:'fixture-publication',baseArtifact:'fixture-base',sourceArtifact:'source.pdf',cache,cacheChecksum:cache+'.sha256',inputSnapshot:'receipt-input-snapshot.json'},true);
   const plan=planSourceReceiptJob(qa,true);checkpoint=join(child,'var/jobs',qa.record.id+'.json');
   if(alter==='cache')await writeFile(join(child,cache),'changed');
   if(alter==='code')await writeFile(join(child,'pipeline/geometry.py'),'changed');
   qa.commandSync(python,[worker,'child'],{env:qa.childEnvironment(),timeout:30000});
   retainSourceReceiptJob(qa,plan);
  });
  if(alter!=='none'){await assert.rejects(run,/failed|contained/);await assert.rejects(()=>readFile(checkpoint),{code:'ENOENT'});}
  else{
   await run();const record=JSON.parse(await readFile(join(directory,'retention.json'),'utf8'));
   assert.equal(record.status,'passed');assert.equal(record.inputs.receipt_child_workspace,true);
   assert.ok(record.resources.filter((r:{kind:string})=>r.kind==='receipt-job-output').every((r:{path:string})=>r.path.includes('/receipt-workspace/var/jobs/')));
   const intent=JSON.parse(await readFile(join(directory,'receipt-intent.json'),'utf8'));assert.equal(intent.schema,'curriculos/receipt-intent-v4');
   assert.equal(JSON.parse(await readFile(checkpoint,'utf8')).state,'completed');
  }
 }finally{await rm(root,{recursive:true,force:true});}
});

test('real ingest module loads and retains child paths at import, and stale defaults are rejected',async()=>{
 const {root,executor}=await fixture();
 try{await executor.run({kind:'receipt-fixture',purpose:'Synthetic real module root binding',requiresDocker:false},async qa=>{
  qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
  const child=createReceiptWorkspace(qa).path;
  await cp(fileURLToPath(new URL('../pipeline',import.meta.url)),join(child,'pipeline'),{recursive:true});
  await cp(fileURLToPath(new URL('../pipeline',import.meta.url)),join(root,'pipeline'),{recursive:true});
  await writeFile(join(child,'source.pdf'),'child source');
  const code=`import sys\nfrom pathlib import Path\nroot=Path(sys.argv[1]); parent=Path(sys.argv[2]); sys.path.insert(0,str(root/'pipeline'))\nimport qa_source_receipt_worker as bridge, ingest, receipt_workspace\nbridge.verify_real_ingestion_origin(ingest,root,parent)\nassert ingest.safe_path('source.pdf').read_text()=='child source'\ningest.safe_path.__defaults__=(parent,)\ntry: bridge.verify_real_ingestion_origin(ingest,root,parent)\nexcept bridge.ClaimError: pass\nelse: raise AssertionError('stale parent default accepted')`;
  execFileSync(python,['-c',code,child,root],{timeout:30000});
  const foreign=`import sys\nfrom pathlib import Path\nchild=Path(sys.argv[1]); parent=Path(sys.argv[2]); sys.path.insert(0,str(parent/'pipeline')); import geometry\nsys.path.remove(str(parent/'pipeline')); sys.path.insert(0,str(child/'pipeline')); import qa_source_receipt_worker as bridge, ingest\ntry: bridge.verify_real_ingestion_origin(ingest,child,parent)\nexcept bridge.ClaimError as e: assert 'geometry' in str(e)\nelse: raise AssertionError('parent module was accepted')`;
  execFileSync(python,['-c',foreign,child,root],{timeout:30000});
  await rm(join(child,'pipeline/correspondence.py'));
  const missing=`import sys\nfrom pathlib import Path\nchild=Path(sys.argv[1]); parent=Path(sys.argv[2]); sys.path.insert(0,str(child/'pipeline')); sys.path.append(str(parent/'pipeline')); import qa_source_receipt_worker as bridge, ingest\ntry: bridge.verify_real_ingestion_origin(ingest,child,parent)\nexcept bridge.ClaimError as e: assert 'missing' in str(e)\nelse: raise AssertionError('missing module fell back to parent')`;
  execFileSync(python,['-c',missing,child,root],{timeout:30000});
  await copyFile(join(root,'pipeline/correspondence.py'),join(child,'pipeline/correspondence.py'));
  const fallback=`import sys\nfrom pathlib import Path\nchild=Path(sys.argv[1]); parent=Path(sys.argv[2]); sys.path.insert(0,str(child/'pipeline')); sys.path.append(str(parent/'pipeline')); import qa_source_receipt_worker as bridge, ingest\ntry: bridge.verify_real_ingestion_origin(ingest,child,parent)\nexcept bridge.ClaimError as e: assert 'import path' in str(e)\nelse: raise AssertionError('parent pipeline remained on import path')`;
  execFileSync(python,['-c',fallback,child,root],{timeout:30000});
 });}finally{await rm(root,{recursive:true,force:true});}
});

const childClaimWorker=fileURLToPath(new URL('./fixtures/child_receipt_claim.py',import.meta.url));
for(const tamper of [false,true])test(tamper?'real executor rejects tampered child despite parent copy':'real executor completes a child receipt under its lease',async()=>{
 const {root,executor}=await fixture();let directory='';
 try{
  const run=()=>executor.run({kind:'receipt-fixture',purpose:'Synthetic child receipt lifecycle',requiresDocker:false},qa=>{
   directory=qa.directory;qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
   const workspace=createReceiptWorkspace(qa);
   mkdirSync(join(workspace.path,'data/bundles'),{recursive:true});mkdirSync(join(workspace.path,'data/schema'),{recursive:true});
   copyFileSync(fileURLToPath(new URL('../data/schema/1.1.0.json',import.meta.url)),join(workspace.path,'data/schema/1.1.0.json'));
   qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
   qa.commandSync(python,[childClaimWorker,...(tamper?['tamper']:[])],{env:qa.childEnvironment(),timeout:30000});
  });
  if(tamper)await assert.rejects(run,/Receipt does not match its plan/);else await run();
  const record=JSON.parse(await readFile(join(directory,'retention.json'),'utf8'));
  assert.equal(record.status,tamper?'failed':'passed');
  const intent=JSON.parse(await readFile(join(directory,'receipt-intent.json'),'utf8'));
  assert.equal(intent.schema,'curriculos/receipt-intent-v4');
  if(!tamper)assert.ok(record.resources.some((r:{kind:string;path?:string})=>r.kind==='receipt-intent-output'&&r.path?.includes('/receipt-workspace/data/bundles/')));
 }finally{await rm(root,{recursive:true,force:true});}
});
