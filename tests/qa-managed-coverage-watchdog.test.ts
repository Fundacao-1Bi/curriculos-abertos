import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtempSync,mkdirSync,readFileSync,readdirSync,realpathSync,writeFileSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';

const fixture=resolve('tests/fixtures/qa-managed-coverage-process.ts');
const python=resolve('var/venv-pipeline/bin/python');
const delay=(milliseconds:number)=>new Promise(resolve=>setTimeout(resolve,milliseconds));

test('managed coverage watchdog contains the checker when its executor dies',async()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'qa-managed-coverage-watchdog-')));
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-managed-coverage-watchdog.test',purpose:'Synthetic coverage checker owner-death test',decision:'retain',review:'Review before cleanup'})+'\n',{flag:'wx'});
 mkdirSync(join(root,'pipeline'));
 writeFileSync(join(root,'pipeline/release_check.py'),'from pathlib import Path\nimport time\nPath("coverage-child-started").write_text("started")\ntime.sleep(30)\n',{flag:'wx'});
 const child=spawn(process.execPath,['--import','tsx',fixture,root,python],{cwd:process.cwd(),stdio:['ignore','ignore','pipe']});let stderr='';child.stderr.on('data',value=>{stderr+=value.toString();});
 const closed=new Promise<void>(resolve=>child.once('close',()=>resolve()));
 try{
  const deadline=Date.now()+15000;while(!existsSync(join(root,'coverage-child-started'))&&Date.now()<deadline){if(child.exitCode!==null)throw Error('Fixture exited before starting checker: '+stderr);await delay(50);}
  assert.ok(existsSync(join(root,'coverage-child-started')),'Checker did not start');
  child.kill('SIGKILL');await closed;
  const jobs=join(root,'var/jobs');let proof:Record<string,unknown>|undefined;
  const deadline2=Date.now()+15000;
  while(Date.now()<deadline2&&!proof){for(const id of readdirSync(jobs)){const dir=join(jobs,id);for(const name of readdirSync(dir)){if(name.startsWith('command-')&&name.endsWith('.result.json'))proof=JSON.parse(readFileSync(join(dir,name),'utf8'));}}if(!proof)await delay(100);}
  assert.ok(proof,'Watchdog did not write its termination proof');
  assert.equal(proof.reason,'parent_identity_mismatch');assert.equal(proof.exit_code,124);
  const stopped=proof.owned_process_group_stop as {requested?:boolean;stopped?:boolean};assert.equal(stopped.requested,true);assert.equal(stopped.stopped,true);
  assert.ok(existsSync(join(root,'var/qa-executor.lock.json')),'Interrupted lease must remain for review');
 }finally{
  if(child.exitCode===null&&child.signalCode===null){child.kill('SIGKILL');await closed;}
  console.log('Fixture mantida para revisão:',root);
 }
});
