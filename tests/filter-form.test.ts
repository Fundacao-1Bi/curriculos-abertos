import test from 'node:test';
import assert from 'node:assert/strict';
import {filterFormKey,sourceFilterFormKey} from '../src/shared/filter-form';

test('filter form resets only when the displayed filter context changes',()=>{
 const base={publication:'p1',uf:'SP',q:'texto',page:1};
 assert.equal(filterFormKey(base,'/buscar',false),filterFormKey({...base,page:2,unrelated:'x'},'/buscar',false));
 for(const delta of [{uf:'RJ'},{q:''},{publication:'p2'},{source_id:'fonte'}])
  assert.notEqual(filterFormKey(base,'/buscar',false),filterFormKey({...base,...delta},'/buscar',false));
 assert.notEqual(filterFormKey(base,'/buscar',false),filterFormKey(base,'/downloads',true));
});

test('source form follows publication and visible filters without resetting on pagination',()=>{
 const base={uf:'SP',q:'secretaria',page:1};
 const key=sourceFilterFormKey(base,'p1');
 assert.equal(key,sourceFilterFormKey({...base,page:2,unrelated:'x'},'p1'));
 for(const delta of [{uf:'RJ'},{q:''},{stage:'EM'}])assert.notEqual(key,sourceFilterFormKey({...base,...delta},'p1'));
 assert.notEqual(key,sourceFilterFormKey(base,'p2'));
});
