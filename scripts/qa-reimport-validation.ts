import assert from 'node:assert/strict';

export interface UfItemIdentity {id:string;uf:string;}

/** Proves each non-support item belongs to the target UF and support is the exact complement. */
export function verifyUfItemMembership(items:readonly UfItemIdentity[],uf:string,supportItemIds:unknown){
 assert.match(uf,/^[A-Z]{2}$/,'UF do recorte inválida.');
 assert.ok(Array.isArray(supportItemIds),'Manifesto precisa listar os IDs de suporte.');
 const support=new Set<string>();
 for(const id of supportItemIds){assert.equal(typeof id,'string','ID de suporte inválido.');assert.ok(id.length>0,'ID de suporte vazio.');assert.ok(!support.has(id),'ID de suporte duplicado.');support.add(id);}
 const seen=new Set<string>();let primary=0;
 for(const item of items){
  assert.ok(item.id,'ID de item vazio.');assert.ok(!seen.has(item.id),`Item duplicado no recorte: ${item.id}`);seen.add(item.id);
  const isSupport=support.has(item.id);assert.equal(item.uf===uf,!isSupport,`${item.id}: item primário precisa ser ${uf}; somente registros de suporte podem pertencer a outra UF.`);
  if(!isSupport)primary++;
 }
 for(const id of support)assert.ok(seen.has(id),`ID de suporte ausente do recorte: ${id}`);
 assert.ok(primary>0,'Recorte precisa conter itens primários da UF alvo.');
 assert.equal(primary+support.size,items.length,'Itens primários e de suporte devem formar exatamente o total exportado.');
 return{primary,support:support.size};
}

export function assertCsvReimportRowWidth(row:readonly unknown[]){
 assert.equal(row.length,3,'Registro CSV deve preservar exatamente três colunas.');
}

/** Tracks IDs and coverage indices across the entire streamed CSV, including batch boundaries. */
export function createCsvReimportVerifier(expectedCoverage:number){
 assert.ok(Number.isSafeInteger(expectedCoverage)&&expectedCoverage>=0,'Contagem de cobertura inválida.');
 const ids={source:new Set<string>(),item:new Set<string>(),relation:new Set<string>()},coverage=new Set<number>();
 return{
  acceptRecord(type:'source'|'item'|'relation',id:string){assert.ok(id.length>0,`ID CSV vazio para ${type}.`);assert.ok(!ids[type].has(id),`ID CSV duplicado em ${type}: ${id}`);ids[type].add(id);},
  acceptCoverage(id:string){assert.match(id,/^(0|[1-9]\d*)$/,'Índice CSV de cobertura inválido.');const index=Number(id);assert.ok(Number.isSafeInteger(index)&&index<expectedCoverage,'Índice CSV de cobertura fora do manifesto.');assert.ok(!coverage.has(index),`Índice CSV de cobertura duplicado: ${index}`);coverage.add(index);},
  finish(){assert.equal(coverage.size,expectedCoverage,'CSV precisa conter todos os índices de cobertura exatamente uma vez.');for(let index=0;index<expectedCoverage;index++)assert.ok(coverage.has(index),`Índice de cobertura ausente no CSV: ${index}`);}
 };
}
