// Synthetic watchdog/lease protocol fixture. It never opens Docker or SQL.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
const root=process.env.QA_EXECUTOR_ROOT!,id=process.env.QA_EXECUTOR_RUN_ID!,token=process.env.QA_EXECUTOR_TOKEN!;
assert.equal(process.env.RECOVERY_TEST_SECRET,undefined);
const record=JSON.parse(readFileSync(join(root,'var/jobs',id,'retention.json'),'utf8')),lock=JSON.parse(readFileSync(join(root,'var/qa-executor.lock.json'),'utf8'));
assert.equal(record.status,'running');assert.equal(record.id,id);assert.equal(lock.run_id,id);assert.equal(lock.token_sha256,createHash('sha256').update(token).digest('hex'));assert.equal(record.token_sha256,lock.token_sha256);
let proved=false;
for(let i=0;i<60&&!proved;i++){
 for(const r of record.resources){if(r.kind!=='process')continue;try{const a=JSON.parse(readFileSync(r.metadata.watchdog_ready_path,'utf8')),b=JSON.parse(readFileSync(r.metadata.watchdog_child_path,'utf8'));if(a.run_id===id&&b.run_id===id&&a.process.pid===process.ppid&&b.process.pid===process.pid&&b.process_group===process.pid&&a.parent.pid===record.process.pid)proved=true;}catch{}}
 if(!proved)await new Promise(r=>setTimeout(r,50));
}
assert.ok(proved);process.stdout.write(JSON.stringify({passed:true,classification:'uncertain',no_database:true}));
