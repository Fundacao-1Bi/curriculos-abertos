import {join} from 'node:path';
import {QaExecutor} from '../../scripts/qa-executor';
import {qaManagedIngestionHooks} from '../../scripts/qa-managed-ingestion-update';

const root=process.argv[2],python=process.argv[3];
process.chdir(root);
const qa=new QaExecutor({root,probes:{inventory:()=>({fixture:true})}});
await qa.run({kind:'managed-ingestion',purpose:'Synthetic managed coverage watchdog owner death test',requiresDocker:false},run=>{
 run.reserve({required_free_bytes:256*1024**2,reserve_bytes:32*1024**2});
 run.setInputs({database:'curriculos_qa',project:'fixture'});
 const marker=join(root,'coverage-child-started');
 run.registerResource({kind:'fixture-marker',id:'fixture-marker',path:marker,owned:true,disposition:'retain'});
 const hooks=qaManagedIngestionHooks(run,join(root,'candidate'),'fixture-default');
 return hooks.runCoverageReport(python,['pipeline/release_check.py'],30000);
});
