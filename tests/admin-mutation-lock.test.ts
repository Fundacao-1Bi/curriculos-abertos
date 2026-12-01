import assert from 'node:assert/strict';
import test from 'node:test';
import {createMutationLock} from '../src/app/admin/mutation-lock';

test('recusa uma segunda submissão antes da conclusão e permite nova após liberação',()=>{
 const lock=createMutationLock();
 const release=lock.acquire();
 assert.ok(release);
 assert.equal(lock.acquire(),null);
 release();
 const next=lock.acquire();
 assert.ok(next);
 // A late duplicate cleanup cannot release the newer operation.
 release();
 assert.equal(lock.acquire(),null);
 next();
 assert.ok(lock.acquire());
});

test('ações de painéis que compartilham a guarda não enviam mutações simultâneas',async()=>{
 const lock=createMutationLock();
 let complete!:()=>void;
 const pending=new Promise<void>(resolve=>{complete=resolve;});
 const calls:string[]=[];
 const mutate=async(name:string)=>{
  const release=lock.acquire();
  if(!release)return;
  try{calls.push(name);await pending;}finally{release();}
 };
 const candidate=mutate('publicar candidato');
 await mutate('reverter publicação');
 assert.deepEqual(calls,['publicar candidato']);
 complete();
 await candidate;
 await mutate('reverter publicação');
 assert.deepEqual(calls,['publicar candidato','reverter publicação']);
});
