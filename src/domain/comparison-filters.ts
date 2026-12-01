import {queryShape} from '../mcp/contracts';
import type {Query} from '../shared/contracts';

/** Keep transport/UI-only comparison controls out of a column's search URL. */
export function comparisonSearchFilters(input:Query):Query {
 const allowed=new Set(Object.keys(queryShape));
 return Object.fromEntries(Object.entries(input).filter(([key])=>allowed.has(key))) as Query;
}

/** A column link/search must retain the explicitly selected edition of its UF. */
export function comparisonColumnFilters(input:Query,publication:string,uf:string,curricula?:Record<string,string>,editions?:Record<string,string>):Query {
 const q=comparisonSearchFilters(input);
 return {...q,publication,uf,curriculum:curricula?.[uf]??q.curriculum,edition:editions?.[uf]??q.edition};
}
