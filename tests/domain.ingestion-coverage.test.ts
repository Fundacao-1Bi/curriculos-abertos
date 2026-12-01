import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mergeIngestionCoverage,mergeSourceAttributedCoverageValues } from '../src/domain/ingestion-coverage';
import { DomainError } from '../src/domain/errors';

const part=(source_id:string,part:string)=>({source_id,part,edition:'test-edition'});
const domainError=(error:unknown)=>error instanceof DomainError&&error.status===422&&error.code==='INGESTION_COVERAGE_AMBIGUOUS';

test('coverage inventory retains every outside-source part and replaces only explicitly targeted entries',()=>{
 const outside=part('source-outside','Unidade 1'),old=part('source-target','Texto antigo'),updated=part('source-target','Texto novo');
 const base={source_ids:['source-outside','source-target'],expected_parts:[outside,old],expected_parts_count:2};
 const raw={source_ids:['source-target','source-foreign'],expected_parts:[updated,part('source-foreign','Não importar')],expected_parts_count:2};
 const originalBase=JSON.stringify(base),originalRaw=JSON.stringify(raw);
 const merged=mergeSourceAttributedCoverageValues([base],[raw],'expected_parts',['source-target']);
 assert.deepEqual(merged,[outside,updated]);assert.equal(merged[0],outside);assert.equal(merged[1],updated);
 assert.equal(JSON.stringify(base),originalBase);assert.equal(JSON.stringify(raw),originalRaw);
});

test('coverage processed/reconciled parts preserve attribution and deterministic first occurrence',()=>{
 for(const key of ['processed_parts','reconciled_parts']){
  const outside=part('untouched','Parte preservada'),target=part('updated','Parte substituída');
  const merged=mergeSourceAttributedCoverageValues([{source_ids:['untouched','updated'],[key]:[outside,part('updated','Antiga')]}],[{source_ids:['updated'],[key]:[target,{edition:'test-edition',part:'Parte substituída',source_id:'updated'}]}],key,['updated']);
  assert.deepEqual(merged,[outside,target]);
 }
});

test('legacy mixed aggregate or unattributed inventories fail explicitly without dropping outside parts',()=>{
 for(const legacy of [3,undefined]){
  const base={source_ids:['outside','target'],expected_parts:legacy,expected_parts_count:3};
  assert.throws(()=>mergeSourceAttributedCoverageValues([base],[],'expected_parts',['target']),domainError);
 }
 assert.throws(()=>mergeSourceAttributedCoverageValues([{source_ids:['outside','target'],expected_parts:[{part:'sem atribuição'}]}],[],'expected_parts',['target']),domainError);
 assert.throws(()=>mergeSourceAttributedCoverageValues([],[{source_ids:['target'],expected_parts:[{part:'sem atribuição'}]}],'expected_parts',['target']),domainError);
 assert.throws(()=>mergeSourceAttributedCoverageValues([{source_ids:['outside'],expected_parts:[part('outside','Real')],expected_parts_count:2}],[],'expected_parts',['target']),domainError);
 assert.deepEqual(mergeSourceAttributedCoverageValues([{source_ids:['target'],expected_parts:3}],[],'expected_parts',['target']),[]);
 assert.deepEqual(mergeSourceAttributedCoverageValues([{source_ids:['outside'],expected_parts:0}],[],'expected_parts',['target']),[]);
});

test('critical errors retain only attributable outside-base and target-raw diagnostics',()=>{
 const outside={source_id:'outside',error:'Erro preservado'},updated={source_id:'target',error:'Erro atual'};
 const result=mergeSourceAttributedCoverageValues([{source_ids:['outside','target'],critical_errors:[outside,{source_id:'target',error:'Erro antigo'}]}],[{source_ids:['target','foreign'],critical_errors:[updated,{source_id:'foreign',error:'Fora do escopo'}]}],'critical_errors',['target']);
 assert.deepEqual(result,[outside,updated]);
 assert.deepEqual(mergeSourceAttributedCoverageValues([{source_ids:['outside'],critical_errors:['Diagnóstico global desta fonte']}],[{source_ids:['target'],critical_errors:['Novo diagnóstico']}],'critical_errors',['target']),['Diagnóstico global desta fonte','Novo diagnóstico']);
 assert.throws(()=>mergeSourceAttributedCoverageValues([{source_ids:['outside','target'],critical_errors:['Diagnóstico sem atribuição']}],[],'critical_errors',['target']),domainError);
});

test('coverage helpers never fabricate inventory entries from positive raw aggregates',()=>{
 assert.throws(()=>mergeSourceAttributedCoverageValues([],[{source_ids:['target'],processed_parts:4}],'processed_parts',['target']),domainError);
 assert.throws(()=>mergeSourceAttributedCoverageValues([],[{source_ids:['target'],processed_parts_count:1}],'processed_parts',['target']),domainError);
 assert.throws(()=>mergeSourceAttributedCoverageValues([{source_ids:[],expected_parts:[{part:'Origem desconhecida'}]}],[],'expected_parts',['target']),domainError);
 assert.deepEqual(mergeSourceAttributedCoverageValues([],[{source_ids:['target'],processed_parts:[],processed_parts_count:0}],'processed_parts',['target']),[]);
});

test('source replacement drops only empty out-of-inventory rows and recomputes target diagnostics',async()=>{
 const makeSource=(id:string,stage:'EI'|'EF'|'EM',components:string[])=>({id,uf:'SP' as const,title:id,issuer:'fixture',official_url:'https://example.invalid',artifact_url:null,stages:[stage],components,document_type:'fixture',normative_parts:['Parte '+id],redistribution:'fixture',status:'ready',mandatory:true,stage_component_inventory:{[stage]:components}});
 const target=makeSource('target-ei','EI',['Campo A']),norm=makeSource('target-em','EM',[]),outside=makeSource('outside-rj','EF',['Matemática']);
 const partRow=(source_id:string)=>({source_id,part:'Parte '+source_id,edition:'fixture'});
 const oldTarget={uf:'SP',stage:'EI',component:'Campo A',source_ids:['target-ei'],expected_parts:[partRow('target-ei')],expected_parts_count:1,processed_parts:[partRow('target-ei')],processed_parts_count:1,reconciled_parts:[],reconciled_parts_count:0,pending:['Reconciliação antiga','Candidatos com fronteiras pendentes'],reconciliation_issues:[{source_id:'target-ei',issues:['stale_receipt'],unaccounted_item_count:9}],whole_sources_reconciled:[],whole_sources_pending:['target-ei'],critical_errors:[]};
 const oldOrphanEi={uf:'SP',stage:'EI',component:null,source_ids:[],pending:['antiga pendência']};
 const oldOrphanEf={uf:'SP',stage:'EF',component:null,source_ids:[],pending:['antiga pendência']};
 const currentEm={uf:'SP',stage:'EM',component:null,source_ids:['target-em'],expected_parts:[partRow('target-em')],expected_parts_count:1,processed_parts:[partRow('target-em')],processed_parts_count:1,reconciled_parts:[partRow('target-em')],reconciled_parts_count:1,pending:[],reconciliation_issues:[],whole_sources_reconciled:['target-em'],whole_sources_pending:[],critical_errors:[]};
 const offTarget={uf:'RJ',stage:'EF',component:'Matemática',source_ids:['outside-rj'],pending:['preserve'],custom:'off-target'};
 const incomingEi={...oldTarget,expected_parts:[partRow('target-ei')],expected_parts_count:1,processed_parts:[partRow('target-ei')],processed_parts_count:1,reconciled_parts:[partRow('target-ei')],reconciled_parts_count:1,pending:[],reconciliation_issues:[],whole_sources_reconciled:['target-ei'],whole_sources_pending:[]};
 const incomingEm={...currentEm};
 const fakeClient={query:async()=>({rows:[{item_count:2,items_with_evidence:2,relation_count:0,learning_types:{habilidade:2},relations:{},relation_types:{},review_statuses:{},technical_review_statuses:{},publication_statuses:{}}]})};
 const merged=await mergeIngestionCoverage(fakeClient as never,[oldTarget,oldOrphanEi,oldOrphanEf,currentEm,offTarget],[incomingEi,incomingEm],['target-ei','target-em'],[target,norm,outside] as never);
 assert.equal(merged.some(row=>row.uf==='SP'&&row.stage==='EI'&&row.component===null),false);
 assert.equal(merged.some(row=>row.uf==='SP'&&row.stage==='EF'&&row.component===null),false);
 const ei=merged.find(row=>row.uf==='SP'&&row.stage==='EI'&&row.component==='Campo A')!;
 assert.deepEqual(ei.reconciliation_issues,[]);assert.deepEqual(ei.pending,['Atualização de fonte exige nova reconciliação documental deste recorte.']);
 assert.deepEqual(ei.whole_sources_reconciled,['target-ei']);assert.deepEqual(ei.whole_sources_pending,[]);assert.equal(ei.coverage_revalidation,undefined);
 const em=merged.find(row=>row.uf==='SP'&&row.stage==='EM'&&row.component===null)!;assert.deepEqual(em.source_ids,['target-em']);
 assert.equal(merged.find(row=>row.uf==='RJ'),offTarget);
});
