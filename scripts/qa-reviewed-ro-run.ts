/** Prepared RO orchestration; deliberately closed until supervised planning,
 * materialization and worker/claim have been verified together. */
import assert from 'node:assert/strict';
import {QaExecutor,type HostReceiptProject} from './qa-executor';

const GiB=1024**3;
export interface ReviewedRoRunOptions {owner:string;reviewedPipelineSha256:string;growthBytes:number;hostReceiptProjects:HostReceiptProject[];}
export function validateReviewedRoRunOptions(o:ReviewedRoRunOptions){
 assert.ok(typeof o.owner==='string'&&o.owner.trim(),'RO retention owner required');
 assert.match(o.reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 assert.ok(Number.isSafeInteger(o.growthBytes)&&o.growthBytes>=4*GiB&&o.growthBytes<=Number.MAX_SAFE_INTEGER-20*GiB,'Calculated RO growth budget required');
 assert.ok(Array.isArray(o.hostReceiptProjects)&&o.hostReceiptProjects.length===2&&new Set(o.hostReceiptProjects.map(x=>x.name)).size===2);
 assert.ok(o.hostReceiptProjects.every(x=>/^curriculos-abertos-clean-[a-z0-9-]+$/.test(x.name)&&/^[a-f0-9]{64}$/.test(x.identity_sha256)));
}
export async function runReviewedRo(options:ReviewedRoRunOptions,_executor=new QaExecutor()):Promise<never>{
 validateReviewedRoRunOptions(options);
 throw Error('RO reviewed receipt planning and materialization are not implemented');
}
