import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {lstatSync,mkdtempSync,mkdirSync,readFileSync,realpathSync,renameSync,symlinkSync,unlinkSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import type {QaRun} from '../scripts/qa-executor';
import {reviewedReceiptStagePlan,stageReviewedReceipt} from '../scripts/qa-reviewed-receipt-stage';

const hash=(bytes:Buffer|string)=>createHash('sha256').update(bytes).digest('hex');
function fixture(){
 const root=realpathSync(mkdtempSync(join(tmpdir(),'reviewed-receipt-stage-fixture-'))),runId='qa-reviewed-to-abcdef',workspace=join(root,'var/jobs',runId,'receipt-workspace');
 const bundles=join(workspace,'data/bundles'),publication='ca-'+'a'.repeat(20),base='ca-update-base',baseSha='b'.repeat(64);
 const target=join(root,'var/jobs/qa-sp-acceptance/acceptance-bundles');mkdirSync(join(bundles,publication),{recursive:true});mkdirSync(target,{recursive:true});
 const part=Buffer.from('synthetic compressed shard'),partHash=hash(part),partPath=`${publication}/items-0001.jsonl.gz`;
 writeFileSync(join(bundles,partPath),part);writeFileSync(join(bundles,partPath+'.sha256'),partHash+'\n');
 const manifest=JSON.stringify({id:publication,format:'curriculos-abertos/sharded-v1',publication_kind:'source_update_receipt',
  base_publication:base,base_publication_sha256:baseSha,base_artifact_sha256:baseSha,target_source_ids:['to-dct-ei'],
  parts:[{path:`data/bundles/${partPath}`,sha256:partHash,bytes:part.length}]});
 const manifestHash=hash(manifest);writeFileSync(join(bundles,`${publication}.manifest.json`),manifest);writeFileSync(join(bundles,`${publication}.manifest.json.sha256`),manifestHash+'\n');
 const sourceStat=lstatSync(workspace,{bigint:true}),sourceManifest=join(bundles,`${publication}.manifest.json`);
 writeFileSync(join(root,'var/jobs',runId,'retention.json'),JSON.stringify({id:runId,root,status:'passed',resources:[
  {kind:'receipt-workspace',path:workspace,owned:true,status:'created',disposition:'retain',metadata:{device:String(sourceStat.dev),inode:String(sourceStat.ino)}},
  {kind:'receipt-intent-output',path:sourceManifest,status:'retained',metadata:{observed_sha256:manifestHash}},
 ]}));
 const project='curriculos-abertos-clean-fixture',registered:string[]=[],events:string[]=[],fingerprint='f'.repeat(64);
 const qa={executor:{root,probes:{snapshot:()=>({host_free_bytes:1024**3,docker_free_bytes:1024**3}),sourceFingerprint:()=>fingerprint,
  runtimeFingerprint:()=>({source_tree_sha256:fingerprint,image_id:'sha256:fixture'}),containers:()=>[
   {Id:'app',State:{Running:true},Config:{Labels:{'com.docker.compose.project':project,'com.docker.compose.service':'app'}},Mounts:[]},
   {Id:'worker',State:{Running:true},Config:{Labels:{'com.docker.compose.project':project,'com.docker.compose.service':'worker'}},Mounts:[{Type:'bind',Source:target,Destination:'/app/data/bundles',RW:true}]},
  ]}},
  record:{budget:{required_free_bytes:1024**2,reserve_bytes:512},baseline:{host_free_bytes:1024**3,docker_free_bytes:1024**3},inputs:{project,database:'curriculos_qa',runtime_source_tree_sha256:fingerprint,runtime_image_id:'sha256:fixture',reviewed_receipt_sha256:manifestHash,reviewed_receipt_base_sha256:baseSha}},
  registerResource:(row:{id:string})=>{registered.push(row.id);events.push('register');return row.id;},setInputs:()=>events.push('inputs'),checkpoint:()=>events.push('checkpoint'),markResource:()=>events.push('mark'),
  commandSync:(_executable:string,args:string[])=>JSON.stringify({verified:JSON.parse(args.at(-1)!).length}),
 } as unknown as QaRun;
 const options={publication,receiptSha256:manifestHash,basePublication:base,baseSha256:baseSha,targetSource:'to-dct-ei'};
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-receipt-stage.test.ts',purpose:'Synthetic staging test',decision:'retain',review:'Review before cleanup'}));
 return {root,workspace,bundles,target,publication,partPath,qa,options,registered,events};
}

test('stage binds hashes and registers every output before exclusive copy',()=>{
 const f=fixture(),plan=reviewedReceiptStagePlan(f.workspace,f.options);
 assert.equal(plan.files.length,4);assert.ok(plan.files.at(-2)?.name.endsWith('.manifest.json'));
 const result=stageReviewedReceipt(f.qa,f.target,f.workspace,f.options);
 assert.equal(result.sha256,f.options.receiptSha256);assert.equal(f.registered.length,5);
 assert.equal(f.events.filter(event=>event==='register').length,5);
 assert.ok(f.events.lastIndexOf('register')<f.events.indexOf('mark'),'Every output must be registered before the first creation');
 assert.equal(readFileSync(join(f.target,f.partPath),'utf8'),'synthetic compressed shard');
 assert.throws(()=>stageReviewedReceipt(f.qa,f.target,f.workspace,f.options),/already exists/);
});

test('stage plan refuses changed shards and mismatched base',()=>{
 const f=fixture();assert.throws(()=>reviewedReceiptStagePlan(f.workspace,{...f.options,baseSha256:'c'.repeat(64)}));
 writeFileSync(join(f.bundles,f.partPath),'changed');
 assert.throws(()=>reviewedReceiptStagePlan(f.workspace,f.options),/changed/);
});

test('stage refuses an unverified QA or nonmatching bind before creating files',()=>{
 const f=fixture();
 (f.qa.record.inputs as Record<string,unknown>).database='other';
 assert.throws(()=>stageReviewedReceipt(f.qa,f.target,f.workspace,f.options),/not verified/);
 assert.equal(f.registered.length,0);
});

test('stage rechecks pinned source, remaining budget and live runtime',()=>{
 const changed=fixture();reviewedReceiptStagePlan(changed.workspace,changed.options);
 writeFileSync(join(changed.bundles,changed.partPath),'changed');
 assert.throws(()=>stageReviewedReceipt(changed.qa,changed.target,changed.workspace,changed.options),/changed/);
 const low=fixture();low.qa.record.budget!.required_free_bytes=513;
 assert.throws(()=>stageReviewedReceipt(low.qa,low.target,low.workspace,low.options),/capacity/);
 const drift=fixture();(drift.qa.record.inputs as Record<string,unknown>).runtime_source_tree_sha256='0'.repeat(64);
 assert.throws(()=>stageReviewedReceipt(drift.qa,drift.target,drift.workspace,drift.options),/fingerprint changed/);
});

test('stage refuses symlinked inputs and replaced source workspace',()=>{
 const linked=fixture(),shard=join(linked.bundles,linked.partPath),copy=join(linked.root,'shard-copy');
 writeFileSync(copy,readFileSync(shard));unlinkSync(shard);symlinkSync(copy,shard);
 assert.throws(()=>stageReviewedReceipt(linked.qa,linked.target,linked.workspace,linked.options),/canonical/);
 const replaced=fixture();renameSync(replaced.workspace,replaced.workspace+'-original');mkdirSync(replaced.workspace);
 assert.throws(()=>stageReviewedReceipt(replaced.qa,replaced.target,replaced.workspace,replaced.options),/identity mismatch/);
 assert.equal(replaced.registered.length,0);
});

test('stage refuses wrong or read-only bind and partial destination collision',()=>{
 for(const mode of ['wrong','read-only'] as const){
  const f=fixture(),original=f.qa.executor.probes.containers;
  f.qa.executor.probes.containers=()=>{const rows=original();const worker=rows.find(row=>row.Id==='worker')!;
   worker.Mounts[0].Source=mode==='wrong'?f.root:f.target;worker.Mounts[0].RW=mode!=='read-only';return rows;};
  assert.throws(()=>stageReviewedReceipt(f.qa,f.target,f.workspace,f.options),/bind/);assert.equal(f.registered.length,0);
 }
 const collision=fixture();mkdirSync(join(collision.target,collision.publication));
 writeFileSync(join(collision.target,collision.partPath),'partial');
 assert.throws(()=>stageReviewedReceipt(collision.qa,collision.target,collision.workspace,collision.options),/already exists/);
 assert.equal(collision.registered.length,0);
});

test('stage fails if the QA worker cannot read the complete staged receipt',()=>{
 const f=fixture();f.qa.commandSync=()=>JSON.stringify({verified:0});
 assert.throws(()=>stageReviewedReceipt(f.qa,f.target,f.workspace,f.options),/could not read/);
 // The registered files stay in the fixture for retention/reconciliation.
 assert.ok(f.registered.length>0);assert.equal(readFileSync(join(f.target,f.partPath),'utf8'),'synthetic compressed shard');
});
