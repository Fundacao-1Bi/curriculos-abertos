/** Release gate. Never substitutes implementation flags for executed evidence. */
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { UFS } from '../src/shared/contracts';

export interface Assertion { name:string; passed:boolean; details?:unknown }
export interface ExecutionEvidence { schema_version:1; kind:string; command:string[]; producer:string; started_at:string; completed_at:string; exit_code:number|null; source_tree_sha256:string; publication:string|null; assertions:Assertion[]; artifacts:{path:string;sha256:string}[]; [key:string]:unknown }
export interface Check {id:string; passed:boolean; detail:string; evidence:string[]; required?:boolean}
export type DeliveryProfile='progressive'|'progressive-em'|'integral';
export function deliveryProfile(value:unknown='progressive'):DeliveryProfile {
 if(value!=='progressive'&&value!=='progressive-em'&&value!=='integral')throw new Error('Perfil de entrega inválido: use progressive, progressive-em ou integral.');
 return value;
}
/** Network monitoring of every complementary URL is diagnostic for the beta. */
export function evidenceRequired(kind:string,profile:DeliveryProfile):boolean {
 return profile==='integral'||kind!=='sources';
}
/** A progressive result must never certify the stronger whole-source acceptance. */
export function documentaryReportApproved(value:unknown,profile:DeliveryProfile):boolean {
 if(!value||typeof value!=='object')return false;
 const report=value as Record<string,unknown>,checks=report.checks;
 if(report.passed!==true||typeof report.publication!=='string'||!report.publication||!Array.isArray(checks)||!checks.length||checks.some(check=>!check||typeof check!=='object'||check.status!=='passed'))return false;
 if(profile==='progressive-em')return emDocumentaryApproved(report);
 if(profile==='progressive')return report.profile==='progressive'&&report.acceptance_level==='progressive_beta'&&report.integral_acceptance===false&&report.ufs_progressive_ready===27&&report.ufs_required===27;
 return report.profile===undefined||report.profile==='integral';
}
const objectRecord=(value:unknown):Record<string,unknown>=>value&&typeof value==='object'&&!Array.isArray(value)?value as Record<string,unknown>:{};
const exactStrings=(value:unknown,expected:string[]):boolean=>Array.isArray(value)&&value.length===expected.length&&value.every((entry,index)=>entry===expected[index]);
const digest=(value:unknown):value is string=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
/** Version 2 narrows only individually proved source/component declarations. */
function emScopePartitionApproved(scope:Record<string,unknown>,report:Record<string,unknown>,rows:Record<string,unknown>[]):boolean {
 if(scope.inventory_mode==='conservative_full_em_envelope')return scope.exclusions_applied===false;
 if(scope.inventory_mode!=='reviewed_source_scope_partition_mixed_retained'||scope.schema!=='curriculos/em-delivery-scope/2'||scope.source_partition_validated!==true)return false;
 const deferred=Array.isArray(scope.deferred_source_scopes)?scope.deferred_source_scopes.map(objectRecord):null;
 const missing=scope.missing_source_ids,reviewed=scope.reviewed_ufs;
 if(!deferred||!Array.isArray(missing)||missing.length||!Array.isArray(reviewed)||JSON.stringify([...reviewed].sort())!==JSON.stringify(Object.keys(UFS).sort()))return false;
 if(scope.exclusions_applied!==(deferred.length>0)||JSON.stringify(report.deferred_fgb_source_scopes)!==JSON.stringify(scope.deferred_source_scopes))return false;
 if(deferred.some(row=>row.stage!=='EM'||typeof row.uf!=='string'||!Object.hasOwn(UFS,row.uf)||typeof row.source_id!=='string'||!row.source_id||(row.component!==null&&typeof row.component!=='string')))return false;
 const key=(row:Record<string,unknown>)=>JSON.stringify([row.uf,row.stage,row.component??null,row.source_id]);
 if(new Set(deferred.map(key)).size!==deferred.length)return false;
 let declarations=0;
 for(const row of rows){
  if(!Array.isArray(row.source_ids)||!row.source_ids.length||row.source_ids.some(sid=>typeof sid!=='string'||!sid)||new Set(row.source_ids).size!==row.source_ids.length)return false;
  declarations+=row.source_ids.length;
  if(row.source_ids.some(sid=>deferred.some(d=>key(d)===key({...row,source_id:sid}))))return false;
 }
 return Number.isSafeInteger(report.em_envelope_required_scopes)&&Number(report.em_envelope_required_scopes)>=Number(report.required_scopes)
  &&report.fgb_required_source_declarations===declarations&&report.em_envelope_source_declarations===declarations+deferred.length;
}
function emDocumentaryApproved(report:Record<string,unknown>):boolean {
 const scope=objectRecord(report.delivery_scope),coverage=Array.isArray(report.coverage)?report.coverage.map(objectRecord):[],rows=Array.isArray(report.scope_readiness)?report.scope_readiness.map(objectRecord):[];
 const expected=Object.keys(UFS).sort(),actual=coverage.map(row=>row.uf).filter((uf):uf is string=>typeof uf==='string').sort();
 const checks=Array.isArray(report.checks)?report.checks.map(objectRecord):[],requiredChecks=['ING-04/OPS-02','DAT-01/DAT-02/DAT-05','BETA-01/ING-03','EM-SCOPE/ESC-02'];
 return requiredChecks.every(id=>checks.filter(check=>check.id===id&&check.status==='passed').length===1)
  &&new Set(checks.map(check=>check.id)).size===checks.length
  &&report.profile==='progressive-em'&&report.acceptance_level==='progressive_em_beta'&&report.integral_acceptance===false
  &&exactStrings(report.required_stages,['EM'])&&exactStrings(report.deferred_stages,['EI','EF'])
  &&scope.status==='reviewed'&&scope.curriculum_part==='formacao_geral_basica'&&emScopePartitionApproved(scope,report,rows)
  &&exactStrings(scope.required_stages,['EM'])&&exactStrings(scope.deferred_stages,['EI','EF'])
  &&typeof scope.path==='string'&&scope.path.length>0&&digest(scope.sha256)&&Array.isArray(scope.issues)&&scope.issues.length===0
  &&digest(report.bundle_sha256)&&report.ufs_progressive_ready===27&&report.ufs_required===27
  &&report.ufs_fgb_ready===27&&report.fgb_ready_scopes===report.required_scopes
  &&coverage.length===27&&JSON.stringify(actual)===JSON.stringify(expected)&&coverage.every(row=>row.progressive_ready===true&&row.fgb_ready===true&&row.integral_acceptance===false)
  &&Number.isSafeInteger(report.required_scopes)&&Number(report.required_scopes)>=27&&rows.length===report.required_scopes
  &&new Set(rows.map(row=>JSON.stringify([row.uf,row.stage,row.component??null]))).size===rows.length
  &&report.progressive_ready_scopes===report.required_scopes&&rows.every(row=>row.stage==='EM'&&typeof row.uf==='string'&&Object.hasOwn(UFS,row.uf)&&row.progressive_ready===true)
  &&expected.every(uf=>rows.some(row=>row.uf===uf));
}
export interface ReleaseInputOptions {inventoryOverlay?:string;inventoryOverlaySha256?:string;asOf?:string;deliveryScope?:string;deliveryScopeSha256?:string;dataOutput?:string}
/** Pass the same pinned cumulative corpus and documentary overlays to Python. */
export function documentaryCommand(python:string,profile:DeliveryProfile,bundleArg?:string,options:ReleaseInputOptions={}):string[] {
 deliveryProfile(profile);
 const {inventoryOverlay,inventoryOverlaySha256,asOf,deliveryScope,deliveryScopeSha256}=options;
 if(Boolean(inventoryOverlay)!==Boolean(inventoryOverlaySha256))throw new Error('Informe --inventory-overlay e --inventory-overlay-sha256 juntos.');
 if(Boolean(deliveryScope)!==Boolean(deliveryScopeSha256))throw new Error('Informe --delivery-scope e --delivery-scope-sha256 juntos.');
 if(inventoryOverlay&&(profile==='integral'||!bundleArg))throw new Error('Overlay exige perfil progressivo e --bundle explícito.');
 if(deliveryScope&&(profile!=='progressive-em'||!bundleArg))throw new Error('Escopo FGB exige --profile progressive-em e --bundle explícito.');
 return [python,'pipeline/release_check.py','--json','--profile',profile,'--output',options.dataOutput||`docs/evidence/data-release-${profile}.json`,
  ...(bundleArg?['--bundle',bundleArg]:[]),...(inventoryOverlay?['--inventory-overlay',inventoryOverlay,'--inventory-overlay-sha256',inventoryOverlaySha256!]:[]),
  ...(asOf?['--as-of',asOf]:[]),...(deliveryScope?['--delivery-scope',deliveryScope,'--delivery-scope-sha256',deliveryScopeSha256!]:[])];
}
/** Technical EM coverage remains visible even while FGB delimitation is pending. */
export function deliveryIndicators(value:unknown,profile:DeliveryProfile) {
 const candidate=objectRecord(value),report=profile==='progressive-em'&&candidate.profile!==profile?{}:candidate,scope=objectRecord(report.delivery_scope);
 const count=(value:unknown)=>Number.isSafeInteger(value)&&Number(value)>=0?Number(value):null;
 return {profile,publication:typeof report.publication==='string'?report.publication:null,bundle_sha256:typeof report.bundle_sha256==='string'?report.bundle_sha256:null,
  required_stages:profile==='progressive-em'?['EM']:['EI','EF','EM'],deferred_stages:profile==='progressive-em'?['EI','EF']:[],
  curriculum_part:profile==='progressive-em'?'formacao_geral_basica':null,scope_status:profile==='progressive-em'?(scope.status||'pending'):null,
  ready_ufs:count(profile==='integral'?report.ufs_ready:report.ufs_progressive_ready),required_ufs:count(report.ufs_required),
  ready_scopes:count(profile==='integral'?report.ready_scopes:report.progressive_ready_scopes),required_scopes:count(report.required_scopes),
  fgb_ready_ufs:profile==='progressive-em'?count(report.ufs_fgb_ready):null,fgb_ready_scopes:profile==='progressive-em'?count(report.fgb_ready_scopes):null,
  documentary_approved:documentaryReportApproved(value,profile),integral_acceptance:profile==='integral'&&documentaryReportApproved(value,profile)};
}
export function negativeReportApproved(value:unknown,profile:DeliveryProfile):boolean {
 if(!value||typeof value!=='object')return false;
 const report=value as Record<string,unknown>;
 const matching=profile==='integral'?(report.profile===undefined||report.profile==='integral'):report.profile===profile;
 if(profile==='progressive-em'&&(!exactStrings(report.required_stages,['EM'])||!Array.isArray(report.newly_missing_scope)||report.newly_missing_scope.some(row=>objectRecord(row).stage!=='EM')||!digest(report.baseline_sha256)||!digest(report.mutated_sha256)))return false;
 return matching&&report.passed===true&&report.fixture_isolated===true&&report.published_data_modified===false&&report.baseline_passed===true&&report.mutated_passed===false&&typeof report.baseline_sha256==='string'&&report.baseline_sha256!==report.mutated_sha256&&Array.isArray(report.newly_missing_scope)&&report.newly_missing_scope.length>0;
}
const trackedRoots=['src','scripts','pipeline','tests','data/schema','data/manifests'];
const trackedFiles=['package.json','package-lock.json','tsconfig.json','next.config.ts','Dockerfile','compose.yaml','Makefile','.env.example','.dockerignore','eslint.config.mjs','playwright.config.ts','docs/requirements.md','docs/delivery-policy.md','docs/em-delivery.md'];
export const sha256=(data:string|Buffer)=>createHash('sha256').update(data).digest('hex');
function pipelinePython(root:string):string {
  const pinned=join(root,'var/venv-pipeline/bin/python');
  return existsSync(pinned)?pinned:'python3';
}
export function sourceTreeHash(root=process.cwd()):string {
  const paths:string[]=[];
  function walk(path:string){ if(!existsSync(path))return; for(const entry of readdirSync(path,{withFileTypes:true})){if(entry.name.startsWith('.')||entry.name==='__pycache__')continue;const p=join(path,entry.name);if(entry.isDirectory())walk(p);else if(entry.isFile()&&!p.endsWith('.pyc'))paths.push(p);} }
  for(const name of trackedRoots)walk(join(root,name));
  for(const name of trackedFiles)if(existsSync(join(root,name)))paths.push(join(root,name));
  const hash=createHash('sha256'); for(const path of paths.sort())hash.update(relative(root,path)).update('\0').update(readFileSync(path)).update('\0');
  return hash.digest('hex');
}

export function validateEvidence(value:unknown, root:string, codeHash:string, publication:string|null):string[] {
  const errors:string[]=[];
  if(!value||typeof value!=='object')return ['registro ausente ou inválido'];
  const e=value as Partial<ExecutionEvidence>;
  if(e.schema_version!==1)errors.push('schema de evidência não suportado');
  if(!e.kind||!e.producer||!Array.isArray(e.command)||!e.command.length)errors.push('tipo, produtor ou comando ausente');
  else errors.push(...commandErrors(e.kind,e.command));
  if(e.exit_code!==0)errors.push('execução não terminou com exit 0');
  if(e.source_tree_sha256!==codeHash)errors.push('código da execução difere da árvore atual');
  if(publication&&!['types','lint','build','tests'].includes(e.kind||'')&&e.publication!==publication)errors.push('publicação da execução difere do bundle');
  const started=Date.parse(e.started_at||''), completed=Date.parse(e.completed_at||'');
  if(!Number.isFinite(started)||!Number.isFinite(completed)||completed<started||completed>Date.now()+60_000)errors.push('datas de execução inválidas');
  if(!Array.isArray(e.assertions)||e.assertions.length===0||e.assertions.some(a=>!a||typeof a.name!=='string'||a.passed!==true))errors.push('asserções ausentes ou falhas');
  if(!Array.isArray(e.artifacts)||!e.artifacts.length)errors.push('artefatos de execução ausentes');
  else for(const artifact of e.artifacts){
    const path=resolve(root,artifact.path);if(!path.startsWith(resolve(root)+'/')||!existsSync(path)||!statSync(path).isFile()){errors.push(`artefato inexistente/externo: ${artifact.path}`);continue;}
    if(sha256(readFileSync(path))!==artifact.sha256)errors.push(`checksum divergente: ${artifact.path}`);
  }
  if(e.producer){const producer=resolve(root,e.producer);if(!producer.startsWith(resolve(root)+'/')||!existsSync(producer))errors.push('produtor não está no repositório');}
  return errors;
}

const evidenceKinds={
  containers:['docker','compose','build'], types:['npm','run','typecheck'], build:['npm','run','build'], lint:['npm','run','lint'], tests:['npm','test'],
  api:['npx','tsx','scripts/api-verify.ts'], mcp:['npx','tsx','scripts/mcp-verify.ts'],
  browser:['npx','playwright','test'], production:['npx','tsx','scripts/qa-production.ts'], recovery:['npx','tsx','scripts/qa-recovery.ts'], operations:['npx','tsx','scripts/ops-smoke.ts'],
  performance:['npx','tsx','scripts/qa-performance.ts'], admin:['npx','tsx','scripts/ops-verify.ts','--admin'],
  admin_browser:['npx','tsx','scripts/qa-admin-browser.ts'], ingestion:['npx','tsx','scripts/qa-ingestion-admin.ts'], reimport:['npx','tsx','scripts/qa-reimport.ts'],
  sources:['bash','scripts/sources-check.sh'], audit:['npx','tsx','scripts/audit-verify.ts'],
} as const;
export type EvidenceKind=keyof typeof evidenceKinds;
/** A successful partial ingestion exercise is not proof of a non-destructive global source update. */
export function ingestionScopeErrors(value:unknown):string[]{
 const object=(entry:unknown):Record<string,unknown>=>entry&&typeof entry==='object'&&!Array.isArray(entry)?entry as Record<string,unknown>:{};
 const report=object(value),scope=object(report.update_scope),errors:string[]=[];
 if(scope.mode!=='base-plus-source-update')return ['J11 global não demonstrado: candidato parcial ou reconstrução sem base publicada preservada'];
 const strings=(entry:unknown)=>Array.isArray(entry)&&entry.every(value=>typeof value==='string')?entry as string[]:[];
 const baseSources=strings(scope.base_source_ids),targets=strings(scope.target_source_ids),proofs=Array.isArray(scope.unaffected_sources)?scope.unaffected_sources.map(object):[];
 if(!report.original_default||scope.base_publication!==report.original_default||!report.publication||scope.candidate_publication!==report.publication)errors.push('base/candidato da preservação divergem da execução real');
 if(targets.length!==1||targets[0]!==report.source)errors.push('o ensaio de fonte única precisa delimitar exatamente sua fonte alvo');
 if(baseSources.length<2||new Set(baseSources).size!==baseSources.length)errors.push('inventário da base para preservar outras fontes está ausente ou duplicado');
 const expected=baseSources.filter(id=>!targets.includes(id)).sort(),actual=proofs.map(row=>row.source_id).sort();
 if(JSON.stringify(expected)!==JSON.stringify(actual))errors.push('conferência das fontes não alteradas difere do inventário da base');
 const hash=(entry:unknown)=>typeof entry==='string'&&/^[a-f0-9]{64}$/.test(entry);
 let preservedItems=0;
 for(const proof of proofs){const before=object(proof.before),after=object(proof.after);if(!Number.isSafeInteger(before.items)||Number(before.items)<0||before.items!==after.items||!hash(before.source_sha256)||before.source_sha256!==after.source_sha256||!hash(before.items_sha256)||before.items_sha256!==after.items_sha256)errors.push('hash/contagem de fonte ou itens não preservados: '+String(proof.source_id));else preservedItems+=Number(before.items);}
 if(!preservedItems)errors.push('não há registros reais de outras fontes preservados');
 for(const key of ['relations_excluding_target','coverage_excluding_target']){const proof=object(scope[key]);if(!Number.isSafeInteger(proof.before_count)||Number(proof.before_count)<0||proof.before_count!==proof.after_count||!hash(proof.before_sha256)||proof.before_sha256!==proof.after_sha256)errors.push('integridade fora do recorte não demonstrada: '+key);}
 const event=object(scope.publication_event);if(typeof event.id!=='string'||!event.id||event.previous_id!==scope.base_publication||event.publication_id!==scope.candidate_publication)errors.push('evento de publicação não fixa a base efetivamente substituída');
 if(scope.actor_type!=='automated'||typeof scope.actor_id!=='string'||!scope.actor_id||typeof scope.method!=='string'||scope.method.length<8)errors.push('autoria/método da conferência de escopo ausentes');
 return errors;
}
function commandErrors(kind:string,command:string[]):string[]{
 if(!Object.hasOwn(evidenceKinds,kind))return ['tipo de execução não corresponde ao gate'];
 const expected=evidenceKinds[kind as EvidenceKind];
 if(!expected.every((part,index)=>command[index]===part))return [`Comando obrigatório para ${kind}: ${expected.join(' ')}`];
 const suffix=command.slice(expected.length);
 if(!suffix.length)return [];
 if(kind==='mcp'&&suffix.length===1&&suffix[0]==='--stdio')return [];
 if(kind==='sources'&&suffix.length===2&&suffix[0]==='--source'&&/^[a-zA-Z0-9][a-zA-Z0-9._-]{0,159}$/.test(suffix[1]))return [];
 return ['O gate exige execução integral do comando, sem help, filtros ou opções não previstas.'];
}
function option(args:string[],key:string):string|undefined{const i=args.indexOf(key);return i<0?undefined:args[i+1];}
export function recordExecution(kind:EvidenceKind, args:string[], root=process.cwd()):number{
  if(!(kind in evidenceKinds))throw new Error('Tipo desconhecido de evidência');
  const sep=args.indexOf('--'); const command=sep<0?[...evidenceKinds[kind]]:args.slice(sep+1);
  const expected=evidenceKinds[kind];
  const commandProblems=commandErrors(kind,command);if(commandProblems.length)throw new Error(commandProblems.join('; '));
  let publication=option(args,'--publication')||null;
  const producer=kind==='containers'?'Dockerfile':kind==='types'||kind==='build'||kind==='lint'||kind==='tests'?'package.json':kind==='browser'?'playwright.config.ts':kind==='sources'?'scripts/sources-check.sh':expected[2]||expected[1];
  const source_tree_sha256=sourceTreeHash(root), started_at=new Date().toISOString();
  const timeout=kind==='ingestion'?3_600_000:600_000;
  const result=spawnSync(command[0],command.slice(1),{cwd:root,encoding:'utf8',timeout,maxBuffer:32*1024*1024,env:process.env});
  const completed_at=new Date().toISOString(), prefix=`docs/evidence/executions/${kind}`;
  mkdirSync(join(root,dirname(prefix)),{recursive:true});
  const log=(result.stdout||'')+(result.stderr||'')+(result.error?`\n${result.error.message}\n`:'');
  writeFileSync(join(root,`${prefix}.log`),log);
  const assertions:Assertion[]=[{name:'processo concluiu com sucesso',passed:result.status===0}];
  const artifacts:{path:string;sha256:string}[]=[{path:`${prefix}.log`,sha256:sha256(log)}];
  const reports:Partial<Record<EvidenceKind,string>>={api:'docs/evidence/api-verification.json',mcp:'docs/evidence/mcp-interoperability.json',browser:'docs/evidence/browser-results.json',admin:'docs/evidence/admin-operations.json',performance:'docs/evidence/performance.json',audit:'docs/evidence/audit-integrated.json',production:'docs/evidence/production-install.json',recovery:'docs/evidence/backup-restore.json',admin_browser:'docs/evidence/admin-browser-verification.json',ingestion:'docs/evidence/ingestion-admin-flow.json',reimport:'docs/evidence/reimport.json'};
  const object=(value:unknown):Record<string,unknown>=>value&&typeof value==='object'&&!Array.isArray(value)?value as Record<string,unknown>:{};
  const path=reports[kind];
  if(path){let report:Record<string,unknown>={};let reportCurrent=false;try{const bytes=readFileSync(join(root,path));report=object(JSON.parse(bytes.toString('utf8')));reportCurrent=statSync(join(root,path)).mtimeMs>=Date.parse(started_at)-1000;artifacts.push({path,sha256:sha256(bytes)});}catch{/* missing execution proof */}
   let reportedPublications:unknown[]=[];let reportPassed=false;
   if(kind==='api'){reportedPublications=[report.publication];reportPassed=report.success===true;}
   else if(kind==='mcp'){const results=Array.isArray(report.results)?report.results.map(object):[];reportedPublications=results.map(row=>row.publication).filter(Boolean);reportPassed=report.success===true&&['http','stdio'].every(transport=>results.some(row=>row.transport===transport&&row.success===true));}
   else if(kind==='admin'){reportedPublications=[report.base_publication];const checks=Array.isArray(report.checks)?report.checks.map(object):[];reportPassed=report.result==='passed'&&['private_preconditions_exist_before_public_visibility_probes','prepared_snapshot_and_cached_export_unavailable_to_public_api_and_real_mcp','published_revision_visible_to_public_api_and_real_mcp','published_history_remains_public_after_default_rollback'].every(name=>checks.some(check=>check.name===name&&check.result==='passed'));}
   else if(kind==='admin_browser'){reportedPublications=[report.publication];const summary=object(report.browser_summary),tests=Array.isArray(summary.tests)?summary.tests.map(object):[];reportPassed=report.result==='passed'&&summary.status==='passed'&&tests.length===2&&tests.every(test=>test.status==='passed');}
   else if(kind==='ingestion'){reportedPublications=[report.original_default];const checks=Array.isArray(report.checks)?report.checks.map(object):[],scopeErrors=ingestionScopeErrors(report);reportPassed=report.passed===true&&typeof report.job_id==='string'&&typeof report.source==='string'&&scopeErrors.length===0&&['real_ingestion_paused_during_prepared_import','actual_compose_worker_restart_preserved_paused_job_and_prepared_snapshot','resume_reused_same_job_artifact_and_imported_idempotently_without_duplicate_records','ingested_candidate_explicitly_published_through_authenticated_administration','rollback_restored_original_default_and_retained_published_history'].every(name=>checks.some(check=>check.name===name&&check.passed===true));assertions.push({name:'J11 preserva as outras fontes da base publicada, não apenas a mecânica de um candidato parcial',passed:scopeErrors.length===0,details:{scope_errors:scopeErrors}});}
   else if(kind==='reimport'){reportedPublications=[report.publication];const national=object(report.national),slice=object(report.slice);reportPassed=report.passed===true&&national.passed===true&&slice.passed===true&&Number(national.items)>0&&Number(slice.items)>0&&national.records_verified===true&&slice.records_verified===true&&national.reimported===true&&slice.reimported===true;}
   else if(kind==='performance'){reportedPublications=[report.publication];reportPassed=report.exit_code===0;}
   else if(kind==='audit'){const artifact=object(report.artifact);reportedPublications=[report.publication];reportPassed=report.passed===true&&artifact.passed===true&&Number(artifact.items)>0&&Number(artifact.sources)>0&&Number(report.http_sample_batches)>0&&artifact.schema_verified===true&&typeof artifact.manifest_sha256==='string'&&(artifact.format!=='curriculos-abertos/sharded-v1'||Number(artifact.parts_verified)>0);}
   else if(kind==='production'||kind==='recovery'){const artifact=object(report.artifact);reportedPublications=[report.publication];reportPassed=report.passed===true&&Number(artifact.items)>0&&Number(artifact.sources)>0&&artifact.schema_verified===true&&typeof artifact.manifest_sha256==='string'&&(artifact.format!=='curriculos-abertos/sharded-v1'||Number(artifact.parts_verified)>0);}
   else if(kind==='browser'){const annotations:Record<string,unknown>[]=[];const visit=(value:unknown)=>{if(Array.isArray(value)){for(const entry of value)visit(entry);}else if(value&&typeof value==='object'){const row=object(value);if(row.type==='data-publication')annotations.push(row);for(const nested of Object.values(row))visit(nested);}};visit(report.suites);reportedPublications=annotations.map(row=>row.description);const stats=object(report.stats),config=object(report.config),projects=Array.isArray(config.projects)?config.projects.map(object):[];reportPassed=Number(stats.expected)>0&&stats.unexpected===0&&stats.skipped===0&&Number(stats.flaky||0)===0&&annotations.length>=Number(stats.expected)&&['desktop','mobile'].every(name=>projects.some(project=>project.name===name));}
   else {reportedPublications=[report.publication];reportPassed=report.passed===true;}
   const unique=[...new Set(reportedPublications.filter((value):value is string=>typeof value==='string'&&value.length>0))];if(!publication&&unique.length===1)publication=unique[0];
   assertions.push({name:'relatório estruturado foi gerado nesta execução e aprovado',passed:reportCurrent&&reportPassed,details:{path,report_current:reportCurrent,report_passed:reportPassed}});
   assertions.push({name:'publicação do relatório real coincide com alvo',passed:unique.length===1&&unique[0]===publication,details:{reported_publications:unique,target:publication}});
  }
  if(kind==='operations'){const records=log.split('\n').flatMap(line=>{try{return[object(JSON.parse(line))];}catch{return[];}});const smoke=records.find(row=>row.event==='ops_smoke_passed');const rows=Array.isArray(smoke?.results)?smoke.results.map(object):[];const actual=rows.map(row=>object(row.result).publication).find(value=>typeof value==='string');if(!publication&&typeof actual==='string')publication=actual;assertions.push({name:'smoke real identifica a publicação consultada',passed:typeof actual==='string'&&actual===publication});}
  if(kind==='tests'){const skipped=[...log.matchAll(/(?:ℹ|#)\s+skipped\s+(\d+)/g)].map(match=>Number(match[1]));assertions.push({name:'testes relevantes executados sem skips',passed:skipped.length>0&&skipped.every(value=>value===0),details:{skipped_counts:skipped}});}
  const record:ExecutionEvidence={schema_version:1,kind,command,producer,started_at,completed_at,exit_code:result.status,source_tree_sha256,publication,data_scope:['types','lint','build','tests'].includes(kind)?'code_only':'publication',assertions,artifacts};
  writeFileSync(join(root,`${prefix}.json`),JSON.stringify(record,null,2)+'\n');
  process.stdout.write(log); return result.status===0&&assertions.every(assertion=>assertion.passed)?0:1;
}

const requirementsEvidence:Record<string,string[]>={
 'ESC-01':['data','browser','api','mcp'],'ESC-02':['data','audit'],'ESC-03':['browser','api','mcp','admin','operations'],'ESC-04':['audit'],'ESC-05':['audit','browser','api','mcp'],
 'ORQ-01':['audit'],'ORQ-02':['audit'],
 'DAT-01':['data','tests','api'],'DAT-02':['data','tests','audit'],'DAT-03':['tests','browser','api','mcp'],'DAT-04':['tests','api','mcp','operations','reimport'],'DAT-05':['data','audit'],
 'ING-01':['data'],'ING-02':['data','operations','admin','ingestion'],'ING-03':['data'],'ING-04':['data','operations'],'ING-05':['data'],
 'FUN-01':['data','browser'],'FUN-02':['data','browser'],'FUN-03':['tests','browser','api'],'FUN-04':['browser','api'],'FUN-05':['data','browser','api'],'FUN-06':['browser','api','tests'],'FUN-07':['data','browser','api'],'FUN-08':['browser','api','operations','reimport'],'FUN-09':['data','browser','api','admin','audit'],'FUN-10':['browser','api','mcp'],'FUN-11':['browser','admin'],'FUN-12':['browser'],
 'API-01':['api'],'API-02':['api','tests'], 'MCP-01':['mcp'],'MCP-02':['mcp'],'MCP-03':['mcp'],
 'ADM-01':['admin','admin_browser'],'ADM-02':['admin','admin_browser','operations','ingestion'],'ADM-03':['sources','operations'],
 'ARQ-01':['types','build','containers','operations'],'ARQ-02':['tests','production','operations'],'ARQ-03':['audit','data'],
 'SEG-01':['audit','tests','api','admin','admin_browser','ingestion'],'SEG-02':['operations','admin','production','recovery'],
 'OPS-01':['containers','production','operations','data','negative'],'OPS-02':['data','operations','recovery'],'OPS-03':['production'],'OPS-04':['production','recovery','operations','admin'],
 'QA-01':['lint','types','tests','build','api','mcp','browser','data','negative'],'QA-02':['browser','api','mcp','admin','admin_browser','ingestion','reimport','operations','production','recovery'],'QA-03':['browser','admin_browser'],'QA-04':['performance','data'],'QA-05':['audit'],
 'ACE-01':['data','browser','api','mcp'],'ACE-02':['data','negative','containers','lint','types','tests','build','api','mcp','browser','admin','admin_browser','ingestion','reimport','operations','production','recovery','performance','audit'],'ACE-03':['audit'],'ACE-04':['audit'],
};
const implementations:Record<string,string>={ESC:'src/shared/contracts.ts; src/domain; portal/API/MCP',ORQ:'docs/architecture.md; docs/progress.md',DAT:'src/shared/contracts.ts; src/db; src/domain',ING:'pipeline; data/manifests; data/bundles; data/coverage-manifest.json',FUN:'src/app; src/components; src/domain/service.ts',API:'src/app/api/v1; src/mcp/contracts.ts',MCP:'src/app/mcp; src/mcp; scripts/mcp-verify.ts',ADM:'src/admin; src/app/admin; src/worker',ARQ:'package-lock.json; src/db; compose.yaml',SEG:'src/admin; src/mcp; pipeline; testes de autorização',OPS:'Dockerfile; compose.yaml; scripts/ops*; Makefile',QA:'tests; docs/evidence; scripts/release-check.ts',ACE:'docs/audit.md; relatório deste comando'};

export function evaluateRelease(root=process.cwd(), bundleArg?:string,profile:DeliveryProfile='progressive',options:ReleaseInputOptions={}){
 deliveryProfile(profile);
 const codeHash=sourceTreeHash(root), checks:Check[]=[];
 const requirements=readFileSync(join(root,'docs/requirements.md'),'utf8');
 const ids=[...requirements.matchAll(/^### ([A-Z]+-\d+)\. (.+)$/gm)].map(m=>({id:m[1],title:m[2]}));
 let dataReport:unknown=null, publication:string|null=null;
 const python=pipelinePython(root);
 const dataOutput=options.dataOutput||`docs/evidence/data-release-${profile}.json`;
 const dataCommand=documentaryCommand(python,profile,bundleArg,options);
 const data=spawnSync(dataCommand[0],dataCommand.slice(1),{cwd:root,encoding:'utf8',timeout:180_000,maxBuffer:16*1024*1024});
 try{dataReport=JSON.parse(data.stdout||'null');publication=(dataReport as {publication?:string;publication_id?:string})?.publication||(dataReport as {publication_id?:string})?.publication_id||null;}catch{/* parser error is blocking */}
 const dataPassed=data.status===0&&documentaryReportApproved(dataReport,profile);
 checks.push({id:'data',passed:dataPassed,detail:dataPassed?`Corpus aprovado no perfil ${profile}`:`Corpus não aprovado no perfil ${profile}; detalhes no resultado documental`,evidence:['pipeline/release_check.py',dataOutput]});
 const negative=spawnSync(python,['pipeline/release_check.py','--self-test','--profile',profile],{cwd:root,encoding:'utf8',timeout:30_000,maxBuffer:1024*1024});let negativeReport:Record<string,unknown>|null=null;try{negativeReport=JSON.parse(negative.stdout);}catch{/* fail closed */}
 const negativePassed=negative.status===0&&negativeReportApproved(negativeReport,profile);
 checks.push({id:'negative',passed:negativePassed,detail:negativePassed?'Recorte isolado passa antes e bloqueia após remoção controlada de componente obrigatório':'Caso negativo documental não demonstrado',evidence:['pipeline/release_check.py (self-test '+profile+')']});
 const evidenceDetails:Record<string,unknown>={};
 for(const kind of Object.keys(evidenceKinds)){
  const path=`docs/evidence/executions/${kind}.json`;let record:unknown=null;let errors:string[];
  try{record=JSON.parse(readFileSync(join(root,path),'utf8'));errors=validateEvidence(record,root,codeHash,publication);const executed=record as ExecutionEvidence;const expected=evidenceKinds[kind as EvidenceKind];if(executed.kind!==kind||!expected.every((part,index)=>executed.command?.[index]===part))errors.push('tipo/comando não corresponde ao gate');}catch{errors=['execução não registrada'];}
  checks.push({id:kind,required:evidenceRequired(kind,profile),passed:errors.length===0,detail:errors.length?errors.join('; '):'Execução e artefatos conferidos para o código/publicação',evidence:[path]});
  evidenceDetails[kind]={errors,record};
 }
 const matrix=ids.map(({id,title})=>{
  const required=profile==='integral'||id!=='ACE-01';
  const inspections=requirementsEvidence[id]||['unmapped'];
  const needed=inspections.filter(kind=>evidenceRequired(kind,profile));
  const deferred=inspections.filter(kind=>!evidenceRequired(kind,profile));
  const failed=needed.filter(kind=>!checks.find(c=>c.id===kind)?.passed);
  return {id,requirement:title,required,implementation:implementations[id.split('-')[0]]||'',test_or_inspection:needed,deferred_inspections:deferred,code_sha256:codeHash,publication,result:!required?'selo integral não avaliado':failed.length?(failed.some(kind=>checks.find(check=>check.id===kind)?.detail==='execução não registrada')?'não executado':'não verificado'):'verificado',pending:!required?['Executar perfil integral para avaliar ACE-01']:failed,evidence:inspections.flatMap(kind=>checks.find(c=>c.id===kind)?.evidence||[])};
 });
 const requiredRows=matrix.filter(row=>row.required);
 const passed=requiredRows.length>0&&checks.filter(check=>check.required!==false).every(check=>check.passed)&&requiredRows.every(row=>row.result==='verificado');
 return {schema_version:1,generated_at:new Date().toISOString(),profile,acceptance_level:profile==='progressive-em'?'progressive_em_beta':profile==='progressive'?'progressive_beta':'integral',delivery_indicators:deliveryIndicators(dataReport,profile),delivery_scope:objectRecord(dataReport).delivery_scope??null,integral_acceptance:profile==='integral'&&passed,actor_type:'automated',actor_id:'codex-independent-auditor',source_tree_sha256:codeHash,publication,passed,checks,requirements:matrix,documentary_report:dataReport,negative_report:negativeReport,documentary_execution:{command:dataCommand,exit_code:data.status,error:data.error?.message||null,stderr:data.stderr?.slice(0,2000)||null},evidence:evidenceDetails,limitations:['Conferência automatizada; não equivale a homologação institucional ou revisão pedagógica humana.','Registros de execução comprovam os comandos e artefatos. A auditoria independente deve conferir o conteúdo dos testes e a cobertura das jornadas.',...(profile!=='integral'?['Beta progressiva: partes complementares e reconciliação integral permanecem identificadas como pendências. Aprovação deste perfil não atribui o selo ACE-01. Monitoramento de todas as URLs permanece diagnóstico; fontes do núcleo continuam sujeitas à validação de proveniência e integridade.']:[]),...(profile==='progressive-em'?['Marco FGB do ensino médio: EI e EF são adiados e preservados na mesma base. Contagens EM são diagnóstico técnico; o aceite exige delimitação FGB revisada e todas as 27 UFs.']:[])]};
}
export function releaseMarkdown(report:ReturnType<typeof evaluateRelease>){
 const indicators=report.delivery_indicators,scopeLabel=report.profile==='progressive-em'?'FGB do ensino médio nas 27 UFs; EI/EF adiados':'publicação nacional / jornadas previstas no mandato';
 return `# Matriz de verificação

Gerada por scripts/release-check.ts em ${report.generated_at}. Ator: auditor automatizado independente. Código SHA-256: \`${report.source_tree_sha256}\`. Publicação: \`${report.publication||'não identificada'}\`. Perfil: **${report.profile}**. Resultado da entrega neste perfil: **${report.passed?'APROVADO':'NÃO APROVADO'}**.

A existência de código ou teste não comprova execução. Cada gate confere código, publicação, término, asserções e checksums dos artefatos.

| Indicador documental deste perfil | Resultado |
| --- | --- |
| Etapas exigidas | ${indicators.required_stages.join(', ')} |
| Etapas adiadas e preservadas | ${indicators.deferred_stages.join(', ')||'nenhuma'} |
| Delimitação FGB | ${indicators.scope_status||'não se aplica'} |
| UFs com recortes técnicos aprovados | ${indicators.ready_ufs??'não identificado'}/${indicators.required_ufs??'não identificado'} |
| Recortes técnicos aprovados | ${indicators.ready_scopes??'não identificado'}/${indicators.required_scopes??'não identificado'} |
| UFs com FGB aprovada | ${indicators.fgb_ready_ufs??'não se aplica'} |
| Recortes com FGB aprovada | ${indicators.fgb_ready_scopes??'não se aplica'} |
| Aceite documental deste perfil | ${indicators.documentary_approved?'aprovado':'não aprovado'} |
| Bundle SHA-256 | ${indicators.bundle_sha256||'não identificado'} |

Contagens técnicas não substituem o aceite documental nem as jornadas e a operação do produto.

| ID | Requisito | Implementação/rota | Teste/inspeção | Entrada/recorte | Evidência | Código | Publicação | Resultado | Pendência |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
${report.requirements.map(row=>`| ${row.id} | ${row.requirement} | ${row.implementation} | ${row.test_or_inspection.join(', ')} | ${scopeLabel} | ${row.evidence.join('; ')} | ${report.source_tree_sha256.slice(0,12)} | ${row.publication||'não identificada'} | ${row.result} | ${row.pending.join(', ')||'—'} |`).join('\n')}

## Gates de execução

${report.checks.map(check=>`- ${check.id}: ${check.passed?'verificado':'não verificado'}${check.required===false?' (diagnóstico complementar)':''} — ${check.detail}`).join('\n')}

## Limites

${report.limitations.join('\n\n')}
`;
}
export function releaseOutputPaths(profile:DeliveryProfile,outputArg?:string,dataOutputArg?:string) {
 const output=outputArg||`docs/evidence/release-check-${profile}.json`;
 return {output,dataOutput:dataOutputArg||(profile==='progressive-em'&&outputArg?output.replace(/\.json$/,'')+'-data.json':`docs/evidence/data-release-${profile}.json`),
  markdown:profile==='progressive-em'&&outputArg?output.replace(/\.json$/,'')+'.md':`docs/verification-${profile}.md`};
}
export function assertNewReleaseOutputs(root:string,paths:ReturnType<typeof releaseOutputPaths>):void {
 const resolved=Object.values(paths).map(path=>resolve(root,path));
 if(new Set(resolved).size!==resolved.length)throw new Error('Relatórios JSON, dados e Markdown precisam de destinos distintos.');
 for(const path of resolved)if(existsSync(path))throw new Error(`Relatório imutável já existe: ${path}. Use --output com destino novo.`);
}

function main(){const args=process.argv.slice(2);if(args.includes('--help')){console.log('Uso: npm run release-check -- [--profile progressive|progressive-em|integral] [--bundle PATH] [--inventory-overlay PATH --inventory-overlay-sha256 SHA] [--delivery-scope PATH --delivery-scope-sha256 SHA] [--as-of YYYY-MM-DD] [--output PATH] [--data-output PATH] [--json]\nPerfil padrão: progressive (beta nacional; não certifica ACE-01 integral).\nprogressive-em exige delimitação FGB revisada, preserva EI/EF e avalia as 27 UFs do EM.\nRelatórios são separados por perfil. progressive-em exige destinos inéditos; --output também delimita o Markdown e o relatório de dados.\nO perfil integral preserva as exigências de reconciliação completa.');return;}if(args[0]==='fingerprint'){console.log(sourceTreeHash());return;}
 if(args[0]==='record'){process.exitCode=recordExecution(option(args,'--kind') as EvidenceKind,args);return;}
 const profile=deliveryProfile(args.includes('--profile')?option(args,'--profile')??null:'progressive');
 const paths=releaseOutputPaths(profile,option(args,'--output'),option(args,'--data-output'));
 if(profile==='progressive-em')assertNewReleaseOutputs(process.cwd(),paths);
 const {output}=paths;
 const report=evaluateRelease(process.cwd(),option(args,'--bundle'),profile,{inventoryOverlay:option(args,'--inventory-overlay'),inventoryOverlaySha256:option(args,'--inventory-overlay-sha256'),asOf:option(args,'--as-of'),deliveryScope:option(args,'--delivery-scope'),deliveryScopeSha256:option(args,'--delivery-scope-sha256'),dataOutput:paths.dataOutput});
 mkdirSync(dirname(output),{recursive:true});mkdirSync(dirname(paths.markdown),{recursive:true});
 const writeOptions=profile==='progressive-em'?{flag:'wx'}:undefined;
 writeFileSync(output,JSON.stringify(report,null,2)+'\n',writeOptions);writeFileSync(paths.markdown,releaseMarkdown(report),writeOptions);
 if(args.includes('--json'))console.log(JSON.stringify(report));else console.log(`Entrega ${profile}: ${report.passed?'APROVADA':'NÃO APROVADA'}; ${report.requirements.filter(r=>r.result==='verificado').length}/${report.requirements.filter(r=>r.required).length} requisitos verificados. Relatório: ${output}`);
 process.exitCode=report.passed?0:1;
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url))main();
