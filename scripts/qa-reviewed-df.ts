/** Bind a reviewed DF receipt request inside an already admitted QaRun.
 * This function alone cannot admit a run or launch a writer. */
import assert from 'node:assert/strict';
import {lstatSync} from 'node:fs';
import {join} from 'node:path';
import type {QaRun} from './qa-executor';
import {DF_BASE,DF_BASE_SHA,DF_PLAN,DF_BINDING,DF_DRAFT,DF_FIXED,DF_PDF,DF_PDF_SHA,readReviewedDfControl,validateDfControls} from './qa-reviewed-df-plan';

const GiB=1024**3;
const names:Record<string,string>={base:DF_BASE,plan:DF_PLAN,binding:DF_BINDING,draft:DF_DRAFT,pdf:DF_PDF};

export function planReviewedDf(qa:QaRun,createdAt:string,pipelineSha:string,runtimeIdentity:string){
 assert.equal(qa.record.kind,'reviewed-df');const budget=qa.record.budget;
 assert.ok(budget&&(budget.reserve_bytes??0)>=20*GiB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GiB,'DF receipt capacity reservation missing');
 assert.ok(Number.isFinite(Date.parse(createdAt))&&new Date(createdAt).toISOString()===createdAt,'Invalid DF creation time');
 assert.match(pipelineSha,/^[a-f0-9]{64}$/);assert.ok(runtimeIdentity.length>0&&runtimeIdentity.length<=2000);
 const child=join(qa.directory,'receipt-workspace'),rows=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===child);
 assert.equal(rows.length,1);const row=rows[0],info=lstatSync(child,{bigint:true});
 assert.ok(row.owned&&row.disposition==='retain'&&row.status==='created'&&info.isDirectory()&&!info.isSymbolicLink()&&(info.mode&0o777n)===0o700n&&
  (process.getuid===undefined||info.uid===BigInt(process.getuid()))&&String(info.dev)===row.metadata?.device&&String(info.ino)===row.metadata?.inode,'DF workspace identity mismatch');
 assert.match(String(qa.record.inputs.reviewed_df_materialization_plan_sha256),/^[a-f0-9]{64}$/,'DF materialization missing');
 const growth=qa.record.inputs.reviewed_df_estimated_growth_bytes;
 assert.ok(typeof growth==='number'&&Number.isSafeInteger(growth)&&growth>=4*GiB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=growth,'DF materialization exceeds budget');
 const values:Record<string,string|boolean>={reviewed_df_request:'df-ei-reviewed-v1',receipt_child_workspace:true,reviewed_df_created_at:createdAt,reviewed_df_pipeline_sha256:pipelineSha,reviewed_df_runtime_identity:runtimeIdentity};
 const controls:Record<string,Buffer>={};
 for(const [key,name] of Object.entries(names)){
  const expected=DF_FIXED[name];assert.ok(expected,'Missing fixed DF pin');const path=join(child,name);
  assert.equal(qa.record.resources.filter(r=>r.kind==='reviewed-input-file'&&r.path===path&&r.owned&&r.disposition==='retain'&&r.status==='retained'&&r.metadata?.sha256===expected).length,1,'DF input not retained');
  controls[key]=readReviewedDfControl(child,name,expected);
  values[`reviewed_df_${key}_path`]=name;values[`reviewed_df_${key}_sha256`]=expected;
 }
 assert.equal(DF_FIXED[DF_BASE],DF_BASE_SHA);assert.equal(DF_FIXED[DF_PDF],DF_PDF_SHA);
 validateDfControls(JSON.parse(controls.base.toString('utf8')),JSON.parse(controls.draft.toString('utf8')),
  JSON.parse(controls.plan.toString('utf8')),JSON.parse(controls.binding.toString('utf8')));
 qa.setInputs(values);qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
}
