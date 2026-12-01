/** Quarantine protocol used only after a caller has authenticated its executor
 * lease, watchdog, code, target ledger and Docker identities. The caller must
 * persist both records durably and exclusively. This module does not grant
 * authority to stop a container or admit a new QA run. */
import assert from 'node:assert/strict';
import type {FixtureClientObservation,FixtureRuntimeObservation} from './qa-fixture-observation';

export type QuarantineObservation={runtime:FixtureRuntimeObservation|null;clients:FixtureClientObservation};
export interface QuarantinePins {runId:string;ledgerSha256:string;containerId:string;volumeName:string;}
export interface QuarantineHooks {
 /** Must revalidate target ledger, owner, children, container, volume and code. */
 inspect():Promise<QuarantineObservation>;
 /** Must synchronously and exclusively persist and fsync the intent. */
 persistIntent(record:Record<string,unknown>):void;
 /** Must stop exactly the pinned container, under the authenticated watchdog. */
 stopContainer(containerId:string):Promise<void>;
 /** Must synchronously and exclusively persist and fsync the receipt. */
 persistReceipt(record:Record<string,unknown>):void;
}

/** A failure after intent leaves an unresolved record and never emits a
 * success receipt. Stopping a container does not prove barrier release. */
export async function quarantineFixture(pins:Readonly<QuarantinePins>,hooks:QuarantineHooks){
 assert.match(pins.runId,/^qa-tests-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/);
 assert.match(pins.ledgerSha256,/^[a-f0-9]{64}$/);assert.match(pins.containerId,/^[a-f0-9]{64}$/);
 assert.match(pins.volumeName,/^ca-tests-data-[a-f0-9]{12}$/);
 const before=await hooks.inspect(),runtime=before.runtime;
 assert.ok(runtime,'Fixture runtime visibility unavailable');
 assert.equal(runtime.running,true);assert.equal(runtime.restarting,false);assert.equal(runtime.restart_policy,'no');
 assert.equal(before.clients.visibility,'superuser');assert.equal(before.clients.other_client_backends,0);
 assert.deepEqual(runtime.volume_consumers,[{container_id:pins.containerId,running:true}],'Unexpected volume consumers');
 const intent={schema:'curriculos/qa-fixture-quarantine-intent-v1',target_run_id:pins.runId,target_ledger_sha256:pins.ledgerSha256,container_id:pins.containerId,volume_name:pins.volumeName,started_at:runtime.started_at,barrier:'unknown',resources_preserved:true};
 hooks.persistIntent(intent);
 // Recheck immediately after durable intent: observed facts can change while
 // writing it. External actors may still race this cooperative protocol.
 const second=await hooks.inspect();assert.deepEqual(second,before,'Fixture changed after intent');
 await hooks.stopContainer(pins.containerId);
 const after=await hooks.inspect(),stopped=after.runtime;
 assert.ok(stopped,'Fixture readback unavailable');assert.equal(stopped.running,false);assert.equal(stopped.restarting,false);
 assert.equal(stopped.restart_policy,'no');assert.equal(stopped.started_at,runtime.started_at);
 assert.deepEqual(stopped.volume_consumers,[{container_id:pins.containerId,running:false}],'Volume references changed after stop');
 // A stopped PostgreSQL process cannot report its own clients; never claim
 // zero clients or release of the unknown barrier after containment.
 const receipt={...intent,schema:'curriculos/qa-fixture-quarantine-receipt-v1',container_stopped:true,reconciled:false,barrier_released:false};
 hooks.persistReceipt(receipt);return receipt;
}
