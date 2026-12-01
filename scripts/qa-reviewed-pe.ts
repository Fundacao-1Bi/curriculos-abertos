/** Bind a reviewed PE receipt request inside an already admitted QaRun.
 * This function alone cannot admit a run or launch a writer. */
import assert from 'node:assert/strict';
import {lstatSync} from 'node:fs';
import {join} from 'node:path';
import type {QaRun} from './qa-executor';
import {PE_BASE,PE_BASE_SHA,PE_DELTA,PE_BINDING,PE_DRAFT,PE_FIXED,PE_PDF,PE_PDF_SHA,readReviewedPeControl,validatePeControls} from './qa-reviewed-pe-plan';

const GiB=1024**3;
const names:Record<string,string>={base:PE_BASE,delta:PE_DELTA,binding:PE_BINDING,draft:PE_DRAFT,pdf:PE_PDF};

export function planReviewedPe(qa:QaRun,createdAt:string,pipelineSha:string,runtimeIdentity:string){
 assert.equal(qa.record.kind,'reviewed-pe');const budget=qa.record.budget;
 assert.ok(budget&&(budget.reserve_bytes??0)>=20*GiB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GiB,'PE receipt capacity reservation missing');
 assert.ok(Number.isFinite(Date.parse(createdAt))&&new Date(createdAt).toISOString()===createdAt,'Invalid PE creation time');
 assert.match(pipelineSha,/^[a-f0-9]{64}$/);assert.ok(runtimeIdentity.length>0&&runtimeIdentity.length<=2000);
 const child=join(qa.directory,'receipt-workspace'),rows=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===child);
 assert.equal(rows.length,1);const row=rows[0],info=lstatSync(child,{bigint:true});
 assert.ok(row.owned&&row.disposition==='retain'&&row.status==='created'&&info.isDirectory()&&!info.isSymbolicLink()&&(info.mode&0o777n)===0o700n&&
  (process.getuid===undefined||info.uid===BigInt(process.getuid()))&&String(info.dev)===row.metadata?.device&&String(info.ino)===row.metadata?.inode,'PE workspace identity mismatch');
 assert.match(String(qa.record.inputs.reviewed_pe_materialization_plan_sha256),/^[a-f0-9]{64}$/,'PE materialization missing');
 const growth=qa.record.inputs.reviewed_pe_estimated_growth_bytes;
 assert.ok(typeof growth==='number'&&Number.isSafeInteger(growth)&&growth>=4*GiB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=growth,'PE materialization exceeds budget');
 const values:Record<string,string|boolean>={reviewed_pe_request:'pe-ei-reviewed-v1',receipt_child_workspace:true,reviewed_pe_created_at:createdAt,reviewed_pe_pipeline_sha256:pipelineSha,reviewed_pe_runtime_identity:runtimeIdentity};
 const controls:Record<string,Buffer>={};
 for(const [key,name] of Object.entries(names)){
  const expected=PE_FIXED[name];assert.ok(expected,'Missing fixed PE pin');const path=join(child,name);
  assert.equal(qa.record.resources.filter(r=>r.kind==='reviewed-input-file'&&r.path===path&&r.owned&&r.disposition==='retain'&&r.status==='retained'&&r.metadata?.sha256===expected).length,1,'PE input not retained');
  controls[key]=readReviewedPeControl(child,name,expected);
  values[`reviewed_pe_${key}_path`]=name;values[`reviewed_pe_${key}_sha256`]=expected;
 }
 assert.equal(PE_FIXED[PE_BASE],PE_BASE_SHA);assert.equal(PE_FIXED[PE_PDF],PE_PDF_SHA);
 validatePeControls(JSON.parse(controls.base.toString('utf8')),JSON.parse(controls.delta.toString('utf8')),
  JSON.parse(controls.binding.toString('utf8')),JSON.parse(controls.draft.toString('utf8')));
 qa.setInputs(values);qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
}
