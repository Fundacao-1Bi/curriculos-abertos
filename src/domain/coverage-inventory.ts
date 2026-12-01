import type {Source} from '../shared/contracts';

type Row=Record<string,unknown>;
type Stage='EI'|'EF'|'EM';
const STAGES:Stage[]=['EI','EF','EM'];
const REVALIDATION_PENDING='Atualização de fonte exige nova reconciliação documental deste recorte.';
const keyOf=(uf:unknown,stage:unknown,component:unknown)=>JSON.stringify([uf??null,stage??null,component??null]);
const stable=(value:unknown):string=>Array.isArray(value)?'['+value.map(stable).join(',')+']':value&&typeof value==='object'?'{'+Object.entries(value as Row).sort(([a],[b])=>a.localeCompare(b)).map(([key,item])=>JSON.stringify(key)+':'+stable(item)).join(',')+'}':JSON.stringify(value)??'null';
const stringIds=(value:unknown):string[]=>Array.isArray(value)?value.filter((id):id is string=>typeof id==='string'):[];
const count=(row:Row,key:string):number=>typeof row[key+'_count']==='number'?Number(row[key+'_count']):Array.isArray(row[key])?(row[key] as unknown[]).length:0;
const equalIds=(left:unknown,right:string[])=>{const a=stringIds(left).sort(),b=[...right].sort();return a.length===b.length&&a.every((id,index)=>id===b[index]);};

function sourceComponents(source:Source,stage:Stage):string[]{
 const inventory=(source as Row).stage_component_inventory;
 const declared=inventory&&typeof inventory==='object'&&!Array.isArray(inventory)?(inventory as Row)[stage]:undefined;
 if(Array.isArray(declared))return declared.filter((value):value is string=>typeof value==='string');
 return source.stages.length===1&&Array.isArray(source.components)?source.components:[];
}

/** Mirror the source-derived key rules used by pipeline/release_check.py. */
export function coverageScopeInventory(sources:Source[],uf:string,stage?:string,component?:string):Map<string,string[]>{
 const output=new Map<string,string[]>();
 for(const currentStage of stage?[stage as Stage]:STAGES){
  const scoped=sources.filter(source=>source.uf===uf&&source.mandatory!==false&&source.stages.includes(currentStage));
  if(!scoped.length)continue;
  const components:(string|null)[]=[...new Set(scoped.flatMap(source=>sourceComponents(source,currentStage)))].sort();
  if(!components.length||scoped.some(source=>sourceComponents(source,currentStage).length===0))components.push(null);
  for(const currentComponent of components){
   if(component!==undefined&&currentComponent!==component)continue;
   const sourceIds=scoped.filter(source=>{const declared=sourceComponents(source,currentStage);return currentComponent===null?!declared.length:declared.includes(currentComponent);}).map(source=>source.id).sort();
   if(sourceIds.length)output.set(keyOf(uf,currentStage,currentComponent),sourceIds);
  }
 }
 return output;
}

/** True only when the current published key set and its source attribution are exact. */
export function coverageInventoryConsistent(rows:Row[],sources:Source[],uf:string,stage?:string,component?:string):boolean{
 const expected=coverageScopeInventory(sources,uf,stage,component);
 const actual=rows.filter(row=>row.uf===uf&&(stage===undefined||row.stage===stage)&&(component===undefined||row.component===component));
 if(!expected.size||actual.length!==expected.size)return false;
 const counts=new Map<string,number>();
 for(const row of actual){const key=keyOf(row.uf,row.stage,row.component);counts.set(key,(counts.get(key)??0)+1);const sourceIds=expected.get(key);if(!sourceIds||!equalIds(row.source_ids,sourceIds))return false;}
 return [...expected.keys()].every(key=>counts.get(key)===1);
}

/** Readiness must carry a checker proof for this content identity and exact inventory row. */
export function coverageRowReadiness(rows:Row[],sources:Source[],contentIdentity:unknown,row:Row):boolean{
 if(typeof row.uf!=='string'||!STAGES.includes(row.stage as Stage)||!(typeof row.component==='string'||row.component===null))return false;
 if(!coverageInventoryConsistent(rows,sources,row.uf,row.stage as string))return false;
 const key=keyOf(row.uf,row.stage,row.component),expected=coverageScopeInventory(sources,row.uf,row.stage as string).get(key);
 if(!expected||!equalIds(row.source_ids,expected))return false;
 const proof=row.coverage_revalidation&&typeof row.coverage_revalidation==='object'&&!Array.isArray(row.coverage_revalidation)?row.coverage_revalidation as Row:null;
 if(!proof||proof.version!=='scope-readiness/1'||proof.ready!==true||!Array.isArray(proof.issues)||proof.issues.length!==0||!equalIds(proof.source_ids,expected)||stable(proof.candidate_content_identity)!==stable(contentIdentity)||typeof proof.report_path!=='string'||!proof.report_path.startsWith('var/ingestion-revalidation/')||typeof proof.report_sha256!=='string'||!/^[a-f0-9]{64}$/.test(proof.report_sha256))return false;
 if(row.ready!==true||row.reconciled!==true||!Array.isArray(row.critical_errors)||row.critical_errors.length>0)return false;
 if(!Array.isArray(row.reconciliation_issues)||row.reconciliation_issues.length>0)return false;
 if(!Array.isArray(row.pending)||row.pending.some(value=>typeof value!=='string'||value!==REVALIDATION_PENDING))return false;
 const expectedCount=count(row,'expected_parts');
 if(count(row,'processed_parts')!==expectedCount||count(row,'reconciled_parts')!==expectedCount)return false;
 if(expectedCount===0){
  return row.reconciliation_basis==='whole_source_v2'&&row.whole_source_reconciliation_complete===true&&equalIds(row.whole_sources_reconciled,expected)&&Array.isArray(row.whole_sources_pending)&&row.whole_sources_pending.length===0;
 }
 return expectedCount>0;
}

/** Prevent a historical ready flag from escaping through the public coverage endpoint. */
export function publicCoverageRows(rows:Row[],sources:Source[],contentIdentity:unknown):Row[]{
 const counts=new Map<string,number>();for(const row of rows){const key=keyOf(row.uf,row.stage,row.component);counts.set(key,(counts.get(key)??0)+1);}
 return rows.map(row=>{
  const expected=typeof row.uf==='string'&&typeof row.stage==='string'?coverageScopeInventory(sources,row.uf,row.stage).get(keyOf(row.uf,row.stage,row.component)):undefined;
  const consistent=Boolean(expected&&equalIds(row.source_ids,expected)&&counts.get(keyOf(row.uf,row.stage,row.component))===1);
  const ready=consistent&&coverageRowReadiness(rows,sources,contentIdentity,row);
  return{...row,inventory_consistent:consistent,readiness_verified:ready,ready,reconciled:ready};
 });
}
