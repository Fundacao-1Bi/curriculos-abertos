/** Synthetic child-root claim interrupted under the real executor/watchdog. */
import {statfsSync,mkdirSync,copyFileSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {QaExecutor} from '../../scripts/qa-executor';
import {createReceiptWorkspace} from '../../scripts/qa-source-receipt';
const root=process.argv[2],worker=fileURLToPath(new URL('./child_receipt_claim.py',import.meta.url)),python=fileURLToPath(new URL('../../var/venv-pipeline/bin/python',import.meta.url));
const free=()=>{const stat=statfsSync(root);return Number(stat.bavail)*Number(stat.bsize);};
const executor=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:free(),projects:[]})}});
try{
 await executor.run({kind:'receipt-child-reconcile-fixture',purpose:'Synthetic child crash with real watchdog',requiresDocker:false},qa=>{
  qa.reserve({required_free_bytes:32*1024*1024,reserve_bytes:16*1024*1024});
  const workspace=createReceiptWorkspace(qa);mkdirSync(join(workspace.path,'data/bundles'),{recursive:true});mkdirSync(join(workspace.path,'data/schema'),{recursive:true});
  copyFileSync(fileURLToPath(new URL('../../data/schema/1.1.0.json',import.meta.url)),join(workspace.path,'data/schema/1.1.0.json'));
  qa.registerResource({kind:'receipt-journal',id:'fixture-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
  qa.commandSync(python,[worker,'crash'],{env:qa.childEnvironment(),timeout:30000});
 });
 throw Error('fixture did not crash as expected');
}catch(error){if(!/failed|contained/i.test(String(error)))throw error;}
