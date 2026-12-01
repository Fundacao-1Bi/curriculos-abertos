/** Fixed executor entry. This is not a CLI and never releases the target. */
import assert from 'node:assert/strict';
import type {QaRun} from './qa-executor';
import type {RecoveryPins} from './qa-barrier-recovery-identity';
import {barrierDependencyHash,nodeExecutableIdentity} from './qa-runtime-code-identity';
import {sourceTreeHash} from './release-check';

export async function runRetainedBarrierRead(qa:QaRun,pins:Readonly<RecoveryPins>){
 const node=nodeExecutableIdentity();
 qa.setInputs({recovery_pins:JSON.stringify(pins),reviewed_source_tree_sha256:sourceTreeHash(qa.executor.root),runtime_dependencies_sha256:barrierDependencyHash(qa.executor.root),node_executable:node.path,node_executable_sha256:node.sha256});
 qa.reserve({stage:'read-only-retained-barrier-adjudication',required_free_bytes:21*1024**3,reserve_bytes:20*1024**3});
 const lease=qa.childEnvironment();
 const output=String(qa.commandSync(node.path,['--import','tsx','scripts/qa-barrier-recovery-child.ts'],{timeout:60000,isolatedEnvironment:true,sensitiveStderr:true,env:{PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',HOME:process.env.HOME,QA_EXECUTOR_RUN_ID:lease.QA_EXECUTOR_RUN_ID,QA_EXECUTOR_TOKEN:lease.QA_EXECUTOR_TOKEN,QA_EXECUTOR_ROOT:lease.QA_EXECUTOR_ROOT}}));
 let receipt:unknown;try{receipt=JSON.parse(output);}catch{throw Error('Barrier read returned invalid receipt');}
 assert.ok(receipt&&typeof receipt==='object'&&!Array.isArray(receipt),'Barrier read receipt invalid');
 const row=receipt as Record<string,unknown>;
 assert.equal(Object.keys(row).sort().join(','),'classification,observation,run_id,target_ledger_sha256,target_run_id');
 assert.ok(['no-matching-objects','present-exact','uncertain'].includes(String(row.classification)));
 assert.equal(row.run_id,qa.record.id);assert.equal(row.target_run_id,pins.runId);assert.equal(row.target_ledger_sha256,pins.ledgerSha256);
 const obs=row.observation as any;assert.ok(obs&&typeof obs==='object'&&!Array.isArray(obs));assert.equal(Object.keys(obs).sort().join(','),'clients,runtime');
 const clients=obs.clients;assert.ok(clients&&typeof clients==='object'&&!Array.isArray(clients));
 if(clients.visibility==='unknown')assert.equal(Object.keys(clients).join(','),'visibility');
 else{assert.equal(clients.visibility,'superuser');assert.equal(Object.keys(clients).sort().join(','),'other_client_backends,visibility');assert.ok(Number.isSafeInteger(clients.other_client_backends)&&clients.other_client_backends>=0);}
 if(obs.runtime!==null){const r=obs.runtime;assert.ok(r&&typeof r==='object'&&!Array.isArray(r));assert.equal(Object.keys(r).sort().join(','),'restart_maximum_retry_count,restart_policy,restarting,running,started_at,volume_consumers');
  assert.ok(['no','always','unless-stopped','on-failure'].includes(r.restart_policy)&&Number.isSafeInteger(r.restart_maximum_retry_count)&&r.restart_maximum_retry_count>=0&&typeof r.running==='boolean'&&typeof r.restarting==='boolean'&&typeof r.started_at==='string'&&Number.isFinite(Date.parse(r.started_at))&&Array.isArray(r.volume_consumers)&&r.volume_consumers.length<=500);
  const ids=new Set<string>();for(const c of r.volume_consumers){assert.ok(c&&typeof c==='object'&&!Array.isArray(c));assert.equal(Object.keys(c).sort().join(','),'container_id,running');assert.match(c.container_id,/^[a-f0-9]{64}$/);assert.ok(!ids.has(c.container_id)&&typeof c.running==='boolean');ids.add(c.container_id);}
 }
 qa.recordReport('retained-barrier-observation',{...row,resources_preserved:true,reconciled:false});
 return row;
}
