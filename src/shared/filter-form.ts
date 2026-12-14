import type {Query} from './contracts';

// Pagination and unrelated URL parameters must not erase edits in progress.
const fields=['publication','q','uf','stage','component','year','area','kind','record_scope','age_group','age_months','edition','curriculum','relation_type','origin','pedagogical_review_status','include_unknown_positions','parent_id','source_id','national_id','period','technical_validation_status','publication_status'] as const;
export function filterFormKey(query:Query,action:string,compact:boolean):string {
 return JSON.stringify([action,compact,...fields.map(key=>[key,query[key]??''])]);
}

/** Source search exposes only these filters; pagination must not erase edits. */
export function sourceFilterFormKey(query:Query,publication:string):string {
 return JSON.stringify([publication,query.uf??'',query.q??'',query.stage??'']);
}
