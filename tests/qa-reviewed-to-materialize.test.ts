import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {closeSync,mkdtempSync,mkdirSync,readFileSync,realpathSync,statfsSync,symlinkSync,writeFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {QaExecutor} from '../scripts/qa-executor';
import {createReceiptWorkspace} from '../scripts/qa-source-receipt';
import {copyCheckpointDue,materializeReviewedInputs,openReviewedRegularFile,readReviewedControl} from '../scripts/qa-reviewed-to-materialize';
const digest=(s:string)=>createHash('sha256').update(s).digest('hex');
const gib=1024**3;

test('reviewed input open does not block on FIFO or follow a symlink',()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'reviewed-input-open-fixture-')));
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-to-materialize.test.ts',purpose:'Synthetic file type checks',root,decision:'retain',review:'Review before disposal'}));
 const file=join(root,'input');writeFileSync(file,'alpha');const opened=openReviewedRegularFile(file,5);closeSync(opened.fd);
 assert.equal(readReviewedControl(file,digest('alpha')).toString(),'alpha');assert.throws(()=>readReviewedControl(file,digest('other')),/hash mismatch/);
 assert.throws(()=>openReviewedRegularFile(file,4),/size mismatch/);
 const link=join(root,'link');symlinkSync(file,link);assert.throws(()=>openReviewedRegularFile(link));
 const fifo=join(root,'fifo');execFileSync('mkfifo',[fifo]);assert.throws(()=>openReviewedRegularFile(fifo),/regular file/);
 console.error(`Fixture de abertura mantida para revisão: ${root}`);
});

test('short reads crossing the copy boundary trigger the capacity checkpoint',()=>{
 const boundary=16*1024*1024;
 assert.equal(copyCheckpointDue(boundary-13,boundary),false);
 assert.equal(copyCheckpointDue(boundary+7,boundary),true);
});

test('materialization registers every input before copy and retains exact bytes under the parent lease',async()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'reviewed-materialize-fixture-')));
 mkdirSync(join(root,'source'));writeFileSync(join(root,'source/a.json'),'alpha');writeFileSync(join(root,'source/b.json'),'beta');
 const free=()=>{const d=statfsSync(root);return Number(d.bavail)*Number(d.bsize)};
 const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
 let run='';
 try{
  await executor.run({kind:'reviewed-materialize-fixture',purpose:'Synthetic retained materialization test',requiresDocker:false},async qa=>{
   run=qa.directory;qa.reserve({required_free_bytes:24*gib,reserve_bytes:20*gib});
   const child=createReceiptWorkspace(qa).path;
   assert.throws(()=>materializeReviewedInputs(qa,child,[{path:'../escape',sha256:digest('x'),bytes:1}],4*gib),/Invalid input path/);
   assert.equal(qa.record.resources.filter(x=>x.kind.startsWith('reviewed-input-')).length,0);
   const files=[{path:'source/a.json',sha256:digest('alpha'),bytes:5},{path:'source/b.json',sha256:digest('beta'),bytes:4}];
   const copied=materializeReviewedInputs(qa,child,files,4*gib);
   assert.equal(copied.files,2);assert.equal(copied.bytes,9);
   assert.equal(qa.record.inputs.reviewed_to_materialization_bytes,9);
   assert.equal(qa.record.inputs.reviewed_ms_materialization_bytes,undefined);
   assert.equal(readFileSync(join(child,'source/a.json'),'utf8'),'alpha');
   const rows=qa.record.resources.filter(x=>x.kind==='reviewed-input-file');
   assert.equal(rows.length,2);assert.ok(rows.every(x=>x.status==='retained'&&x.owned&&x.disposition==='retain'));
  });
  const ledger=JSON.parse(readFileSync(join(run,'retention.json'),'utf8'));assert.equal(ledger.status,'passed');
 }finally{
  writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-to-materialize.test.ts',purpose:'Synthetic materialization fixture',root,run,decision:'retain',review:'review ledger and resources before any cleanup'}));
  console.error(`Fixture mantida para revisão: ${root}`);
 }
});

for(const namespace of ['reviewed_ms','reviewed_pe'] as const) test(`${namespace} materialization records its own ledger namespace`,async()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),`${namespace}-materialize-fixture-`)));let run='';
 mkdirSync(join(root,'source'));writeFileSync(join(root,'source/a'),'alpha');
 const free=()=>{const d=statfsSync(root);return Number(d.bavail)*Number(d.bsize)};
 const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
 try{
  await executor.run({kind:'reviewed-ms-materialize-fixture',purpose:'Synthetic MS materialization test',requiresDocker:false},async qa=>{
   run=qa.directory;qa.reserve({required_free_bytes:24*gib,reserve_bytes:20*gib});
   const child=createReceiptWorkspace(qa).path;
   materializeReviewedInputs(qa,child,[{path:'source/a',sha256:digest('alpha'),bytes:5}],4*gib,namespace);
   assert.equal(qa.record.inputs[`${namespace}_materialization_bytes`],5);
   assert.equal(qa.record.inputs.reviewed_to_materialization_bytes,undefined);
  });
 }finally{
  writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-to-materialize.test.ts',purpose:`Synthetic ${namespace} materialization fixture`,root,run,decision:'retain',review:'review ledger and resources before cleanup'}));
  console.error(`Fixture ${namespace} mantida para revisão: ${root}`);
 }
});

test('invalid untrusted paths and mismatched child are refused before copying',()=>{
 const fake={executor:{root:'/tmp'},directory:'/tmp/run',record:{resources:[],budget:{required_free_bytes:24*gib,reserve_bytes:20*gib}}};
 assert.throws(()=>materializeReviewedInputs(fake as never,'/tmp/elsewhere',[{path:'../escape',sha256:digest('x'),bytes:1}],4*gib));
});

test('failed copy keeps planned and partial resources and blocks a subsequent run',async()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'reviewed-materialize-failure-')));
 mkdirSync(join(root,'source'));writeFileSync(join(root,'source/a'),'unchanged');writeFileSync(join(root,'source/b'),'second');
 const free=()=>{const d=statfsSync(root);return Number(d.bavail)*Number(d.bsize)};
 const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
 let run='';
 try{
  await assert.rejects(executor.run({kind:'reviewed-materialize-fixture',purpose:'Synthetic failed materialization test',requiresDocker:false},async qa=>{
   run=qa.directory;qa.reserve({required_free_bytes:24*gib,reserve_bytes:20*gib});
   const child=createReceiptWorkspace(qa).path;
   materializeReviewedInputs(qa,child,[{path:'source/a',sha256:digest('other'),bytes:9},{path:'source/b',sha256:digest('second'),bytes:6}],4*gib);
  }),/Input changed during copy/);
  const ledger=JSON.parse(readFileSync(join(run,'retention.json'),'utf8'));
  assert.equal(ledger.status,'failed');
  const files=ledger.resources.filter((r:{kind:string})=>r.kind==='reviewed-input-file');
  assert.equal(files.length,2);assert.deepEqual(files.map((r:{status:string})=>r.status),['created','planned']);
  assert.equal(readFileSync(join(run,'receipt-workspace/source/a'),'utf8'),'unchanged');
  await assert.rejects(executor.run({kind:'reviewed-materialize-fixture',purpose:'blocked continuation',requiresDocker:false},()=>{}),/Unreconciled QA runs/);
 }finally{
  writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-to-materialize.test.ts',purpose:'Synthetic failed materialization fixture',root,run,decision:'retain',review:'reconcile failed run and review before cleanup'}));
  console.error(`Fixture de falha mantida para revisão: ${root}`);
 }
});
