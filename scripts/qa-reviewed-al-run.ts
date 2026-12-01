/** Prepared AL orchestration. No receipt can be started through this entry
 * until materialization and the worker/claim path have been reviewed together. */
import assert from 'node:assert/strict';
import {QaExecutor,type HostReceiptProject} from './qa-executor';

const GIB=1024**3;
export interface ReviewedAlRunOptions {
 owner:string;
 reviewedPipelineSha256:string;
 growthBytes:number;
 hostReceiptProjects:HostReceiptProject[];
}
export function validateReviewedAlRunOptions(options:ReviewedAlRunOptions){
 assert.ok(typeof options.owner==='string'&&options.owner.trim(),'AL retention owner required');
 assert.match(options.reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 assert.ok(Number.isSafeInteger(options.growthBytes)&&options.growthBytes>=4*GIB&&options.growthBytes<=Number.MAX_SAFE_INTEGER-20*GIB,'Calculated AL growth budget required');
 assert.ok(Array.isArray(options.hostReceiptProjects)&&options.hostReceiptProjects.length===2&&new Set(options.hostReceiptProjects.map(x=>x.name)).size===2);
 assert.ok(options.hostReceiptProjects.every(x=>/^curriculos-abertos-clean-[a-z0-9-]+$/.test(x.name)&&/^[a-f0-9]{64}$/.test(x.identity_sha256)));
}
export async function runReviewedAl(options:ReviewedAlRunOptions,_executor=new QaExecutor()):Promise<never>{
 validateReviewedAlRunOptions(options);
 throw Error('AL reviewed receipt planning and materialization are not yet enabled');
}
