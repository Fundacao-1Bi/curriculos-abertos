/** Synthetic receipt crash under the real QA supervisor and watchdog. */
import {statfsSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {QaExecutor} from '../../scripts/qa-executor';
const root=process.argv[2],worker=fileURLToPath(new URL('./guarded_receipt_worker.py',import.meta.url)),python=fileURLToPath(new URL('../../var/venv-pipeline/bin/python',import.meta.url));
const free=()=>{const stat=statfsSync(root);return Number(stat.bavail)*Number(stat.bsize);};
const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
try{
 await executor.run({kind:'receipt-reconcile-fixture',purpose:'Synthetic crash with real watchdog',requiresDocker:false},async qa=>{
  qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
  qa.registerResource({kind:'receipt-journal',id:'fixture-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
  qa.commandSync(python,[worker,'crash-after-claim'],{env:qa.childEnvironment(),timeout:30000});
 });
 throw Error('fixture did not crash as expected');
}catch(error){if(!/failed|contained/i.test(String(error)))throw error;}
