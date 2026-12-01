import test from 'node:test';
import assert from 'node:assert/strict';
import {restoreQaDefault} from '../scripts/qa-default-restoration';

test('QA restoration binds its write to the observed publication and event',async()=>{
 const calls:{publication:string;event:string|null}[]=[];
 await restoreQaDefault({original:'base',owned:['candidate'],actor:'qa',read:async()=>({publication_id:'candidate',event_id:'17',event_publication:'candidate',event_actor:'qa'}),restore:async expected=>{calls.push(expected);}});
 assert.deepEqual(calls,[{publication:'candidate',event:'17'}]);
});

test('QA restoration does not overwrite unrelated or unreadable state',async()=>{
 let called=false;
 for(const observed of [{publication_id:'other',event_id:'17',event_publication:'other',event_actor:'qa'},null,{publication_id:'base',event_id:'invalid',event_publication:'base',event_actor:'qa'},{publication_id:'candidate',event_id:'invalid',event_publication:'candidate',event_actor:'qa'},{publication_id:'candidate',event_id:'18',event_publication:'candidate',event_actor:'other'},{publication_id:'candidate',event_id:'18',event_publication:'different',event_actor:'qa'}]){
  await assert.rejects(restoreQaDefault({original:'base',owned:['candidate'],actor:'qa',read:async()=>observed,restore:async()=>{called=true;}}));
 }
 assert.equal(called,false);
});

test('already restored pointer requires no write and stale compare failure propagates',async()=>{
 let called=false;
 await restoreQaDefault({original:'base',owned:['candidate'],actor:'qa',read:async()=>({publication_id:'base',event_id:null,event_publication:null,event_actor:null}),restore:async()=>{called=true;}});
 assert.equal(called,false);
 await assert.rejects(restoreQaDefault({original:'base',owned:['candidate'],actor:'qa',read:async()=>({publication_id:'candidate',event_id:'17',event_publication:'candidate',event_actor:'qa'}),restore:async()=>{throw Error('stale event');}}),/stale event/);
});
