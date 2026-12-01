import type { Query } from '../shared/contracts';

/** A referring matrix page is unrelated to the per-UF preview in a panorama. */
export function panoramaPageQuery(query: Query): Query {
 return { ...query, page: 1 };
}

/** Preserve the visible recorte when changing its relation filter. */
export function panoramaHiddenFilters(query: Query): Array<[string,string]> {
 return Object.entries(query).flatMap(([key,value]) => {
  if (['publication','relation_type','page'].includes(key) || value === undefined || value === null || value === '') return [];
  return typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean'
   ? [[key,String(value)] as [string,string]] : [];
 });
}
