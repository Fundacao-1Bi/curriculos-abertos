export const UFS = {AC:'Acre',AL:'Alagoas',AM:'Amazonas',AP:'Amapá',BA:'Bahia',CE:'Ceará',DF:'Distrito Federal',ES:'Espírito Santo',GO:'Goiás',MA:'Maranhão',MG:'Minas Gerais',MS:'Mato Grosso do Sul',MT:'Mato Grosso',PA:'Pará',PB:'Paraíba',PE:'Pernambuco',PI:'Piauí',PR:'Paraná',RJ:'Rio de Janeiro',RN:'Rio Grande do Norte',RO:'Rondônia',RR:'Roraima',RS:'Rio Grande do Sul',SC:'Santa Catarina',SE:'Sergipe',SP:'São Paulo',TO:'Tocantins'} as const;
export type UF = keyof typeof UFS;
export type Stage = 'EI'|'EF'|'EM';
/** Shared public/domain pagination ceiling; a page may contain one record. */
export const MAX_PAGE = 1_000_000;
/** Exposes a reached ceiling instead of emitting an invalid page or hiding remaining results. */
export function paginationLimit(page:number,limit:number,total:number) {
 return page>=MAX_PAGE&&page*limit<total
  ? {reason:'maximum_page_reached' as const,max_page:MAX_PAGE,returned_through:page*limit,total,
     message:'O limite de páginas foi atingido; refine os filtros ou aumente o tamanho da página e reinicie a consulta.'}
  : undefined;
}
export interface Source { id:string; uf:UF|'BR'; title:string; issuer:string; official_url:string; artifact_url:string|null; stages:Stage[]; components:string[]; edition?:string|null; document_date?:string|null; homologation_date?:string|null; application_period?:string|null; document_type:string; normative_parts:string[]; redistribution:string; collected_at?:string|null; sha256?:string|null; local_path?:string|null; status:string; error?:string|null; [key:string]:unknown }
export interface Evidence { source_id:string; page:number|null; printed_page?:string|null; section?:string|null; excerpt:string; }
export interface Position { stage:Stage; component?:string|null; area?:string|null; years?:number[]|null; year_label?:string|null; age_group?:string|null; period?:string|null; age_label?:string|null; age_min_months?:number|null; age_max_months?:number|null; age_evidence?:Evidence[]; age_interval_origin?:'explicit_source_header_units_to_months'; age_unknown_reason?:string|null; position_component_source_label?:string; position_component_mapping_evidence?:{source_id:string;artifact_sha256:string;evidence_source:string;evidence_source_sha256:string;source_pages:number[];excerpt:string;method:string;scope_note:string}; }
export interface Learning { id:string; curriculum_id:string; source_id:string; uf:UF|'BR'; code:string|null; text:string; normalized_text:string; editorial_note:string|null; kind:string; parent_id:string|null; positions:Position[]; evidence:Evidence[]; extraction_revision:string; [key:string]:unknown }
export interface Relation {id:string; members:{item_id:string;role:'source'|'target';scope:string}[]; relation_type:string; origin:string; technical_validation_status:string; pedagogical_review_status:string; publication_status:string; method:string; evidence:Evidence[]; [key:string]:unknown }
export interface Bundle {id:string; schema_version:string; created_at:string; extraction_revision:string; mapping_revision:string; sources:Source[]; items:Learning[]; relations:Relation[]; coverage:unknown[]; changelog:unknown[]; [key:string]:unknown }
export interface Query {publication?:string; uf?:string; q?:string; stage?:string; component?:string; year?:string; age_group?:string; age_months?:string; kind?:string; record_scope?:'learning'|'documentary'|'all'; curriculum?:string; edition?:string; page?:number; limit?:number; [key:string]:unknown }
export interface Result<T=unknown> {publication:string; data:T; total?:number; page?:number; limit?:number; next?:string|null; [key:string]:unknown }
