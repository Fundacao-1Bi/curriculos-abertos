/** Binding for a reviewed RO receipt. This does not itself admit or run QA. */
import assert from 'node:assert/strict';
import {lstatSync} from 'node:fs';
import {join} from 'node:path';
import type {QaRun} from './qa-executor';
import {readReviewedPeControl} from './qa-reviewed-pe-plan';

const GiB=1024**3;
const publication='ca-update-eca79f490623fc39addc954989d5e83f';
export const RO_PDF_SHA='ab2d01a92bf251cd0f6177013a840543eb3ca837ede374f74b2c2d2f0abd355d';
export const RO_BASE_SHA='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952';
export const RO_PINS:Readonly<Record<string,readonly [string,string]>>={
 base:['data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json',RO_BASE_SHA],
 adapter:['data/manifests/uncoded/ro-ei-complete-primary.json','614d26c2a9ef233ad290d0b879a934954a7eaa9be0eca209c31177b539e9d8a7'],
 patch:['var/jobs/ro-ei-source-patch-20261105/source-patch-v2.json','6fa25bd35b261445a5588b2bb5f357d801853344badd8d480f507eaa8e66b8e1'],
 collision:['var/jobs/ro-ei-id-scan-20261105/report.json','db2a70d77632e48c7d02b25a1e941a00b6e1b9f573355cbaa71cfd4022b5d54e'],
 review:['docs/evidence/ro-ei-p74-p97-correction-20261105/page65-independent-review.json','b586c9e3e24e96ce1f8f04de201f1bca5f5535321d9306199270f61baff80368'],
 proposal:['docs/evidence/ro-ei-p74-p97-correction-20261105/ordered-source-proposal-v2.json','fb6279607de66a15701804b0a988ea67ccd57a729dd23aec327bddabd13676df'],
 pdf:['data/raw/RO/ro-rcro-ei.pdf',RO_PDF_SHA],
};

/** Checks documentary scope after the caller has authenticated each byte sequence. */
export function validateRoControls(base:any,adapter:any,patch:any,collision:any,review:any,proposal:any){
 assert.equal(base?.id,publication);assert.equal(base?.format,'curriculos-abertos/sharded-v1');
 const source=base?.sources?.filter((x:any)=>x?.id==='ro-rcro-ei');assert.ok(Array.isArray(source)&&source.length===1);
 assert.equal(source[0].uf,'RO');assert.equal(source[0].local_path,RO_PINS.pdf[0]);assert.equal(source[0].sha256,RO_PDF_SHA);
 assert.equal(adapter?.source_id,'ro-rcro-ei');assert.equal(adapter?.artifact_sha256,RO_PDF_SHA);
 assert.equal(patch?.source_id,'ro-rcro-ei');assert.equal(patch?.artifact_sha256,RO_PDF_SHA);
 assert.equal(patch?.binding?.publication,publication);assert.equal(patch?.binding?.manifest_sha256,RO_BASE_SHA);
 assert.equal(collision?.publication,publication);assert.equal(collision?.manifest_sha256,RO_BASE_SHA);
 assert.equal(collision?.status,'clear');assert.deepEqual(collision?.id_collisions,[]);
 assert.equal(review?.source_sha256,RO_PDF_SHA);assert.equal(review?.adapter_sha256,RO_PINS.adapter[1]);
 assert.equal(review?.code_and_body_clips_exact,true);
 assert.equal(proposal?.kind,'source-only-ordered-proposal-not-receipt');assert.equal(proposal?.source_id,'ro-rcro-ei');
 assert.equal(proposal?.base_manifest_sha256,RO_BASE_SHA);assert.equal(proposal?.count,774);
}

/** Requires an existing admitted run and a materialized workspace; cannot start QA. */
export function planReviewedRo(qa:QaRun,createdAt:string,pipelineSha:string,runtimeIdentity:string){
 assert.equal(qa.record.kind,'reviewed-ro');const budget=qa.record.budget;
 assert.ok(budget&&(budget.reserve_bytes??0)>=20*GiB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GiB,'RO receipt capacity reservation missing');
 assert.ok(Number.isFinite(Date.parse(createdAt))&&new Date(createdAt).toISOString()===createdAt,'Invalid RO creation time');
 assert.match(pipelineSha,/^[a-f0-9]{64}$/);assert.ok(runtimeIdentity.length>0&&runtimeIdentity.length<=2000);
 const child=join(qa.directory,'receipt-workspace'),rows=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===child);
 assert.equal(rows.length,1);const row=rows[0],info=lstatSync(child,{bigint:true});
 assert.ok(row.owned&&row.disposition==='retain'&&row.status==='created'&&info.isDirectory()&&!info.isSymbolicLink()&&(info.mode&0o777n)===0o700n&&
  (process.getuid===undefined||info.uid===BigInt(process.getuid()))&&String(info.dev)===row.metadata?.device&&String(info.ino)===row.metadata?.inode,'RO workspace identity mismatch');
 assert.match(String(qa.record.inputs.reviewed_ro_materialization_plan_sha256),/^[a-f0-9]{64}$/,'RO materialization missing');
 const growth=qa.record.inputs.reviewed_ro_estimated_growth_bytes;
 assert.ok(typeof growth==='number'&&Number.isSafeInteger(growth)&&growth>=4*GiB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=growth,'RO materialization exceeds budget');
 const values:Record<string,string|boolean>={reviewed_ro_request:'ro-ei-reviewed-v1',receipt_child_workspace:true,reviewed_ro_created_at:createdAt,reviewed_ro_pipeline_sha256:pipelineSha,reviewed_ro_runtime_identity:runtimeIdentity};
 const controls:Record<string,Buffer>={};
 for(const [key,[name,expected]] of Object.entries(RO_PINS)){
  const path=join(child,name);assert.equal(qa.record.resources.filter(r=>r.kind==='reviewed-input-file'&&r.path===path&&r.owned&&r.disposition==='retain'&&r.status==='retained'&&r.metadata?.sha256===expected).length,1,'RO input not retained');
  controls[key]=readReviewedPeControl(child,name,expected);values[`reviewed_ro_${key}_path`]=name;values[`reviewed_ro_${key}_sha256`]=expected;
 }
 validateRoControls(...(['base','adapter','patch','collision','review','proposal'].map(k=>JSON.parse(controls[k].toString('utf8'))) as [any,any,any,any,any,any]));
 qa.setInputs(values);qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
}
