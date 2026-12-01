import assert from 'node:assert/strict';
import {join} from 'node:path';
import {test} from 'node:test';
import {isHostReceiptCommand,QaExecutor} from '../scripts/qa-executor';
import {RO_PINS,validateRoControls} from '../scripts/qa-reviewed-ro';
import {readReviewedPeControl} from '../scripts/qa-reviewed-pe-plan';
import {runReviewedRo} from '../scripts/qa-reviewed-ro-run';

test('RO documentary controls bind the exact current publication and source',()=>{
 const root=process.cwd();const c:Record<string,any>={};
 for(const [key,[path,digest]] of Object.entries(RO_PINS))if(key!=='pdf')c[key]=JSON.parse(readReviewedPeControl(root,path,digest).toString('utf8'));
 validateRoControls(c.base,c.adapter,c.patch,c.collision,c.review,c.proposal);
 assert.throws(()=>validateRoControls(c.base,c.adapter,c.patch,{...c.collision,id_collisions:['forged']},c.review,c.proposal));
 assert.throws(()=>validateRoControls(c.base,c.adapter,c.patch,c.collision,c.review,{...c.proposal,count:773}));
});

test('RO orchestration remains closed before invoking the executor',async()=>{
 let called=false;const executor={run:()=>{called=true;throw Error('unexpected');}} as any;
 await assert.rejects(runReviewedRo({owner:'test',reviewedPipelineSha256:'a'.repeat(64),growthBytes:4*1024**3,hostReceiptProjects:[
  {name:'curriculos-abertos-clean-first',identity_sha256:'b'.repeat(64)},
  {name:'curriculos-abertos-clean-second',identity_sha256:'c'.repeat(64)},
 ]},executor),/not implemented/);assert.equal(called,false);
});

test('RO host-only worker command cannot be used under another source',()=>{
 const root=process.cwd(),directory=join(root,'var/jobs','qa-reviewed-ro-fixture');
 const python=join(root,'var/venv-pipeline/bin/python'),entry=join(directory,'receipt-workspace/pipeline/qa_reviewed_ro_entry.py');
 assert.equal(isHostReceiptCommand(root,directory,python,['-B',entry],'reviewed-ro'),true);
 assert.equal(isHostReceiptCommand(root,directory,python,['-B',entry],'reviewed-to'),false);
 assert.equal(isHostReceiptCommand(root,directory,python,['-B',entry],'reviewed-mt'),false);
 assert.equal(isHostReceiptCommand(root,directory,python,['-B',entry],'reviewed-pe'),false);
 for(const name of ['to','mt','pe'])assert.equal(isHostReceiptCommand(root,directory,python,['-B',join(directory,`receipt-workspace/pipeline/qa_reviewed_${name}_entry.py`)],'reviewed-ro'),false);
});

test('RO kind cannot enter without host-only classification',async()=>{
 let entered=false;const executor=new QaExecutor();
 await assert.rejects(executor.run({kind:'reviewed-ro',purpose:'test classification'},()=>{entered=true;}),/requires the host-only project classification/);
 assert.equal(entered,false);
});
