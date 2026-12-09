import test,{mock} from 'node:test';
import assert from 'node:assert/strict';
import type {PoolClient} from 'pg';
import {pool} from '../src/db/client';
import {setDefaultPublication} from '../src/domain/publication';
import {publishDraft,rollbackPublication} from '../src/admin/curation';

const publicationLookup='SELECT id,payload FROM publications WHERE id=$1';
const actor={id:'curator',actor_type:'human' as const,reason:'Publicar revisão aprovada'};
function connection(current:string|null, failure?:'draft'|'audit',eventId:string|null='20',visibility='published'){
 const calls:{sql:string;values?:unknown[]}[]=[];
 const client={query:async(sql:string,values?:unknown[])=>{
  calls.push({sql,values});
  if(sql===publicationLookup)return {rowCount:1,rows:[{id:values?.[0],payload:{}}]};
  if(sql.startsWith('SELECT id,payload FROM items WHERE publication_id='))return {rowCount:0,rows:[]};
  if(sql==="SELECT payload->'update_scope' AS scope,sha256 FROM publications WHERE id=$1")return {rowCount:1,rows:[{scope:null,sha256:'a'.repeat(64)}]};
  if(sql==='SELECT sha256 FROM publications WHERE id=$1')return {rowCount:1,rows:[{sha256:'b'.repeat(64)}]};
  if(sql==='SELECT publication_id FROM current_publication WHERE singleton=true FOR UPDATE')return {rowCount:current===null?0:1,rows:current===null?[]:[{publication_id:current}]};
  if(sql==='SELECT max(id)::text AS event_id FROM publication_events')return {rowCount:1,rows:[{event_id:eventId}]};
  if(sql==='SELECT status FROM publication_visibility WHERE publication_id=$1 FOR UPDATE')return {rowCount:1,rows:[{status:visibility}]};
  if(sql==='SELECT pg_advisory_xact_lock(81726354)')return {rowCount:1,rows:[{pg_advisory_xact_lock:null}]};
  if(sql.startsWith('SELECT '))assert.fail('Unmocked SELECT: '+sql);
  if(sql.startsWith('UPDATE publication_visibility'))return {rowCount:1,rows:[{publication_id:values?.[0]}]};
  if(sql.startsWith('UPDATE drafts')&&failure==='draft')return {rowCount:0,rows:[]};
  if(sql.startsWith('INSERT INTO audit_events')&&failure==='audit')throw Error('audit unavailable');
  return {rowCount:1,rows:[]};
 },release:()=>{}} as unknown as PoolClient;
 return {client,calls};
}

test('draft publication refuses a changed base before changing visibility or default',async()=>{
 const {client,calls}=connection('new-ingested-publication');
 const connect=mock.method(pool,'connect',async()=>client);
 try{
  await assert.rejects(setDefaultPublication('draft-snapshot',actor,{expectedCurrentPublication:'old-base'}),(error:unknown)=>error instanceof Error&&'code' in error&&error.code==='STALE_PUBLICATION_BASE');
  assert.deepEqual(calls.map(c=>c.sql),['BEGIN','SELECT pg_advisory_xact_lock(81726354)',publicationLookup,'SELECT publication_id FROM current_publication WHERE singleton=true FOR UPDATE','ROLLBACK']);
 }finally{connect.mock.restore();}
});

test('draft state and audit failure roll back the same publication transaction',async()=>{
 for(const failure of ['draft','audit'] as const){
  const {client,calls}=connection('old-base',failure);
  const connect=mock.method(pool,'connect',async()=>client);
  const query=mock.method(pool,'query',async()=>({rows:[{id:'7ee2a4d5-4c02-4fbf-92f7-210f6ded0a0b',status:'prepared',revision:4,prepared_publication:'draft-snapshot',base_publication:'old-base'}],rowCount:1}) as never);
  try{
   await assert.rejects(publishDraft({id:'curator',name:'Curador',role:'administrator',actor_type:'human'},'7ee2a4d5-4c02-4fbf-92f7-210f6ded0a0b','Publicar revisão aprovada'),failure==='draft'?{code:'draft_changed'}:{message:'audit unavailable'});
   assert.equal(calls.at(-1)?.sql,'ROLLBACK');
   assert.ok(!calls.some(c=>c.sql==='COMMIT'));
   assert.equal(query.mock.callCount(),1);
  }finally{query.mock.restore();connect.mock.restore();}
 }
});

test('draft status and audit are written before the publication commit',async()=>{
 const {client,calls}=connection('old-base');
 const connect=mock.method(pool,'connect',async()=>client);
 const query=mock.method(pool,'query',async()=>({rows:[{id:'7ee2a4d5-4c02-4fbf-92f7-210f6ded0a0b',status:'prepared',revision:4,prepared_publication:'draft-snapshot',base_publication:'old-base'}],rowCount:1}) as never);
 try{
  await publishDraft({id:'curator',name:'Curador',role:'administrator',actor_type:'human'},'7ee2a4d5-4c02-4fbf-92f7-210f6ded0a0b','Publicar revisão aprovada');
  const sql=calls.map(c=>c.sql);
  assert.ok(sql.findIndex(s=>s.startsWith('INSERT INTO publication_events'))<sql.findIndex(s=>s.startsWith('UPDATE drafts')));
  assert.ok(sql.findIndex(s=>s.startsWith('UPDATE drafts'))<sql.findIndex(s=>s.startsWith('INSERT INTO audit_events')));
  assert.equal(sql.at(-1),'COMMIT');assert.equal(query.mock.callCount(),1);
 }finally{query.mock.restore();connect.mock.restore();}
});

test('draft publication compares under lock before writing and records the previous base',async()=>{
 const {client,calls}=connection('old-base');
 const connect=mock.method(pool,'connect',async()=>client);
 try{
  assert.deepEqual(await setDefaultPublication('draft-snapshot',actor,{expectedCurrentPublication:'old-base'}),{id:'draft-snapshot',previous_id:'old-base'});
  const sql=calls.map(c=>c.sql);
  assert.ok(sql.indexOf('SELECT pg_advisory_xact_lock(81726354)')<sql.indexOf('SELECT publication_id FROM current_publication WHERE singleton=true FOR UPDATE'));
  assert.ok(sql.indexOf('SELECT publication_id FROM current_publication WHERE singleton=true FOR UPDATE')<sql.findIndex(s=>s.startsWith('UPDATE publication_visibility')));
  assert.deepEqual(calls.find(c=>c.sql.startsWith('INSERT INTO publication_events'))?.values,['draft-snapshot','old-base',actor.id,actor.actor_type,actor.reason]);
  assert.equal(sql.at(-1),'COMMIT');
 }finally{connect.mock.restore();}
});

test('publishDraft binds its prepared snapshot to the draft base',async()=>{
 const {client,calls}=connection('new-ingested-publication');
 const connect=mock.method(pool,'connect',async()=>client);
 const query=mock.method(pool,'query',async()=>({rows:[{id:'7ee2a4d5-4c02-4fbf-92f7-210f6ded0a0b',status:'prepared',prepared_publication:'draft-snapshot',base_publication:'old-base'}],rowCount:1}) as never);
 try{
  await assert.rejects(publishDraft({id:'curator',name:'Curador',role:'administrator',actor_type:'human'},'7ee2a4d5-4c02-4fbf-92f7-210f6ded0a0b','Publicar revisão aprovada'),(error:unknown)=>error instanceof Error&&'code' in error&&error.code==='STALE_PUBLICATION_BASE');
  assert.equal(query.mock.callCount(),1);
  assert.ok(!calls.some(c=>c.sql.startsWith('UPDATE publication_visibility')||c.sql.startsWith('INSERT INTO publication_events')));
 }finally{query.mock.restore();connect.mock.restore();}
});

test('rollback uses current event and default under lock and commits audit atomically',async()=>{
 const {client,calls}=connection('new-ingested-publication');
 const connect=mock.method(pool,'connect',async()=>client);
 try{
  const result=await rollbackPublication({id:'curator',name:'Curador',role:'administrator',actor_type:'human'},'old-snapshot','Reverter publicação anterior','new-ingested-publication','20');
  assert.deepEqual(result,{id:'old-snapshot',previous_id:'new-ingested-publication'});
  const sql=calls.map(c=>c.sql);
  assert.ok(sql.indexOf('SELECT max(id)::text AS event_id FROM publication_events')<sql.findIndex(s=>s.startsWith('UPDATE publication_visibility')));
  assert.ok(sql.findIndex(s=>s.startsWith('INSERT INTO audit_events'))<sql.indexOf('COMMIT'));
  assert.equal(sql.at(-1),'COMMIT');
 }finally{connect.mock.restore();}
});

test('rollback refuses stale publication, ABA event, unpublished target and audit failure',async()=>{
 const expectedErrors={
  stale:{code:'STALE_PUBLICATION_BASE'},
  aba:{code:'STALE_PUBLICATION_EVENT'},
  prepared:{code:'not_published'},
  audit:{message:'audit unavailable'},
 };
 for(const scenario of ['stale','aba','prepared','audit'] as const){
  const {client,calls}=connection(scenario==='stale'?'another':'current',scenario==='audit'?'audit':undefined,scenario==='aba'?'22':'20',scenario==='prepared'?'prepared':'published');
  const connect=mock.method(pool,'connect',async()=>client);
  try{
   await assert.rejects(rollbackPublication({id:'curator',name:'Curador',role:'administrator',actor_type:'human'},'old-snapshot','Reverter publicação anterior','current','20'),expectedErrors[scenario]);
   assert.equal(calls.at(-1)?.sql,'ROLLBACK');assert.ok(!calls.some(c=>c.sql==='COMMIT'));
   if(scenario!=='audit')assert.ok(!calls.some(c=>c.sql.startsWith('UPDATE publication_visibility')||c.sql.startsWith('INSERT INTO publication_events')));
  }finally{connect.mock.restore();}
 }
});

test('rollback requires an observed default and explicit event token',async()=>{
 const admin={id:'curator',name:'Curador',role:'administrator' as const,actor_type:'human' as const};
 await assert.rejects(rollbackPublication(admin,'old-snapshot','Reverter publicação anterior','',null));
 await assert.rejects(rollbackPublication(admin,'old-snapshot','Reverter publicação anterior','current',undefined as never));
 await assert.rejects(rollbackPublication(admin,'old-snapshot','Reverter publicação anterior','current','garbage'));
});
