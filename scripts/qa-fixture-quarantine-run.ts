/** Fixed orchestration body for future executor admission. It is not exposed as
 * a standalone CLI; the executor entry remains disabled pending review. */
import assert from 'node:assert/strict';
import {join} from 'node:path';
import type {QaRun} from './qa-executor';
import type {RecoveryPins} from './qa-barrier-recovery-identity';
import {barrierDependencyHash,nodeExecutableIdentity} from './qa-runtime-code-identity';
import {sourceTreeHash} from './release-check';
import {readPrivateProof} from './qa-private-proof';

export async function runFixtureQuarantine(qa:QaRun,pins:Readonly<RecoveryPins>){
 const node=nodeExecutableIdentity();
 qa.setInputs({recovery_pins:JSON.stringify(pins),reviewed_source_tree_sha256:sourceTreeHash(qa.executor.root),runtime_dependencies_sha256:barrierDependencyHash(qa.executor.root),node_executable:node.path,node_executable_sha256:node.sha256});
 qa.reserve({stage:'fixture-quarantine',required_free_bytes:21*1024**3,reserve_bytes:20*1024**3});
 const intent=qa.registerResource({kind:'quarantine-intent',id:'quarantine-intent',path:join(qa.directory,'quarantine-intent.json'),owned:true,disposition:'retain'});
 const receipt=qa.registerResource({kind:'quarantine-receipt',id:'quarantine-receipt',path:join(qa.directory,'quarantine-receipt.json'),owned:true,disposition:'retain'});
 const lease=qa.childEnvironment();
 const output=String(qa.commandSync(node.path,['--import','tsx','scripts/qa-fixture-quarantine-child.ts'],{timeout:60000,isolatedEnvironment:true,sensitiveStderr:true,env:{PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',HOME:process.env.HOME,QA_EXECUTOR_RUN_ID:lease.QA_EXECUTOR_RUN_ID,QA_EXECUTOR_TOKEN:lease.QA_EXECUTOR_TOKEN,QA_EXECUTOR_ROOT:lease.QA_EXECUTOR_ROOT}}));
 const result=JSON.parse(output);assert.deepEqual(Object.keys(result).sort(),['barrier_released','container_stopped','reconciled','run_id','target_ledger_sha256','target_run_id']);
 assert.equal(result.run_id,qa.record.id);assert.equal(result.target_run_id,pins.runId);assert.equal(result.target_ledger_sha256,pins.ledgerSha256);
 assert.equal(result.container_stopped,true);assert.equal(result.barrier_released,false);assert.equal(result.reconciled,false);
 const intentData=JSON.parse(readPrivateProof(join(qa.directory,'quarantine-intent.json')).toString('utf8')),receiptData=JSON.parse(readPrivateProof(join(qa.directory,'quarantine-receipt.json')).toString('utf8'));
 for(const row of [intentData,receiptData]){assert.equal(row.run_id,qa.record.id);assert.equal(row.target_run_id,pins.runId);assert.equal(row.target_ledger_sha256,pins.ledgerSha256);assert.equal(row.container_id,pins.containerId);assert.equal(row.volume_name,pins.volumeName);assert.equal(row.barrier,'unknown');}
 assert.equal(intentData.schema,'curriculos/qa-fixture-quarantine-intent-v1');assert.equal(receiptData.schema,'curriculos/qa-fixture-quarantine-receipt-v1');
 assert.equal(receiptData.container_stopped,true);assert.equal(receiptData.barrier_released,false);assert.equal(receiptData.reconciled,false);
 qa.markResource(intent,'retained');qa.markResource(receipt,'retained');qa.recordReport('fixture-quarantine-result',result);return result;
}
