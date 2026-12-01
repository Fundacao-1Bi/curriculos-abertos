import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {lstatSync,mkdirSync,renameSync,rmdirSync,symlinkSync,writeFileSync} from 'node:fs';
import {mkdtemp,mkdir,writeFile,readFile,rm,symlink,realpath,copyFile,readdir} from 'node:fs/promises';
import {tmpdir,hostname} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {QaExecutor,processIdentity,type QaResource} from '../scripts/qa-executor';
import {discoverReceiptIntentResources} from '../scripts/qa-receipt-reconcile';

const runId='qa-receipt-unit-123',pub='ca-'+'a'.repeat(20),dir=`data/bundles/${pub}`,manifest=`data/bundles/${pub}.manifest.json`,shard=`${dir}/items-0001.jsonl.gz`;
const names=[manifest,manifest+'.tmp',manifest+'.sha256',shard,shard+'.tmp',shard+'.sha256'];
const owner={pid:98765432,start:'dead',host:hostname()},watchdog={pid:13,start:'watchdog',host:hostname()},child={pid:12,start:'child',host:hostname()};
const noUse=(rows:QaResource[])=>rows.map(r=>({resource_id:r.id,path:r.path,open_paths:[] as string[],filesystem_mounts:[] as string[],bind_mounts:[] as {container_id:string;source:string;destination:string}[],volume_references:[] as {container_id:string;name:string}[]}));
async function fixture(body:(root:string,journal:string,resources:QaResource[])=>Promise<void>,retain=false){
 const root=await realpath(await mkdtemp(join(tmpdir(),'receipt-reconcile-test-'))),run=join(root,'var/jobs',runId),journal=join(run,'receipt-intent.json'),ready=join(run,'command.ready.json'),childPath=join(run,'command.child.json');
 const plan={publication:pub,directory:dir,manifest_path:manifest,manifest_temporary_path:manifest+'.tmp',manifest_checksum_path:manifest+'.sha256',metadata_sha256:'d'.repeat(64),identity_payload_sha256:'d'.repeat(64),items_jsonl_sha256:'d'.repeat(64),relations_jsonl_sha256:'d'.repeat(64),item_count:1,relation_count:0,total_decoded_bytes:3,shards:[{kind:'items',path:shard,temporary_path:shard+'.tmp',checksum_path:shard+'.sha256',records:1,decoded_bytes:3}]},plan_json=JSON.stringify(plan);
 try{await mkdir(run,{recursive:true});await mkdir(join(root,dir),{recursive:true});await writeFile(journal,JSON.stringify({schema:'curriculos/receipt-intent-v2',run_id:runId,publication:pub,directory:dir,paths:[...names].sort(),owner_pid:12,plan_json,plan_sha256:createHash('sha256').update(plan_json).digest('hex')}),{mode:0o600});
  await writeFile(ready,JSON.stringify({schema:'curriculos/qa-command-watchdog-v1',run_id:runId,process:watchdog,parent:owner}),{mode:0o600});
  await writeFile(childPath,JSON.stringify({schema:'curriculos/qa-command-watchdog-v1',run_id:runId,process:child,parent:watchdog,child_pid:12,process_group:12}),{mode:0o600});
  await body(root,journal,[{kind:'receipt-journal',id:'journal',path:journal,owned:true,disposition:'retain',status:'planned'},{kind:'process',id:'command',owned:true,disposition:'disposable',status:'cleaned',metadata:{watchdog_ready_path:ready,watchdog_child_path:childPath}}]);
 }finally{if(retain){await writeFile(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-receipt-reconcile.test.ts',purpose:'Materialized input reconciliation fixture',decision:'retain',review:'Review before cleanup'}));console.error(`Fixture mantida para revisão: ${root}`);}else await rm(root,{recursive:true,force:true});}
}

test('records every planned receipt output without inferring ownership',()=>fixture(async(root,_journal,resources)=>{
 await writeFile(join(root,shard),'partial');
 const rows=discoverReceiptIntentResources(root,runId,resources,owner);
 assert.equal(rows.length,7);assert.ok(rows.every(r=>!r.owned&&r.disposition==='retain'&&r.status==='retained'));
 assert.equal(rows.find(r=>r.path===join(root,shard))?.metadata?.observed_size,7);
 assert.equal(rows.find(r=>r.path===join(root,shard))?.metadata?.observed_sha256,createHash('sha256').update('partial').digest('hex'));
 assert.equal(rows.find(r=>r.path===join(root,manifest))?.metadata?.observed_exists,false);
 assert.equal(await readFile(join(root,shard),'utf8'),'partial');
}));

test('reconciliation retains anchored receipt paths and can retry after ledger write',()=>fixture(async(root,journal,resources)=>{
 await writeFile(join(root,shard),'partial');
 const retention=join(root,'var/jobs',runId,'retention.json');
 await writeFile(retention,JSON.stringify({schema:'curriculos/qa-run-v1',id:runId,kind:'receipt',purpose:'fixture',owner:'test',root,created_at:'2026-01-01',updated_at:'2026-01-01',process:owner,token_sha256:'c'.repeat(64),status:'interrupted',inputs:{},resources,reports:[],children:[]}));
 let observed:QaResource[]=[];
 const executor=new QaExecutor({root,probes:{processIdentity:pid=>pid===owner.pid?null:processIdentity(pid),resourceUsage:rows=>{observed=rows;return noUse(rows);}}});
 const lease=join(root,'var/qa-executor.lock.json');await writeFile(lease,JSON.stringify({run_id:runId,token_sha256:'c'.repeat(64)}));
 executor.reconcile({runId,decision:'retain',reason:'Preserve all journaled output for later review'});
 const record=JSON.parse(await readFile(retention,'utf8'));
 assert.equal(record.status,'retained');assert.equal(record.resources.filter((r:QaResource)=>r.kind==='receipt-intent-output').length,7);
 assert.ok(observed.some(r=>r.path===join(root,shard)));assert.ok(!observed.some(r=>r.path===join(root,manifest)));
 await assert.rejects(()=>readFile(lease));
 assert.equal(await readFile(join(root,shard),'utf8'),'partial');assert.ok(await readFile(journal,'utf8'));
 await writeFile(lease,JSON.stringify({run_id:runId,token_sha256:'c'.repeat(64)}));
 executor.reconcile({runId,decision:'retain',reason:'Retry after a reviewed interruption without duplicating evidence'});
 const retried=JSON.parse(await readFile(retention,'utf8'));assert.equal(retried.resources.filter((r:QaResource)=>r.kind==='receipt-intent-output').length,7);
 await assert.rejects(()=>readFile(lease));await writeFile(lease,JSON.stringify({run_id:runId,token_sha256:'c'.repeat(64)}));
 await writeFile(join(root,shard),'changed-size');
 assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'Changed output requires separate explicit investigation'}),/resource changed/i);
 assert.ok(await readFile(lease));
}));

test('malformed or symlinked journal output blocks reconciliation without touching evidence',()=>fixture(async(root,journal,resources)=>{
 const value=JSON.parse(await readFile(journal,'utf8'));value.paths.push('data/bundles/../foreign');await writeFile(journal,JSON.stringify(value));
 assert.throws(()=>discoverReceiptIntentResources(root,runId,resources,owner),/path|output/i);
 value.paths=[...names].sort();await writeFile(journal,JSON.stringify(value));
 await symlink(join(root,'var'),join(root,manifest));
 assert.throws(()=>discoverReceiptIntentResources(root,runId,resources,owner),/untrusted resource type/i);
}));

test('missing journal is only accepted before watchdog start',()=>fixture(async(root,journal,resources)=>{
 await rm(journal);const ready=join(root,'var/jobs',runId,'command.ready.json'),childPath=join(root,'var/jobs',runId,'command.child.json');
 await rm(ready);await rm(childPath);
 assert.deepEqual(discoverReceiptIntentResources(root,runId,resources,owner),[]);
 await writeFile(ready,'{}');
 assert.throws(()=>discoverReceiptIntentResources(root,runId,resources,owner),/missing after watchdog start/i);
}));

test('a receipt output changed during usage inspection retains the lease',()=>fixture(async(root,_journal,resources)=>{
 await writeFile(join(root,shard),'initial');const retention=join(root,'var/jobs',runId,'retention.json'),lease=join(root,'var/qa-executor.lock.json');
 await writeFile(retention,JSON.stringify({schema:'curriculos/qa-run-v1',id:runId,kind:'receipt',purpose:'fixture',owner:'test',root,created_at:'2026-01-01',updated_at:'2026-01-01',process:owner,token_sha256:'c'.repeat(64),status:'interrupted',inputs:{},resources,reports:[],children:[]}));
 await writeFile(lease,JSON.stringify({run_id:runId,token_sha256:'c'.repeat(64)}));
 const executor=new QaExecutor({root,probes:{processIdentity:pid=>pid===owner.pid?null:processIdentity(pid),resourceUsage:rows=>{writeFileSync(join(root,shard),'replace');return noUse(rows);}}});
 assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'Keep receipt when its resources change during inspection'}),/resources changed/i);
 assert.ok(await readFile(lease));assert.equal(JSON.parse(await readFile(retention,'utf8')).status,'interrupted');
}));

test('an incomplete usage inventory blocks reconciliation',()=>fixture(async(root,_journal,resources)=>{
 await writeFile(join(root,shard),'partial');const retention=join(root,'var/jobs',runId,'retention.json'),lease=join(root,'var/qa-executor.lock.json');
 await writeFile(retention,JSON.stringify({schema:'curriculos/qa-run-v1',id:runId,kind:'receipt',purpose:'fixture',owner:'test',root,created_at:'2026-01-01',updated_at:'2026-01-01',process:owner,token_sha256:'c'.repeat(64),status:'interrupted',inputs:{},resources,reports:[],children:[]}));
 await writeFile(lease,JSON.stringify({run_id:runId,token_sha256:'c'.repeat(64)}));
 const executor=new QaExecutor({root,probes:{processIdentity:pid=>pid===owner.pid?null:processIdentity(pid),resourceUsage:()=>[]}});
 assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'An incomplete inventory cannot release this lease'}),/usage inspection is incomplete/i);
 assert.ok(await readFile(lease));assert.equal(await readFile(join(root,shard),'utf8'),'partial');
}));

test('a swapped receipt directory during usage inspection blocks release',()=>fixture(async(root,_journal,resources)=>{
 await writeFile(join(root,shard),'partial');const retention=join(root,'var/jobs',runId,'retention.json'),lease=join(root,'var/qa-executor.lock.json');
 await writeFile(retention,JSON.stringify({schema:'curriculos/qa-run-v1',id:runId,kind:'receipt',purpose:'fixture',owner:'test',root,created_at:'2026-01-01',updated_at:'2026-01-01',process:owner,token_sha256:'c'.repeat(64),status:'interrupted',inputs:{},resources,reports:[],children:[]}));
 await writeFile(lease,JSON.stringify({run_id:runId,token_sha256:'c'.repeat(64)}));
 const outside=join(root,'foreign');mkdirSync(outside);
 const executor=new QaExecutor({root,probes:{processIdentity:pid=>pid===owner.pid?null:processIdentity(pid),resourceUsage:rows=>{renameSync(join(root,dir),join(root,dir+'-displaced'));symlinkSync(outside,join(root,dir));return noUse(rows);}}});
 assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'A swapped directory must block receipt reconciliation'}),/untrusted resource type/i);
 assert.ok(await readFile(lease));assert.equal(await readFile(join(root,dir+'-displaced/items-0001.jsonl.gz'),'utf8'),'partial');
}));

test('an open receipt output blocks release and preserves the evidence',()=>fixture(async(root,_journal,resources)=>{
 await writeFile(join(root,shard),'partial');const retention=join(root,'var/jobs',runId,'retention.json'),lease=join(root,'var/qa-executor.lock.json');
 await writeFile(retention,JSON.stringify({schema:'curriculos/qa-run-v1',id:runId,kind:'receipt',purpose:'fixture',owner:'test',root,created_at:'2026-01-01',updated_at:'2026-01-01',process:owner,token_sha256:'c'.repeat(64),status:'interrupted',inputs:{},resources,reports:[],children:[]}));
 await writeFile(lease,JSON.stringify({run_id:runId,token_sha256:'c'.repeat(64)}));
 const executor=new QaExecutor({root,probes:{processIdentity:pid=>pid===owner.pid?null:processIdentity(pid),resourceUsage:rows=>noUse(rows).map(use=>use.resource_id==='receipt-intent:'+shard?{...use,open_paths:[join(root,shard)]}:use)}});
 assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'Retain while the receipt is still in use'}),/resource is open/i);
 assert.ok(await readFile(lease));assert.equal(await readFile(join(root,shard),'utf8'),'partial');
}));

test('a receipt-specific mount or ancestral bind blocks release, while the workspace volume is not mistaken for one',()=>fixture(async(root,_journal,resources)=>{
 await writeFile(join(root,shard),'partial');const retention=join(root,'var/jobs',runId,'retention.json'),lease=join(root,'var/qa-executor.lock.json');
 await writeFile(retention,JSON.stringify({schema:'curriculos/qa-run-v1',id:runId,kind:'receipt',purpose:'fixture',owner:'test',root,created_at:'2026-01-01',updated_at:'2026-01-01',process:owner,token_sha256:'c'.repeat(64),status:'interrupted',inputs:{},resources,reports:[],children:[]}));
 await writeFile(lease,JSON.stringify({run_id:runId,token_sha256:'c'.repeat(64)}));
 const path=join(root,dir),use={resource_id:'receipt-intent:'+dir,path,open_paths:[] as string[],filesystem_mounts:[] as string[],bind_mounts:[] as {container_id:string;source:string;destination:string}[],volume_references:[] as {container_id:string;name:string}[]};
 const executor=new QaExecutor({root,probes:{processIdentity:pid=>pid===owner.pid?null:processIdentity(pid),resourceUsage:rows=>noUse(rows).map(row=>row.resource_id===use.resource_id?use:row)}});
 use.filesystem_mounts=[`device on ${path} (rw)`];assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'Receipt mount remains in active use'}),/open or mounted/i);assert.ok(await readFile(lease));
 use.filesystem_mounts=[];use.bind_mounts=[{container_id:'fixture',source:root,destination:'/data'}];assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'A container bind still exposes the receipt'}),/open or mounted/i);assert.ok(await readFile(lease));
 use.bind_mounts=[];use.filesystem_mounts=['device on / (rw)'];executor.reconcile({runId,decision:'retain',reason:'The regular workspace volume is not a receipt mount'});
 await assert.rejects(()=>readFile(lease));assert.equal(await readFile(join(root,shard),'utf8'),'partial');
}));

test('unplanned files, changed plans and wrong child identity fail closed',()=>fixture(async(root,journal,resources)=>{
 await writeFile(join(root,dir,'items-0002.jsonl.gz'),'foreign');
 assert.throws(()=>discoverReceiptIntentResources(root,runId,resources,owner),/unplanned bundle entries/i);
 await rm(join(root,dir,'items-0002.jsonl.gz'));
 const intent=JSON.parse(await readFile(journal,'utf8'));intent.plan_json=intent.plan_json.replace('items-0001','items-0002');
 await writeFile(journal,JSON.stringify(intent));
 assert.throws(()=>discoverReceiptIntentResources(root,runId,resources,owner),/invalid receipt intent/i);
 intent.plan_sha256=createHash('sha256').update(intent.plan_json).digest('hex');await writeFile(journal,JSON.stringify(intent));
 assert.throws(()=>discoverReceiptIntentResources(root,runId,resources,owner),/shard paths|plan paths/i);
 intent.plan_json=intent.plan_json.replace('items-0002','items-0001');intent.plan_sha256=createHash('sha256').update(intent.plan_json).digest('hex');intent.owner_pid=99;await writeFile(journal,JSON.stringify(intent));
 assert.throws(()=>discoverReceiptIntentResources(root,runId,resources,owner),/watchdog child identity/i);
}));

test('a real executor/watchdog crash can be reconciled without removing its receipt resources',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'receipt-real-crash-')));
 try{
  await mkdir(join(root,'data/bundles'),{recursive:true});await mkdir(join(root,'data/schema'),{recursive:true});
  await copyFile(fileURLToPath(new URL('../data/schema/1.1.0.json',import.meta.url)),join(root,'data/schema/1.1.0.json'));
  const worker=fileURLToPath(new URL('./fixtures/receipt-crash-owner.ts',import.meta.url));
  const childProcess=spawnSync(process.execPath,['--import','tsx',worker,root],{encoding:'utf8',timeout:30000});assert.equal(childProcess.status,0,childProcess.stderr);
  const run=(await readdir(join(root,'var/jobs'))).find(value=>value.startsWith('qa-receipt-reconcile-fixture-'));assert.ok(run);
  const ledgerPath=join(root,'var/jobs',run,'retention.json'),journal=JSON.parse(await readFile(join(root,'var/jobs',run,'receipt-intent.json'),'utf8'));
  const qa=new QaExecutor({root,probes:{resourceUsage:noUse}});
  qa.reconcile({runId:run,decision:'retain',reason:'Preserve the interrupted synthetic receipt and its intent'});
  const ledger=JSON.parse(await readFile(ledgerPath,'utf8'));
  assert.equal(ledger.status,'retained');assert.equal(ledger.resources.filter((row:QaResource)=>row.kind==='receipt-intent-output').length,journal.paths.length+2);
  assert.ok(ledger.resources.some((row:QaResource)=>row.kind==='receipt-intent-output'&&row.path===join(root,journal.template_path)));
  assert.ok((await readdir(join(root,'data/bundles'))).includes(journal.publication));
 }finally{await rm(root,{recursive:true,force:true});}
});

test('a child-root watchdog crash is reconciled under the parent lease without deleting evidence',async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'receipt-child-crash-')));
 try{
  await mkdir(join(root,'data/bundles'),{recursive:true});await mkdir(join(root,'data/schema'),{recursive:true});
  const worker=fileURLToPath(new URL('./fixtures/receipt-child-crash-owner.ts',import.meta.url));
  const childProcess=spawnSync(process.execPath,['--import','tsx',worker,root],{encoding:'utf8',timeout:30000});assert.equal(childProcess.status,0,childProcess.stderr);
  const run=(await readdir(join(root,'var/jobs'))).find(value=>value.startsWith('qa-receipt-child-reconcile-fixture-'));assert.ok(run);
  const ledgerPath=join(root,'var/jobs',run,'retention.json'),intent=JSON.parse(await readFile(join(root,'var/jobs',run,'receipt-intent.json'),'utf8'));
  assert.equal(intent.schema,'curriculos/receipt-intent-v4');
  const qa=new QaExecutor({root,probes:{resourceUsage:noUse}});
  qa.reconcile({runId:run,decision:'retain',reason:'Preserve the interrupted child receipt and its parent-owned intent'});
  const ledger=JSON.parse(await readFile(ledgerPath,'utf8'));
  assert.equal(ledger.status,'retained');
  const receiptDirectory=join(root,'var/jobs',run,'receipt-workspace',intent.directory);
  assert.ok(ledger.resources.some((r:QaResource)=>r.kind==='receipt-intent-output'&&r.path===receiptDirectory));
  assert.ok((await readdir(join(root,'var/jobs',run,'receipt-workspace','data/bundles'))).includes(intent.publication));
  assert.ok(!(await readdir(join(root,'data/bundles'))).includes(intent.publication));
 }finally{await rm(root,{recursive:true,force:true});}
});

test('materialized input usage must be complete and quiescent before reconciliation',()=>fixture(async(root,_journal,resources)=>{
 const input=join(root,'var/jobs',runId,'receipt-workspace','source','input.json');
 await mkdir(join(root,'var/jobs',runId,'receipt-workspace','source'),{recursive:true});await writeFile(input,'partial');
 const workspace=join(root,'var/jobs',runId,'receipt-workspace'),identity=lstatSync(workspace,{bigint:true});
 resources.push({kind:'receipt-workspace',id:'receipt-workspace',path:workspace,owned:true,disposition:'retain',status:'created',metadata:{device:String(identity.dev),inode:String(identity.ino)}});
 resources.push({kind:'reviewed-input-file',id:'reviewed-input-file-0',path:input,owned:true,disposition:'retain',status:'created'});
 const retention=join(root,'var/jobs',runId,'retention.json'),lease=join(root,'var/qa-executor.lock.json');
 await writeFile(retention,JSON.stringify({schema:'curriculos/qa-run-v1',id:runId,kind:'receipt',purpose:'fixture',owner:'test',root,created_at:'2026-01-01',updated_at:'2026-01-01',process:owner,token_sha256:'c'.repeat(64),status:'interrupted',inputs:{},resources,reports:[],children:[]}));
 await writeFile(lease,JSON.stringify({run_id:runId,token_sha256:'c'.repeat(64)}));
 let mode='missing';
 const executor=new QaExecutor({root,probes:{processIdentity:pid=>pid===owner.pid?null:processIdentity(pid),resourceUsage:rows=>noUse(rows).flatMap(use=>{
  if(use.resource_id!=='reviewed-input-file-0')return [use];
  if(mode==='missing')return [];
  if(mode==='open')return [{...use,open_paths:[input]}];
  if(mode==='mount')return [{...use,filesystem_mounts:[`device on ${input} (rw)`]}];
  if(mode==='bind')return [{...use,bind_mounts:[{container_id:'fixture',source:root,destination:'/data'}]}];
  if(mode==='change'){writeFileSync(input,'altered');return [use];}
  return [{...use,filesystem_mounts:['device on / (rw)']}];
 })}});
 renameSync(workspace,workspace+'-original');mkdirSync(workspace);
 assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'A substituted workspace cannot be reconciled'}),/workspace identity differs/i);
 rmdirSync(workspace);renameSync(workspace+'-original',workspace);
 renameSync(input,input+'-original');mkdirSync(input);
 assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'A file changed to a directory cannot be reconciled'}),/input must remain a file/i);
 rmdirSync(input);renameSync(input+'-original',input);
 const planned=JSON.parse(await readFile(retention,'utf8'));planned.resources.find((r:QaResource)=>r.id==='reviewed-input-file-0').status='planned';await writeFile(retention,JSON.stringify(planned));
 assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'An unproven planned input needs adjudication'}),/planned materialized resource exists/i);
 planned.resources.find((r:QaResource)=>r.id==='reviewed-input-file-0').status='created';await writeFile(retention,JSON.stringify(planned));
 for(const value of ['missing','open','mount','bind']){
  mode=value;assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'Review materialized input before releasing the lease'}),/usage inspection is incomplete|open or mounted/i);
  assert.ok(await readFile(lease));assert.equal(await readFile(input,'utf8'),'partial');
 }
 mode='change';assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'Do not release a changed materialized input'}),/inputs changed during usage/i);
 assert.ok(await readFile(lease));await writeFile(input,'partial');
 mode='clear';executor.reconcile({runId,decision:'retain',reason:'Preserve quiescent materialized input for review'});
 await assert.rejects(()=>readFile(lease));assert.equal(await readFile(input,'utf8'),'partial');
},true));
