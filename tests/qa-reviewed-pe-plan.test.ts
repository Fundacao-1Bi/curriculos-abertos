import test from 'node:test';
import assert from 'node:assert/strict';
import {assertPeMaterializationMatchesPlan,materializeReviewedPe,PE_PDF,PE_PDF_SHA,readReviewedPeControl,validatePeControls} from '../scripts/qa-reviewed-pe-plan';
import {QaExecutor,QaRun} from '../scripts/qa-executor';
import {runReviewedPe} from '../scripts/qa-reviewed-pe-run';
import {mkdtempSync,realpathSync,symlinkSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
const pub='ca-update-eca79f490623fc39addc954989d5e83f',source='pe-curriculo-ei';
function controls(){return {
 base:{id:pub,format:'curriculos-abertos/sharded-v1',sources:[{id:source,uf:'PE',local_path:PE_PDF,sha256:PE_PDF_SHA}]},
 delta:{publication:pub,source_id:source,count:71,patch:Array(71).fill({})},
 binding:{publication:pub,source_id:source,status:'virtual_drafts_not_accepted',samples:Array(14).fill({})},
 draft:{publication:pub,source_id:source,status:'draft_not_ingestible',items:Array(60).fill({})},
};}
test('PE control identities and draft completeness are mandatory',()=>{
 const {base,delta,binding,draft}=controls();assert.doesNotThrow(()=>validatePeControls(base,delta,binding,draft));
 assert.throws(()=>validatePeControls({...base,sources:[{...base.sources[0],uf:'BR'}]},delta,binding,draft));
 assert.throws(()=>validatePeControls(base,{...delta,patch:delta.patch.slice(1)},binding,draft));
 assert.throws(()=>validatePeControls(base,delta,{...binding,status:'approved'},draft));
 assert.throws(()=>validatePeControls(base,delta,binding,{...draft,items:draft.items.slice(1)}));
});
test('PE control parsing reads the bytes authenticated by its descriptor and rejects a changed input',()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'reviewed-pe-control-fixture-')));
 const data=Buffer.from('{"source":"PE"}');const hash=createHash('sha256').update(data).digest('hex');
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-pe-plan.test.ts',purpose:'Small synthetic pinned-control checks',root,decision:'retain',review:'Review before disposal'}));
 writeFileSync(join(root,'control.json'),data);
 assert.deepEqual(readReviewedPeControl(root,'control.json',hash),data);
 writeFileSync(join(root,'control.json'),'{"source":"XX"}');
 assert.throws(()=>readReviewedPeControl(root,'control.json',hash),/hash mismatch/);
 symlinkSync('control.json',join(root,'alias.json'));
 assert.throws(()=>readReviewedPeControl(root,'alias.json',hash));
 console.error(`Fixture de controle PE mantida: ${root}`);
});
test('PE orchestration refuses before invoking the executor',async(t)=>{
 const executor=new QaExecutor();
 const run=t.mock.method(executor,'run',()=>{throw Error('unexpected executor invocation');});
 await assert.rejects(runReviewedPe({owner:'test',reviewedPipelineSha256:'a'.repeat(64),growthBytes:4*1024**3,hostReceiptProjects:[{name:'curriculos-abertos-clean-one',identity_sha256:'a'.repeat(64)},{name:'curriculos-abertos-clean-two',identity_sha256:'b'.repeat(64)}]},executor),/admission and materialization are not implemented/);
 assert.equal(run.mock.callCount(),0);
});
test('PE materialization fails before reading until supervised admission is implemented',()=>{
 const executor=new QaExecutor();
 const options={kind:'tests',purpose:'PE admission guard'};
 const qa=new QaRun(executor,{
  schema:'curriculos/qa-run-v1',id:'synthetic-pe',...options,owner:'test',root:executor.root,
  created_at:'2026-01-01',updated_at:'2026-01-01',process:{pid:1,start:'synthetic',host:'test'},
  token_sha256:'0'.repeat(64),status:'admitting',inputs:{},resources:[],reports:[],children:[],
  budget:{required_free_bytes:24*1024**3,reserve_bytes:20*1024**3},
 },'synthetic',options);
 assert.throws(()=>materializeReviewedPe(qa,'/missing/receipt-workspace','0'.repeat(64)),/dedicated admitted run/);
 qa.record.kind='reviewed-pe';
 assert.throws(()=>materializeReviewedPe(qa,'/missing/receipt-workspace','0'.repeat(64)),/host-only executor admission/);
});
test('PE materialization must match the full pre-workspace inventory and budget',()=>{
 const plan={files:[{path:'data/bundles/part.gz',sha256:'a'.repeat(64),bytes:37},{path:'pipeline/ingest.py',sha256:'b'.repeat(64),bytes:51}],estimatedGrowthBytes:4096};
 const plan_sha256=createHash('sha256').update(JSON.stringify(plan.files)).digest('hex');
 assert.doesNotThrow(()=>assertPeMaterializationMatchesPlan(plan,{plan_sha256,estimated_growth_bytes:4096}));
 assert.throws(()=>assertPeMaterializationMatchesPlan(plan,{plan_sha256,estimated_growth_bytes:4097}),/estimate changed/);
 const altered=[{...plan.files[0],sha256:'c'.repeat(64)},plan.files[1]];
 assert.throws(()=>assertPeMaterializationMatchesPlan(plan,{plan_sha256:createHash('sha256').update(JSON.stringify(altered)).digest('hex'),estimated_growth_bytes:4096}),/inventory changed/);
 assert.throws(()=>assertPeMaterializationMatchesPlan(plan,{plan_sha256:createHash('sha256').update(JSON.stringify([...plan.files].reverse())).digest('hex'),estimated_growth_bytes:4096}),/inventory changed/);
});
