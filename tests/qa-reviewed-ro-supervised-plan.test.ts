import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {realpathSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {isHostReceiptCommand} from '../scripts/qa-executor';
import {validateSupervisedRoPlanReceipt} from '../scripts/qa-reviewed-ro-plan';

test('host-only RO permits only its fixed supervised planner command',()=>{
 const root=realpathSync(process.cwd()),dir=join(root,'var/jobs/qa-reviewed-ro-test'),node=realpathSync(process.execPath),child=join(root,'scripts/qa-reviewed-ro-plan-child.ts');
 assert.equal(isHostReceiptCommand(root,dir,node,['--import','tsx',child],'reviewed-ro'),true);
 for(const [kind,args] of [['reviewed-mt',['--import','tsx',child]],['reviewed-pe',['--import','tsx',child]],['reviewed-to',['--import','tsx',child]],['reviewed-ro',['--import','tsx',child,'extra']],['reviewed-ro',['--import','tsx',join(root,'scripts/qa-reviewed-ms-plan.ts')]]] as const)
  assert.equal(isHostReceiptCommand(root,dir,node,[...args],kind),false);
 assert.equal(isHostReceiptCommand(root,dir,'node',['--import','tsx',child],'reviewed-ro'),false);
});

test('supervised RO planner refuses direct invocation without lease',()=>{
 const root=realpathSync(process.cwd()),result=spawnSync(process.execPath,['--import','tsx',join(root,'scripts/qa-reviewed-ro-plan-child.ts')],{cwd:root,encoding:'utf8',env:{NODE_ENV:'test',PATH:process.env.PATH??'/usr/bin:/bin'},timeout:15000});
 assert.notEqual(result.status,0);assert.equal(result.stdout,'');assert.match(result.stderr,/^RO supervised plan failed; review retained run\s*$/);
});

test('untrusted child receipt rejects scope, path, count and budget drift',()=>{
 const run='qa-reviewed-ro-00000000-0000-4000-8000-000000000000',hash='a'.repeat(64);
 const pipelineHash=createHash('sha256').update(`worker.py:${hash}\n`).digest('hex');
 const expected={pins:{'source.pdf':hash},schema:{path:'schema.json',sha256:hash},parts:[{path:'data/bundles/x.gz',sha256:hash,bytes:5,decoded_bytes:10}],pipelineNames:['worker.py']};
 const plan={source:'ro-rcro-ei',base:'ca-update-eca79f490623fc39addc954989d5e83f',files:[{path:'data/bundles/x.gz',sha256:hash,bytes:5},{path:'source.pdf',sha256:hash,bytes:0},{path:'schema.json',sha256:hash,bytes:0},{path:'pipeline/worker.py',sha256:hash,bytes:0}],copiedBytes:5,decodedBytes:10,estimatedGrowthBytes:4*1024**3,reviewedPipelineSha256:pipelineHash};
 const receipt={schema:'curriculos/reviewed-ro-plan-v1',run_id:run,plan};
 assert.doesNotThrow(()=>validateSupervisedRoPlanReceipt(receipt,run,pipelineHash,expected));
 for(const changed of [{...receipt,run_id:'other'},{...receipt,extra:true},{...receipt,plan:{...plan,source:'ms-cr-eief-v110'}},{...receipt,plan:{...plan,files:[{...plan.files[0],path:'../outside'}]}},{...receipt,plan:{...plan,copiedBytes:6}},{...receipt,plan:{...plan,estimatedGrowthBytes:4*1024**3+1}},{...receipt,plan:{...plan,files:[...plan.files,...plan.files]}},{...receipt,plan:{...plan,files:plan.files.filter(x=>x.path!=='source.pdf')}},{...receipt,plan:{...plan,files:plan.files.map(x=>x.path==='schema.json'?{...x,sha256:'b'.repeat(64)}:x)}},{...receipt,plan:{...plan,decodedBytes:11}},{...receipt,plan:{...plan,files:plan.files.map(x=>x.path==='pipeline/worker.py'?{...x,sha256:'b'.repeat(64)}:x)}}])
  assert.throws(()=>validateSupervisedRoPlanReceipt(changed,run,pipelineHash,expected));
});
