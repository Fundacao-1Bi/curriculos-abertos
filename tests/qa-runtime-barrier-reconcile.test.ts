import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,readFile,readdir,realpath,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {QaExecutor} from '../scripts/qa-executor';

const fixture=fileURLToPath(new URL('./fixtures/qa-executor-process.ts',import.meta.url));

for(const mode of ['hold-barrier','hold-planned-barrier','hold-fixture-container','hold-fixture-planned-container'])test(`SIGKILL with ${mode} blocks generic reconciliation`,async()=>{
 const root=await realpath(await mkdtemp(join(tmpdir(),'qa-runtime-barrier-fixture-')));
 let success=false;
 try{
  const child=spawn(process.execPath,['--import','tsx',fixture,root,mode],{stdio:['ignore','pipe','pipe']});
  let stderr='';child.stderr.on('data',(value:Buffer)=>{stderr+=value.toString();});
  const acquired=new Promise<void>((resolve,reject)=>{let buffer='';child.stdout.on('data',(value:Buffer)=>{buffer+=value.toString();if(buffer.includes('"event":"acquired"'))resolve();});child.once('error',reject);child.once('close',()=>reject(Error('Fixture exited before acquisition: '+stderr)));});
  const closed=new Promise<void>((resolve,reject)=>{child.once('error',reject);child.once('close',()=>resolve());});
  await acquired;child.kill('SIGKILL');await closed;
  const runIds=await readdir(join(root,'var/jobs'));assert.equal(runIds.length,1);
  const runId=runIds[0],ledgerPath=join(root,'var/jobs',runId,'retention.json');
  // A prior absence observation is not a release proof: it can be stale by
  // the time a separate reconciliation is requested. Keep the pending barrier
  // and fixture checks independent even when such a report exists.
  const ledger=JSON.parse(await readFile(ledgerPath,'utf8')) as {reports:string[]};
  ledger.reports.push('retained-barrier-observation.json');
  await writeFile(join(root,'var/jobs',runId,'retained-barrier-observation.json'),JSON.stringify({classification:'absent',target_run_id:runId,reconciled:false,resources_preserved:true})+'\n',{mode:0o600,flag:'wx'});
  await writeFile(ledgerPath,JSON.stringify(ledger)+'\n',{mode:0o600});
  const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:100*1024**3,projects:[]}),resourceUsage:()=>[]}});
  assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'Preserve test evidence after barrier crash'}),/quiescence release is unproven|fixture resources require explicit adjudication/);
  // The current observer uses a narrower name that describes only matching
  // signals. Its presence must not be mistaken for permission to reconcile.
  await writeFile(join(root,'var/jobs',runId,'retained-barrier-observation.json'),JSON.stringify({classification:'no-matching-objects',target_run_id:runId,reconciled:false,resources_preserved:true})+'\n',{mode:0o600});
  assert.throws(()=>executor.reconcile({runId,decision:'retain',reason:'Preserve test evidence after barrier crash'}),/quiescence release is unproven|fixture resources require explicit adjudication/);
  const record=JSON.parse(await readFile(ledgerPath,'utf8')) as {resources:{kind:string;status:string}[]};
  if(mode.startsWith('hold-fixture'))assert.equal(record.resources.find(r=>r.kind==='container'&&r.status!=='retained')?.status,mode==='hold-fixture-container'?'created':'planned');
  else assert.equal(record.resources.find(r=>r.kind==='qa-runtime-quiescence')?.status,mode==='hold-barrier'?'created':'planned');
  assert.ok((await readFile(join(root,'var/qa-executor.lock.json'),'utf8')).includes(runId));success=true;
 }finally{
  await writeFile(join(root,'fixture-retention.json'),JSON.stringify({owner:'automated QA test',purpose:mode,passed:success,decision:'retain',review:'Before any cleanup; barrier is a synthetic ledger record'})+'\n',{mode:0o600,flag:'wx'});
  console.error('Fixture mantida para revisão: '+root);
 }
});
