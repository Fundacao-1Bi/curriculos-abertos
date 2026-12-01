import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,realpathSync,statfsSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {QaExecutor} from '../scripts/qa-executor';

test('independent watchdog command receives only its isolated environment',async()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'qa-isolated-env-')));
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa environment isolation unit test',purpose:'Watchdog environment isolation',status:'retained for review',decision:'retain',review:'Review before later cleanup',fixture_path:root})+'\n',{flag:'wx',mode:0o600});
 const snapshot=()=>{const d=statfsSync(root);return {host_free_bytes:d.bavail*d.bsize,projects:[]};};
 const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot}});
 const keys=['NODE_OPTIONS','NODE_PATH','NODE_PG_FORCE_NATIVE','PYTHONPATH'];const prior=keys.map(k=>process.env[k]);
 try{
  for(const k of keys)process.env[k]='injected';
  await executor.run({kind:'unit',purpose:'test isolated environment',requiresDocker:false},async qa=>{
   qa.reserve({required_free_bytes:1024**3,reserve_bytes:1024**2});
   const output=qa.commandSync(process.execPath,['-e','process.stdout.write(JSON.stringify([process.env.NODE_OPTIONS,process.env.NODE_PATH,process.env.NODE_PG_FORCE_NATIVE,process.env.PYTHONPATH,process.env.SAFE_MARKER]))'],{isolatedEnvironment:true,env:{PATH:'/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin',SAFE_MARKER:'present'},timeout:5000});
   assert.deepEqual(JSON.parse(String(output)),[null,null,null,null,'present']);
  });
 }finally{keys.forEach((k,i)=>{if(prior[i]===undefined)delete process.env[k];else process.env[k]=prior[i];});}
});
