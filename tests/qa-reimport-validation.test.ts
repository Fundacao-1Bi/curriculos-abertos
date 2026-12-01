import {test} from 'node:test';
import assert from 'node:assert/strict';
import {assertCsvReimportRowWidth,createCsvReimportVerifier,verifyUfItemMembership} from '../scripts/qa-reimport-validation';

test('UF reimport requires primary items to be SP and support IDs to be the exact complement',()=>{
 const proof=verifyUfItemMembership([{id:'sp-primary',uf:'SP'},{id:'br-support',uf:'BR'}],'SP',['br-support']);
 assert.deepEqual(proof,{primary:1,support:1});
 assert.throws(()=>verifyUfItemMembership([{id:'wrong-primary',uf:'BR'}],'SP',[]),/item primário precisa ser SP/);
 assert.throws(()=>verifyUfItemMembership([{id:'sp-support',uf:'SP'}],'SP',['sp-support']),/item primário precisa ser SP/);
 assert.throws(()=>verifyUfItemMembership([{id:'sp-primary',uf:'SP'}],'SP',['missing']),/ID de suporte ausente/);
 assert.throws(()=>verifyUfItemMembership([{id:'sp-primary',uf:'SP'}],'SP',['x','x']),/duplicado/);
});

test('CSV reimport rejects extra columns, duplicate IDs, and duplicate or missing coverage indexes',()=>{
 assertCsvReimportRowWidth(['item','id','{}']);assert.throws(()=>assertCsvReimportRowWidth(['item','id','{}','extra']),/três colunas/);
 const duplicate=createCsvReimportVerifier(1);duplicate.acceptRecord('item','item-a');assert.throws(()=>duplicate.acceptRecord('item','item-a'),/duplicado/);
 const duplicateCoverage=createCsvReimportVerifier(2);duplicateCoverage.acceptCoverage('0');assert.throws(()=>duplicateCoverage.acceptCoverage('0'),/duplicado/);
 const incompleteCoverage=createCsvReimportVerifier(2);incompleteCoverage.acceptCoverage('0');assert.throws(()=>incompleteCoverage.finish(),/todos os índices/);
 const complete=createCsvReimportVerifier(2);complete.acceptCoverage('0');complete.acceptCoverage('1');complete.finish();
});
