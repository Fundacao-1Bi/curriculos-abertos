import {test} from 'node:test';
import assert from 'node:assert/strict';
import type {Source} from '../src/shared/contracts';
import {coverageInventoryConsistent,coverageRowReadiness,publicCoverageRows} from '../src/domain/coverage-inventory';

const identity={version:'test-content-identity',items_jsonl_sha256:'a'.repeat(64)};
const source=(overrides:Record<string,unknown>={})=>({id:'sp-ei',uf:'SP',title:'Currículo de fixture',issuer:'fixture',official_url:'https://example.invalid',artifact_url:null,stages:['EI'],components:['Campo A'],document_type:'fixture',normative_parts:['Parte A'],redistribution:'fixture',status:'ready',mandatory:true,stage_component_inventory:{EI:['Campo A']},...overrides}) as unknown as Source;
const mappedRow=(overrides:Record<string,unknown>={})=>({uf:'SP',stage:'EI',component:'Campo A',source_ids:['sp-ei'],expected_parts:[{source_id:'sp-ei',part:'Parte A'}],expected_parts_count:1,processed_parts:[{source_id:'sp-ei',part:'Parte A'}],processed_parts_count:1,reconciled_parts:[{source_id:'sp-ei',part:'Parte A'}],reconciled_parts_count:1,critical_errors:[],reconciliation_issues:[],pending:[],ready:true,reconciled:true,coverage_revalidation:{version:'scope-readiness/1',ready:true,issues:[],source_ids:['sp-ei'],candidate_content_identity:identity,report_path:'var/ingestion-revalidation/candidate.json',report_sha256:'b'.repeat(64)},...overrides});

test('public readiness requires exact scope inventory and current content-bound checker proof',()=>{
 const rows=[mappedRow()];const sources=[source()];
 assert.equal(coverageInventoryConsistent(rows,sources,'SP','EI'),true);
 assert.equal(coverageRowReadiness(rows,sources,identity,rows[0]),true);
 assert.equal(publicCoverageRows(rows,sources,identity)[0].ready,true);
 assert.equal(publicCoverageRows(rows,sources,{...identity,items_jsonl_sha256:'c'.repeat(64)})[0].ready,false);
});

test('a historical ready flag cannot replace the checker proof or source attribution',()=>{
 const stale=mappedRow({coverage_revalidation:undefined});
 assert.equal(publicCoverageRows([stale],[source()],identity)[0].ready,false);
 const mismatched=mappedRow({source_ids:['another-source']});
 assert.equal(publicCoverageRows([mismatched],[source()],identity)[0].ready,false);
});

test('an extra legacy null scope invalidates an otherwise ready component row',()=>{
 const rows=[mappedRow(),mappedRow({component:null,source_ids:[],expected_parts:[],expected_parts_count:0,processed_parts:[],processed_parts_count:0,reconciled_parts:[],reconciled_parts_count:0})];
 assert.equal(coverageInventoryConsistent(rows,[source()],'SP','EI'),false);
 assert.equal(publicCoverageRows(rows,[source()],identity).every(row=>row.ready===false),true);
});

test('a source-level non-component scope needs its own complete whole-source reconciliation',()=>{
 const normative=source({id:'sp-em-act',stages:['EM'],components:[],stage_component_inventory:{EM:[]}});
 const row=mappedRow({stage:'EM',component:null,source_ids:['sp-em-act'],expected_parts:[],expected_parts_count:0,processed_parts:[],processed_parts_count:0,reconciled_parts:[],reconciled_parts_count:0,reconciliation_basis:'whole_source_v2',whole_source_reconciliation_complete:true,whole_sources_reconciled:['sp-em-act'],whole_sources_pending:[],coverage_revalidation:{version:'scope-readiness/1',ready:true,issues:[],source_ids:['sp-em-act'],candidate_content_identity:identity,report_path:'var/ingestion-revalidation/candidate.json',report_sha256:'b'.repeat(64)}});
 assert.equal(coverageRowReadiness([row],[normative],identity,row),true);
 const incomplete={...row,whole_sources_reconciled:[],whole_sources_pending:['sp-em-act']};
 assert.equal(coverageRowReadiness([incomplete],[normative],identity,incomplete),false);
});
