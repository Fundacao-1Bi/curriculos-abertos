import assert from 'node:assert/strict';
import test from 'node:test';
import {adminMutation} from '../src/app/admin/admin-mutation';

test('preserva a confirmação e o identificador quando a atualização falha',async()=>{
 let calls=0;
 const fetcher=async(input:string|URL|Request,init?:RequestInit)=>{
  calls++;assert.equal(String(input),'/api/admin/drafts');assert.equal(init?.method,'POST');
  assert.deepEqual(JSON.parse(String(init?.body)),{title:'Correção'});
  return Response.json({data:{id:'draft-1'}},{status:201});
 };
 const result=await adminMutation<{id:string}>('/api/admin/drafts',{title:'Correção'},async()=>{throw Error('indisponível');},fetcher as typeof fetch);
 assert.deepEqual(result,{data:{id:'draft-1'},refreshFailed:true});assert.equal(calls,1);
});

test('propaga falha de escrita e não executa atualização',async()=>{
 let refreshed=false;
 await assert.rejects(adminMutation('/api/admin/drafts',{},async()=>{refreshed=true;},(async()=>Response.json({error:{message:'Não autorizado'}},{status:403})) as typeof fetch),/Não autorizado/);
 assert.equal(refreshed,false);
});

test('confirma escrita e atualização quando ambas são bem-sucedidas',async()=>{
 let refreshed=false;
 const result=await adminMutation<{id:string}>('/api/admin/drafts',{},async()=>{refreshed=true;},(async()=>Response.json({data:{id:'draft-2'}})) as typeof fetch);
 assert.equal(refreshed,true);assert.deepEqual(result,{data:{id:'draft-2'},refreshFailed:false});
});

test('falhas de transporte, servidor ou resposta ilegível preservam incerteza',async()=>{
 const cases=[
  async()=>{throw Error('rede');},
  async()=>Response.json({error:{message:'Falhou'}},{status:503}),
  async()=>new Response('não é JSON',{status:200}),
  async()=>Response.json(null),
  async()=>Response.json({}),
 ];
 for(const fetcher of cases){
  let refreshed=false;
  await assert.rejects(adminMutation('/api/admin/drafts',{},async()=>{refreshed=true;},fetcher as typeof fetch),/Não foi possível confirmar a operação/);
  assert.equal(refreshed,false);
 }
});
