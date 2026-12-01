import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdtempSync,mkdirSync,symlinkSync,lstatSync,writeFileSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';

test('admission and list reject non-regular workspace locks without following or blocking',()=>{
 const root=mkdtempSync(join(tmpdir(),'qa-lock-boundary-'));
 const retention=join(root,'retention.json');
 const digest=(path:string)=>createHash('sha256').update(readFileSync(path)).digest('hex');
 const record={owner:`pid:${process.pid}`,purpose:'Synthetic workspace lock boundary test; no database or Docker',status:'planned',
  inputs:{executor_sha256:digest(resolve('scripts/qa-executor.ts')),test_sha256:digest(resolve('tests/qa-workspace-lock-boundary.test.ts'))},
  resources:['dangling','symlink','fifo'].map(name=>join(root,name)),retention:'Preserve for review; no automatic removal'};
 const save=()=>writeFileSync(retention,JSON.stringify(record,null,2)+'\n');save();
 try{
  const script=`import {QaExecutor} from ${JSON.stringify(resolve('scripts/qa-executor.ts'))};
   const qa=new QaExecutor({root:process.argv[1],probes:{inventory:()=>({}),snapshot:()=>({host_free_bytes:1e12,projects:[]})}});
   try { if(process.argv[2]==='list') qa.list(); else await qa.run({kind:'unit',purpose:'test',requiresDocker:false},()=>{throw Error('body executed')}); process.exitCode=2; }
   catch(e) { if(String(e).includes('body executed')) process.exitCode=3; else console.log('rejected'); }`;
  const check=(workspace:string)=>{for(const action of ['run','list']){
   const result=spawnSync(process.execPath,['--import','tsx','--input-type=module','-e',script,workspace,action],{encoding:'utf8',timeout:5000});
   assert.equal(result.error,undefined,`${action}: ${result.error}`);assert.equal(result.status,0,result.stderr);assert.match(result.stdout,/rejected/);
  }};
  for(const name of ['dangling','symlink','fifo']){
   const workspace=join(root,name),lock=join(workspace,'var/qa-executor.lock.json'),target=join(workspace,'target');
   mkdirSync(join(workspace,'var/jobs'),{recursive:true});
   if(name==='fifo'){const fifo=spawnSync('mkfifo',[lock],{encoding:'utf8'});assert.equal(fifo.status,0,fifo.stderr);}
   else {if(name==='symlink')writeFileSync(target,'sentinel');symlinkSync(target,lock);}
   check(workspace);
   if(name==='fifo')assert.ok(lstatSync(lock).isFIFO());
   else {assert.ok(lstatSync(lock).isSymbolicLink());if(name==='symlink')assert.equal(readFileSync(target,'utf8'),'sentinel');}
  }
  record.status='passed';save();
 }catch(error){record.status='failed';save();throw error;}
});
