import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {existsSync,lstatSync,mkdtempSync,mkdirSync,readFileSync,realpathSync,renameSync,symlinkSync,unlinkSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join} from 'node:path';
import type {QaRun} from '../scripts/qa-executor';
import {reviewedProofPlan,stageReviewedProofs} from '../scripts/qa-reviewed-proof-plan';
const hash=(v:Buffer|string)=>createHash('sha256').update(v).digest('hex');
function fixture(){
 const root=realpathSync(mkdtempSync(join(tmpdir(),'reviewed-proof-fixture-'))),run='qa-reviewed-to-abcdef',workspace=join(root,'var/jobs',run,'receipt-workspace');
 const target=join(root,'var/jobs/qa-sp-acceptance/acceptance-bundles'),publication='ca-'+'a'.repeat(20),project='curriculos-abertos-clean-fixture',fingerprint='f'.repeat(64),baseSha='b'.repeat(64);
 const pdf='data/raw/TO/file.pdf',proof='docs/evidence/to/proof.json',pins=[[pdf,hash('pdf')],[proof,hash('proof')]].sort(([a],[b])=>a.localeCompare(b));
 for(const [path,data] of [[pdf,'pdf'],[proof,'proof']]){mkdirSync(dirname(join(workspace,path)),{recursive:true});writeFileSync(join(workspace,path),data);}
 mkdirSync(join(workspace,'data/bundles'),{recursive:true});mkdirSync(target,{recursive:true});
 const sample={position_attestation:{version:'test',denominator:{path:proof,sha256:hash('proof')}}};
 const manifest=JSON.stringify({id:publication,publication_kind:'source_update_receipt',base_publication_sha256:baseSha,target_source_ids:['to-dct-ei'],sources:[{id:'to-dct-ei',local_path:pdf,sha256:hash('pdf')}],verification:{samples:Array(15).fill(sample)}});
 const sha=hash(manifest),manifestFile=join(workspace,'data/bundles',`${publication}.manifest.json`);writeFileSync(manifestFile,manifest);
 const stat=lstatSync(workspace,{bigint:true});const ledger={id:run,root,status:'passed',inputs:{reviewed_to_proof_pins:JSON.stringify(pins)},resources:[
  {kind:'receipt-workspace',path:workspace,owned:true,status:'created',disposition:'retain',metadata:{device:String(stat.dev),inode:String(stat.ino)}},
  {kind:'receipt-intent-output',path:manifestFile,status:'retained',metadata:{observed_sha256:sha}},
  ...pins.map(([path,digest])=>({kind:'reviewed-input-file',path:join(workspace,path),owned:true,status:'retained',disposition:'retain',metadata:{sha256:digest,bytes:readFileSync(join(workspace,path)).length}}))]};
 const ledgerPath=join(root,'var/jobs',run,'retention.json');writeFileSync(ledgerPath,JSON.stringify(ledger));
 const events:string[]=[];const qa={executor:{root,probes:{snapshot:()=>({host_free_bytes:1e9,docker_free_bytes:1e9}),sourceFingerprint:()=>fingerprint,
 runtimeFingerprint:()=>({source_tree_sha256:fingerprint,image_id:'sha256:fixture'}),containers:()=>[
  {Id:'app',State:{Running:true},Config:{Labels:{'com.docker.compose.project':project,'com.docker.compose.service':'app'}},Mounts:[]},
  {Id:'worker',State:{Running:true},Config:{Labels:{'com.docker.compose.project':project,'com.docker.compose.service':'worker'}},Mounts:[{Type:'bind',Source:target,Destination:'/app/data/bundles',RW:true}]},
 ]}},record:{budget:{required_free_bytes:1e6,reserve_bytes:100},baseline:{host_free_bytes:1e9,docker_free_bytes:1e9},inputs:{project,database:'curriculos_qa',runtime_source_tree_sha256:fingerprint,runtime_image_id:'sha256:fixture',reviewed_receipt_sha256:sha,reviewed_receipt_base_sha256:baseSha}},
 registerResource:(row:{id:string})=>{assert.equal(existsSync(join(target,`to-proof-${publication}`)),false,'All resources must be declared before mkdir');events.push('register');return row.id;},setInputs:()=>events.push('inputs'),checkpoint:()=>{},markResource:()=>events.push('mark'),
 commandSync:(_exe:string,args:string[])=>JSON.stringify({verified:JSON.parse(args.at(-1)!)[1].length})} as unknown as QaRun;
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-proof-plan.test.ts',purpose:'Synthetic proof staging fixture',decision:'retain',review:'Review before cleanup'}));
 return {root,workspace,target,publication,sha,pdf,proof,ledger,ledgerPath,events,qa};
}
test('reviewer proof staging derives pins from receipt and registers before creation',()=>{
 const f=fixture(),plan=reviewedProofPlan(f.root,f.workspace,f.publication,f.sha);assert.equal(plan.files.length,2);assert.equal(plan.bytes,8);assert.equal(plan.kind,'reviewer-inputs-only');
 const result=stageReviewedProofs(f.qa,f.target,f.workspace,f.publication,f.sha);assert.equal(result.files,2);
 assert.ok(f.events.lastIndexOf('register')<f.events.indexOf('mark'));assert.equal(readFileSync(join(f.target,`to-proof-${f.publication}`,f.proof),'utf8'),'proof');
 assert.throws(()=>stageReviewedProofs(f.qa,f.target,f.workspace,f.publication,f.sha),/exists/);
});
test('reviewer proof staging refuses changed, unretained or symlinked evidence',()=>{
 const changed=fixture();writeFileSync(join(changed.workspace,changed.proof),'other');assert.throws(()=>reviewedProofPlan(changed.root,changed.workspace,changed.publication,changed.sha),/changed/);
 const unretained=fixture();unretained.ledger.resources.at(-1)!.status='planned';writeFileSync(unretained.ledgerPath,JSON.stringify(unretained.ledger));assert.throws(()=>reviewedProofPlan(unretained.root,unretained.workspace,unretained.publication,unretained.sha),/not retained/);
 const linked=fixture(),path=join(linked.workspace,linked.proof),copy=join(linked.root,'copy');writeFileSync(copy,'proof');unlinkSync(path);symlinkSync(copy,path);assert.throws(()=>reviewedProofPlan(linked.root,linked.workspace,linked.publication,linked.sha),/canonical/);
 const replaced=fixture();renameSync(replaced.workspace,replaced.workspace+'-old');mkdirSync(replaced.workspace);assert.throws(()=>reviewedProofPlan(replaced.root,replaced.workspace,replaced.publication,replaced.sha),/identity mismatch/);
});
test('staging fails closed for budget, bind and worker visibility',()=>{
 const low=fixture();low.qa.record.budget!.required_free_bytes=100;assert.throws(()=>stageReviewedProofs(low.qa,low.target,low.workspace,low.publication,low.sha),/capacity/);assert.equal(low.events.length,0);
 const invisible=fixture();invisible.qa.commandSync=()=>JSON.stringify({verified:0});assert.throws(()=>stageReviewedProofs(invisible.qa,invisible.target,invisible.workspace,invisible.publication,invisible.sha),/could not read/);assert.ok(invisible.events.includes('mark'));
});

test('proofs require a writable matching bind and unchanged QA fingerprints',()=>{
 const mount=fixture(),containers=mount.qa.executor.probes.containers;
 mount.qa.executor.probes.containers=()=>{const rows=containers();rows.find(x=>x.Id==='worker')!.Mounts[0].RW=false;return rows;};
 assert.throws(()=>stageReviewedProofs(mount.qa,mount.target,mount.workspace,mount.publication,mount.sha),/bind/);assert.equal(mount.events.length,0);
 const drift=fixture();(drift.qa.record.inputs as Record<string,unknown>).runtime_source_tree_sha256='0'.repeat(64);
 assert.throws(()=>stageReviewedProofs(drift.qa,drift.target,drift.workspace,drift.publication,drift.sha),/runtime differs/);assert.equal(drift.events.length,0);
});

test('receipt and proof inventory cannot appoint new pins',()=>{
 const f=fixture();f.ledger.inputs.reviewed_to_proof_pins=JSON.stringify([[f.pdf,hash('different')],[f.proof,hash('proof')]].sort(([a],[b])=>a.localeCompare(b)));
 writeFileSync(f.ledgerPath,JSON.stringify(f.ledger));assert.throws(()=>reviewedProofPlan(f.root,f.workspace,f.publication,f.sha),/differ from run inventory/);
 const receipt=fixture();assert.throws(()=>reviewedProofPlan(receipt.root,receipt.workspace,receipt.publication,'b'.repeat(64)),/manifest changed/);
});

test('wrong bind, staged partial destination and changed receipt are refused',()=>{
 const wrong=fixture(),original=wrong.qa.executor.probes.containers;
 wrong.qa.executor.probes.containers=()=>{const rows=original();rows.find(x=>x.Id==='worker')!.Mounts[0].Source=wrong.root;return rows;};
 assert.throws(()=>stageReviewedProofs(wrong.qa,wrong.target,wrong.workspace,wrong.publication,wrong.sha));assert.equal(wrong.events.length,0);
 const partial=fixture();mkdirSync(join(partial.target,`to-proof-${partial.publication}`));
 assert.throws(()=>stageReviewedProofs(partial.qa,partial.target,partial.workspace,partial.publication,partial.sha),/exists/);assert.equal(partial.events.length,0);
 const corrupt=fixture();writeFileSync(join(corrupt.workspace,'data/bundles',`${corrupt.publication}.manifest.json`),'{}');
 assert.throws(()=>stageReviewedProofs(corrupt.qa,corrupt.target,corrupt.workspace,corrupt.publication,corrupt.sha),/manifest changed/);assert.equal(corrupt.events.length,0);
});

test('interrupted copy leaves its declared partial tree for reconciliation',()=>{
 const f=fixture();let marks=0;const original=f.qa.markResource;
 f.qa.markResource=((...args:Parameters<QaRun['markResource']>)=>{marks++;if(marks===6)throw Error('simulated interruption');return original(...args);}) as QaRun['markResource'];
 assert.throws(()=>stageReviewedProofs(f.qa,f.target,f.workspace,f.publication,f.sha),/simulated interruption/);
 assert.ok(existsSync(join(f.target,`to-proof-${f.publication}`)));assert.ok(f.events.includes('register'));
});
