import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdirSync, mkdtempSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {classifyReplay,dispatchReplay,dispatchPreparedEntry,invokePreparedHarness} from '../scripts/qa-sp-replay';
const candidate='ca-update-eca79f490623fc39addc954989d5e83f',base='ca-41c0553542d47d558786',sha='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',overlay='a937d0e13c587bd5fe18edbe1535e2332f2d0c028e69c7f1ec8b39f6bca5827c';
const state={id:candidate,sha,current:base,visibility:'published'};
const evidence={artifact:sha,base,overlay,publicationEvent:{id:'2',publication_id:candidate,previous_id:base},rollbackEvent:{id:'3',publication_id:base,previous_id:candidate}};
test('prepared dispatches exactly once to original guarded path',async()=>{const calls:string[]=[];const result=await dispatchReplay({...state,visibility:'prepared'},evidence,{prepared:async()=>{calls.push('prepared');},published:async()=>{calls.push('published');}});assert.equal(result,'prepared-original-flow');assert.deepEqual(calls,['prepared']);});
test('prepared entry refuses a missing or altered harness before invoking it', () => {
  const initialDirectory = process.cwd();
  const directory = mkdtempSync(join(tmpdir(), 'sp-replay-'));
  try {
    process.chdir(directory);
    mkdirSync('var');
    const calls: string[] = [];
    const run = () => invokePreparedHarness(path => calls.push(path));
    assert.throws(run, {code: 'ENOENT'});
    writeFileSync('var/qa-prepared-sp-candidate-runner.ts', '// synthetic harness');
    assert.throws(run, /original prepared harness hash mismatch/);
    assert.deepEqual(calls, []);
  } finally {
    process.chdir(initialDirectory);
    rmSync(directory, {recursive: true, force: true});
  }
});
test('published current and after rollback use only the read-only callback',async()=>{for(const [current,expected] of [[candidate,'published-current-read-only'],[base,'published-historical-read-only']] as const){const calls:string[]=[];const result=await dispatchReplay({...state,current},evidence,{prepared:async()=>{calls.push('mutation');},published:async()=>{calls.push('read-only');}});assert.equal(result,expected);assert.deepEqual(calls,['read-only']);}});
test('reject inconsistent identity, evidence, order and state before any callback',async()=>{const bad:[typeof state,typeof evidence][]=[
 [{...state,sha:'bad'},evidence],[{...state,id:'bad'},evidence],[{...state,current:'unexpected'},evidence],[{...state,visibility:'private'},evidence],[{...state,visibility:'prepared',current:candidate},evidence],
 [state,{...evidence,artifact:'bad'}],[state,{...evidence,base:'bad'}],[state,{...evidence,overlay:'bad'}],[state,{...evidence,publicationEvent:{...evidence.publicationEvent,previous_id:'bad'}}],[state,{...evidence,rollbackEvent:{...evidence.rollbackEvent,previous_id:'bad'}}],[state,{...evidence,rollbackEvent:{...evidence.rollbackEvent,id:'1'}}]
 ];for(const [s,e] of bad){let invoked=false;await assert.rejects(dispatchReplay(s,e,{prepared:async()=>{invoked=true;},published:async()=>{invoked=true;}}));assert.equal(invoked,false);}});
test('historical state without rollback event is not accepted',()=>{assert.throws(()=>classifyReplay(state,{...evidence,rollbackEvent:undefined}),/rollback event missing/);});

test('prepared entry refuses already public candidate before invoking harness',()=>{let calls=0;assert.throws(()=>dispatchPreparedEntry([base,candidate],()=>{calls++;}),/already public/);assert.equal(calls,0);dispatchPreparedEntry([base],()=>{calls++;});assert.equal(calls,1);});
