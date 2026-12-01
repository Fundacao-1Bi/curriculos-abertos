import assert from 'node:assert/strict';
import type {QaProcessIdentity} from './qa-executor';

/** Refuse live original owners, children and watchdog/child identities. A
 * receipt without captured identity cannot prove a currently reused PID safe. */
export function assertOriginalFixtureProcessesInactive(record:any,watchdogs:any[],probe:(pid:number)=>QaProcessIdentity|null,host:string){
 const valid=(p:any):p is QaProcessIdentity=>p&&Number.isSafeInteger(p.pid)&&p.pid>0&&typeof p.start==='string'&&p.start.length>0&&p.host===host;
 assert.ok(valid(record.process),'Target owner identity invalid');assert.ok(Array.isArray(record.children));
 const children=[record.process,...record.children];assert.ok(children.every(valid),'Target child identity invalid');
 for(const receipt of watchdogs){
  assert.equal(receipt.schema,'curriculos/qa-command-watchdog-v1');
  assert.equal(receipt.run_id,record.id);
  if(!receipt.process){assert.ok(Number.isSafeInteger(receipt.child_pid)&&receipt.child_pid>0);assert.equal(probe(receipt.child_pid),null,'Unidentified child PID occupied');continue;}
  assert.ok(valid(receipt.process),'Watchdog identity invalid');children.push(receipt.process);
 }
 for(const p of children){const live=probe(p.pid);assert.ok(!live||live.pid!==p.pid||live.start!==p.start||live.host!==p.host,'Target owner or child is still active');}
}
