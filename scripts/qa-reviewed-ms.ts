/** Bind a reviewed MS receipt request under an already admitted QaRun.
 * This is a preparation primitive, not an executable national QA entrypoint. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {lstatSync,readFileSync,realpathSync} from 'node:fs';
import {join} from 'node:path';
import type {QaRun} from './qa-executor';
import {MS_BASE,MS_DELTA,MS_BINDING,MS_FIXED,msDocumentaryPins} from './qa-reviewed-ms-plan';

const GIB=1024**3;
const pins:Record<string,[string,string]>={
 base:[MS_BASE,'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'],
 delta:[MS_DELTA,'95743df01cf3cda163157772a14c8a47d2498511e6a879cbc92514aafbfb6091'],
 binding:[MS_BINDING,'f017d4f7265582e40d1f6ea4dd1b4adcbb63c2559725afdc2cabd7283ec7dbc6'],
};
const sha=(bytes:Buffer)=>createHash('sha256').update(bytes).digest('hex');
export function planReviewedMs(qa:QaRun,createdAt:string,reviewedPipelineSha256:string,runtimeIdentity:string){
 const budget=qa.record.budget;
 assert.ok(budget&&(budget.reserve_bytes??0)>=20*GIB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GIB,'MS receipt budget missing');
 assert.ok(Number.isFinite(Date.parse(createdAt))&&new Date(createdAt).toISOString()===createdAt,'Invalid creation time');
 assert.match(reviewedPipelineSha256,/^[0-9a-f]{64}$/);assert.ok(runtimeIdentity.length>0&&runtimeIdentity.length<=2000);
 const child=join(qa.directory,'receipt-workspace');const entries=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===child);
 assert.equal(entries.length,1);const row=entries[0],info=lstatSync(child,{bigint:true});
 assert.ok(row.owned&&row.disposition==='retain'&&row.status==='created'&&info.isDirectory()&&!info.isSymbolicLink()&&(info.mode&0o777n)===0o700n&&(process.getuid===undefined||info.uid===BigInt(process.getuid()))&&String(info.dev)===row.metadata?.device&&String(info.ino)===row.metadata?.inode,'Child identity mismatch');
 assert.match(String(qa.record.inputs.reviewed_ms_materialization_plan_sha256),/^[0-9a-f]{64}$/,'MS inputs were not materialized');
 const growth=qa.record.inputs.reviewed_ms_estimated_growth_bytes;
 assert.ok(typeof growth==='number'&&Number.isSafeInteger(growth)&&growth>=4*GIB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=growth,'MS materialization exceeds budget');
 const values:Record<string,string|boolean>={reviewed_ms_request:'ms-ei-reviewed-v1',receipt_child_workspace:true,reviewed_ms_created_at:createdAt,reviewed_ms_pipeline_sha256:reviewedPipelineSha256,reviewed_ms_runtime_identity:runtimeIdentity};
 for(const [key,[name,expected]] of Object.entries(pins)){
  const path=join(child,name);assert.equal(realpathSync(path),path);assert.ok(lstatSync(path).isFile());assert.equal(sha(readFileSync(path)),expected,`MS ${key} changed`);
  const resources=qa.record.resources.filter(r=>r.kind==='reviewed-input-file'&&r.path===path&&r.owned&&r.disposition==='retain'&&r.status==='retained'&&r.metadata?.sha256===expected);
  assert.equal(resources.length,1,`MS ${key} is not retained`);values[`reviewed_ms_${key}_path`]=name;values[`reviewed_ms_${key}_sha256`]=expected;
 }
 // The authenticated binding and proposal select documentary dependencies;
 // require the fixed peer reviews and every selected dependency to be retained.
 const binding=JSON.parse(readFileSync(join(child,MS_BINDING),'utf8'));
 const delta=JSON.parse(readFileSync(join(child,MS_DELTA),'utf8'));
 for(const [name,expected] of [...Object.entries(MS_FIXED),...msDocumentaryPins(binding,delta)]){
  const path=join(child,name);assert.equal(realpathSync(path),path);assert.ok(lstatSync(path).isFile());assert.equal(sha(readFileSync(path)),expected,`MS documentary input changed: ${name}`);
  assert.equal(qa.record.resources.filter(r=>r.kind==='reviewed-input-file'&&r.path===path&&r.owned&&r.disposition==='retain'&&r.status==='retained'&&r.metadata?.sha256===expected).length,1,`MS documentary input is not retained: ${name}`);
 }
 qa.setInputs(values);
 qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
}
