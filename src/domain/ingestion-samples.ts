import {DomainError} from './errors';
import {createHash} from 'node:crypto';

type Row=Record<string,unknown>;
const stable=(v:unknown):string=>Array.isArray(v)?'['+v.map(stable).join(',')+']':v&&typeof v==='object'?'{'+Object.entries(v).sort(([a],[b])=>a.localeCompare(b)).map(([k,x])=>JSON.stringify(k)+':'+stable(x)).join(',')+'}':JSON.stringify(v)??'null';
const key=(row:Row)=>JSON.stringify([row.uf,row.stage,row.component,row.item_id]);

/** Parse each input separately; do not silently accept duplicate keys or RAW samples outside the target. */
export function readUpdateSamples(verification:unknown,inventory:Set<string>,targets:Set<string>,raw:boolean):Row[]{
 if(verification==null)return [];
 if(typeof verification!=='object'||Array.isArray(verification))throw new DomainError(409,'UPDATE_SAMPLE_INVALID','Verificação de amostras inválida.');
 const values=(verification as Row).samples;if(values===undefined)return [];
 if(!Array.isArray(values))throw new DomainError(409,'UPDATE_SAMPLE_INVALID','Lista de amostras inválida.');
 const seen=new Set<string>();return values.map(value=>{
  if(!value||typeof value!=='object'||Array.isArray(value))throw new DomainError(409,'UPDATE_SAMPLE_INVALID','Amostra inválida.');
  const row=value as Row;
  if(typeof row.source_id!=='string'||typeof row.item_id!=='string'||typeof row.uf!=='string'||typeof row.stage!=='string'||!(typeof row.component==='string'||row.component===null)||!Number.isInteger(row.page)||Number(row.page)<1||typeof row.artifact_sha256!=='string'||!/^[a-f0-9]{64}$/.test(row.artifact_sha256)||typeof row.literal_text_in_page!=='boolean')throw new DomainError(409,'UPDATE_SAMPLE_INVALID','Amostra sem âncora ou escopo válido.');
  if(!inventory.has(row.source_id)||raw&&!targets.has(row.source_id))throw new DomainError(409,'UPDATE_SAMPLE_OUTSIDE_SCOPE','Amostra fora do inventário ou alvo.');
  const k=key(row);if(seen.has(k))throw new DomainError(409,'UPDATE_SAMPLE_DUPLICATE','Amostras duplicadas para o mesmo item e estrato.');seen.add(k);return row;
 });
}
function anchored(sample:Row,source:Row|undefined,item:Row|undefined):boolean{
 if(!source||!item||!Object.hasOwn(sample,'code')||!Object.hasOwn(item,'code')||source.sha256!==sample.artifact_sha256||item.id!==sample.item_id||item.source_id!==sample.source_id||item.uf!==sample.uf||item.code!==sample.code)return false;
 if(Object.hasOwn(sample,'text')&&sample.text!==item.text)return false;
 if(sample.text_sha256!=null&&(typeof item.text!=='string'||typeof sample.text_sha256!=='string'||createHash('sha256').update(item.text,'utf8').digest('hex')!==sample.text_sha256))return false;
 if(!Array.isArray(item.evidence)||!item.evidence.some(e=>e&&typeof e==='object'&&e.source_id===sample.source_id&&e.page===sample.page))return false;
 if(Object.hasOwn(sample,'evidence')&&stable(sample.evidence)!==stable(item.evidence))return false;
 if(!Array.isArray(item.positions))return false;
 const positions=item.positions.filter(p=>p&&typeof p==='object'&&p.stage===sample.stage&&(p.component||p.area||null)===sample.component);
 if(!positions.length)return false;
 // These fields are optional on historical samples, but a provided claim must
 // refer to the actual candidate rather than silently carrying stale locators.
 if(Object.hasOwn(sample,'positions')&&stable(sample.positions)!==stable(item.positions))return false;
 if(Object.hasOwn(sample,'position')&&(!Array.isArray(sample.position)||!sample.position.length||!sample.position.every(p=>positions.some(current=>stable(current)===stable(p)))))return false;
 if(sample.year_stratum!=null&&(!Number.isInteger(sample.year_stratum)||Number(sample.year_stratum)<1||Number(sample.year_stratum)>12||!positions.some(p=>Array.isArray(p.years)&&p.years.includes(sample.year_stratum))))return false;
 if(sample.year_stratum!=null&&Array.isArray(sample.position)&&!sample.position.some(p=>p&&typeof p==='object'&&Array.isArray(p.years)&&p.years.includes(sample.year_stratum)))return false;
 return true;
}
/** Target samples survive only if the underlying source and item are byte-value equivalent and still anchor the sample.
 * Outside-target samples keep their order and content. Changed target samples are recorded, never silently carried forward. */
export function mergeUpdateSamples(input:{base:Row[];raw:Row[];targets:Set<string>;baseSources:Map<string,Row>;candidateSources:Map<string,Row>;baseItems:Map<string,Row>;candidateItems:Map<string,Row>}){
 const merged:Row[]=[],byKey=new Map<string,Row>(),invalidated:{source_id:unknown;item_id:unknown;uf:unknown;stage:unknown;component:unknown;reason:string}[]=[];
 for(const sample of input.base){
  const sourceId=sample.source_id as string,itemId=sample.item_id as string;
  if(input.targets.has(sourceId)){
   const bs=input.baseSources.get(sourceId),cs=input.candidateSources.get(sourceId),bi=input.baseItems.get(itemId),ci=input.candidateItems.get(itemId);
   const reason=!bs||!cs||stable(bs)!==stable(cs)?'source_changed_or_missing':!bi||!ci||stable(bi)!==stable(ci)?'item_changed_or_missing':!anchored(sample,cs,ci)?'anchor_invalid':null;
   if(reason){invalidated.push({source_id:sample.source_id,item_id:sample.item_id,uf:sample.uf,stage:sample.stage,component:sample.component,reason});continue;}
  }
  merged.push(sample);byKey.set(key(sample),sample);
 }
 for(const sample of input.raw){
  if(!anchored(sample,input.candidateSources.get(sample.source_id as string),input.candidateItems.get(sample.item_id as string)))throw new DomainError(409,'UPDATE_SAMPLE_ANCHOR_INVALID','Amostra RAW não corresponde à fonte, item, página e posição do candidato.');
  const k=key(sample),previous=byKey.get(k);if(previous){if(stable(previous)!==stable(sample))throw new DomainError(409,'UPDATE_SAMPLE_CONFLICT','Amostras conflitam no mesmo item e estrato.');continue;}
  merged.push(sample);byKey.set(k,sample);
 }
 return {samples:merged,invalidated};
}
