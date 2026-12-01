import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtempSync,mkdirSync,realpathSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {verifyQaReceiptOverlayMount} from '../scripts/qa-overlay-copy';

const sha=(value:string|Buffer)=>createHash('sha256').update(value).digest('hex');
function fixture(){
 const root=realpathSync(mkdtempSync(join(tmpdir(),'qa-overlay-copy-'))),project='curriculos-abertos-clean-fixture',runId='qa-sp-acceptance-fixture',expected=join(root,'var/jobs/overlay/reconciliation'),runRoot=join(root,'var/jobs',runId),copy=join(runRoot,'candidate-reconciliation');
 mkdirSync(expected,{recursive:true});mkdirSync(copy,{recursive:true});
 const receipt=Buffer.from('{"receipt":"current"}\n'),manifest=Buffer.from(JSON.stringify({root:'var/candidate-reconciliation',base_publication:'ca-fixture',target_source_ids:['sp-fixture'],receipts:[{path:'sp-fixture.json',sha256:sha(receipt)}]})+'\n'),closeout=Buffer.from('{"closeout":"pinned"}\n');
 writeFileSync(join(expected,'manifest.json'),manifest);writeFileSync(join(expected,'sp-fixture.json'),receipt);writeFileSync(join(copy,'manifest.json'),manifest);writeFileSync(join(copy,'sp-fixture.json'),receipt);writeFileSync(join(copy,'ca-632-private-composition-closeout-v6.json'),closeout);
 const manifestSha=sha(manifest),closeoutSha=sha(closeout),resourcePath=resolve(copy);
 const record={schema:'curriculos/qa-run-v1',id:runId,kind:'sp-acceptance',purpose:'fixture',owner:'test',root,created_at:new Date().toISOString(),updated_at:new Date().toISOString(),process:{pid:1,start:'fixture',host:'fixture'},token_sha256:'a'.repeat(64),status:'retained',inputs:{project,overlay_sha256:manifestSha,closeout_sha256:closeoutSha},resources:[{kind:'directory',id:`var/jobs/${runId}/candidate-reconciliation`,path:resourcePath,project,owned:true,disposition:'retain',metadata:{manifest_sha256:manifestSha},status:'created'}],reports:[],children:[],retention:{reason:'fixture retained',review_event:'test',resource_use_snapshot:[{resource_id:`var/jobs/${runId}/candidate-reconciliation`,path:resourcePath,open_paths:[],filesystem_mounts:[],bind_mounts:[{container_id:'app-fixture',source:resourcePath,destination:'/app/var/candidate-reconciliation'},{container_id:'worker-fixture',source:resourcePath,destination:'/app/var/candidate-reconciliation'}],volume_references:[]}]}};
 writeFileSync(join(runRoot,'retention.json'),JSON.stringify(record));
 return{root,project,expected,copy,manifestSha,closeoutSha,manifest,receipt,mount:{Destination:'/app/var/candidate-reconciliation',Source:resourcePath,RW:false},verify:()=>verifyQaReceiptOverlayMount({mount:{Destination:'/app/var/candidate-reconciliation',Source:resourcePath,RW:false},root,expectedSource:'var/jobs/overlay/reconciliation',expectedManifestSha256:manifestSha,expectedProject:project,expectedContainerIds:['app-fixture','worker-fixture']}),cleanup:()=>rmSync(root,{recursive:true,force:true})};
}

test('verified read-only overlay copy from a retained ACE run can be reused for runtime refresh',()=>{
 const f=fixture();try{const result=f.verify();assert.equal(result.present,true);assert.equal(result.read_only,true);assert.equal(result.reused_copy,true);assert.equal(result.verified_copy_run_id,'qa-sp-acceptance-fixture');}finally{f.cleanup();}
});

test('retained overlay copy rejects writable mounts, altered receipts, and unrecorded run resources',()=>{
 const f=fixture();try{
  assert.throws(()=>verifyQaReceiptOverlayMount({mount:{...f.mount,RW:true},root:f.root,expectedSource:'var/jobs/overlay/reconciliation',expectedManifestSha256:f.manifestSha,expectedProject:f.project,expectedContainerIds:['app-fixture','worker-fixture']}));
  writeFileSync(join(f.copy,'sp-fixture.json'),'{"receipt":"tampered"}\n');assert.throws(()=>f.verify());
 }finally{f.cleanup();}
 const extra=fixture();try{writeFileSync(join(extra.copy,'unexpected.json'),'{}\n');assert.throws(()=>extra.verify());}finally{extra.cleanup();}
});

test('the pinned canonical overlay path is accepted only after its manifest and receipt hashes pass',()=>{
 const f=fixture();try{
  const expectedRoot=resolve(f.expected);const result=verifyQaReceiptOverlayMount({mount:{Destination:'/app/var/candidate-reconciliation',Source:expectedRoot,RW:false},root:f.root,expectedSource:'var/jobs/overlay/reconciliation',expectedManifestSha256:f.manifestSha,expectedProject:f.project,expectedContainerIds:[]});
  assert.equal(result.reused_copy,false);assert.equal(result.source,expectedRoot);
  writeFileSync(join(f.expected,'sp-fixture.json'),'{"receipt":"tampered"}\n');assert.throws(()=>verifyQaReceiptOverlayMount({mount:{Destination:'/app/var/candidate-reconciliation',Source:expectedRoot,RW:false},root:f.root,expectedSource:'var/jobs/overlay/reconciliation',expectedManifestSha256:f.manifestSha,expectedProject:f.project,expectedContainerIds:[]}));
 }finally{f.cleanup();}
});
