import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {UFS} from '../src/shared/contracts';
import {deliveryProfile,documentaryReportApproved,negativeReportApproved,evidenceRequired,documentaryCommand,deliveryIndicators,releaseOutputPaths,assertNewReleaseOutputs} from '../scripts/release-check';

const emReport=()=>({publication:'isolated-em-publication',bundle_sha256:'a'.repeat(64),profile:'progressive-em',passed:true,acceptance_level:'progressive_em_beta',integral_acceptance:false,
 required_stages:['EM'],deferred_stages:['EI','EF'],ufs_progressive_ready:27,ufs_fgb_ready:27,ufs_required:27,required_scopes:27,progressive_ready_scopes:27,fgb_ready_scopes:27,
 delivery_scope:{status:'reviewed',exclusions_applied:false,curriculum_part:'formacao_geral_basica',inventory_mode:'conservative_full_em_envelope',required_stages:['EM'],deferred_stages:['EI','EF'],path:'isolated-scope.json',sha256:'b'.repeat(64),issues:[]},
 coverage:Object.keys(UFS).map(uf=>({uf,progressive_ready:true,fgb_ready:true,integral_acceptance:false})),scope_readiness:Object.keys(UFS).map(uf=>({uf,stage:'EM',component:'organização equivalente',progressive_ready:true})),checks:['ING-04/OPS-02','DAT-01/DAT-02/DAT-05','BETA-01/ING-03','EM-SCOPE/ESC-02'].map(id=>({id,status:'passed'}))});

test('EM acceptance requires its own national, reviewed FGB contract without inheriting other profiles',()=>{
 assert.equal(deliveryProfile('progressive-em'),'progressive-em');
 assert.equal(documentaryReportApproved(emReport(),'progressive-em'),true);
 assert.equal(documentaryReportApproved(emReport(),'progressive'),false);
 assert.equal(documentaryReportApproved(emReport(),'integral'),false);
 for(const mutation of [{profile:'progressive'},{profile:'integral'},{acceptance_level:'progressive_beta'},{integral_acceptance:true},{required_stages:['EI','EF','EM']},{deferred_stages:[]},{ufs_required:26},{ufs_progressive_ready:26},{ufs_fgb_ready:0},{fgb_ready_scopes:0},{bundle_sha256:'unbound'},{progressive_ready_scopes:26},{required_scopes:26}]){
  assert.equal(documentaryReportApproved({...emReport(),...mutation},'progressive-em'),false,JSON.stringify(mutation));
 }
 for(const mutation of [{status:'pending'},{status:'invalid'},{exclusions_applied:true},{curriculum_part:'ensino_medio'},{inventory_mode:'filtered_extracted_rows'},{issues:['unreviewed source']},{sha256:'unbound'},{path:''},{required_stages:['EF']},{deferred_stages:[]}]){
  const report=emReport();assert.equal(documentaryReportApproved({...report,delivery_scope:{...report.delivery_scope,...mutation}},'progressive-em'),false,JSON.stringify(mutation));
 }
});

test('27 duplicated counters cannot replace 27 unique Brazilian UFs or introduce EF scopes',()=>{
 const missingCheck=emReport();missingCheck.checks.pop();assert.equal(documentaryReportApproved(missingCheck,'progressive-em'),false);
 const duplicateCheck=emReport();duplicateCheck.checks.push(duplicateCheck.checks[0]);assert.equal(documentaryReportApproved(duplicateCheck,'progressive-em'),false);
 const singleCheck=emReport();singleCheck.checks=[singleCheck.checks[3]];assert.equal(documentaryReportApproved(singleCheck,'progressive-em'),false);
 const duplicate=emReport();duplicate.coverage[26]=duplicate.coverage[0];assert.equal(documentaryReportApproved(duplicate,'progressive-em'),false);
 const absent=emReport();absent.coverage.pop();assert.equal(documentaryReportApproved(absent,'progressive-em'),false);
 const foreign=emReport();foreign.coverage[26].uf='XX';assert.equal(documentaryReportApproved(foreign,'progressive-em'),false);
 const failed=emReport();failed.coverage[0].progressive_ready=false;assert.equal(documentaryReportApproved(failed,'progressive-em'),false);
 const fgb=emReport();fgb.coverage[0].fgb_ready=false;assert.equal(documentaryReportApproved(fgb,'progressive-em'),false);
 const duplicateExtra=emReport();duplicateExtra.scope_readiness.push(duplicateExtra.scope_readiness[0]);duplicateExtra.required_scopes=28;duplicateExtra.progressive_ready_scopes=28;duplicateExtra.fgb_ready_scopes=28;assert.equal(documentaryReportApproved(duplicateExtra,'progressive-em'),false);
 const ef=emReport();ef.scope_readiness[0].stage='EF';assert.equal(documentaryReportApproved(ef,'progressive-em'),false);
 const duplicateScope=emReport();duplicateScope.scope_readiness[26]=duplicateScope.scope_readiness[0];assert.equal(documentaryReportApproved(duplicateScope,'progressive-em'),false);
});

test('EM negative control removes EM content under the same isolated profile',()=>{
 const negative={profile:'progressive-em',required_stages:['EM'],passed:true,fixture_isolated:true,published_data_modified:false,baseline_passed:true,mutated_passed:false,baseline_sha256:'a'.repeat(64),mutated_sha256:'b'.repeat(64),newly_missing_scope:[{uf:'SP',stage:'EM',component:'Matemática'}]};
 assert.equal(negativeReportApproved(negative,'progressive-em'),true);
 assert.equal(negativeReportApproved(negative,'progressive'),false);
 for(const mutation of [{profile:'progressive'},{required_stages:['EF']},{newly_missing_scope:[{uf:'SP',stage:'EF',component:'Matemática'}]},{newly_missing_scope:[]},{baseline_sha256:'unbound'},{mutated_passed:true},{published_data_modified:true}])assert.equal(negativeReportApproved({...negative,...mutation},'progressive-em'),false,JSON.stringify(mutation));
});

test('release gate forwards the exact corpus, overlay, scope and date without composing data',()=>{
 const options={inventoryOverlay:'existing-overlay.json',inventoryOverlaySha256:'a'.repeat(64),deliveryScope:'reviewed-fgb.json',deliveryScopeSha256:'b'.repeat(64),asOf:'2026-11-16',dataOutput:'isolated-output.json'};
 assert.deepEqual(documentaryCommand('python','progressive-em','existing-manifest.json',options),['python','pipeline/release_check.py','--json','--profile','progressive-em','--output','isolated-output.json','--bundle','existing-manifest.json','--inventory-overlay','existing-overlay.json','--inventory-overlay-sha256','a'.repeat(64),'--as-of','2026-11-16','--delivery-scope','reviewed-fgb.json','--delivery-scope-sha256','b'.repeat(64)]);
 assert.throws(()=>documentaryCommand('python','progressive-em',undefined,options),/bundle/);
 assert.throws(()=>documentaryCommand('python','progressive-em','bundle',{inventoryOverlay:'overlay'}),/juntos/);
 assert.throws(()=>documentaryCommand('python','progressive-em','bundle',{deliveryScope:'scope'}),/juntos/);
 assert.throws(()=>documentaryCommand('python','progressive','bundle',options),/progressive-em/);
 assert.throws(()=>documentaryCommand('python','integral','bundle',options),/perfil progressivo/);
 assert.ok(documentaryCommand('python','progressive-em').includes('docs/evidence/data-release-progressive-em.json'));
});

test('technical EM progress remains visible while scope and national product acceptance are pending',()=>{
 const report=emReport();report.passed=false;report.ufs_progressive_ready=3;report.required_scopes=132;report.progressive_ready_scopes=14;report.delivery_scope.status='pending';report.ufs_fgb_ready=0;report.fgb_ready_scopes=0;
 const indicators=deliveryIndicators(report,'progressive-em');
 assert.equal(indicators.ready_ufs,3);assert.equal(indicators.required_ufs,27);assert.equal(indicators.ready_scopes,14);assert.equal(indicators.required_scopes,132);
 assert.equal(indicators.fgb_ready_ufs,0);assert.equal(indicators.fgb_ready_scopes,0);assert.equal(indicators.scope_status,'pending');assert.equal(indicators.documentary_approved,false);assert.equal(indicators.integral_acceptance,false);
 assert.deepEqual(indicators.required_stages,['EM']);assert.deepEqual(indicators.deferred_stages,['EI','EF']);
 assert.equal(deliveryIndicators(null,'progressive-em').ready_ufs,null);
 assert.equal(deliveryIndicators({...report,profile:'progressive'},'progressive-em').ready_ufs,null);
 assert.equal(evidenceRequired('sources','progressive-em'),false);
 for(const kind of ['data','negative','api','mcp','tests','production','recovery','audit'])assert.equal(evidenceRequired(kind,'progressive-em'),true,kind);
});


test('new EM reports preserve previous evidence and keep JSON, data and Markdown destinations separate',()=>{
 const root=mkdtempSync(join(tmpdir(),'curriculos-em-evidence-'));
 try {
  for(const profile of ['progressive','integral'] as const){
   assert.deepEqual(releaseOutputPaths(profile,'custom.json'),{output:'custom.json',dataOutput:`docs/evidence/data-release-${profile}.json`,markdown:`docs/verification-${profile}.md`});
   assert.equal(releaseOutputPaths(profile,'custom.json','explicit-data.json').dataOutput,'explicit-data.json');
  }
  const paths=releaseOutputPaths('progressive-em','run.json');
  assert.deepEqual(paths,{output:'run.json',dataOutput:'run-data.json',markdown:'run.md'});
  assert.doesNotThrow(()=>assertNewReleaseOutputs(root,paths));
  writeFileSync(join(root,'run-data.json'),'immutable original');
  assert.throws(()=>assertNewReleaseOutputs(root,paths),/imutável já existe/);
  assert.throws(()=>assertNewReleaseOutputs(root,{...paths,dataOutput:paths.output}),/destinos distintos/);
 } finally {rmSync(root,{recursive:true,force:true});}
});

test('versioned FGB partition requires complete national review and reconciled source declarations',()=>{
 const make=()=>{
  const base=emReport();
  return {...base,em_envelope_required_scopes:28,em_envelope_source_declarations:28,fgb_required_source_declarations:27,
   deferred_fgb_source_scopes:[{uf:'TO',stage:'EM',component:'Eletivas',source_id:'isolated-outside'}],
   scope_readiness:base.scope_readiness.map(row=>({...row,source_ids:[`${row.uf}-fgb`]})),
   delivery_scope:{...base.delivery_scope,schema:'curriculos/em-delivery-scope/2',inventory_mode:'reviewed_source_scope_partition_mixed_retained',source_partition_validated:true,
    exclusions_applied:true,deferred_source_scopes:[{uf:'TO',stage:'EM',component:'Eletivas',source_id:'isolated-outside'}],missing_source_ids:[] as string[],reviewed_ufs:Object.keys(UFS).sort()}};
 };
 assert.equal(documentaryReportApproved(make(),'progressive-em'),true);
 for(const field of ['em_envelope_source_declarations','fgb_required_source_declarations','em_envelope_required_scopes']){
  assert.equal(documentaryReportApproved({...make(),[field]:0},'progressive-em'),false,field);
 }
 for(const change of [{source_partition_validated:false},{schema:'curriculos/em-delivery-scope/1'},{exclusions_applied:false},{missing_source_ids:['AP-missing']},{reviewed_ufs:['SP']}]){
  const report=make();assert.equal(documentaryReportApproved({...report,delivery_scope:{...report.delivery_scope,...change}},'progressive-em'),false,JSON.stringify(change));
 }
 const mismatched=make();mismatched.deferred_fgb_source_scopes=[];assert.equal(documentaryReportApproved(mismatched,'progressive-em'),false);
 const duplicate=make();duplicate.delivery_scope.deferred_source_scopes.push(duplicate.delivery_scope.deferred_source_scopes[0]);duplicate.deferred_fgb_source_scopes=duplicate.delivery_scope.deferred_source_scopes;duplicate.em_envelope_source_declarations++;
 assert.equal(documentaryReportApproved(duplicate,'progressive-em'),false);
 const excludedStillRequired=make();excludedStillRequired.scope_readiness.find(row=>row.uf==='TO')!.source_ids=['isolated-outside'];excludedStillRequired.delivery_scope.deferred_source_scopes[0].component='organização equivalente';excludedStillRequired.deferred_fgb_source_scopes=excludedStillRequired.delivery_scope.deferred_source_scopes;
 assert.equal(documentaryReportApproved(excludedStillRequired,'progressive-em'),false);
 const missingIds=make();missingIds.scope_readiness[0].source_ids=[];assert.equal(documentaryReportApproved(missingIds,'progressive-em'),false);
});
