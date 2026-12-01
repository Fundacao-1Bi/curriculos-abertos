import type { Query } from '../shared/contracts';

/** A search filter is navigation context, not a filter on the item's evidence. */
export function learningDetailQueries(query: Query, publication: string, itemId: string) {
 const { relation_page, ...searchContext } = query;
 return {
  searchContext: { ...searchContext, publication },
  relations: { publication, item_id: itemId, limit: 100, page: Number(relation_page ?? 1) },
  sources: { publication },
 };
}
