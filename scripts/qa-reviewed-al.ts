/** Bind an AL receipt request to an already admitted and materialized QaRun.
 * This module is not an admission, materializer or executable entry point.
 */
import assert from 'node:assert/strict';
import {lstatSync} from 'node:fs';
import {join} from 'node:path';
import type {QaRun} from './qa-executor';
import {AL_BASE,AL_BASE_SHA,AL_DRAFT,AL_FIXED,AL_PDF,AL_PDF_SHA,readReviewedAlControl,validateAlControls} from './qa-reviewed-al-plan';

const GIB=1024**3;
const NAMES:Readonly<Record<string,string>>={base:AL_BASE,draft:AL_DRAFT,pdf:AL_PDF};

export function planReviewedAl(qa:QaRun,createdAt:string,pipelineSha:string,runtimeIdentity:string){
 assert.equal(qa.record.kind,'reviewed-al');
 const budget=qa.record.budget;
 assert.ok(budget&&(budget.reserve_bytes??0)>=20*GIB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GIB,'AL receipt capacity reservation missing');
 assert.ok(Number.isFinite(Date.parse(createdAt))&&new Date(createdAt).toISOString()===createdAt,'Invalid AL creation time');
 assert.match(pipelineSha,/^[a-f0-9]{64}$/);assert.ok(runtimeIdentity.length>0&&runtimeIdentity.length<=2000);
 const child=join(qa.directory,'receipt-workspace');
 const rows=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===child);
 assert.equal(rows.length,1,'AL workspace not uniquely registered');
 const row=rows[0],info=lstatSync(child,{bigint:true});
 assert.ok(row.owned&&row.disposition==='retain'&&row.status==='created'&&info.isDirectory()&&!info.isSymbolicLink()&&(info.mode&0o777n)===0o700n&&
  (process.getuid===undefined||info.uid===BigInt(process.getuid()))&&String(info.dev)===row.metadata?.device&&String(info.ino)===row.metadata?.inode,'AL workspace identity mismatch');
 assert.match(String(qa.record.inputs.reviewed_al_materialization_plan_sha256),/^[a-f0-9]{64}$/,'AL materialization missing');
 const growth=qa.record.inputs.reviewed_al_estimated_growth_bytes;
 assert.ok(typeof growth==='number'&&Number.isSafeInteger(growth)&&growth>=4*GIB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=growth,'AL materialization exceeds budget');
 const values:Record<string,string|boolean>={reviewed_al_request:'al-ei-reviewed-v1',receipt_child_workspace:true,reviewed_al_created_at:createdAt,reviewed_al_pipeline_sha256:pipelineSha,reviewed_al_runtime_identity:runtimeIdentity};
 const controls:Record<string,Buffer>={};
 for(const [key,name] of Object.entries(NAMES)){
  const expected=AL_FIXED[name];assert.ok(expected,'Missing AL fixed pin');const path=join(child,name);
  assert.equal(qa.record.resources.filter(r=>r.kind==='reviewed-input-file'&&r.path===path&&r.owned&&r.disposition==='retain'&&r.status==='retained'&&r.metadata?.sha256===expected).length,1,'AL input not retained');
  controls[key]=readReviewedAlControl(child,name,expected);
  values[`reviewed_al_${key}_path`]=name;values[`reviewed_al_${key}_sha256`]=expected;
 }
 assert.equal(AL_FIXED[AL_BASE],AL_BASE_SHA);assert.equal(AL_FIXED[AL_PDF],AL_PDF_SHA);
 validateAlControls(JSON.parse(controls.base.toString('utf8')),JSON.parse(controls.draft.toString('utf8')));
 qa.setInputs(values);
 qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
}
