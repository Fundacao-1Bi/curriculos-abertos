/** Synthetic integration with the real QA executor and watchdog, no corpus or DB. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,mkdir,readFile,writeFile,rm,realpath,readdir,copyFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {statfsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {QaExecutor} from '../scripts/qa-executor';

const worker=fileURLToPath(new URL('./fixtures/guarded_receipt_worker.py',import.meta.url));
const python=fileURLToPath(new URL('../var/venv-pipeline/bin/python',import.meta.url));
test('real executor and watchdog authorize a journaled synthetic receipt before writing',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'receipt-executor-fixture-')));
 try{
  await mkdir(join(root,'data/bundles'),{recursive:true});
  await mkdir(join(root,'data/schema'),{recursive:true});
  await copyFile(fileURLToPath(new URL('../data/schema/1.1.0.json',import.meta.url)),join(root,'data/schema/1.1.0.json'));
  const free=()=>{const stat=statfsSync(root);return Number(stat.bavail)*Number(stat.bsize);};
  const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
  let runDirectory='';
  await executor.run({kind:'receipt-fixture',purpose:'Synthetic guarded receipt executor integration',requiresDocker:false},async qa=>{
   runDirectory=qa.directory;
   qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
   const journal=join(qa.directory,'receipt-intent.json');
   const resource=qa.registerResource({kind:'receipt-journal',id:'fixture-journal',path:journal,owned:true,disposition:'retain'});
   const out=qa.commandSync(python,[worker],{env:qa.childEnvironment(),timeout:30000}) as string;
   qa.markResource(resource,'retained');
   const result=JSON.parse(out);const intent=JSON.parse(await readFile(journal,'utf8'));
   assert.equal(intent.publication,result.publication);
   const manifest=JSON.parse(await readFile(join(root,'data/bundles',result.publication+'.manifest.json'),'utf8'));
   assert.equal(manifest.id,result.publication);
   assert.ok(intent.paths.includes('data/bundles/'+result.publication+'.manifest.json'));
  });
  const record=JSON.parse(await readFile(join(runDirectory,'retention.json'),'utf8'));
  const intent=JSON.parse(await readFile(join(runDirectory,'receipt-intent.json'),'utf8'));
  const outputs=record.resources.filter((r:{kind:string})=>r.kind==='receipt-intent-output');
  assert.equal(record.status,'passed');
  assert.equal(outputs.length,intent.paths.length+2); // bundle directory and private template
  assert.ok(outputs.every((r:{path:string;status:string;owned:boolean;metadata:{observed_exists:boolean}})=>r.status==='retained'&&!r.owned&&(r.metadata.observed_exists||r.path.endsWith('.gz.tmp'))));
  assert.ok(outputs.some((r:{path:string})=>r.path===join(root,intent.template_path)));
  assert.ok(record.retention.reason.includes('retained'));
 }finally{await rm(root,{recursive:true,force:true});}
});

test('completion fails and retains the run if an intended output disappears',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'receipt-executor-incomplete-')));
 try{
  await mkdir(join(root,'data/bundles'),{recursive:true});
  await mkdir(join(root,'data/schema'),{recursive:true});
  await copyFile(fileURLToPath(new URL('../data/schema/1.1.0.json',import.meta.url)),join(root,'data/schema/1.1.0.json'));
  const free=()=>{const stat=statfsSync(root);return Number(stat.bavail)*Number(stat.bsize);};
  const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
  let directory='';
  await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Detect missing synthetic output',requiresDocker:false},async qa=>{
   directory=qa.directory;
   qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
   qa.registerResource({kind:'receipt-journal',id:'fixture-journal',path:join(directory,'receipt-intent.json'),owned:true,disposition:'retain'});
   const result=JSON.parse(qa.commandSync(python,[worker],{env:qa.childEnvironment(),timeout:30000}) as string);
   await rm(join(root,'data/bundles',result.publication+'.manifest.json'));
  }),/missing outputs/);
  assert.equal(JSON.parse(await readFile(join(directory,'retention.json'),'utf8')).status,'failed');
  await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Reject unreconciled output',requiresDocker:false},()=>{}),/Unreconciled QA runs/);
 }finally{await rm(root,{recursive:true,force:true});}
});

test('completion rejects a manifest replaced by a directory',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'receipt-executor-type-')));
 try{
  await mkdir(join(root,'data/bundles'),{recursive:true});
  await mkdir(join(root,'data/schema'),{recursive:true});
  await copyFile(fileURLToPath(new URL('../data/schema/1.1.0.json',import.meta.url)),join(root,'data/schema/1.1.0.json'));
  const free=()=>{const stat=statfsSync(root);return Number(stat.bavail)*Number(stat.bsize);};
  const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
  await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Detect substituted synthetic manifest',requiresDocker:false},async qa=>{
   qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
   qa.registerResource({kind:'receipt-journal',id:'fixture-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
   const result=JSON.parse(qa.commandSync(python,[worker],{env:qa.childEnvironment(),timeout:30000}) as string);
   const manifest=join(root,'data/bundles',result.publication+'.manifest.json');
   await rm(manifest);await mkdir(manifest);
  }),/unexpected type/);
 }finally{await rm(root,{recursive:true,force:true});}
});

test('completion rejects a coherently rehashed manifest that differs from the journaled plan',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'receipt-executor-rehash-')));
 try{
  await mkdir(join(root,'data/bundles'),{recursive:true});await mkdir(join(root,'data/schema'),{recursive:true});
  await copyFile(fileURLToPath(new URL('../data/schema/1.1.0.json',import.meta.url)),join(root,'data/schema/1.1.0.json'));
  const free=()=>{const stat=statfsSync(root);return Number(stat.bavail)*Number(stat.bsize);};
  const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
  await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Detect replaced synthetic manifest',requiresDocker:false},async qa=>{
   qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
   qa.registerResource({kind:'receipt-journal',id:'fixture-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
   const result=JSON.parse(qa.commandSync(python,[worker],{env:qa.childEnvironment(),timeout:30000}) as string);
   const name=result.publication+'.manifest.json',path=join(root,'data/bundles',name),digest=createHash('sha256').update('{}').digest('hex');
   await writeFile(path,'{}');await writeFile(path+'.tmp','{}');await writeFile(path+'.sha256',`${digest}  ${name}\n`);
  }),/does not match its plan/);
 }finally{await rm(root,{recursive:true,force:true});}
});


test('real executor retains a crashed receipt claim and refuses another run until review',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'receipt-executor-crash-')));
 try{
  await mkdir(join(root,'data/bundles'),{recursive:true});
  await mkdir(join(root,'data/schema'),{recursive:true});
  await copyFile(fileURLToPath(new URL('../data/schema/1.1.0.json',import.meta.url)),join(root,'data/schema/1.1.0.json'));
  const free=()=>{const stat=statfsSync(root);return Number(stat.bavail)*Number(stat.bsize);};
  const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
  let runDirectory='';
  await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Synthetic guarded receipt crash',requiresDocker:false},async qa=>{
   runDirectory=qa.directory;
   qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
   qa.registerResource({kind:'receipt-journal',id:'fixture-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
   qa.commandSync(python,[worker,'crash-after-claim'],{env:qa.childEnvironment(),timeout:30000});
  }),/failed|contained/i);
  const intent=JSON.parse(await readFile(join(runDirectory,'receipt-intent.json'),'utf8'));
  const record=JSON.parse(await readFile(join(runDirectory,'retention.json'),'utf8'));
  assert.equal(record.status,'failed');
  assert.ok((await readdir(join(root,'data/bundles'))).includes(intent.publication));
  assert.ok(!(await readdir(join(root,'data/bundles'))).includes(intent.publication+'.manifest.json'));
  await assert.rejects(()=>executor.run({kind:'receipt-fixture',purpose:'Must reject unreconciled resources',requiresDocker:false},()=>{}),/Unreconciled QA runs/);
 }finally{await rm(root,{recursive:true,force:true});}
});
