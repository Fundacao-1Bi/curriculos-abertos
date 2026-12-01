import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtemp,mkdir,readFile,rm,writeFile} from 'node:fs/promises';
import {relative,resolve} from 'node:path';
import {DomainError} from '../src/domain/errors';
import {verifyCandidateReconciliationOverlay} from '../src/domain/reconciliation-overlay';
import {ingestionTargetSources} from '../src/worker/jobs';

const sha=(value:string|Buffer)=>createHash('sha256').update(value).digest('hex');
const targets=[
 'sp-curriculo-eief-isbn',
 'sp-curriculo-em-isbn',
 'sp-educacao-digital-midiatica-2026',
 'sp-seduc156-corpo-2026',
 'sp-seduc156-anexos-matrizes-2026'
].sort();

test('SP admin ingestion accepts exactly its five registered sources as one target scope',async()=>{
 assert.deepEqual(await ingestionTargetSources(undefined,[...targets].reverse()),targets);
 await assert.rejects(()=>ingestionTargetSources(targets[0],targets),error=>error instanceof DomainError&&error.code==='INVALID_SOURCE_SCOPE');
 await assert.rejects(()=>ingestionTargetSources(undefined,[...targets,targets[0]]),error=>error instanceof DomainError&&error.code==='INVALID_SOURCE_SCOPE');
 await assert.rejects(()=>ingestionTargetSources(undefined,[...targets,'unknown-source']),error=>error instanceof DomainError&&error.code==='INVALID_SOURCE_SCOPE');
});

test('candidate reconciliation overlay binds exact base, targets, and receipt bytes',async()=>{
 const jobs=resolve('var/jobs');await mkdir(jobs,{recursive:true});
 const fixture=await mkdtemp(resolve(jobs,'overlay-contract-'));
 try{
  const overlay=resolve(fixture,'reconciliation');await mkdir(overlay);
  const root=relative(process.cwd(),overlay),base='ca-overlay-fixture',baseSha='a'.repeat(64),receiptBytes=Buffer.from(JSON.stringify({source_id:targets[0],artifact_sha256:'b'.repeat(64),extraction_revision:'fixture'}));
  await writeFile(resolve(overlay,`${targets[0]}.json`),receiptBytes);
  const manifest={schema:'curriculos/reconciliation-overlay-v1',root,base_publication:base,base_artifact_sha256:baseSha,target_source_ids:[targets[0]],receipts:[{source_id:targets[0],path:`${targets[0]}.json`,sha256:sha(receiptBytes)}],inheritance:'All other source receipts inherit from active reconciliation.',active_reconciliation_modified:false};
  const manifestBytes=Buffer.from(JSON.stringify(manifest));await writeFile(resolve(overlay,'manifest.json'),manifestBytes);
  const pin={root,manifest_sha256:sha(manifestBytes)};
  const verified=await verifyCandidateReconciliationOverlay({pin,base_publication:base,base_artifact_sha256:baseSha,target_source_ids:[targets[0]]});
  assert.equal(verified.manifest_sha256,pin.manifest_sha256);assert.deepEqual(verified.receipt_sha256,{[targets[0]]:sha(receiptBytes)});
  await assert.rejects(()=>verifyCandidateReconciliationOverlay({pin,base_publication:base,base_artifact_sha256:'c'.repeat(64),target_source_ids:[targets[0]]}),error=>error instanceof DomainError&&error.code==='RECONCILIATION_OVERLAY_SCOPE_MISMATCH');
  await assert.rejects(()=>verifyCandidateReconciliationOverlay({pin,base_publication:base,base_artifact_sha256:baseSha,target_source_ids:targets}),error=>error instanceof DomainError&&error.code==='RECONCILIATION_OVERLAY_SCOPE_MISMATCH');
  await writeFile(resolve(overlay,`${targets[0]}.json`),Buffer.concat([receiptBytes,Buffer.from(' ')]));
  await assert.rejects(()=>verifyCandidateReconciliationOverlay({pin,base_publication:base,base_artifact_sha256:baseSha,target_source_ids:[targets[0]]}),error=>error instanceof DomainError&&error.code==='RECONCILIATION_OVERLAY_RECEIPT_HASH_MISMATCH');
  assert.equal((await readFile(resolve(overlay,'manifest.json'))).length,manifestBytes.length);
 }finally{await rm(fixture,{recursive:true,force:true});}
});
