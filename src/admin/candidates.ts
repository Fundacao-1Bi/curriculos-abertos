import {pool} from '../db/client';
import {createHash} from 'node:crypto';
import {lstat,readFile,realpath,stat} from 'node:fs/promises';
import {isAbsolute,relative,resolve,sep} from 'node:path';
import {getPublicationInternal,searchLearningsInternal} from '../domain/service';
import {publishGlobalIngestionUpdate,revalidatePersistedGlobalIngestionCoverage,verifyGlobalIngestionPreservation} from '../domain/ingestion-update';
import {verifyCandidateReconciliationOverlay} from '../domain/reconciliation-overlay';
import {loadBundleFile} from '../domain/bundle-file';
import {verifyShardedManifest,verifyShardedPublicationInDatabase,type ShardedManifest} from '../domain/shards';
import {currentCoverageScopeInventory} from '../domain/ingestion-coverage';
import {audit,AdminError,type Actor} from './auth';
import {assertPreparedRawSourceUpdateManifest,parsePreparedCandidateEvidence,rawArtifactPublicationMatches} from './prepared-candidate-evidence';

const sha256=(value:string|Buffer)=>createHash('sha256').update(value).digest('hex');
const stable=(value:unknown):string=>Array.isArray(value)?'['+value.map(stable).join(',')+']':value&&typeof value==='object'?'{'+Object.entries(value as Record<string,unknown>).sort(([a],[b])=>a.localeCompare(b)).map(([key,item])=>JSON.stringify(key)+':'+stable(item)).join(',')+'}':JSON.stringify(value)??'null';
type PreparedArtifactRequest={evidence_path:string;evidence_sha256:string};
function validDigest(value:unknown):value is string{return typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);}
function candidateOverlayEvidenceRoot(){
 const workspace=resolve(process.cwd()),configured=process.env.CANDIDATE_RECONCILIATION_ROOT,root=resolve(workspace,configured??'var/candidate-reconciliation'),relativeRoot=relative(workspace,root).split(sep).join('/');
 return relativeRoot==='var/candidate-reconciliation'?relativeRoot:null;
}
async function readPreparedEvidence(request:PreparedArtifactRequest,id:string){
 const overlayRoot=candidateOverlayEvidenceRoot(),allowedRoot=request?.evidence_path?.startsWith('var/jobs/')?'var/jobs':overlayRoot&&request?.evidence_path?.startsWith(`${overlayRoot}/`)?overlayRoot:null;
 if(!request||typeof request.evidence_path!=='string'||!validDigest(request.evidence_sha256)||isAbsolute(request.evidence_path)||request.evidence_path.split(/[\\/]/).includes('..')||!allowedRoot)throw new AdminError(422,'prepared_evidence_path_invalid','Recibo preparado deve permanecer sob var/jobs/ ou na raiz do overlay candidato montado como somente leitura.');
 const workspace=resolve(process.cwd()),jobsRoot=resolve(workspace,allowedRoot),path=resolve(workspace,request.evidence_path),rel=relative(jobsRoot,path);
 if(rel===''||rel==='..'||rel.startsWith('..'+sep)||isAbsolute(rel))throw new AdminError(422,'prepared_evidence_path_invalid','Recibo preparado escapou de var/jobs/.');
 let current=jobsRoot;for(const part of rel.split(sep)){current=resolve(current,part);const info=await lstat(current);if(info.isSymbolicLink())throw new AdminError(422,'prepared_evidence_symlink','Recibo preparado não pode percorrer links simbólicos.');}
 const [actualRoot,actualPath,info]=await Promise.all([realpath(jobsRoot),realpath(path),stat(path)]);
 if(actualRoot!==jobsRoot||actualPath!==path||!info.isFile())throw new AdminError(422,'prepared_evidence_path_invalid','Recibo preparado precisa ser um arquivo regular dentro de var/jobs/.');
 const bytes=await readFile(path);if(sha256(bytes)!==request.evidence_sha256)throw new AdminError(409,'prepared_evidence_hash_mismatch','Hash do recibo preparado diverge do pin enviado.');
 let parsed:unknown;try{parsed=JSON.parse(bytes.toString('utf8'));}catch{throw new AdminError(422,'prepared_evidence_invalid','Recibo preparado não contém JSON válido.');}
 let evidence;try{evidence=parsePreparedCandidateEvidence(parsed,id);}catch(error){throw new AdminError(409,'prepared_evidence_invalid',error instanceof Error?error.message:'Recibo preparado inválido.');}
 return{evidence,evidence_path:request.evidence_path,evidence_sha256:request.evidence_sha256,receipt:parsed as Record<string,unknown>};
}
function safeBundlePath(path:string){return typeof path==='string'&&!isAbsolute(path)&&path.startsWith('data/bundles/')&&!path.split(/[\\/]/).includes('..');}
async function readSafeWorkspaceFile(relativePath:string,relativeRoot:string){
 if(isAbsolute(relativePath)||relativePath.split(/[\\/]/).includes('..')||!relativePath.startsWith(`${relativeRoot}/`))throw new AdminError(422,'prepared_evidence_path_invalid',`Arquivo pinado deve permanecer sob ${relativeRoot}/.`);
 const workspace=resolve(process.cwd()),root=resolve(workspace,relativeRoot),path=resolve(workspace,relativePath),rel=relative(root,path);
 if(rel===''||rel==='..'||rel.startsWith('..'+sep)||isAbsolute(rel))throw new AdminError(422,'prepared_evidence_path_invalid',`Arquivo pinado escapou de ${relativeRoot}/.`);
 let current=root;for(const part of rel.split(sep)){current=resolve(current,part);const info=await lstat(current);if(info.isSymbolicLink())throw new AdminError(422,'prepared_evidence_symlink','Evidência pinada não pode percorrer links simbólicos.');}
 const [actualRoot,actualPath,info]=await Promise.all([realpath(root),realpath(path),stat(path)]);
 if(actualRoot!==root||actualPath!==path||!info.isFile())throw new AdminError(422,'prepared_evidence_path_invalid','Evidência pinada precisa ser arquivo regular no diretório permitido.');
 return readFile(path);
}

/** Distinct route for a private, prepared artifact with an independently pinned closeout. */
async function assertPreparedCandidate(id:string,request:PreparedArtifactRequest){
 const pinned=await readPreparedEvidence(request,id);
 const row=(await pool.query(`SELECT p.id,p.sha256,p.artifact_manifest_sha256,p.payload,p.item_count,p.source_count,p.relation_count,v.status AS visibility
  FROM publications p JOIN publication_visibility v ON v.publication_id=p.id WHERE p.id=$1`,[id])).rows[0];
 if(!row)throw new AdminError(404,'candidate_not_found','Publicação preparada não existe no banco local.');
 const successfulJob=await pool.query("SELECT 1 FROM jobs WHERE type='ingest' AND status='succeeded' AND result->>'publication'=$1 AND result->'import_receipt' IS NOT NULL LIMIT 1",[id]);
 if(successfulJob.rowCount)throw new AdminError(409,'prepared_route_not_applicable','Candidato com recibo de ingestão deve seguir o fluxo normal de validação.');
 const e=pinned.evidence,receipt=pinned.receipt,stored=(row.payload??{}) as Record<string,unknown>,scope=stored.update_scope as Record<string,unknown>|undefined;
 if(row.visibility!=='prepared'||row.sha256!==e.artifact_sha256||row.artifact_manifest_sha256!==e.artifact_sha256||row.item_count!==e.item_count||row.source_count!==e.source_count||row.relation_count!==e.relation_count||stored.id!==id)throw new AdminError(409,'prepared_candidate_database_mismatch','Estado, hash ou contagens da publicação preparada divergem do recibo.');
 if(scope?.mode!=='base-plus-source-update'||scope.base_publication!==e.base_publication||scope.base_publication_sha256!==e.base_sha256||scope.base_artifact_sha256!==e.base_sha256||scope.raw_publication!==e.raw_publication||scope.raw_artifact_sha256!==e.raw_sha256||JSON.stringify(scope.target_source_ids)!==JSON.stringify(e.target_source_ids))throw new AdminError(409,'prepared_candidate_scope_mismatch','Escopo persistido da publicação diverge do recibo preparado.');
 const scopeOverlay=scope.reconciliation_overlay as Record<string,unknown>|undefined;
 if(!scopeOverlay||scopeOverlay.root!==e.overlay_root||scopeOverlay.manifest_sha256!==e.overlay_manifest_sha256||stable(scopeOverlay.receipt_sha256)!==stable(e.overlay_receipt_sha256))throw new AdminError(409,'prepared_candidate_overlay_mismatch','Overlay persistido diverge do recibo preparado.');
 const rawEvidence=receipt.raw_receipt as Record<string,unknown>|undefined,global=receipt.global_preservation as Record<string,unknown>,baseRecord=(await pool.query('SELECT sha256,artifact_manifest_sha256 FROM publications WHERE id=$1',[e.base_publication])).rows[0];
 if(!rawEvidence||rawEvidence.publication!==e.raw_publication||rawEvidence.sha256!==e.raw_sha256||stable(rawEvidence.target_source_ids)!==stable(e.target_source_ids)||global?.candidate_publication!==id||global.base_publication!==e.base_publication)throw new AdminError(409,'prepared_raw_receipt_mismatch','Recibo RAW ou prova de preservação diverge do closeout.');
 if(!baseRecord||baseRecord.sha256!==e.base_sha256||baseRecord.artifact_manifest_sha256!==e.base_sha256)throw new AdminError(409,'prepared_candidate_base_mismatch','Base fixada não corresponde ao artefato persistido.');
 const baseLoaded=await loadBundleFile(resolve('data/bundles',`${e.base_publication}.manifest.json`),{root:resolve('data/bundles'),expected:{sha256:e.base_sha256}});
 if((baseLoaded.bundle as unknown as ShardedManifest).id!==e.base_publication)throw new AdminError(409,'prepared_base_manifest_mismatch','Manifesto local da base não corresponde à publicação fixada.');
 const rawLoaded=await loadBundleFile(resolve('data/bundles',`${e.raw_publication}.manifest.json`),{root:resolve('data/bundles'),expected:{sha256:e.raw_sha256}}),rawManifest=rawLoaded.bundle as unknown as ShardedManifest;
 await verifyShardedManifest(rawManifest,resolve('data/bundles'));
 if(!safeBundlePath(e.manifest_path))throw new AdminError(422,'prepared_manifest_path_invalid','Manifesto preparado precisa estar sob data/bundles/.');
 const manifestPath=resolve(process.cwd(),e.manifest_path),loaded=await loadBundleFile(manifestPath,{root:resolve('data/bundles'),expected:{sha256:e.artifact_sha256}}),manifest=loaded.bundle as unknown as ShardedManifest;
 if(manifest.id!==id||manifest.item_count!==e.item_count||manifest.source_count!==e.source_count||manifest.relation_count!==e.relation_count||stable(manifest)!==stable(storedPayloadManifest(stored)))throw new AdminError(409,'prepared_manifest_binding_mismatch','Manifesto local diverge da publicação ou de suas contagens.');
 await verifyShardedManifest(manifest,resolve('data/bundles'));
 try{assertPreparedRawSourceUpdateManifest(rawManifest,baseLoaded.bundle,manifest,e);}catch(error){throw new AdminError(409,'prepared_raw_manifest_mismatch',error instanceof Error?error.message:'Manifesto RAW diverge da base ou do candidato.');}
 const targetSet=new Set(e.target_source_ids),targetSources=manifest.sources.filter(source=>targetSet.has(source.id));
 if(targetSources.length!==targetSet.size||targetSources.some(source=>source.uf!=='SP'||source.mandatory===false))throw new AdminError(409,'prepared_target_inventory_mismatch','Fontes alvo não correspondem ao inventário obrigatório de SP.');
 const expectedInventory=currentCoverageScopeInventory(manifest.sources,new Set(['SP']));
 const spRows=manifest.coverage.filter(value=>(value as Record<string,unknown>).uf==='SP').map(value=>value as Record<string,unknown>);
 const spKeys=spRows.map(value=>JSON.stringify([value.uf,value.stage,value.component??null]));
 if(spKeys.length!==expectedInventory.keys.size||new Set(spKeys).size!==spKeys.length||spKeys.some(key=>!expectedInventory.keys.has(key)))throw new AdminError(409,'prepared_sp_scope_inventory_mismatch','Escopos SP do artefato não cobrem exatamente o inventário de fontes vigente.');
 for(const scopeRow of spRows){
  const key=JSON.stringify([scopeRow.uf,scopeRow.stage,scopeRow.component??null]),proof=scopeRow.coverage_revalidation as Record<string,unknown>|undefined,expectedSources=expectedInventory.sourceIdsByKey.get(key)??[];
  if(scopeRow.ready!==true||scopeRow.reconciled!==true||!Array.isArray(scopeRow.source_ids)||stable([...scopeRow.source_ids].sort())!==stable(expectedSources)||!proof||proof.ready!==true||proof.candidate_manifest_sha256!==e.checker_input_bundle_sha256||proof.report_path!==e.checker_path||proof.report_sha256!==e.checker_report_sha256)throw new AdminError(409,'prepared_sp_scope_not_ready','Prontidão SP detalhada ou sua prova pinada não está completa.');
 }
 if(Number(receipt.sp&&((receipt.sp as Record<string,unknown>).scope_count))!==expectedInventory.keys.size)throw new AdminError(409,'prepared_sp_scope_denominator_mismatch','Denominador do recibo não corresponde ao inventário atual de SP.');
 const overlay=await verifyCandidateReconciliationOverlay({pin:{root:e.overlay_root,manifest_sha256:e.overlay_manifest_sha256},base_publication:e.base_publication,base_artifact_sha256:e.base_sha256,target_source_ids:e.target_source_ids});
 if(stable(overlay.receipt_sha256)!==stable(e.overlay_receipt_sha256))throw new AdminError(409,'prepared_overlay_receipt_mismatch','Recibos de reconciliação atuais divergem do closeout pinado.');
 const reportBytes=await readSafeWorkspaceFile(e.checker_path,'var/ingestion-revalidation');if(sha256(reportBytes)!==e.checker_report_sha256)throw new AdminError(409,'prepared_checker_hash_mismatch','Hash do relatório original do checker diverge do closeout.');
 let report:Record<string,unknown>;try{report=JSON.parse(reportBytes.toString('utf8')) as Record<string,unknown>;}catch{throw new AdminError(422,'prepared_checker_invalid','Relatório do checker não contém JSON válido.');}
 if(report.publication!==id||report.bundle_sha256!==e.checker_input_bundle_sha256||!Array.isArray(report.scope_readiness))throw new AdminError(409,'prepared_checker_binding_mismatch','Relatório original do checker não se vincula ao candidato preliminar pinado.');
 const checkerScopes=new Map<string,Record<string,unknown>>();for(const value of report.scope_readiness){if(value&&typeof value==='object'&&!Array.isArray(value)){const scopeRow=value as Record<string,unknown>;checkerScopes.set(JSON.stringify([scopeRow.uf,scopeRow.stage,scopeRow.component??null]),scopeRow);}}
 for(const key of expectedInventory.keys){const scopeRow=checkerScopes.get(key);if(!scopeRow||scopeRow.uf!=='SP'||scopeRow.ready!==true||stable(Array.isArray(scopeRow.source_ids)?[...scopeRow.source_ids].sort():[])!==stable(expectedInventory.sourceIdsByKey.get(key)??[]))throw new AdminError(409,'prepared_checker_scope_mismatch','Relatório original não aprova exatamente o inventário detalhado de SP.');}
 const currentDefault=(await pool.query('SELECT publication_id FROM current_publication WHERE singleton=true')).rows[0]?.publication_id;
 if(currentDefault!==e.base_publication)throw new AdminError(409,'STALE_INGESTION_BASE','A publicação padrão mudou desde a composição preparada.');
 const preservation=await verifyGlobalIngestionPreservation(e.base_publication,id,e.target_source_ids,'curriculos-abertos:prepared-candidate-validator');
 const replay=await revalidatePersistedGlobalIngestionCoverage({manifest,filename:loaded.path,sha256:loaded.file_sha256,reconciliation_overlay:{root:e.overlay_root,manifest_sha256:e.overlay_manifest_sha256}});
 if(replay.scopes_checked!==expectedInventory.keys.size||replay.scopes_ready!==expectedInventory.keys.size||replay.reconciliation_manifest_sha256!==e.overlay_manifest_sha256||stable(replay.reconciliation_receipt_sha256)!==stable(e.overlay_receipt_sha256))throw new AdminError(409,'prepared_sp_revalidation_failed','Revalidação atual não aprovou todos os escopos SP afetados.');
 const currentReportBytes=await readSafeWorkspaceFile(replay.report_path,'var/ingestion-revalidation');if(sha256(currentReportBytes)!==replay.report_sha256)throw new AdminError(409,'prepared_current_checker_hash_mismatch','Hash da revalidação atual diverge do resultado retornado.');
 let currentReport:Record<string,unknown>;try{currentReport=JSON.parse(currentReportBytes.toString('utf8')) as Record<string,unknown>;}catch{throw new AdminError(422,'prepared_current_checker_invalid','Revalidação atual não contém JSON válido.');}
 const ufCoverage=Array.isArray(currentReport.coverage)?currentReport.coverage as Record<string,unknown>[]:[],spCoverage=ufCoverage.find(value=>value.uf==='SP'),spReady=ufCoverage.filter(value=>value.ready===true);
 const currentScopes=Array.isArray(currentReport.scope_readiness)?currentReport.scope_readiness as Record<string,unknown>[]:[],currentSpScopes=currentScopes.filter(value=>value.uf==='SP');
 if(currentReport.publication!==id||currentReport.bundle_sha256!==loaded.file_sha256||currentReport.passed!==false||currentReport.ufs_required!==27||ufCoverage.length!==27||spReady.length!==1||spCoverage?.ready!==true||currentSpScopes.length!==expectedInventory.keys.size||currentSpScopes.some(value=>value.ready!==true))throw new AdminError(409,'prepared_national_gate_mismatch','Checker atual não confirma SP pronta mantendo o gate nacional fechado em 1/27.');
 const client=await pool.connect();let dbProof:{counts:Record<string,number>;integrity:Record<string,number>},rawDatabasePublicationPresent=false;
 try{
  await client.query('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY');await client.query("SET LOCAL statement_timeout='120s'");
  const rawDatabaseRecord=(await client.query('SELECT sha256,artifact_manifest_sha256 FROM publications WHERE id=$1',[e.raw_publication])).rows[0];
  rawDatabasePublicationPresent=Boolean(rawDatabaseRecord);
  if(rawDatabaseRecord&&(!rawArtifactPublicationMatches(rawDatabaseRecord,e.raw_sha256)||!await verifyShardedPublicationInDatabase(client,rawManifest,rawLoaded.file_sha256,resolve('data/bundles'))))throw new AdminError(409,'prepared_raw_database_mismatch','Publicação RAW persistida diverge do artefato fonte pinado.');
  if(!await verifyShardedPublicationInDatabase(client,manifest,loaded.file_sha256,resolve('data/bundles')))throw new AdminError(409,'prepared_database_artifact_mismatch','Banco e artefato preparado não têm igualdade integral.');
  const counts=(await client.query('SELECT (SELECT count(*)::int FROM items WHERE publication_id=$1) AS items,(SELECT count(*)::int FROM sources WHERE publication_id=$1) AS sources,(SELECT count(*)::int FROM relations WHERE publication_id=$1) AS relations',[id])).rows[0];
  const integrity=(await client.query(`SELECT
   (SELECT count(*)::int FROM items i LEFT JOIN sources s ON s.publication_id=i.publication_id AND s.id=i.source_id WHERE i.publication_id=$1 AND s.id IS NULL) AS source_orphans,
   (SELECT count(*)::int FROM items i LEFT JOIN items p ON p.publication_id=i.publication_id AND p.id=i.payload->>'parent_id' WHERE i.publication_id=$1 AND i.payload->>'parent_id' IS NOT NULL AND p.id IS NULL) AS parent_orphans,
   (SELECT count(*)::int FROM relation_members m LEFT JOIN items i ON i.publication_id=m.publication_id AND i.id=m.item_id LEFT JOIN relations r ON r.publication_id=m.publication_id AND r.id=m.relation_id WHERE m.publication_id=$1 AND (i.id IS NULL OR r.id IS NULL)) AS member_orphans,
   (SELECT count(*)::int FROM items i WHERE i.publication_id=$1 AND (jsonb_array_length(i.evidence)=0 OR NOT EXISTS(SELECT 1 FROM jsonb_array_elements(i.evidence)e WHERE e->>'source_id'=i.source_id))) AS missing_evidence`,[id])).rows[0];
  if(counts.items!==e.item_count||counts.sources!==e.source_count||counts.relations!==e.relation_count||Object.values(integrity).some(value=>value!==0))throw new AdminError(422,'candidate_integrity_failed','Candidato preparado falhou nas contagens ou referências relacionais.');
  dbProof={counts,integrity};await client.query('COMMIT');
 }catch(error){await client.query('ROLLBACK').catch(()=>{});throw error;}finally{client.release();}
 return{row:{...row,update_scope:scope,job_id:null},evidence:e,evidence_path:pinned.evidence_path,evidence_sha256:pinned.evidence_sha256,preservation,revalidation:replay,database:dbProof,raw_database_publication_present:rawDatabasePublicationPresent};
}
function storedPayloadManifest(stored:Record<string,unknown>){const result={...stored};delete result.storage_format;return result;}
function sameHashMap(left:unknown,right:unknown){
 if(!left||!right||typeof left!=='object'||typeof right!=='object'||Array.isArray(left)||Array.isArray(right))return false;
 const a=left as Record<string,unknown>,b=right as Record<string,unknown>,keys=Object.keys(a).sort();return JSON.stringify(keys)===JSON.stringify(Object.keys(b).sort())&&keys.every(key=>a[key]===b[key]);
}
function sameOverlay(left:{root?:unknown;manifest_sha256?:unknown;receipt_sha256?:unknown}|undefined,right:{root?:unknown;manifest_sha256?:unknown;receipt_sha256?:unknown}|undefined){return !!left&&!!right&&left.root===right.root&&left.manifest_sha256===right.manifest_sha256&&sameHashMap(left.receipt_sha256,right.receipt_sha256);}
export async function listIngestCandidates(){
 const rows=await pool.query(`WITH latest AS (SELECT DISTINCT ON (result->>'publication') id,result,updated_at FROM jobs WHERE type='ingest' AND status='succeeded' AND result->>'publication' IS NOT NULL AND result->'import_receipt' IS NOT NULL ORDER BY result->>'publication',updated_at DESC)
 SELECT p.id,p.created_at,p.item_count,p.source_count,p.relation_count,v.status AS visibility,j.id AS job_id,j.result->>'artifact' AS artifact,j.result->>'artifact_sha256' AS artifact_sha256,a.after_data AS validation
 FROM latest j JOIN publications p ON p.id=j.result->>'publication' JOIN publication_visibility v ON v.publication_id=p.id
 LEFT JOIN LATERAL(SELECT after_data FROM audit_events WHERE action='validate_ingested_candidate' AND entity_id=p.id AND after_data->>'sha256'=p.sha256 ORDER BY created_at DESC LIMIT 1)a ON true
 WHERE p.payload->'update_scope'->>'mode'='base-plus-source-update'
 ORDER BY p.created_at DESC,p.id DESC LIMIT 100`);return rows.rows;
}
async function validationFor(id:string,sha:string){return(await pool.query("SELECT after_data FROM audit_events WHERE action='validate_ingested_candidate' AND entity_type='publication' AND entity_id=$1 AND after_data->>'sha256'=$2 ORDER BY created_at DESC LIMIT 1",[id,sha])).rows[0]?.after_data || null;}
export async function getIngestCandidate(id:string){
 const response=await getPublicationInternal(id);const row=response.data;
 const [sample,jobs,validation]=await Promise.all([searchLearningsInternal({publication:id,limit:10}),pool.query("SELECT id,type,status,payload,progress,result,created_at,updated_at FROM jobs WHERE type='ingest' AND status='succeeded' AND result->>'publication'=$1 ORDER BY updated_at DESC LIMIT 20",[id]),validationFor(id,row.sha256)]);
 return{publication:id,visibility:row.visibility_status,metadata:{id:row.id,schema_version:row.schema_version,created_at:row.created_at,extraction_revision:row.extraction_revision,mapping_revision:row.mapping_revision,storage_format:row.storage_format,sha256:row.sha256,artifact_manifest_sha256:row.artifact_manifest_sha256,coverage_statement:row.metadata?.coverage_statement,publication_kind:row.metadata?.publication_kind,update_scope:row.metadata?.update_scope},counts:{items:row.item_count,sources:row.source_count,relations:row.relation_count},sources:row.sources,sample_items:sample.data,validation,ingestion_jobs:jobs.rows};
}
async function assertImportedCandidate(id:string){
 const row=(await pool.query("SELECT p.id,p.sha256,p.artifact_manifest_sha256,p.payload->'update_scope' AS update_scope,p.item_count,p.source_count,p.relation_count,v.status AS visibility,j.id AS job_id,j.payload AS job_payload,j.result AS job_result,j.result->'import_receipt' AS receipt FROM publications p JOIN publication_visibility v ON v.publication_id=p.id JOIN LATERAL(SELECT id,payload,result FROM jobs WHERE type='ingest' AND status='succeeded' AND result->>'publication'=p.id AND result->'import_receipt'->>'id'=p.id ORDER BY updated_at DESC LIMIT 1)j ON true WHERE p.id=$1",[id])).rows[0];
 if(!row)throw new AdminError(404,'candidate_not_found','Candidato de ingestão com recibo verificado não encontrado.');
 if(row.receipt?.sha256!==row.sha256||row.job_result.artifact_sha256!==row.artifact_manifest_sha256)throw new AdminError(409,'candidate_receipt_mismatch','Recibo da ingestão não corresponde ao snapshot global imutável.');
 const scope=row.update_scope,proof=row.job_result.update_scope,targets=Array.isArray(row.job_payload?.target_sources)?row.job_payload.target_sources:null;
 const jobOverlay=row.job_payload?.reconciliation_overlay as {root?:unknown;manifest_sha256?:unknown}|undefined,scopeOverlay=scope?.reconciliation_overlay as {root?:unknown;manifest_sha256?:unknown;receipt_sha256?:unknown}|undefined,proofOverlay=proof?.reconciliation_overlay as {root?:unknown;manifest_sha256?:unknown;receipt_sha256?:unknown}|undefined;
 if(!targets||scope?.mode!=='base-plus-source-update'||proof?.mode!=='base-plus-source-update'||scope.base_publication!==row.job_payload.base_publication||scope.base_publication!==proof.base_publication||scope.base_publication_sha256!==row.job_payload.base_publication_sha256||JSON.stringify(scope.target_source_ids)!==JSON.stringify([...targets].sort())||JSON.stringify(proof.target_source_ids)!==JSON.stringify(scope.target_source_ids)||scope.raw_publication!==row.job_result.raw_receipt?.publication||scope.raw_artifact_sha256!==row.job_result.raw_receipt?.artifact_sha256||Boolean(jobOverlay)!==Boolean(scopeOverlay)||Boolean(scopeOverlay)!==Boolean(proofOverlay)||jobOverlay&&(jobOverlay.root!==scopeOverlay?.root||jobOverlay.manifest_sha256!==scopeOverlay?.manifest_sha256)||scopeOverlay&&!sameOverlay(scopeOverlay,proofOverlay))throw new AdminError(409,'candidate_scope_mismatch','Candidato precisa comprovar base fixada, alvo explícito, overlay imutável e preservação global.');
 if(jobOverlay&&scopeOverlay){
  const verified=await verifyCandidateReconciliationOverlay({pin:{root:String(jobOverlay.root),manifest_sha256:String(jobOverlay.manifest_sha256)},base_publication:String(scope.base_publication),base_artifact_sha256:String(scope.base_publication_sha256),target_source_ids:scope.target_source_ids as string[]});
  const coverage=row.job_result.coverage_revalidation as {reconciliation_manifest_sha256?:unknown;reconciliation_receipt_sha256?:unknown}|undefined;
  if(verified.manifest_sha256!==scopeOverlay.manifest_sha256||!sameHashMap(verified.receipt_sha256,scopeOverlay.receipt_sha256)||coverage?.reconciliation_manifest_sha256!==verified.manifest_sha256||!sameHashMap(coverage?.reconciliation_receipt_sha256,verified.receipt_sha256))throw new AdminError(409,'candidate_overlay_receipt_mismatch','Recibos documentais usados na revalidação divergem do overlay pinado.');
 }
 return row;
}
export async function validateIngestCandidate(actor:Actor,id:string,reason:string,prepared?:PreparedArtifactRequest){
 if(actor.role!=='administrator')throw new AdminError(403,'forbidden','Somente administrador valida candidatos de ingestão.');
 if(reason.length<8)throw new AdminError(422,'reason_required','Informe uma justificativa para a validação.');
 const preparedResult=prepared?await assertPreparedCandidate(id,prepared):null;
 const candidate=preparedResult?.row??await assertImportedCandidate(id);
 const preservation=preparedResult?.preservation??await verifyGlobalIngestionPreservation(candidate.update_scope.base_publication,id,candidate.update_scope.target_source_ids,'curriculos-abertos:candidate-validator');
 const client=await pool.connect();
 try{await client.query('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY');await client.query("SET LOCAL statement_timeout='120s'");
 const counts=(await client.query('SELECT (SELECT count(*)::int FROM items WHERE publication_id=$1) AS items,(SELECT count(*)::int FROM sources WHERE publication_id=$1) AS sources,(SELECT count(*)::int FROM relations WHERE publication_id=$1) AS relations',[id])).rows[0];
 const integrity=(await client.query(`SELECT
 (SELECT count(*)::int FROM items i LEFT JOIN sources s ON s.publication_id=i.publication_id AND s.id=i.source_id WHERE i.publication_id=$1 AND s.id IS NULL) AS source_orphans,
 (SELECT count(*)::int FROM items i LEFT JOIN items p ON p.publication_id=i.publication_id AND p.id=i.payload->>'parent_id' WHERE i.publication_id=$1 AND i.payload->>'parent_id' IS NOT NULL AND p.id IS NULL) AS parent_orphans,
 (SELECT count(*)::int FROM relation_members m LEFT JOIN items i ON i.publication_id=m.publication_id AND i.id=m.item_id LEFT JOIN relations r ON r.publication_id=m.publication_id AND r.id=m.relation_id WHERE m.publication_id=$1 AND (i.id IS NULL OR r.id IS NULL)) AS member_orphans,
 (SELECT count(*)::int FROM items i WHERE i.publication_id=$1 AND (jsonb_array_length(i.evidence)=0 OR NOT EXISTS(SELECT 1 FROM jsonb_array_elements(i.evidence)e WHERE e->>'source_id'=i.source_id))) AS missing_evidence`,[id])).rows[0];
 await client.query('COMMIT');
 const valid=counts.items===candidate.item_count&&counts.sources===candidate.source_count&&counts.relations===candidate.relation_count&&Object.values(integrity).every(value=>value===0);
 const validation={valid,publication:id,sha256:candidate.sha256,counts,integrity,...(preparedResult?{validation_mode:'prepared-artifact',artifact_manifest_sha256:candidate.artifact_manifest_sha256,prepared_evidence:{path:preparedResult.evidence_path,sha256:preparedResult.evidence_sha256},current_checker_revalidation:preparedResult.revalidation,database_artifact_parity:true,raw_database_publication_present:preparedResult.raw_database_publication_present}:{import_job_id:candidate.job_id,validation_mode:'succeeded-ingest-job'}),base_publication:candidate.update_scope.base_publication,update_scope:preservation,global_update_verified:true,technical_validation_status:valid?'validated':'failed',method:preparedResult?'hash-pinned prepared closeout + current official-source overlay + current documentary checker replay + full candidate artifact/database equality + pinned RAW artifact integrity + outside-target preservation':'verified global receipt + pinned base/scope + full outside-target preservation + relational counts/references/evidence',actor_id:'curriculos-abertos:candidate-validator',actor_type:'automated',requested_by:{id:actor.id,actor_type:actor.actor_type},reason,checked_at:new Date().toISOString(),pedagogical_review_status:'not_asserted',human_pedagogical_approval:false,national_release_ready:false,national_launch_gate:'make release-check; technical validation does not assert documentary/national completeness'};
 await audit({id:validation.actor_id,actor_type:'automated'},'validate_ingested_candidate','publication',id,reason,null,validation);
 if(!valid)throw new AdminError(422,'candidate_integrity_failed','Candidato não passou nas verificações técnicas. Consulte o resultado administrativo.');return validation;
 }catch(error){await client.query('ROLLBACK').catch(()=>{});throw error;}finally{client.release();}
}
export async function publishIngestCandidate(actor:Actor,id:string,reason:string,prepared?:PreparedArtifactRequest){
 if(actor.role!=='administrator')throw new AdminError(403,'forbidden','Somente administrador publica candidatos de ingestão.');if(reason.length<8)throw new AdminError(422,'reason_required','Informe justificativa de publicação.');
 const preparedResult=prepared?await assertPreparedCandidate(id,prepared):null,candidate=preparedResult?.row??await assertImportedCandidate(id),validation=await validationFor(id,candidate.sha256);
 if(!validation?.valid||validation.global_update_verified!==true)throw new AdminError(409,'candidate_not_validated','Valide tecnicamente o candidato global e sua preservação antes de publicar.');
 if(preparedResult&&(validation.validation_mode!=='prepared-artifact'||validation.prepared_evidence?.path!==preparedResult.evidence_path||validation.prepared_evidence?.sha256!==preparedResult.evidence_sha256||validation.artifact_manifest_sha256!==candidate.artifact_manifest_sha256||validation.current_checker_revalidation?.report_path!==preparedResult.revalidation.report_path||validation.current_checker_revalidation?.report_sha256!==preparedResult.revalidation.report_sha256||validation.current_checker_revalidation?.scopes_ready!==preparedResult.revalidation.scopes_ready))throw new AdminError(409,'candidate_validation_evidence_mismatch','Validação técnica não está vinculada ao mesmo recibo preparado, artefato e checker atual.');
 if(!preparedResult&&validation.validation_mode==='prepared-artifact')throw new AdminError(409,'candidate_validation_evidence_required','Publicação exige reapresentar o recibo preparado usado na validação.');
 const result=await publishGlobalIngestionUpdate(id,candidate.update_scope.base_publication,{...actor,reason});
 await audit(actor,'publish_ingested_candidate','publication',id,reason,{publication:result.previous_id},{publication:result.id,validation_sha256:validation.sha256,validation_actor_type:validation.actor_type});
 return{...result,visibility:'published',pedagogical_review_status:'not_asserted',validation_mode:validation.validation_mode};
}
