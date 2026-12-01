/** Bind a reviewed MT receipt request inside an already admitted QaRun.
 * This function alone cannot admit a run or launch a writer. */
import assert from 'node:assert/strict';
import {lstatSync} from 'node:fs';
import {join} from 'node:path';
import type {QaRun} from './qa-executor';
import {MT_BASE,MT_BASE_SHA,MT_DELTA,MT_AGE_DELTA,MT_FIXED,MT_PDF,MT_PDF_SHA,readReviewedMtControl,validateMtControls} from './qa-reviewed-mt-plan';

const GiB=1024**3;
const names:Record<string,string>={base:MT_BASE,delta:MT_DELTA,age_delta:MT_AGE_DELTA,pdf:MT_PDF,
 proposal:'docs/evidence/source-audit-mt-ei-progressive-20261105/page43-six-proposal.json',
 inventory:'docs/evidence/source-audit-mt-ei-progressive-20261105/global-reference-inventory-20261105.json',
 relation_audit:'docs/evidence/source-audit-mt-ei-progressive-20261105/relation-scope-audit-v2-20261105.json',
 relation_plan:'docs/evidence/source-audit-mt-ei-progressive-20261105/relation-preservation-plan-20261105.json'};

export function planReviewedMt(qa:QaRun,createdAt:string,pipelineSha:string,runtimeIdentity:string){
 assert.equal(qa.record.kind,'reviewed-mt');const budget=qa.record.budget;
 assert.ok(budget&&(budget.reserve_bytes??0)>=20*GiB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GiB,'MT receipt capacity reservation missing');
 assert.ok(Number.isFinite(Date.parse(createdAt))&&new Date(createdAt).toISOString()===createdAt,'Invalid MT creation time');
 assert.match(pipelineSha,/^[a-f0-9]{64}$/);assert.ok(runtimeIdentity.length>0&&runtimeIdentity.length<=2000);
 const child=join(qa.directory,'receipt-workspace'),rows=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===child);
 assert.equal(rows.length,1);const row=rows[0],info=lstatSync(child,{bigint:true});
 assert.ok(row.owned&&row.disposition==='retain'&&row.status==='created'&&info.isDirectory()&&!info.isSymbolicLink()&&(info.mode&0o777n)===0o700n&&
  (process.getuid===undefined||info.uid===BigInt(process.getuid()))&&String(info.dev)===row.metadata?.device&&String(info.ino)===row.metadata?.inode,'MT workspace identity mismatch');
 assert.match(String(qa.record.inputs.reviewed_mt_materialization_plan_sha256),/^[a-f0-9]{64}$/,'MT materialization missing');
 const growth=qa.record.inputs.reviewed_mt_estimated_growth_bytes;
 assert.ok(typeof growth==='number'&&Number.isSafeInteger(growth)&&growth>=4*GiB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=growth,'MT materialization exceeds budget');
 const values:Record<string,string|boolean>={reviewed_mt_request:'mt-ei-reviewed-v1',receipt_child_workspace:true,reviewed_mt_created_at:createdAt,reviewed_mt_pipeline_sha256:pipelineSha,reviewed_mt_runtime_identity:runtimeIdentity};
 const controlBytes=new Map<string,Buffer>();
 for(const [key,name] of Object.entries(names)){
  const expected=MT_FIXED[name];assert.ok(expected,'Missing fixed MT pin');const path=join(child,name);
  const bytes=readReviewedMtControl(child,name,expected);if(name===MT_BASE||name===MT_DELTA)controlBytes.set(name,bytes);
  assert.equal(qa.record.resources.filter(r=>r.kind==='reviewed-input-file'&&r.path===path&&r.owned&&r.disposition==='retain'&&r.status==='retained'&&r.metadata?.sha256===expected).length,1,'MT input not retained');
  values[`reviewed_mt_${key}_path`]=name;values[`reviewed_mt_${key}_sha256`]=expected;
 }
 assert.equal(MT_FIXED[MT_BASE],MT_BASE_SHA);assert.equal(MT_FIXED[MT_PDF],MT_PDF_SHA);
 const base=controlBytes.get(MT_BASE),delta=controlBytes.get(MT_DELTA);assert.ok(base&&delta,'MT reviewed controls missing');
 validateMtControls(JSON.parse(base.toString('utf8')),JSON.parse(delta.toString('utf8')));
 qa.setInputs(values);qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
}
