import assert from 'node:assert/strict';
import {join} from 'node:path';
import {test} from 'node:test';
import {isHostReceiptCommand,QaExecutor} from '../scripts/qa-executor';
import {RO_BASE_SHA,RO_PDF_SHA,RO_PINS,validateRoControls} from '../scripts/qa-reviewed-ro';
import {runReviewedRo} from '../scripts/qa-reviewed-ro-run';

test('RO controls require a single source, exact provenance and a collision-free proposal', () => {
 const publication = 'ca-update-eca79f490623fc39addc954989d5e83f';
 const source = {id: 'ro-rcro-ei', uf: 'RO', local_path: RO_PINS.pdf[0], sha256: RO_PDF_SHA};
 const base = {id: publication, format: 'curriculos-abertos/sharded-v1', sources: [source]};
 const adapter = {source_id: source.id, artifact_sha256: RO_PDF_SHA};
 const binding = {publication, manifest_sha256: RO_BASE_SHA};
 const patch = {...adapter, binding};
 const collision = {...binding, status: 'clear', id_collisions: []};
 const review = {source_sha256: RO_PDF_SHA, adapter_sha256: RO_PINS.adapter[1], code_and_body_clips_exact: true};
 const proposal = {
  kind: 'source-only-ordered-proposal-not-receipt', source_id: source.id,
  base_manifest_sha256: RO_BASE_SHA, count: 774,
 };
 validateRoControls(base, adapter, patch, collision, review, proposal);
 assert.throws(() => validateRoControls({...base, sources: [source, source]}, adapter, patch, collision, review, proposal));
 assert.throws(() => validateRoControls(base, adapter, patch, {...collision, id_collisions: ['duplicate']}, review, proposal));
 assert.throws(() => validateRoControls(base, adapter, patch, collision, {...review, code_and_body_clips_exact: false}, proposal));
 assert.throws(() => validateRoControls(base, adapter, patch, collision, review, {...proposal, count: 773}));
});

test('RO orchestration remains closed before invoking the executor',async(t)=>{
 const executor=new QaExecutor();
 const run=t.mock.method(executor,'run',()=>{throw Error('unexpected executor invocation');});
 await assert.rejects(runReviewedRo({owner:'test',reviewedPipelineSha256:'a'.repeat(64),growthBytes:4*1024**3,hostReceiptProjects:[
  {name:'curriculos-abertos-clean-first',identity_sha256:'b'.repeat(64)},
  {name:'curriculos-abertos-clean-second',identity_sha256:'c'.repeat(64)},
 ]},executor),/not implemented/);assert.equal(run.mock.callCount(),0);
});

test('RO host-only worker command cannot be used under another source',()=>{
 const root=process.cwd(),directory=join(root,'var/jobs','qa-reviewed-ro-fixture');
 const python=join(root,'var/venv-pipeline/bin/python'),entry=join(directory,'receipt-workspace/pipeline/qa_reviewed_ro_entry.py');
 assert.equal(isHostReceiptCommand(root,directory,python,['-B',entry],'reviewed-ro'),true);
 assert.equal(isHostReceiptCommand(root,directory,python,['-B',entry],'reviewed-to'),false);
 assert.equal(isHostReceiptCommand(root,directory,python,['-B',entry],'reviewed-mt'),false);
 assert.equal(isHostReceiptCommand(root,directory,python,['-B',entry],'reviewed-pe'),false);
 for(const name of ['to','mt','pe'])assert.equal(isHostReceiptCommand(root,directory,python,['-B',join(directory,`receipt-workspace/pipeline/qa_reviewed_${name}_entry.py`)],'reviewed-ro'),false);
});

test('RO kind cannot enter without host-only classification',async()=>{
 let entered=false;const executor=new QaExecutor();
 await assert.rejects(executor.run({kind:'reviewed-ro',purpose:'test classification'},()=>{entered=true;}),/requires the host-only project classification/);
 assert.equal(entered,false);
});
