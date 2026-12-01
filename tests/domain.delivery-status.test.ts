import {test} from 'node:test';
import assert from 'node:assert/strict';
import {deliveryStatus} from '../src/domain/delivery-status';

test('context, references, decoration and unknown kinds do not establish curricular availability',()=>{
 const counts=['secao_normativa','referencia_no_documento','credito_documental','brasao','tipo_desconhecido'].map(kind=>({kind,item_count:100,stages:['EI','EF','EM']}));
 assert.deepEqual(deliveryStatus(counts,false),{learning_item_count:0,available_stages:[],integral_ready:false,delivery_status:'pending'});
});

test('available learning is separate from integral acceptance and only describes its actual stages',()=>{
 const available=deliveryStatus([{kind:'objetivo_aprendizagem',item_count:12,stages:['EI']},{kind:'habilidade',item_count:35,stages:['EF','EF','INVALID']}],false);
 assert.deepEqual(available,{learning_item_count:47,available_stages:['EI','EF'],integral_ready:false,delivery_status:'available'});
 assert.equal('progressive_ready' in available,false);
 assert.equal(deliveryStatus([{kind:'habilidade',item_count:2,stages:['EM']}],true).delivery_status,'integral');
});

test('known critical errors override even an integral flag without fabricating availability',()=>{
 const blocked=deliveryStatus([{kind:'habilidade',item_count:7,stages:['EF']}],true,['code_text_mismatch']);
 assert.equal(blocked.delivery_status,'blocked');
 assert.equal(blocked.integral_ready,false);
 assert.equal(blocked.learning_item_count,7);
});

test('unpositioned or invalid counts cannot create a populated stage',()=>{
 const invalid=[0,-1,NaN,1.5].map(item_count=>({kind:'habilidade',item_count,stages:['EF']}));
 invalid.push({kind:'habilidade',item_count:5,stages:[]},{kind:'habilidade',item_count:2,stages:['INVALID']});
 assert.equal(deliveryStatus(invalid,false).delivery_status,'pending');
});
