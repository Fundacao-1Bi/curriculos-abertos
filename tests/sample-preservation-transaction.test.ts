import {test} from 'node:test';
import assert from 'node:assert/strict';
import type pg from 'pg';
import {preserveSamplesInTransaction} from '../src/domain/sample-preservation-transaction';
const hash='a'.repeat(64);
const source={id:'s',uf:'SP',sha256:hash};
const item={id:'i',source_id:'s',uf:'SP',code:'C',text:'Texto',kind:'habilidade',positions:[{stage:'EF',component:'Matemática'}],evidence:[{source_id:'s',page:1,excerpt:'Texto'}]};
const sample={item_id:'i',source_id:'s',uf:'SP',stage:'EF',component:'Matemática',code:'C',page:1,artifact_sha256:hash,literal_text_in_page:true};
function input({same=true,raw=true}:{same?:boolean;raw?:boolean}={}){
 const calls:string[]=[];
 const client={query:async(text:string,values:unknown[])=>{
  calls.push(text);
  assert.ok(text.includes('ANY('));
  if(text.startsWith('SELECT id,payload FROM ingestion_raw_items'))return{rows:raw?[{id:'i',payload:item}]:[]};
  if(text.startsWith('SELECT b.id,b.payload,'))return{rows:[{id:'i',payload:item,unchanged:same}]};
  throw Error('unexpected query');
 }} as unknown as Pick<pg.PoolClient,'query'>;
 return {client,calls,base:{publication:'base',artifact_sha256:'b'.repeat(64)},raw:{publication:'raw',artifact_sha256:'c'.repeat(64)},target_source_ids:['s'],base_sources:[source],candidate_sources:[source],base_samples:[sample],raw_samples:[] as (typeof sample)[]};
}
test('transaction planner preserves an unchanged sampled item only after complete JSONB equality',async()=>{
 const x=input();const result=await preserveSamplesInTransaction(x);assert.equal(result.samples.length,1);assert.equal(result.dropped.length,0);
 assert.ok(x.calls.some(sql=>sql.includes('r.payload=b.payload')));
 const changed=await preserveSamplesInTransaction(input({same:false}));assert.equal(changed.samples.length,0);assert.equal(changed.dropped.length,1);
 const removed=await preserveSamplesInTransaction(input({raw:false,same:false}));assert.equal(removed.samples.length,0);assert.equal(removed.dropped.length,1);
});
test('RAW samples must reference an actual RAW target item in the same snapshot',async()=>{
 const x=input({raw:false});x.raw_samples=[sample];await assert.rejects(()=>preserveSamplesInTransaction(x),/UPDATE_SAMPLE_PRESERVATION_INVALID|amostras/i);
});
test('rejects excessive sampled identities before querying SQL',async()=>{
 const x=input();x.base_samples=Array.from({length:10001},(_,n)=>({...sample,item_id:String(n)}));
 await assert.rejects(()=>preserveSamplesInTransaction(x),/Amostras alvo excedem/);assert.equal(x.calls.length,0);
});
