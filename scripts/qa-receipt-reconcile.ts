/** Descriptor-anchored, read-only inventory of interrupted receipt intents. */
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {basename,dirname,join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import type {QaProcessIdentity,QaResource} from './qa-executor';

/** Intent records planned paths, never proof of ownership or cleanup authority. */
export function discoverReceiptIntentResources(rootInput:string,runId:string,resources:readonly QaResource[],owner:QaProcessIdentity):QaResource[]{
 const root=resolve(rootInput),runDirectory=join(root,'var/jobs',runId),journals:{name:string}[]=[],processes:{child?:string;ready?:string}[]=[],workspaces:Record<string,unknown>[]=[];
 for(const resource of resources){
  if(resource.kind==='receipt-journal'){
   assert.ok(resource.owned&&resource.disposition==='retain'&&typeof resource.path==='string','Untrusted receipt journal declaration');
   const path=resolve(resource.path);assert.equal(dirname(path),runDirectory,'Unexpected receipt journal path');journals.push({name:basename(path)});
  }
  if(resource.kind==='receipt-workspace'){
   assert.ok(typeof resource.path==='string'&&resolve(resource.path)===join(runDirectory,'receipt-workspace'),'Unexpected receipt workspace path');
   workspaces.push({path:resource.path,owned:resource.owned,disposition:resource.disposition,status:resource.status,device:resource.metadata?.device,inode:resource.metadata?.inode});
  }
  if(resource.kind==='process'&&resource.owned){
   const child=resource.metadata?.watchdog_child_path,ready=resource.metadata?.watchdog_ready_path;
   const checked=(value:unknown)=>{if(value===undefined)return undefined;assert.equal(typeof value,'string');const path=resolve(value as string);assert.equal(dirname(path),runDirectory,'Unexpected watchdog proof path');return basename(path);};
   processes.push({child:checked(child),ready:checked(ready)});
  }
 }
 if(!journals.length)return [];
 const script=fileURLToPath(new URL('./qa-receipt-snapshot.py',import.meta.url));
 const claim=fileURLToPath(new URL('../pipeline/receipt_claim.py',import.meta.url));
 const digest=(path:string)=>createHash('sha256').update(readFileSync(path)).digest('hex');
 const scriptHash=digest(script),claimHash=digest(claim);
 const result=spawnSync('python3',[script],{input:JSON.stringify({root,run_id:runId,owner,journals,processes,workspaces}),encoding:'utf8',timeout:30000,maxBuffer:8*1024*1024});
 assert.equal(result.status,0,`Receipt snapshot failed: ${(result.stderr||result.error?.message||'unknown error').slice(0,1000)}`);
 assert.equal(digest(script),scriptHash,'Receipt snapshot verifier changed during inspection');assert.equal(digest(claim),claimHash,'Receipt plan validator changed during inspection');
 const payload=JSON.parse(result.stdout) as {resources:Record<string,unknown>[]};assert.ok(Array.isArray(payload.resources));
 return payload.resources.map(row=>{
  assert.ok(typeof row.path==='string'&&typeof row.publication==='string'&&typeof row.exists==='boolean');
  assert.ok(typeof row.journal_sha256==='string'&&typeof row.plan_sha256==='string'&&Number.isSafeInteger(row.owner_pid));
  return {kind:'receipt-intent-output',id:'receipt-intent:'+row.path,path:resolve(root,row.path),owned:false,disposition:'retain',status:'retained',metadata:{publication:row.publication,planned:true,observed_exists:row.exists,observed_size:Number(row.size),observed_type:String(row.type),observed_dev:String(row.dev),observed_ino:String(row.ino),observed_mtime_ns:String(row.mtime_ns),observed_ctime_ns:String(row.ctime_ns),observed_sha256:String(row.sha256??''),journal_sha256:row.journal_sha256,plan_sha256:row.plan_sha256,owner_pid:Number(row.owner_pid),snapshot_verifier_sha256:scriptHash,plan_validator_sha256:claimHash,ownership:'not inferred from intent'}} satisfies QaResource;
 });
}

/** Explicit, one-run adjudication. Never treats an absent intent as general success. */
export function discoverReviewedToPreclaim(rootInput:string,runId:string,resources:readonly QaResource[],status:string,pipelineSha256:unknown):QaResource[]{
 const root=resolve(rootInput),runDirectory=join(root,'var/jobs',runId);
 assert.equal(runId,'qa-reviewed-to-3a82cb37-3727-48fa-af80-76d59e64309d','Pre-claim adjudication is not authorized for this run');
 const workspace=resources.filter(r=>r.kind==='receipt-workspace');
 const journals=resources.filter(r=>r.kind==='receipt-journal');
 assert.ok(workspace.length===1&&workspace[0].owned&&workspace[0].disposition==='retain'&&workspace[0].status==='created');
 assert.ok(journals.length===1&&journals[0].owned&&journals[0].status==='planned'&&journals[0].path===join(runDirectory,'receipt-intent.json'));
 const inputs=resources.filter(r=>r.kind==='reviewed-input-file'||r.kind==='reviewed-input-directory').map(r=>{
  assert.ok(r.owned&&r.disposition==='retain'&&r.status==='retained'&&typeof r.path==='string','Untrusted materialized input');
  return {kind:r.kind,path:r.path,bytes:r.metadata?.bytes??null,sha256:r.metadata?.sha256??null};
 });
 const script=fileURLToPath(new URL('./qa-preclaim-adjudicate.py',import.meta.url));
 const scriptHash=createHash('sha256').update(readFileSync(script)).digest('hex');
 const result=spawnSync('python3',[script],{input:JSON.stringify({root,run_id:runId,status,pipeline_sha256:pipelineSha256,device:workspace[0].metadata?.device,inode:workspace[0].metadata?.inode,inputs}),encoding:'utf8',timeout:120000,maxBuffer:1024*1024});
 assert.equal(result.status,0,`Pre-claim adjudication failed: ${(result.stderr||result.error?.message||'unknown error').slice(0,1000)}`);
 assert.equal(createHash('sha256').update(readFileSync(script)).digest('hex'),scriptHash,'Pre-claim adjudicator changed during inspection');
 const rows=JSON.parse(result.stdout).resources as Array<Record<string,unknown>>;assert.ok(Array.isArray(rows));
 return rows.map(row=>{
  assert.ok(typeof row.path==='string'&&typeof row.type==='string');
  const path=join(runDirectory,'receipt-workspace',row.path as string);
  return {kind:'receipt-intent-output',id:'preclaim:'+path,path,owned:false,disposition:'retain',status:'retained',metadata:{observed_exists:true,observed_size:Number(row.size),observed_type:String(row.type),observed_dev:String(row.dev),observed_ino:String(row.ino),observed_mtime_ns:String(row.mtime_ns),observed_ctime_ns:String(row.ctime_ns),observed_sha256:String(row.sha256),phase_proof:'reviewed-to-preclaim-failure-v1',snapshot_verifier_sha256:scriptHash,ownership:'not inferred from inspection'}} satisfies QaResource;
 });
}
