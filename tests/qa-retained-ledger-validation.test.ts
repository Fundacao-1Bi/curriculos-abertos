import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,realpathSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {QaExecutor} from '../scripts/qa-executor';

test('retained ledger with malformed resources or recorded children remains pending',()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'qa-retained-ledger-validation-')));
 // Preserve the owned synthetic fixture for explicit later review.
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-retained-ledger-validation',purpose:'synthetic retained-ledger admission checks',decision:'retain',review_event:'before disposal'}));
 const id='qa-unit-12345678-1234-4234-8234-123456789abc',dir=join(root,'var','jobs',id);mkdirSync(dir,{recursive:true});
 const path=join(dir,'retention.json');
 const resource={kind:'file',id:'preserved',owned:true,disposition:'retain',status:'retained'};
 const base={schema:'curriculos/qa-run-v1',id,root,status:'retained',inputs:{},resources:[resource],children:[]};
 const qa=new QaExecutor({root});
 const pending=()=> (qa as unknown as {pendingRuns():string[]}).pendingRuns();
 writeFileSync(path,JSON.stringify(base));assert.deepEqual(pending(),[]);
 for(const patch of [
  {inputs:null},
  {resources:[{...resource,owned:'true'}],children:[]},
  {resources:[{...resource,disposition:'invalid'}],children:[]},
  {resources:[null],children:[]},
  {resources:[resource],children:[{pid:123,start:'stale',host:'host'}]},
  {resources:[resource],children:[null]},
 ]){
  writeFileSync(path,JSON.stringify({...base,...patch}));assert.deepEqual(pending(),[id]);
 }
 console.log(`Retained synthetic fixture: ${root}`);
});
