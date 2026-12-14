import { and,eq } from 'drizzle-orm';
import { pool,db } from '../db/client';
import { publications,currentPublication,publicationVisibility } from '../db/schema';
import { MAX_PAGE, UFS, paginationLimit, type Learning, type Query, type Relation, type Result, type Source, type UF } from '../shared/contracts';
import {documentaryContext} from './documentary-context';
import { DomainError } from './errors';
import {coverageInventoryConsistent,coverageRowReadiness,publicCoverageRows} from './coverage-inventory';
import {deliveryStatus,type AvailableKindCount} from './delivery-status';
import {catalogueStage,catalogueSources} from './uf-catalogue';
import {comparisonColumnFilters,comparisonSearchFilters} from './comparison-filters';
import {canonicalFacetValue, facetValueMatches} from '../shared/curricular-facets';
import {componentCondition, namedFacetCondition} from './facet-predicates';
import { normalize } from './normalize';
import {parseAgeMonths} from './age';
import { queryCache } from './query-cache';
import {LEARNING_KINDS,isLearningKind,itemKindCategory,summarizeKindCategories,ITEM_KIND_POLICY,ITEM_KIND_CATEGORY_LABELS} from './item-kinds';
export { DomainError } from './errors';
export { importBundle, setDefaultPublication, validateBundle } from './publication';
export {LEARNING_KINDS} from './item-kinds';
export const LIMITS={page:100,batch:100,comparison_ufs:3,export:1_000_000};
const methodology='Contagens descrevem registros do recorte publicado. Ausência de vínculo não comprova ausência pedagógica. Código comum ou referência nacional comum não demonstram equivalência integral. Verificação automatizada não é revisão pedagógica humana.';
function originValues(origin:unknown):string[] {const value=String(origin);for(const group of [['declaracao_fonte','source_declaration','declared_by_source'],['regra_fonte','regra_explicada_fonte','source_rule'],['interpretacao_editorial','editorial_interpretation'],['sugestao_automatica','automatic_suggestion']])if(group.includes(value))return group;return[value];}
/** Apply relation filters to the particular link being inspected, including historical origin aliases. */
export function relationFilterConditions(q:Query,alias:string,bind:(value:unknown)=>string):string[] {
 const conditions:string[]=[];
 for(const key of ['relation_type','origin','technical_validation_status','pedagogical_review_status','publication_status'] as const){
  if(q[key])conditions.push(key==='origin'?`${alias}.origin=ANY(${bind(originValues(q[key]))}::text[])`:`${alias}.${key}=${bind(q[key])}`);
 }
 return conditions;
}
function relationMatches(relation:Relation,q:Query):boolean {return(!q.relation_type||relation.relation_type===q.relation_type)&&(!q.origin||originValues(q.origin).includes(relation.origin))&&(!q.technical_validation_status||relation.technical_validation_status===q.technical_validation_status)&&(!q.pedagogical_review_status||relation.pedagogical_review_status===q.pedagogical_review_status)&&(q.publication_status?relation.publication_status===q.publication_status:relation.publication_status!=='rejected');}

export function boundedQuery(q:Query={}):Query & {page:number;limit:number} {
 const page=Number(q.page??1), limit=Number(q.limit??25);
 if(!Number.isSafeInteger(page)||page<1||page>MAX_PAGE||!Number.isSafeInteger(limit)||limit<1||limit>LIMITS.page)throw new DomainError(400,'INVALID_PAGINATION','Página deve ser positiva; limite de 1 a 100.');
 if(q.q!==undefined&&(typeof q.q!=='string'||q.q.length>500))throw new DomainError(400,'INVALID_QUERY','Busca deve ter até 500 caracteres.');
 if(q.uf!==undefined&&!String(q.uf).split(',').every(u=>u==='BR'||Object.hasOwn(UFS,u)))throw new DomainError(400,'INVALID_UF','UF inválida.');
 if(q.stage!==undefined&&!['EI','EF','EM'].includes(String(q.stage)))throw new DomainError(400,'INVALID_STAGE','Etapa deve ser EI, EF ou EM.');
 if(q.record_scope!==undefined&&!['learning','documentary','all'].includes(q.record_scope))throw new DomainError(400,'INVALID_FILTER','Escolha uma categoria válida de registros.');
 for(const key of ['parent_id','source_id','national_id','curriculum','edition','component','area','kind','age_group','period','relation_type','origin','technical_validation_status','pedagogical_review_status','publication_status'])if(q[key]!==undefined&&(typeof q[key]!=='string'||!(q[key] as string).length||(q[key] as string).length>500))throw new DomainError(400,'INVALID_FILTER',`Filtro ${key} deve ser texto de 1 a 500 caracteres.`);
 if(q.age_months!==undefined)parseAgeMonths(q.age_months);
 return{...q,page,limit};
}
export async function resolvePublication(publication?:string):Promise<string> {
 if(publication){if(typeof publication!=='string'||publication.length>160)throw new DomainError(400,'INVALID_PUBLICATION','Publicação inválida.');const found=await db.select({id:publications.id}).from(publications).innerJoin(publicationVisibility,eq(publications.id,publicationVisibility.publicationId)).where(and(eq(publications.id,publication),eq(publicationVisibility.status,'published'))).limit(1);if(!found.length)throw new DomainError(404,'PUBLICATION_NOT_FOUND','Publicação de dados inexistente.');return publication;}
 const selected=await db.select({publication_id:currentPublication.publicationId}).from(currentPublication).innerJoin(publicationVisibility,eq(currentPublication.publicationId,publicationVisibility.publicationId)).where(and(eq(currentPublication.singleton,true),eq(publicationVisibility.status,'published'))).limit(1);
 if(!selected.length)throw new DomainError(503,'NO_PUBLICATION','Nenhuma publicação carregada. Importe um bundle verificado.');
 return selected[0].publication_id;
}
async function coverageRows(id:string):Promise<Record<string,unknown>[]> {const r=await pool.query('SELECT payload FROM publication_coverage WHERE publication_id=$1 ORDER BY row_index',[id]);return r.rows.map(x=>x.payload as Record<string,unknown>);}
async function readCoverageContext(id:string){const[rows,sources,publication]=await Promise.all([coverageRows(id),pool.query('SELECT payload FROM sources WHERE publication_id=$1 ORDER BY uf,id',[id]),pool.query("SELECT payload->'content_identity' AS content_identity FROM publications WHERE id=$1",[id])]);return{rows,sources:sources.rows.map(row=>row.payload as Source),contentIdentity:publication.rows[0]?.content_identity};}
const coverageByEdition=queryCache<Awaited<ReturnType<typeof readCoverageContext>>>(2);
function coverageContext(id:string){const load=()=>readCoverageContext(id);return coverageByEdition(id,load)??load();}
function coverageComplete(rows:Record<string,unknown>[],sources:Source[],contentIdentity:unknown,uf:string,stage?:string,component?:string):boolean {
 if(component&&canonicalFacetValue(component,'component')){
  const matches=rows.filter(row=>row.uf===uf&&typeof row.stage==='string'&&(!stage||row.stage===stage)&&typeof row.component==='string'&&facetValueMatches('component',row.component,component,row.stage));
  return matches.length>0&&matches.every(row=>coverageComplete(rows,sources,contentIdentity,uf,String(row.stage),String(row.component)));
 }
 const selected=rows.filter(row=>row.uf===uf&&(stage===undefined||row.stage===stage)&&(component===undefined||row.component===component));
 return selected.length>0&&coverageInventoryConsistent(rows,sources,uf,stage,component)&&selected.every(row=>coverageRowReadiness(rows,sources,contentIdentity,row));
}
export function nextPage(q:Query,publication:string,total:number) {const page=Number(q.page??1),limit=Number(q.limit??25);if(page*limit>=total||paginationLimit(page,limit,total))return null;const p=new URLSearchParams();for(const[k,v]of Object.entries({...q,publication,page:page+1,limit}))if(v!==undefined&&v!==null)p.set(k,String(v));return'/api/v1/aprendizagens?'+p.toString();}
function result<T>(publication:string,data:T,extra:Record<string,unknown>={}):Result<T>{return{publication,data,...extra};}
interface Filter {where:string; values:unknown[]; rank:string;}
export function itemFilter(q:Query,publication:string,alias='i',positionDiscipline?:string):Filter {
 const values:unknown[]=[publication],conditions=[`${alias}.publication_id=$1`];
 const bind=(v:unknown)=>{values.push(v);return'$'+values.length;};
 if(q.uf)conditions.push(`${alias}.uf=ANY(${bind(String(q.uf).split(','))}::text[])`);
 if(q.curriculum)conditions.push(`${alias}.curriculum_id=${bind(q.curriculum)}`);
 if(q.kind)conditions.push(`${alias}.kind=${bind(q.kind)}`);
 if(q.record_scope==='learning')conditions.push(`${alias}.kind=ANY(${bind(LEARNING_KINDS)}::text[])`);
 if(q.record_scope==='documentary')conditions.push(`${alias}.kind<>ALL(${bind(LEARNING_KINDS)}::text[])`);
 if(q.edition)conditions.push(`EXISTS(SELECT 1 FROM sources sx WHERE sx.publication_id=${alias}.publication_id AND sx.id=${alias}.source_id AND sx.payload->>'edition'=${bind(q.edition)})`);
 if(q.parent_id)conditions.push(`${alias}.payload->>'parent_id'=${bind(q.parent_id)}`);
 if(q.source_id)conditions.push(`${alias}.source_id=${bind(q.source_id)}`);
 if(q.national_id)conditions.push(`EXISTS(SELECT 1 FROM relation_members local_member JOIN relation_members national_member ON national_member.publication_id=local_member.publication_id AND national_member.relation_id=local_member.relation_id WHERE local_member.publication_id=${alias}.publication_id AND local_member.item_id=${alias}.id AND national_member.item_id=${bind(q.national_id)})`);
 const positionConditions:string[]=[];
 if(q.stage)positionConditions.push(`p->>'stage'=${bind(q.stage)}`);
 const disciplines=new Set([q.component,positionDiscipline].filter((value):value is string=>Boolean(value)));
 for(const discipline of disciplines) positionConditions.push(componentCondition(discipline,bind));
 if(q.area)positionConditions.push(namedFacetCondition('area',String(q.area),bind));
 if(q.age_group)positionConditions.push(namedFacetCondition('age_group',String(q.age_group),bind,q.include_unknown_positions===true||q.include_unknown_positions==='true'));
 if(q.age_months!==undefined){const range=parseAgeMonths(q.age_months),lo=bind(range.min),hi=bind(range.max);const ageMin="CASE WHEN p->>'age_min_months' ~ '^[0-9]{1,4}$' THEN (p->>'age_min_months')::integer END",ageMax="CASE WHEN p->>'age_max_months' ~ '^[0-9]{1,4}$' THEN (p->>'age_max_months')::integer END";const known=`(${ageMin})>=0 AND (${ageMax})<=1800 AND (${ageMin})<=(${ageMax}) AND jsonb_typeof(p->'age_evidence')='array' AND p->'age_evidence'<>'[]'::jsonb`;const overlap=`((${known}) AND (${ageMin})<=${hi} AND (${ageMax})>=${lo})`;positionConditions.push(q.include_unknown_positions===true||q.include_unknown_positions==='true'?`(${overlap} OR (${ageMin}) IS NULL OR (${ageMax}) IS NULL OR p->'age_evidence' IS NULL OR p->'age_evidence'='null'::jsonb OR p->'age_evidence'='[]'::jsonb)`:overlap);}
 if(q.period)positionConditions.push(`p->>'period'=${bind(q.period)}`);
 if(q.year){const yearText=String(q.year);if(!/^\d{1,2}(-\d{1,2})?$/.test(yearText))throw new DomainError(400,'INVALID_YEAR','Ano deve ser inteiro ou faixa, como 6-9.');const[a,b]=yearText.split('-').map(Number);const end=b??a;if(a<1||end>12||a>end)throw new DomainError(400,'INVALID_YEAR','Faixa de anos inválida.');const years=Array.from({length:end-a+1},(_,n)=>String(a+n));const match=`EXISTS(SELECT 1 FROM jsonb_array_elements_text(CASE WHEN jsonb_typeof(p->'years')='array' THEN p->'years' ELSE '[]'::jsonb END) y WHERE y=ANY(${bind(years)}::text[]))`;positionConditions.push(q.include_unknown_positions===true||q.include_unknown_positions==='true'?`(${match} OR p->'years' IS NULL OR p->'years'='null'::jsonb OR p->'years'='[]'::jsonb)`:match);}
 const includeUnknownPositions=q.include_unknown_positions===true||q.include_unknown_positions==='true';
 // JSONB containment uses the existing positions GIN index to narrow stage
 // searches before the exact per-position predicate below. Keep the EXISTS as
 // the semantic check, and omit this prefilter when unknown positions are
 // explicitly included because that path also admits empty position arrays.
 if(q.stage&&!includeUnknownPositions)conditions.push(`${alias}.positions @> ${bind(JSON.stringify([{stage:q.stage}]))}::jsonb`);
 if(positionConditions.length){const positioned=`EXISTS(SELECT 1 FROM jsonb_array_elements(${alias}.positions) p WHERE ${positionConditions.join(' AND ')})`;const includeUnknown=includeUnknownPositions;
  if(includeUnknown&&!q.area&&!q.period&&!positionDiscipline){const sourceContext=[`sx.publication_id=${alias}.publication_id`,`sx.id=${alias}.source_id`];if(q.stage)sourceContext.push(`sx.payload->'stages' @> ${bind(JSON.stringify([q.stage]))}::jsonb`);if(q.component)sourceContext.push(`jsonb_array_length(sx.payload->'components')=1 AND ${componentCondition(String(q.component),bind,"sx.payload->'components'->>0")}`);conditions.push(`(${positioned} OR (jsonb_array_length(${alias}.positions)=0 AND EXISTS(SELECT 1 FROM sources sx WHERE ${sourceContext.join(' AND ')})))`);}else conditions.push(positioned);
 }
 let rank='(0+0)';let searchPredicates:string[]=[];
 if(q.q&&normalize(String(q.q))){
  const needle=normalize(String(q.q)),codeNeedle=needle.replace(/[\p{White_Space}\uFEFF]/gu,'');
  const like=bind('%'+needle.replace(/[\\%_]/g,'\\$&')+'%'),n=bind(needle),code=bind(codeNeedle),codeLike=bind('%'+codeNeedle.replace(/[\\%_]/g,'\\$&')+'%'),aliasNeedle=bind(JSON.stringify([codeNeedle]));
  const pdfHyphen=`${alias}.normalized_text ~ '[[:alpha:]]-[[:space:]]+[[:alpha:]]'`;
  searchPredicates=[
   `curriculum_search_code(${alias}.code)=${code}`,
   `curriculum_search_code(${alias}.code) LIKE ${codeLike} ESCAPE '\\'`,
   `${alias}.normalized_text LIKE ${like} ESCAPE '\\'`,
   `${alias}.search_vector @@ plainto_tsquery('portuguese',${n})`,
   `curriculum_search_aliases(${alias}.payload->'code_aliases') @> ${aliasNeedle}::jsonb`,
   `(${pdfHyphen}) AND public.curriculum_join_pdf_hyphens(${alias}.normalized_text) LIKE ${like} ESCAPE '\\'`,
   `(${pdfHyphen}) AND pg_catalog.to_tsvector('pg_catalog.portuguese'::pg_catalog.regconfig,public.curriculum_join_pdf_hyphens(${alias}.normalized_text)) @@ pg_catalog.plainto_tsquery('pg_catalog.portuguese'::pg_catalog.regconfig,${n})`,
  ];
  rank=`CASE WHEN curriculum_search_code(${alias}.code)=${code} THEN 100 WHEN curriculum_search_aliases(${alias}.payload->'code_aliases') @> ${aliasNeedle}::jsonb THEN 90 WHEN curriculum_search_code(${alias}.code) LIKE (${code} || '%') THEN 80 WHEN ${alias}.normalized_text LIKE ${like} ESCAPE '\\' THEN 20 WHEN ${alias}.normalized_text ~ '[[:alpha:]]-[[:space:]]+[[:alpha:]]' AND public.curriculum_join_pdf_hyphens(${alias}.normalized_text) LIKE ${like} ESCAPE '\\' THEN 18 ELSE 1 END`;
 }
 const relationConditions=relationFilterConditions(q,'rr',bind);
 if(relationConditions.length)conditions.push(`EXISTS(SELECT 1 FROM relation_members rm JOIN relations rr ON rr.publication_id=rm.publication_id AND rr.id=rm.relation_id WHERE rm.publication_id=${alias}.publication_id AND rm.item_id=${alias}.id AND ${relationConditions.join(' AND ')})`);
 // Keep the seven indexed searches separate. A combined BitmapOr causes
 // false-positive trigram candidates to recheck aliases/PDF forms in wide
 // payloads. UNION deduplicates only IDs; the original relevance/order and
 // every publication/context filter still apply to each branch and the result.
 const baseWhere=conditions.join(' AND ');
 const where=searchPredicates.length?`${baseWhere} AND ${alias}.id IN (${searchPredicates.map(predicate=>`SELECT ${alias}.id FROM items ${alias} WHERE ${baseWhere} AND (${predicate})`).join(' UNION ')})`:baseWhere;
 return{where,values,rank};
}

async function searchAt(q:Query&{page:number;limit:number},publication:string) {
 const f=itemFilter(q,publication);
 const limit=`$${f.values.length+1}`,offset=`$${f.values.length+2}`;
 const rows=await pool.query(`WITH matches AS MATERIALIZED (
  SELECT i.id FROM items i WHERE ${f.where}
 ), totals AS (
  SELECT count(*)::int AS total FROM matches
 ), page AS (
  SELECT i.id,i.code,${f.rank} AS score FROM matches m
  JOIN items i ON i.publication_id=$1 AND i.id=m.id
  ORDER BY score DESC,i.code NULLS LAST,i.id LIMIT ${limit} OFFSET ${offset}
 )
 SELECT page.id,i.payload,totals.total FROM totals LEFT JOIN page ON true
 LEFT JOIN items i ON i.publication_id=$1 AND i.id=page.id
 ORDER BY page.score DESC,page.code NULLS LAST,page.id`,[...f.values,q.limit,(q.page-1)*q.limit]);
 const total=Number(rows.rows[0]?.total??0),data=rows.rows.flatMap(row=>row.payload===null?[]:[row.payload as Learning]);
 return result(publication,data,{total,page:q.page,limit:q.limit,next:nextPage(q,publication,total),pagination_limit:paginationLimit(q.page,q.limit,total),filters:q,age_filter_policy:'Interseção inclusiva de limites em meses documentados com evidência. age_group compara o grupo e o rótulo etário da fonte com normalização de português; include_unknown_positions=true também inclui registros sem grupo e sem rótulo. Sem limites documentados o posicionamento fica fora do filtro em meses, salvo include_unknown_positions=true. Nunca se inferem idades por código, ordem ou rótulo macro.',year_filter_policy:'Interseção de anos documentados. include_unknown_positions=true inclui anos desconhecidos e posições vazias quando a etapa consta da fonte; componente vazio só quando a fonte tem componente único compatível. Nenhum ano ou posicionamento é atribuído ao registro.',methodology});
}
export async function searchLearnings(input:Query={}) {const q=boundedQuery(input);return searchAt(q,await resolvePublication(q.publication));}
/** Authenticated administrative inspection; never registered as a public API/MCP operation. */
export async function searchLearningsInternal(input:Query={}) {const q=boundedQuery(input);return searchAt(q,await resolvePublicationInternal(q.publication));}
async function allLearnings(q:Query,publication:string):Promise<Result<Learning[]>> {const f=itemFilter(q,publication);const rows=await pool.query(`SELECT i.payload FROM items i WHERE ${f.where} ORDER BY i.code NULLS LAST,i.id`,f.values);if((rows.rowCount??0)>LIMITS.export)throw new DomainError(413,'EXPORT_TOO_LARGE','Recorte excede limite operacional.');return result(publication,rows.rows.map(x=>x.payload as Learning),{total:rows.rowCount??0,next:null});}
async function learningRecord(id:string,publication:string) {
 if(typeof id!=='string'||!id||id.length>500)throw new DomainError(400,'INVALID_ID','Identificador inválido.');
 const found=await pool.query('SELECT payload FROM items WHERE publication_id=$1 AND id=$2',[publication,id]);if(!found.rowCount)throw new DomainError(404,'LEARNING_NOT_FOUND','Aprendizagem inexistente nesta publicação.');
 const item=found.rows[0].payload as Learning;
 const [relations,sources,context]=await Promise.all([pool.query('SELECT DISTINCT r.payload FROM relations r JOIN relation_members m ON m.publication_id=r.publication_id AND m.relation_id=r.id WHERE r.publication_id=$1 AND m.item_id=$2 ORDER BY r.payload',[publication,id]),pool.query('SELECT payload FROM sources WHERE publication_id=$1 AND id=$2',[publication,item.source_id]),documentaryContext(pool,publication,item)]);
 return result(publication,{...item,relations:relations.rows.map(x=>x.payload),source:sources.rows[0]?.payload??null,documentary_context:context.items,documentary_context_has_more:context.has_more,review_status:'Não há revisão pedagógica humana presumida. Consulte os eventos e as dimensões de cada vínculo.'});
}
export async function resolvePublicationInternal(publication?:string):Promise<string> {if(!publication)return resolvePublication();if(typeof publication!=='string'||publication.length>160)throw new DomainError(400,'INVALID_PUBLICATION','Publicação inválida.');const row=await pool.query('SELECT id FROM publications WHERE id=$1',[publication]);if(!row.rowCount)throw new DomainError(404,'PUBLICATION_NOT_FOUND','Publicação inexistente.');return publication;}
export async function getLearning(id:string,q:Query={}) {return learningRecord(id,await resolvePublication(q.publication));}
/** Internal authenticated administration only. Never exposed by public API/MCP. */
export async function getLearningInternal(id:string,publication:string) {return learningRecord(id,await resolvePublicationInternal(publication));}
export async function batchLearnings(ids:unknown[],q:Query={}) {
 if(!Array.isArray(ids)||ids.length<1||ids.length>LIMITS.batch)throw new DomainError(400,'INVALID_BATCH','Envie entre 1 e 100 IDs.');
 const publication=await resolvePublication(q.publication),valid=ids.filter((id):id is string=>typeof id==='string'&&!!id&&id.length<=500);
 const found=await pool.query('SELECT id,payload FROM items WHERE publication_id=$1 AND id=ANY($2::text[])',[publication,valid]);const byId=new Map(found.rows.map(r=>[r.id,r.payload]));
 return result(publication,ids.map(id=>typeof id!=='string'||!id||id.length>500?{id,status:'invalid',item:null}:{id,status:byId.has(id)?'found':'not_found',item:byId.get(id)??null}),{total:ids.length,limit:LIMITS.batch});
}
export async function listUfs(q:Query={}) {
 const stage=catalogueStage(q.stage),publication=await resolvePublication(q.publication),filter=itemFilter({stage},publication);
 const[counts,ctx,available]=await Promise.all([pool.query(`SELECT i.uf,count(*)::int item_count FROM items i WHERE ${filter.where} GROUP BY i.uf`,filter.values),coverageContext(publication),pool.query(`
  SELECT i.uf,i.kind,i.source_id,public.curriculum_catalogue_stages(i.positions) AS stages,count(*)::int AS item_count
  FROM items i
  WHERE i.publication_id=$1 AND i.kind=ANY($2::text[])
   AND public.curriculum_catalogue_eligible(i.source_id,i.text,i.evidence,i.payload)
  GROUP BY i.uf,i.kind,i.source_id,public.curriculum_catalogue_stages(i.positions)`,[publication,LEARNING_KINDS])]);
 const countsBy=new Map(counts.rows.map(x=>[x.uf,x.item_count])),{counts:sourceBy,stages:stagesBy}=catalogueSources(ctx.sources,stage);
 const availableBy=new Map<string,AvailableKindCount[]>();
 // Reconcile the grouped counts against the sources of this exact publication.
 // An item spanning several supported stages still counts once for the whole UF.
 const documentarySources=new Map(ctx.sources.filter(source=>source.primary_document!==false&&
  /^[a-f0-9]{64}$/.test(source.sha256??'')&&/^https?:\/\//.test(source.official_url)).map(source=>[source.id,source]));
 for(const group of available.rows){
  const source=documentarySources.get(group.source_id);
  if(!source||source.uf!==group.uf)continue;
  const stages=source.stages.filter(s=>(!stage||s===stage)&&group.stages.includes(s));
  if(!stages.length)continue;
  const entries=availableBy.get(group.uf)??[];
  entries.push({kind:group.kind,item_count:group.item_count,stages});
  availableBy.set(group.uf,entries);
 }
 return result(publication,Object.entries(UFS).map(([uf,name])=>{const ready=['EI','EF','EM'].every(stage=>coverageComplete(ctx.rows,ctx.sources,ctx.contentIdentity,uf,stage));const stages=[...(stagesBy.get(uf)??[])].sort();const errors=ctx.rows.filter(row=>row.uf===uf).flatMap(row=>Array.isArray(row.critical_errors)?row.critical_errors:[]);const delivery=deliveryStatus(availableBy.get(uf)??[],ready,errors);return{uf,name,item_count:countsBy.get(uf)??0,source_count:sourceBy.get(uf)??0,ready,status:ready?'verificado':countsBy.get(uf)?'processamento_parcial':'dados_insuficientes',stages,...delivery};}),{total:27,filters:{publication,...(stage?{stage}:{})},acceptance_profile:'integral',methodology:'item_count conta todos os registros consultáveis no recorte. learning_item_count conta aprendizagens posicionadas com evidência documental e hash de origem. No catálogo simples, a evidência estadual exige fonte primária e página no PDF. ready e integral_ready informam a reconciliação de todas as etapas da UF.'});
}
export async function listNetworks(q:Query={}) {const u=await listUfs(q);return result(u.publication,u.data.filter(x=>!q.uf||x.uf===q.uf).map(x=>({id:`${x.uf}-referenciais`,uf:x.uf,name:`Referenciais publicados por ${x.name}`,network_type:'estadual_distrital',scope:'Jurisdição da fonte; não comprova adoção por todas as redes municipais.',item_count:x.item_count})));}
async function curriculaFor(publication:string,q:Query={}) {
 const conditions=['i.publication_id=$1'];const values:unknown[]=[publication];if(q.uf){values.push(q.uf);conditions.push(`i.uf=$${values.length}`);}if(q.curriculum){values.push(q.curriculum);conditions.push(`i.curriculum_id=$${values.length}`);}
 const grouped=await pool.query(`SELECT i.curriculum_id AS id,i.uf,count(*)::int item_count,array_agg(DISTINCT i.source_id) source_ids FROM items i WHERE ${conditions.join(' AND ')} GROUP BY i.curriculum_id,i.uf ORDER BY i.uf,i.curriculum_id`,values);
 const sources=(await pool.query('SELECT id,payload FROM sources WHERE publication_id=$1',[publication])).rows.map(x=>x.payload as Source);
 const rows=grouped.rows.map(x=>{const docs=sources.filter(s=>x.source_ids.includes(s.id));const first=docs[0];return{...x,title:first?.title??x.id,issuer:first?.issuer??null,edition:first?.edition??null,stages:[...new Set(docs.flatMap(s=>s.stages))],components:[...new Set(docs.flatMap(s=>s.components))],coverage_status:'Extração consultável; reconciliação informada no manifesto de cobertura.',sources:docs};});
 // Catalog sources without extracted items explicitly as unavailable, never synthetic learning records.
 for(const s of sources)if((!q.uf||q.uf===s.uf)&&(!q.curriculum||q.curriculum===s.id)&&!rows.some(x=>x.source_ids.includes(s.id)))rows.push({id:s.id,uf:s.uf,item_count:0,source_ids:[s.id],title:s.title,issuer:s.issuer,edition:s.edition,stages:s.stages,components:s.components,coverage_status:'dados_insuficientes',sources:[s]});
 return rows.filter(c=>(!q.edition||c.edition===q.edition)&&(!q.stage||c.stages.includes(q.stage as never))&&(!q.component||c.components.some((x:string)=>normalize(x)===normalize(String(q.component)))));
}
export async function listCurricula(q:Query={}) {boundedQuery(q);const publication=await resolvePublication(q.publication),data=await curriculaFor(publication,q);return result(publication,data,{total:data.length});}
export async function getCurriculum(id:string,q:Query={}) {const publication=await resolvePublication(q.publication),data=(await curriculaFor(publication,{...q,curriculum:id}))[0];if(!data)throw new DomainError(404,'CURRICULUM_NOT_FOUND','Currículo inexistente nesta publicação.');return result(publication,{...data,scope:'Referencial do órgão emissor. Adoção por outra rede exige evidência.',vigency_status:'Consulte vigência por documento; edição não equivale a vigência confirmada.'});}
export async function getStructure(id:string,q:Query={}) {const curriculum=await getCurriculum(id,q);const publication=curriculum.publication;const r=await pool.query(`SELECT p->>'stage' AS stage,p->>'component' AS component,p->>'area' AS area,count(DISTINCT i.id)::int AS item_count,array_agg(DISTINCT i.kind) AS kinds,array_remove(array_agg(DISTINCT p->>'year_label'),NULL) AS year_labels,array_remove(array_agg(DISTINCT p->>'age_group'),NULL) AS age_groups FROM items i CROSS JOIN LATERAL jsonb_array_elements(i.positions) p WHERE i.publication_id=$1 AND i.curriculum_id=$2 GROUP BY 1,2,3 ORDER BY 1,2,3`,[publication,id]);const nodes=await pool.query(`WITH children AS (SELECT payload->>'parent_id' AS parent_id,count(*)::int AS child_count,count(*) FILTER(WHERE kind=ANY($3::text[]))::int AS learning_child_count FROM items WHERE publication_id=$1 AND curriculum_id=$2 GROUP BY 1) SELECT i.id,i.code,i.text,i.kind,i.source_id,i.payload->>'parent_id' AS parent_id,i.payload->'source_number' AS source_number,i.payload->'source_order' AS source_order,i.payload->'document_order' AS document_order,i.positions,i.evidence,coalesce(c.child_count,0) AS child_count,coalesce(c.learning_child_count,0) AS learning_child_count FROM items i LEFT JOIN children c ON c.parent_id=i.id WHERE i.publication_id=$1 AND i.curriculum_id=$2 AND (c.child_count>0 OR i.kind NOT IN ('habilidade','objetivo_aprendizagem','habilidade_ifa','habilidade_projeto_vida','referencia_no_documento','secao_normativa')) ORDER BY i.source_id,(i.evidence->0->>'page')::integer NULLS LAST,CASE WHEN i.payload->>'document_order' ~ '^[0-9]+([.][0-9]+)?$' THEN (i.payload->>'document_order')::numeric END NULLS LAST,CASE WHEN i.payload->>'source_order' ~ '^[0-9]+([.][0-9]+)?$' THEN (i.payload->>'source_order')::numeric END NULLS LAST,CASE WHEN i.payload->>'source_number' ~ '^[0-9]+([.][0-9]+)?$' THEN (i.payload->>'source_number')::numeric END NULLS LAST,i.id`,[publication,id,[...LEARNING_KINDS]]);return result(publication,r.rows,{total:r.rows.length,curriculum:curriculum.data,hierarchy:{nodes:nodes.rows,total:nodes.rowCount??0,origin:'preserved_from_published_parent_id',methodology:'Estrutura e evidências da publicação, sem inferir pré-requisitos. Contagens são de filhos diretos; learning_child_count usa a lista explícita de expectativas de aprendizagem/qualificação da política documental, incluindo capacidades e competências sem código. Finalidades, direitos, avaliação, normas e contextos são contados separadamente; não se convertem em habilidades. Consulte parent_id para navegar.',pending_reason:nodes.rowCount?null:'Nenhuma hierarquia de nós foi estruturada neste currículo.'}});}
async function sourcesAt(publication:string,q:Query={}) {let data=(await pool.query('SELECT payload FROM sources WHERE publication_id=$1 ORDER BY uf,id',[publication])).rows.map(x=>x.payload as Source);if(q.q&&normalize(String(q.q))){const needle=normalize(String(q.q));data=data.filter(s=>normalize(s.title+' '+s.issuer+' '+s.id).includes(needle));}if(q.uf)data=data.filter(s=>s.uf===q.uf);if(q.stage)data=data.filter(s=>s.stages.includes(q.stage as never));if(q.edition)data=data.filter(s=>s.edition===q.edition);return result(publication,data,{total:data.length});}
export async function listSources(q:Query={}) {return sourcesAt(await resolvePublication(q.publication),q);}
export async function listSourcesInternal(q:Query={}) {return sourcesAt(await resolvePublicationInternal(q.publication),q);}
export async function getSourceInternal(id:string,publication:string) {const selected=await resolvePublicationInternal(publication),found=await pool.query('SELECT payload FROM sources WHERE publication_id=$1 AND id=$2',[selected,id]);if(!found.rowCount)throw new DomainError(404,'SOURCE_NOT_FOUND','Fonte inexistente.');return result(selected,found.rows[0].payload as Source);}
export async function getPublicationInternal(publication:string) {const selected=await resolvePublicationInternal(publication);const row=(await pool.query("SELECT p.id,p.schema_version,p.created_at,p.extraction_revision,p.mapping_revision,p.item_count,p.source_count,p.relation_count,p.storage_format,p.sha256,p.artifact_manifest_sha256,v.status AS visibility_status,v.published_at,(p.payload - 'items' - 'relations') AS metadata FROM publications p JOIN publication_visibility v ON v.publication_id=p.id WHERE p.id=$1",[selected])).rows[0];return result(selected,{...row,sources:(await sourcesAt(selected)).data,coverage:await coverageRows(selected)});}
export async function listCurriculaInternal(q:Query={}) {const publication=await resolvePublicationInternal(q.publication),data=await curriculaFor(publication,q);return result(publication,data,{total:data.length});}
export async function getSource(id:string,q:Query={}) {const publication=await resolvePublication(q.publication),found=await pool.query('SELECT payload FROM sources WHERE publication_id=$1 AND id=$2',[publication,id]);if(!found.rowCount)throw new DomainError(404,'SOURCE_NOT_FOUND','Fonte inexistente.');return result(publication,found.rows[0].payload as Source);}
export async function listPublications(q:Query={}) {const found=await pool.query(`SELECT p.id,p.schema_version,p.created_at,p.extraction_revision,p.mapping_revision,p.sha256,p.storage_format,p.artifact_manifest_sha256,CASE WHEN p.storage_format='embedded-v1' THEN 'json-serialization-sha256' WHEN p.artifact_manifest_sha256 IS NOT NULL THEN 'artifact-manifest-sha256' ELSE 'base-and-patch-sha256' END AS checksum_kind,p.item_count,p.source_count,p.relation_count,m.changelog,(c.publication_id=p.id) IS TRUE AS is_default FROM publications p JOIN publication_visibility v ON v.publication_id=p.id AND v.status='published' LEFT JOIN publication_metadata m ON m.publication_id=p.id LEFT JOIN current_publication c ON c.singleton=true ORDER BY p.created_at DESC,p.id DESC`);if(q.publication&&!found.rows.some(x=>x.id===q.publication))throw new DomainError(404,'PUBLICATION_NOT_FOUND','Publicação inexistente.');return result(q.publication??found.rows.find(x=>x.is_default)?.id??'none',found.rows,{total:found.rowCount??0});}
export async function coverage(q:Query={}) {const publication=await resolvePublication(q.publication),ctx=await coverageContext(publication),allRows=publicCoverageRows(ctx.rows,ctx.sources,ctx.contentIdentity);const rows=allRows.filter(row=>(!q.uf||row.uf===q.uf)&&(!q.stage||row.stage===q.stage)&&(!q.component||(typeof row.component==='string'&&facetValueMatches('component',row.component,q.component,String(row.stage)))));return result(publication,rows,{total:rows.length,methodology:'Cada linha é comparada com o inventário de fontes da mesma publicação. Prontidão pública exige uma revalidação vinculada à identidade do conteúdo, fontes exatas e reconciliação; flags antigas não bastam.'});}
export async function listRelations(input:Query={}) {
 const q=boundedQuery(input),publication=await resolvePublication(q.publication);const conditions=['r.publication_id=$1'],values:unknown[]=[publication];const bind=(v:unknown)=>{values.push(v);return'$'+values.length;};
 conditions.push(...relationFilterConditions(q,'r',bind));
 const itemId=q.item_id??q.national_id;if(itemId)conditions.push(`EXISTS(SELECT 1 FROM relation_members m WHERE m.publication_id=r.publication_id AND m.relation_id=r.id AND m.item_id=${bind(itemId)})`);
 if(['uf','stage','component','area','curriculum','edition','source_id','parent_id','year','age_group','age_months','period','kind','record_scope','q'].some(key=>q[key]!==undefined)){const f=itemFilter({...q,national_id:undefined,relation_type:undefined,origin:undefined,technical_validation_status:undefined,pedagogical_review_status:undefined,publication_status:undefined},publication,'i');const offset=values.length;const sql=f.where.replace(/\$(\d+)/g,(_,n)=>'$'+(Number(n)+offset));values.push(...f.values);conditions.push(`EXISTS(SELECT 1 FROM relation_members m JOIN items i ON i.publication_id=m.publication_id AND i.id=m.item_id WHERE m.publication_id=r.publication_id AND m.relation_id=r.id AND ${sql})`);}
 const where=conditions.join(' AND ');const count=await pool.query(`SELECT count(*)::int total FROM relations r WHERE ${where}`,values);const total=count.rows[0].total;
 const rows=await pool.query(`SELECT r.payload FROM relations r WHERE ${where} ORDER BY r.id LIMIT $${values.length+1} OFFSET $${values.length+2}`,[...values,q.limit,(q.page-1)*q.limit]);return result(publication,rows.rows.map(r=>r.payload as Relation),{total,page:q.page,limit:q.limit,next:nextPage(q,publication,total)?.replace('/aprendizagens?','/correspondencias?')??null,pagination_limit:paginationLimit(q.page,q.limit,total),methodology});
}
/** The strongest recorded basis for a link, considering only eligible relations. */
export function linkedStateStatus(origins: string[]) {
 if (origins.some(origin => ['declaracao_fonte','source_declaration','declared_by_source','regra_fonte','regra_explicada_fonte','source_rule'].includes(origin)))
  return 'correspondencia_documentada' as const;
 if (origins.some(origin => ['interpretacao_editorial','editorial_interpretation'].includes(origin)))
  return 'correspondencia_interpretativa' as const;
 return 'candidata_pendente' as const;
}

function relationState(relations:Relation[],processedComplete:boolean) {
 const origins = relations.filter(relation => relation.publication_status !== 'rejected').map(relation => relation.origin);
 return origins.length ? linkedStateStatus(origins) : processedComplete ? 'nenhuma_correspondencia_localizada' : 'dados_insuficientes';
}
export async function panorama(id:string,input:Query={},options:{unpaginated?:boolean}={}) {
 const q=boundedQuery(input),national=await getLearning(id,q),publication=national.publication;
 const nationalStages=[...new Set(national.data.positions.map(p=>p.stage))];if(!q.stage&&nationalStages.length===1)q.stage=nationalStages[0];const coverage=await coverageContext(publication);
 if(national.data.uf!=='BR')throw new DomainError(400,'NOT_NATIONAL_ITEM','Panorama exige ID canônico de uma aprendizagem nacional.');
 const relations=(await pool.query('SELECT DISTINCT r.payload FROM relations r JOIN relation_members m ON m.publication_id=r.publication_id AND m.relation_id=r.id WHERE r.publication_id=$1 AND m.item_id=$2 ORDER BY r.payload',[publication,id])).rows.map(x=>x.payload as Relation).filter(r=>relationMatches(r,q));
 const linkedIds=[...new Set(relations.flatMap(r=>r.members.map(m=>m.item_id)).filter(x=>x!==id))];const f=itemFilter({...q,uf:undefined,q:undefined,relation_type:undefined,origin:undefined},publication);
 const localRows=linkedIds.length?await pool.query(`SELECT i.payload FROM items i WHERE ${f.where} AND i.id=ANY($${f.values.length+1}::text[]) AND i.uf<>'BR' ORDER BY i.uf,i.code NULLS LAST,i.id`,[...f.values,linkedIds]):{rows:[]};
 const items=localRows.rows.map(x=>x.payload as Learning);
 return result(publication,{national_item:national.data,ufs:Object.entries(UFS).map(([uf,name])=>{const local=items.filter(i=>i.uf===uf);const localIds=new Set(local.map(x=>x.id));const rel=relations.filter(r=>r.members.some(m=>localIds.has(m.item_id)));return{uf,name,status:relationState(rel,coverageComplete(coverage.rows,coverage.sources,coverage.contentIdentity,uf,q.stage,q.component)),items:options.unpaginated?local:local.slice((q.page-1)*q.limit,q.page*q.limit),relations:rel,total:local.length,page:q.page,limit:q.limit,has_more:options.unpaginated?false:q.page*q.limit<local.length&&!paginationLimit(q.page,q.limit,local.length),pagination_limit:options.unpaginated?undefined:paginationLimit(q.page,q.limit,local.length),source_ids:[...new Set(local.map(x=>x.source_id))]};}),methodology,filters:{...q,publication}},{total:27,page:q.page,limit:q.limit});
}
export async function compare(input:Query&{ufs:string[]},options:{unpaginated?:boolean}={}) {
 const q=boundedQuery(comparisonSearchFilters(input));if(!Array.isArray(input.ufs)||input.ufs.length<2||input.ufs.length>3||new Set(input.ufs).size!==input.ufs.length||input.ufs.some(uf=>!Object.hasOwn(UFS,uf)))throw new DomainError(400,'INVALID_COMPARISON','Selecione duas ou três UFs distintas.');
 const publication=await resolvePublication(q.publication);
 const maps:Record<string,Record<string,string>>={}; for(const key of ['curricula','editions']) {const value=input[key];if(value!==undefined) {if(!value||typeof value!=='object'||Array.isArray(value)||Object.entries(value).some(([uf,v])=>!input.ufs.includes(uf)||typeof v!=='string'||v.length>500))throw new DomainError(400,'INVALID_COMPARISON_EDITION','Currículos/edições devem indicar somente UFs selecionadas.');maps[key]=value as Record<string,string>;}}
 const columns=await Promise.all(input.ufs.map(async uf=>{const columnQuery=comparisonColumnFilters(q,publication,uf,maps.curricula,maps.editions);const [items,sources]=await Promise.all([options.unpaginated?allLearnings(columnQuery,publication):searchLearnings(columnQuery),listSources({publication,uf,edition:columnQuery.edition})]);return{uf,name:UFS[uf as UF],items:items.data,total:items.total??0,sources:sources.data,page:items.page,limit:items.limit,next:items.next,pagination_limit:items.pagination_limit};}));
 const allIds=columns.flatMap(c=>c.items.map(i=>i.id));const rels=allIds.length?(await pool.query('SELECT DISTINCT r.payload FROM relations r JOIN relation_members m ON m.publication_id=r.publication_id AND m.relation_id=r.id WHERE r.publication_id=$1 AND m.item_id=ANY($2::text[]) ORDER BY r.payload',[publication,allIds])).rows.map(x=>x.payload as Relation).filter(r=>relationMatches(r,q)):[];
 const candidateReferences=[...new Set(rels.flatMap(r=>r.members.map(m=>m.item_id)).filter(id=>!allIds.includes(id)))];const nationalReferences=new Set(candidateReferences.length?(await pool.query("SELECT id FROM items WHERE publication_id=$1 AND uf='BR' AND id=ANY($2::text[])",[publication,candidateReferences])).rows.map(x=>x.id as string):[]);
 const targets=new Map<string,Set<string>>();for(const r of rels)for(const m of r.members)if(nationalReferences.has(m.item_id)){const groups=targets.get(m.item_id)??new Set<string>();for(const c of columns)if(r.members.some(x=>c.items.some(i=>i.id===x.item_id)))groups.add(c.uf);targets.set(m.item_id,groups);}
 const shared=[...targets].filter(([,ufs])=>ufs.size>1).map(([item_id,ufs])=>({item_id,ufs:[...ufs],relationship:'referencia_compartilhada',equivalence_established:false}));
 const comparable=columns.every(c=>c.total>0);return result(publication,{ufs:input.ufs,columns,shared_references:shared,relations:rels,comparable,reason:comparable?null:'Uma ou mais UFs não têm itens processados no recorte. Ajuste filtros ou consulte pendências; isto não prova ausência pedagógica.',methodology,filters:{...q,publication},textual_differences:'Compare as redações integrais por coluna. Diferença de texto não é juízo pedagógico.'},{total:columns.reduce((n,c)=>n+c.total,0),page:q.page,limit:q.limit});
}
type CountRow<Value extends string | null> = {value:Value;count:number};

/** Count every item once per position label, including explicitly missing labels. */
async function readAnalysisItemCounts(f:Filter) {
 type Dimension='total'|'uf'|'kind'|'stage'|'component'|'year'|'age';
 const {rows}=await pool.query<CountRow<string|null>&{dimension:Dimension;occurrences:number|null}>(`
  WITH filtered AS MATERIALIZED (
   SELECT i.uf,i.kind,i.positions,jsonb_array_length(i.positions) AS position_count
   FROM items i WHERE ${f.where}
  ), item_counts AS (
   SELECT CASE WHEN grouping(uf)=0 THEN 'uf' WHEN grouping(kind)=0 THEN 'kind' ELSE 'total' END AS dimension,
     coalesce(uf,kind) AS value,count(*)::int AS count,coalesce(sum(position_count),0)::int AS occurrences
   FROM filtered GROUP BY GROUPING SETS ((),(uf),(kind))
  ), single_positions AS (
   SELECT positions->0->>'stage' AS stage,positions->0->>'component' AS component,
     positions->0->>'year_label' AS year_label,positions->0->>'age_group' AS age_group
   FROM filtered WHERE position_count=1
  ), label_counts AS (
   SELECT CASE WHEN grouping(stage)=0 THEN 'stage' WHEN grouping(component)=0 THEN 'component'
     WHEN grouping(year_label)=0 THEN 'year' ELSE 'age' END AS dimension,
     coalesce(stage,component,year_label,age_group) AS value,count(*) AS count
   FROM single_positions GROUP BY GROUPING SETS ((stage),(component),(year_label),(age_group))
   UNION ALL
   SELECT label.dimension,label.value,count(*) AS count
   FROM filtered CROSS JOIN LATERAL (
    SELECT DISTINCT labels.dimension,labels.value
    FROM jsonb_array_elements(filtered.positions) p
    CROSS JOIN LATERAL (VALUES ('stage',p->>'stage'),('component',p->>'component'),
                               ('year',p->>'year_label'),('age',p->>'age_group')) labels(dimension,value)
   ) label WHERE position_count>1
   GROUP BY label.dimension,label.value
  )
  SELECT * FROM item_counts
  UNION ALL
  SELECT dimension,value,sum(count)::int,NULL::int FROM label_counts GROUP BY dimension,value
  ORDER BY dimension,value`,f.values);
 const counts=(dimension:Dimension)=>rows.filter(row=>row.dimension===dimension).map(({value,count})=>({value,count}));
 const knownCounts=(dimension:'uf'|'kind')=>counts(dimension).filter((row):row is CountRow<string>=>row.value!==null);
 const total=rows.find(row=>row.dimension==='total');
 return {
  unique_items:total?.count??0,position_occurrences:total?.occurrences??0,
  by_uf:knownCounts('uf'),by_kind:knownCounts('kind'),by_stage:counts('stage'),
  by_component:counts('component'),by_year:counts('year'),by_age:counts('age'),
 };
}

/** Aggregate each relation once, even when several members satisfy the item filters. */
async function readAnalysisRelationCounts(f:Filter) {
 // With no item predicates, the member-to-item foreign key already proves membership in the edition.
 const cohort=f.values.length===1 ? `
  FROM relations r WHERE r.publication_id=$1 AND EXISTS (
   SELECT 1 FROM relation_members m WHERE m.publication_id=$1 AND m.relation_id=r.id
  )` : `
  FROM matching_relations m JOIN relations r ON r.publication_id=$1 AND r.id=m.relation_id`;
 const {rows}=await pool.query<CountRow<string>&{dimension:string}>(`
  ${f.values.length>1 ? `WITH matching_relations AS (
   SELECT DISTINCT m.relation_id FROM items i
   JOIN relation_members m ON m.publication_id=i.publication_id AND m.item_id=i.id
   WHERE ${f.where}
  )` : ''}
  SELECT CASE
    WHEN grouping(r.relation_type)=0 THEN 'relation_type'
    WHEN grouping(r.origin)=0 THEN 'origin'
    WHEN grouping(r.pedagogical_review_status)=0 THEN 'review'
    WHEN grouping(r.technical_validation_status)=0 THEN 'technical_validation'
    WHEN grouping(r.publication_status)=0 THEN 'publication_status'
    ELSE 'total' END AS dimension,
   coalesce(r.relation_type,r.origin,r.pedagogical_review_status,r.technical_validation_status,r.publication_status) AS value,
   count(*)::int AS count
  ${cohort}
  GROUP BY GROUPING SETS ((),(r.relation_type),(r.origin),(r.pedagogical_review_status),
                         (r.technical_validation_status),(r.publication_status))`,f.values);
 const counts=(dimension:string)=>rows.filter(row=>row.dimension===dimension)
  .map(({value,count})=>({value,count})).sort((a,b)=>a.value.localeCompare(b.value));
 return {
  relations:rows.find(row=>row.dimension==='total')?.count??0,
  by_relation_type:counts('relation_type'),by_origin:counts('origin'),by_review:counts('review'),
  by_technical_validation:counts('technical_validation'),by_publication_status:counts('publication_status'),
 };
}

const itemCountsCache=queryCache<Awaited<ReturnType<typeof readAnalysisItemCounts>>>(32);
const relationCountsCache=queryCache<Awaited<ReturnType<typeof readAnalysisRelationCounts>>>(32);

// Use the actual predicates and bindings from itemFilter. Pagination, display
// options and equivalent spellings then reuse the same immutable counts.
const analysisFilterKey=(filter:Filter)=>JSON.stringify([filter.where,filter.values]);

export function analysisItemCounts(q:Query,publication:string) {
 const filter=itemFilter(q,publication),load=()=>readAnalysisItemCounts(filter);
 return itemCountsCache(analysisFilterKey(filter),load)??load();
}

export function analysisRelationCounts(q:Query,publication:string) {
 const filter=itemFilter(q,publication),load=()=>readAnalysisRelationCounts(filter);
 return relationCountsCache(analysisFilterKey(filter),load)??load();
}

export async function analyses(input:Query={},options:{unpaginated?:boolean}={}) {
 const q=boundedQuery(input),publication=await resolvePublication(q.publication);
 const [counts,links,matrix]=await Promise.all([
  analysisItemCounts(q,publication),analysisRelationCounts(q,publication),nationalMatrix(q,publication,options),
 ]);
 const items=counts.unique_items,categories=summarizeKindCategories(counts.by_kind);
 return result(publication,{
  ...counts,...links,matrix,learning_items:categories.learning,structural_or_documentary_items:items-categories.learning,
  formative_purpose_items:categories.formative_purpose,experience_items:categories.experience,rights_items:categories.rights,
  assessment_items:categories.assessment,contextual_items:categories.context,normative_items:categories.normative,
  unclassified_items:categories.unclassified,kind_categories:categories,learning_kind_policy:ITEM_KIND_POLICY,
  learning_kinds_included:[...LEARNING_KINDS],
  by_kind:counts.by_kind.map(row=>({...row,category:itemKindCategory(row.value),included_in_learning_items:isLearningKind(row.value)})),
  denominator:{items,relations:links.relations,ufs:27,scope:'Registros canônicos únicos de granularidades diferentes que satisfazem os filtros; não são unidades equivalentes de aprendizagem. Posicionamentos são ocorrências documentadas; grupos/blocos não são anos individuais inferidos.'},
  methodology:methodology+' '+ITEM_KIND_POLICY.definition+' '+ITEM_KIND_POLICY.legacy_complement,filters:{...q,publication},
  details_url:'/api/v1/aprendizagens?'+new URLSearchParams(Object.entries({...q,publication}).map(([k,v])=>[k,String(v)])),
 });
}
async function matrixContext(q:Query,publication:string) {
 const identified=(q.curriculum||q.source_id||q.parent_id)?(await pool.query(`SELECT DISTINCT uf FROM (SELECT uf FROM items WHERE publication_id=$1 AND (($2::text IS NOT NULL AND curriculum_id=$2) OR ($3::text IS NOT NULL AND source_id=$3) OR ($4::text IS NOT NULL AND id=$4)) UNION SELECT uf FROM sources WHERE publication_id=$1 AND id=ANY($5::text[])) namespaces`,[publication,q.curriculum??null,q.source_id??null,q.parent_id??null,[q.curriculum,q.source_id].filter((x):x is string=>typeof x==='string')])).rows.map(x=>x.uf as string):[];
 const requestedLocalUfs=q.uf&&q.uf!=='BR'?q.uf.split(',').filter(uf=>Object.hasOwn(UFS,uf)):[];
 const onlyNationalIds=identified.length>0&&identified.every(uf=>uf==='BR');
 const local=q.uf!=='BR'&&(requestedLocalUfs.length>0||!onlyNationalIds&&Boolean(q.curriculum||q.source_id||q.parent_id||q.edition));
 const knownLocalUfs=identified.filter(uf=>uf!=='BR');
 const selectedUfs=local?(requestedLocalUfs.length?requestedLocalUfs:knownLocalUfs.length?knownLocalUfs:Object.keys(UFS)):[];
 const common:Query={publication,stage:q.stage,component:q.component,area:q.area,year:q.year,age_group:q.age_group,age_months:q.age_months,period:q.period,include_unknown_positions:q.include_unknown_positions,relation_type:q.relation_type,origin:q.origin,technical_validation_status:q.technical_validation_status,pedagogical_review_status:q.pedagogical_review_status,publication_status:q.publication_status};
 if(!local)return{local:false,selectedUfs,common,identified,cohortQuery:null,projection:null};
 const cohortQuery:Query={...q,publication,uf:(requestedLocalUfs.length?requestedLocalUfs:Object.keys(UFS)).join(',')};
 const f=itemFilter(cohortQuery,publication,'ci'),values:unknown[]=[...f.values];const bind=(value:unknown)=>{values.push(value);return'$'+values.length;};const kinds=bind([...LEARNING_KINDS]);
 const relationConditions=relationFilterConditions(q,'r',bind);
 if(!q.publication_status)relationConditions.push("r.publication_status<>'rejected'");
 const query=`WITH cohort AS MATERIALIZED (SELECT ci.id,ci.uf,ci.kind FROM items ci WHERE ${f.where}), mapped AS MATERIALIZED (SELECT DISTINCT c.id AS local_id,n.id AS national_id FROM cohort c JOIN relation_members lm ON lm.publication_id=$1 AND lm.item_id=c.id JOIN relations r ON r.publication_id=lm.publication_id AND r.id=lm.relation_id JOIN relation_members nm ON nm.publication_id=r.publication_id AND nm.relation_id=r.id JOIN items n ON n.publication_id=nm.publication_id AND n.id=nm.item_id WHERE n.uf='BR' AND n.kind=ANY(${kinds}::text[]) AND ${relationConditions.join(' AND ')||'true'}) SELECT (SELECT count(*)::int FROM cohort) AS local_items_consulted,(SELECT count(*)::int FROM cohort WHERE kind=ANY(${kinds}::text[])) AS local_learning_items,(SELECT count(DISTINCT local_id)::int FROM mapped) AS local_items_with_identified_link,(SELECT coalesce(array_agg(DISTINCT national_id ORDER BY national_id),'{}'::text[]) FROM mapped) AS national_ids,(SELECT coalesce(array_agg(DISTINCT uf ORDER BY uf),'{}'::text[]) FROM cohort) AS ufs_with_items`;
 const projection=(await pool.query(query,values)).rows[0] as {local_items_consulted:number;local_learning_items:number;local_items_with_identified_link:number;national_ids:string[];ufs_with_items:string[]};
 return{local:true,selectedUfs,common,identified,cohortQuery,projection};
}
export async function nationalMatrix(q:Query,publication:string,options:{unpaginated?:boolean;discipline?:string;versionsOnly?:boolean}={}) {
 const context=await matrixContext(q,publication),excludedKind=Boolean(q.kind&&!isLearningKind(q.kind));
 const nationalQuery=boundedQuery(context.local?{publication,uf:'BR',page:q.page,limit:q.limit,record_scope:q.record_scope,...(excludedKind?{kind:q.kind}:{})}:{...q,uf:'BR',publication});
 // The matrix discipline selects national rows while the local cohort and link columns retain their existing filters.
 const rowQuery=options.discipline&&context.local?{...nationalQuery,stage:q.stage}:nationalQuery;
 const f=itemFilter(rowQuery,publication,'i',options.discipline),values:unknown[]=[...f.values,[...LEARNING_KINDS]];let where=f.where+` AND i.kind=ANY($${values.length}::text[])`;
 if(context.local){values.push(context.projection?.national_ids??[]);where+=` AND i.id=ANY($${values.length}::text[])`;}
 const total=(await pool.query(`SELECT count(*)::int total FROM items i WHERE ${where}`,values)).rows[0].total as number;
 const nationalRows=options.unpaginated?await pool.query(`SELECT i.payload FROM items i WHERE ${where} ORDER BY ${f.rank} DESC,i.code NULLS LAST,i.id`,values):await pool.query(`SELECT i.payload FROM items i WHERE ${where} ORDER BY ${f.rank} DESC,i.code NULLS LAST,i.id LIMIT $${values.length+1} OFFSET $${values.length+2}`,[...values,nationalQuery.limit,(nationalQuery.page-1)*nationalQuery.limit]);
 const national=nationalRows.rows.map(r=>r.payload as Learning),nationalIds=national.map(i=>i.id);
 // Base and adaptation cells use the independent edition-wide version inventory.
 const [cover,relationRows]=nationalIds.length&&!options.versionsOnly?await Promise.all([
  coverageContext(publication),
  pool.query(`SELECT DISTINCT r.payload FROM relations r JOIN relation_members m ON m.publication_id=r.publication_id AND m.relation_id=r.id WHERE r.publication_id=$1 AND m.item_id=ANY($2::text[]) ORDER BY r.payload`,[publication,nationalIds]).then(found=>found.rows),
 ]):[undefined,[]];
 const matrixStates=Object.entries(UFS).map(([uf,name])=>({uf,name,
  processed:cover?coverageComplete(cover.rows,cover.sources,cover.contentIdentity,uf,q.stage,q.component):false,
  cohortLimited:context.local&&context.selectedUfs.includes(uf),
 }));
 const relations=relationRows.map(x=>x.payload as Relation).filter(r=>relationMatches(r,q));
 const linkedIds=[...new Set(relations.flatMap(r=>r.members.map(m=>m.item_id)))];
 const commonFilter=itemFilter(context.common,publication),columnValues:unknown[]=[...commonFilter.values];let columnPredicate=commonFilter.where;
 if(context.local&&context.cohortQuery){columnValues.push(context.selectedUfs);const ufParameter='$'+columnValues.length;const selectedFilter=itemFilter(context.cohortQuery,publication);const offset=columnValues.length;const selectedWhere=selectedFilter.where.replace(/\$(\d+)/g,(_,n)=>'$'+(Number(n)+offset));columnValues.push(...selectedFilter.values);columnPredicate=`((i.uf=ANY(${ufParameter}::text[]) AND ${selectedWhere}) OR (NOT i.uf=ANY(${ufParameter}::text[]) AND ${commonFilter.where}))`;}
 columnValues.push(linkedIds);const locals=linkedIds.length?(await pool.query(`SELECT i.id,i.uf FROM items i WHERE (${columnPredicate}) AND i.id=ANY($${columnValues.length}::text[]) AND i.uf<>'BR'`,columnValues)).rows:[];
 const localUf=new Map(locals.map(x=>[x.id,x.uf]));
 const noRowsReason=total?null:q.record_scope==='documentary'?'Esta matriz reúne referências nacionais de aprendizagem. Os demais registros documentais continuam na busca e nos gráficos.':excludedKind?`O tipo selecionado é ${ITEM_KIND_CATEGORY_LABELS[itemKindCategory(q.kind!)]} e não compõe o denominador de aprendizagens nacionais desta matriz. Seus registros continuam consultáveis na busca e nas contagens da categoria.`:context.local&&context.projection?.local_items_consulted===0?'Nenhum item local processado corresponde a estes filtros, IDs e edição. O recorte pode estar pendente ou não ser comparável; ajuste os filtros e consulte a cobertura. Isso não comprova ausência pedagógica.':context.local?'O recorte contém itens locais, mas nenhuma referência nacional de aprendizagem foi identificada nos vínculos selecionados. Ausência de vínculo identificado não comprova ausência pedagógica.':q.uf==='BR'&&context.identified.some(uf=>uf!=='BR')?'O identificador de currículo, fonte ou nó selecionado pertence a outra UF e não é comparável com o filtro BR. Ajuste o identificador nacional.':'Nenhuma aprendizagem nacional foi localizada nos filtros selecionados; fontes, edições e contexto podem não ser comparáveis.';
 const cohort=context.projection;const scope={mode:context.local?'local_reference_projection':'national_learning_inventory',row_filters:context.local?{publication,uf:'BR',projected_from_local_links:true,learning_kinds_included:[...LEARNING_KINDS]}:nationalQuery,column_filters:{...context.common,national_learning_kinds:context.local?[...LEARNING_KINDS]:q.kind?[q.kind]:[...LEARNING_KINDS],item_type_policy:'Tipos originais dos itens relacionados são preservados; nenhum tipo ou vínculo comprova equivalência.'},selected_ufs:context.selectedUfs,selected_uf_policy:'Nas UFs selecionadas, somente membros da coorte local filtrada são incluídos; as outras UFs usam o contexto comum, sem IDs ou edições locais alheios.',local_filters:context.local?context.cohortQuery:null,local_items_consulted:cohort?.local_items_consulted??null,local_learning_items:cohort?.local_learning_items??null,local_items_with_identified_link:cohort?.local_items_with_identified_link??null,local_items_without_identified_link:cohort?cohort.local_items_consulted-cohort.local_items_with_identified_link:null,local_ufs_with_items:cohort?.ufs_with_items??null,projected_national_references:context.local?total:null,denominator:{name:context.local?'unique_national_references_projected_from_local_cohort':'national_learning_items_in_selected_national_filters',value:total,unit:'unique_national_learning_items'},comparable:total>0,reason:noRowsReason,link_definition:'Relações selecionadas com itens BR dos tipos de aprendizagem explícitos. Não é cobertura integral nem equivalência. Vínculos rejeitados ficam fora salvo filtro explícito.',local_items_query:context.local?'/api/v1/aprendizagens?'+new URLSearchParams(Object.entries(context.cohortQuery??{}).filter(([,value])=>value!==undefined&&value!==null).map(([key,value])=>[key,String(value)])):null};
 return{rows:national.map(n=>{const rel=relations.filter(r=>r.members.some(m=>m.item_id===n.id));return{national_item:n,ufs:matrixStates.map(({uf,name,processed,cohortLimited})=>{const related=rel.filter(r=>r.members.some(m=>localUf.get(m.item_id)===uf));const ids=[...new Set(related.flatMap(r=>r.members.filter(m=>localUf.get(m.item_id)===uf).map(m=>m.item_id)))];return{uf,name,status:relationState(related,processed),item_ids:ids,item_count:ids.length,relation_count:related.length,cohort_limited:cohortLimited};})};}),total,page:options.unpaginated?1:q.page??1,limit:options.unpaginated?national.length:q.limit??25,next:options.unpaginated?null:nextPage(q,publication,total)?.replace('/aprendizagens?','/analises?')??null,pagination_limit:options.unpaginated?undefined:paginationLimit(q.page??1,q.limit??25,total),learning_kinds_included:[...LEARNING_KINDS],scope,no_rows_reason:noRowsReason,definition:context.local?'Referências nacionais de aprendizagem únicas projetadas a partir dos vínculos do recorte local. Este denominador não é o total da BNCC; itens locais sem vínculo identificado permanecem legítimos e consultáveis.':'Inventário de registros nacionais de expectativa de aprendizagem/qualificação dos tipos explícitos × 27 UFs, incluindo competências, objetivos e capacidades sem código. Blocos literais de capacidades contam como um registro, não como subitens inferidos. Finalidades, direitos, avaliação, objetos, unidades, campos e atos normativos ficam fora deste denominador; registros de diferentes granularidades não são unidades equivalentes de aprendizagem.'};
}

/** Compatibility helper for bounded small exports/tests. Production jobs use streamExportToFile. */
export async function exportData(input:Query={},format:'json'|'csv'='json') {
 const {mkdtemp,readFile,rm}=await import('node:fs/promises');const {tmpdir}=await import('node:os');const {join}=await import('node:path');
 const directory=await mkdtemp(join(tmpdir(),'ca-inline-export-'));try{const {streamExportToFile}=await import('./stream-exports');const written=await streamExportToFile(input,format,join(directory,'export.'+format));if(written.size>32*1024*1024)throw new DomainError(413,'USE_EXPORT_JOB','Exportação grande exige job persistente; use a API de exportações.');return result(written.publication,{format,filename:written.filename,mime_type:written.mime_type,content:await readFile(join(directory,'export.'+format),'utf8'),record_count:written.record_count,manifest:written.manifest});}finally{await rm(directory,{recursive:true,force:true});}
}
