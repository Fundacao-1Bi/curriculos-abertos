/** Real ingestion against a tiny synthetic PDF/cache/base under one QA lease. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtemp,mkdir,readFile,rm,realpath,copyFile,cp} from 'node:fs/promises';
import {statfsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {gunzipSync} from 'node:zlib';
import {fileURLToPath} from 'node:url';
import {QaExecutor} from '../scripts/qa-executor';
import {bindSourceReceiptInputs,createReceiptWorkspace,planSourceReceiptJob,retainSourceReceiptJob} from '../scripts/qa-source-receipt';
const python=fileURLToPath(new URL('../var/venv-pipeline/bin/python',import.meta.url));
const helper=fileURLToPath(new URL('./fixtures/real_source_receipt_ingestion.py',import.meta.url));
const project=fileURLToPath(new URL('..',import.meta.url));

test('real ingest consumes synthetic cache and emits child receipt under executor lease',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'real-ingest-receipt-')));
 const free=()=>{const s=statfsSync(root);return Number(s.bavail)*Number(s.bsize);};
 const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});let directory='',passed=false;
 try{
  await cp(join(project,'pipeline'),join(root,'pipeline'),{recursive:true});
  await executor.run({kind:'receipt-fixture',purpose:'Real ingest against bounded synthetic data',requiresDocker:false},async qa=>{
   directory=qa.directory;qa.reserve({required_free_bytes:64*1024*1024,reserve_bytes:16*1024*1024});
   const child=createReceiptWorkspace(qa).path;
   await cp(join(project,'pipeline'),join(child,'pipeline'),{recursive:true});
   await mkdir(join(child,'data/schema'),{recursive:true});
   await copyFile(join(project,'data/schema/1.1.0.json'),join(child,'data/schema/1.1.0.json'));
   const data=JSON.parse(execFileSync(python,[helper,'setup',child],{encoding:'utf8',timeout:30000}));
   bindSourceReceiptInputs(qa,{source:'s',basePublication:data.base_publication,baseArtifact:data.base,sourceArtifact:'source.pdf',cache:data.cache,cacheChecksum:data.cache+'.sha256',inputSnapshot:'receipt-input-snapshot.json'},true);
   const plan=planSourceReceiptJob(qa,true);
   qa.commandSync(python,[helper,'run',child,data.base,data.base_publication],{env:qa.childEnvironment(),timeout:60000});
   retainSourceReceiptJob(qa,plan);
  });
  const record=JSON.parse(await readFile(join(directory,'retention.json'),'utf8'));
  assert.equal(record.status,'passed');
  const child=join(directory,'receipt-workspace');
  const checkpoint=JSON.parse(await readFile(join(child,'var/jobs',record.id+'.json'),'utf8'));
  assert.equal(checkpoint.state,'completed');assert.deepEqual(checkpoint.completed,['s']);
  const manifest=JSON.parse(await readFile(join(child,checkpoint.artifact),'utf8'));
  assert.equal(manifest.publication_kind,'source_update_receipt');assert.deepEqual(manifest.target_source_ids,['s']);
  assert.equal(manifest.item_count,2);assert.equal(manifest.national_release_ready,false);
  assert.deepEqual(manifest.context_source_ids,['br']);assert.equal(manifest.relation_count,1);
  const readRecords=async(kind:string)=>{const out:Record<string,unknown>[]=[];for(const part of manifest.parts.filter((p:{kind:string})=>p.kind===kind)){const text=gunzipSync(await readFile(join(child,part.path))).toString('utf8');out.push(...text.trim().split('\n').map((line:string)=>JSON.parse(line)));}return out;};
  const items=await readRecords('items'),relations=await readRecords('relations');
  const national=items.find(item=>item.source_id==='br'),local=items.find(item=>item.source_id==='s');
  assert.ok(national&&local);assert.equal(national.text,'Texto nacional sintetico.');assert.equal(local.text,'Texto sintetico de ciencias para fixture.');
  const relation=relations[0];assert.equal(relation.relation_type,'referencia_nacional');
  assert.deepEqual((relation.members as Array<{item_id:string;role:string}>).map(({item_id,role})=>({item_id,role})).sort((a,b)=>a.role.localeCompare(b.role)),[{item_id:local.id,role:'source'},{item_id:national.id,role:'target'}]);
  assert.ok(manifest.verification.samples.some((sample:{source_id:string;code:string;literal_text_in_page:boolean})=>sample.source_id==='s'&&sample.code==='EF01CI01'&&sample.literal_text_in_page===true));
  assert.ok(record.resources.some((r:{kind:string;path?:string})=>r.kind==='receipt-intent-output'&&r.path?.includes('/receipt-workspace/data/bundles/')));
  passed=true;
 }finally{if(passed)await rm(root,{recursive:true,force:true});else process.stderr.write(`Retained synthetic fixture for diagnosis: ${root}\n`);}
});
