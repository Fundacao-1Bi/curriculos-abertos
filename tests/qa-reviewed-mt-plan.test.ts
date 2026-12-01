import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtempSync,realpathSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {materializeReviewedMt,assertMtMaterializationMatchesPlan,MT_BASE_SHA,MT_FIXED,MT_PDF,MT_PDF_SHA,validateMtControls,asMtPlan,readReviewedMtControl} from '../scripts/qa-reviewed-mt-plan';

function controls(){return {
 base:{id:'ca-update-eca79f490623fc39addc954989d5e83f',format:'curriculos-abertos/sharded-v1',sources:[{id:'mt-drc-ei-primario-2018',uf:'MT',local_path:MT_PDF,sha256:MT_PDF_SHA}]},
 delta:{schema:'mt-ei-page43-additions-draft/2',status:'draft_not_ingestible',base_manifest_sha256:MT_BASE_SHA,pdf_sha256:MT_PDF_SHA,global_inventory_sha256:MT_FIXED['docs/evidence/source-audit-mt-ei-progressive-20261105/global-reference-inventory-20261105.json'],additions:Array(6).fill({}),national_references:Array(6).fill({})},
};}

test('MT controls bind the fixed publication, source PDF and draft inventory',()=>{
 const {base,delta}=controls();assert.doesNotThrow(()=>validateMtControls(base,delta));
 for(const [field,value] of [['status','ready'],['base_manifest_sha256','0'.repeat(64)],['pdf_sha256','0'.repeat(64)],['global_inventory_sha256','0'.repeat(64)]] as const)
  assert.throws(()=>validateMtControls(base,{...delta,[field]:value}));
 assert.throws(()=>validateMtControls({...base,sources:[{...base.sources[0],uf:'BR'}]},delta));
 assert.throws(()=>validateMtControls({...base,sources:[...base.sources,...base.sources]},delta));
 assert.throws(()=>validateMtControls(base,{...delta,additions:delta.additions.slice(1)}));
});

test('MT control parsing uses authenticated bytes even if the path later changes',()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'reviewed-mt-control-fixture-')));
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-mt-plan.test.ts',purpose:'MT authenticated control read',status:'retained',review:'Before disposal'}));
 const original=Buffer.from(JSON.stringify({publication:'reviewed'}));const path=join(root,'control.json');
 const digest=createHash('sha256').update(original).digest('hex');writeFileSync(path,original);
 const authenticated=readReviewedMtControl(root,'control.json',digest);
 writeFileSync(path,JSON.stringify({publication:'changed'}));
 assert.equal(JSON.parse(authenticated.toString('utf8')).publication,'reviewed');
 assert.throws(()=>readReviewedMtControl(root,'control.json',digest),/hash mismatch/);
});

test('shared inventory is labeled with the MT source without mutating MS defaults',()=>{
 const shared={source:'ms-cr-eief-v110',files:[{path:'example'}]};const mt=asMtPlan(shared);
 assert.equal(mt.source,'mt-drc-ei-primario-2018');assert.equal(shared.source,'ms-cr-eief-v110');assert.equal(mt.files,shared.files);
});

test('MT planner refuses an unrelated or unreserved run before reading any input',()=>{
 const qa:any={record:{kind:'tests',budget:{required_free_bytes:24*1024**3,reserve_bytes:20*1024**3}},directory:'/missing'};
 assert.throws(()=>materializeReviewedMt(qa,'/missing/receipt-workspace','0'.repeat(64)),/dedicated admitted run/);
 qa.record.kind='reviewed-mt';qa.record.budget={required_free_bytes:23*1024**3,reserve_bytes:20*1024**3};
 assert.throws(()=>materializeReviewedMt(qa,'/missing/receipt-workspace','0'.repeat(64)),/capacity reservation/);
 qa.record.budget={required_free_bytes:24*1024**3,reserve_bytes:20*1024**3};
 assert.throws(()=>materializeReviewedMt(qa,'/missing/receipt-workspace','0'.repeat(64)),/host-only executor admission/);
});

test('MT materialization must match the pre-allocation input inventory and estimate',()=>{
 const files=[{path:'data/bundles/example.gz',sha256:'a'.repeat(64),bytes:42}];
 const plan={files,estimatedGrowthBytes:4*1024**3};
 const result={plan_sha256:createHash('sha256').update(JSON.stringify(files)).digest('hex'),estimated_growth_bytes:plan.estimatedGrowthBytes};
 assert.doesNotThrow(()=>assertMtMaterializationMatchesPlan(plan,result));
 assert.throws(()=>assertMtMaterializationMatchesPlan(plan,{...result,estimated_growth_bytes:result.estimated_growth_bytes+1}),/estimate changed/);
 assert.throws(()=>assertMtMaterializationMatchesPlan({...plan,files:[{...files[0],sha256:'b'.repeat(64)}]},result),/inventory changed/);
});
