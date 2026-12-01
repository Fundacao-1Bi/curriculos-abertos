import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {realpathSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {isHostReceiptCommand} from '../scripts/qa-executor';
import {validateSupervisedMtPlanReceipt} from '../scripts/qa-reviewed-mt-plan';

test('host-only MT permits only its fixed supervised planner command',()=>{
 const root=realpathSync(process.cwd()),dir=join(root,'var/jobs/qa-reviewed-mt-test'),node=realpathSync(process.execPath),child=join(root,'scripts/qa-reviewed-mt-plan-child.ts');
 assert.equal(isHostReceiptCommand(root,dir,node,['--import','tsx',child],'reviewed-mt'),true);
 for(const [kind,args] of [['reviewed-pe',['--import','tsx',child]],['reviewed-to',['--import','tsx',child]],['reviewed-mt',['--import','tsx',child,'extra']],['reviewed-mt',['--import','tsx',join(root,'scripts/qa-reviewed-ms-plan.ts')]]] as const)
  assert.equal(isHostReceiptCommand(root,dir,node,[...args],kind),false);
 assert.equal(isHostReceiptCommand(root,dir,'node',['--import','tsx',child],'reviewed-mt'),false);
});

test('supervised MT planner refuses direct invocation without lease',()=>{
 const root=realpathSync(process.cwd()),result=spawnSync(process.execPath,['--import','tsx',join(root,'scripts/qa-reviewed-mt-plan-child.ts')],{cwd:root,encoding:'utf8',env:{NODE_ENV:'test',PATH:process.env.PATH??'/usr/bin:/bin'},timeout:15000});
 assert.notEqual(result.status,0);assert.equal(result.stdout,'');assert.match(result.stderr,/^MT supervised plan failed; review retained run\s*$/);
});

test('untrusted child receipt rejects scope, path, count and budget drift',()=>{
 const run='qa-reviewed-mt-00000000-0000-4000-8000-000000000000',hash='a'.repeat(64),pipelineHash=createHash('sha256').update(`one.py:${hash}\n`).digest('hex');
 const expected={pins:{'data/base.json':hash},parts:[{path:'data/bundles/x.gz',sha256:hash,bytes:5,decoded_bytes:10}],schema:{path:'data/schema.json',sha256:hash},pipelineNames:['one.py']};
 const plan={source:'mt-drc-ei-primario-2018',base:'ca-update-eca79f490623fc39addc954989d5e83f',files:[{path:'data/base.json',sha256:hash,bytes:1},{path:'data/bundles/x.gz',sha256:hash,bytes:5},{path:'data/schema.json',sha256:hash,bytes:1},{path:'pipeline/one.py',sha256:hash,bytes:1}],copiedBytes:8,decodedBytes:10,estimatedGrowthBytes:4*1024**3,reviewedPipelineSha256:pipelineHash};
 const receipt={schema:'curriculos/reviewed-mt-plan-v1',run_id:run,plan};
 assert.doesNotThrow(()=>validateSupervisedMtPlanReceipt(receipt,run,pipelineHash,expected));
 const missing={...plan,files:plan.files.slice(1),copiedBytes:7};
 for(const changed of [{...receipt,run_id:'other'},{...receipt,extra:true},{...receipt,plan:{...plan,source:'ms-cr-eief-v110'}},{...receipt,plan:{...plan,files:[{...plan.files[0],path:'../outside'}]}},{...receipt,plan:{...plan,copiedBytes:6}},{...receipt,plan:{...plan,estimatedGrowthBytes:4*1024**3+1}},{...receipt,plan:{...plan,files:[...plan.files,...plan.files]}},{...receipt,plan:missing},{...receipt,plan:{...plan,decodedBytes:11}},{...receipt,plan:{...plan,files:plan.files.map((r,i)=>i===1?{...r,sha256:'b'.repeat(64)}:r)}}])
  assert.throws(()=>validateSupervisedMtPlanReceipt(changed,run,pipelineHash,expected));
 for(const badPart of [{...expected.parts[0],sha256:undefined},{...expected.parts[0],bytes:undefined},{...expected.parts[0],sha256:'not-a-hash'}])
  assert.throws(()=>validateSupervisedMtPlanReceipt(receipt,run,pipelineHash,{...expected,parts:[badPart]} as unknown as typeof expected));
});
