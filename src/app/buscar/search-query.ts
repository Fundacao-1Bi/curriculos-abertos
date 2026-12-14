import { pool } from '@/db/client';
import { listFacetOptions } from '@/domain/facet-options';
import { isLearningKind } from '@/domain/item-kinds';
import { itemFilter, resolvePublication } from '@/domain/service';
import { facetSlug, findFacetOption } from '@/shared/curricular-facets';
import type { Query } from '@/shared/contracts';

export function isRecordDrilldown(query: Query): boolean {
  return Boolean((query.uf && query.uf !== 'BR') || query.curriculum || query.edition ||
    query.source_id || query.parent_id || query.national_id);
}

export function searchScope(query: Query, recordsMode: unknown): NonNullable<Query['record_scope']> {
  if (query.record_scope) return query.record_scope;
  if (query.kind) return isLearningKind(query.kind) ? 'learning' : 'documentary';
  return recordsMode === 'registros' || query.source_id || query.parent_id || query.national_id
    ? 'all' : 'learning';
}

// Interpret an explicit BNCC search using component and area names from the selected edition.
export async function searchQuery(query: Query): Promise<Query> {
  if (!query.q || query.q.length > 500 || query.component || query.area || isRecordDrilldown(query)) return query;
  const match = /^bncc(?:\s+(?:de|da|do)\s+(.+))?$/iu.exec(query.q.trim());
  if (!match) return query;
  if (!match[1]) return { ...query, q: undefined, uf: 'BR' };

  const publication = await resolvePublication(query.publication);
  const term = match[1].trim();
  const options = await listFacetOptions(publication);
  const context = { stage: query.stage, ufs: ['BR'] };
  const component = findFacetOption(options, 'component', term, context);
  const area = findFacetOption(options, 'area', term, context);
  const both = component && area && facetSlug(component.label) === facetSlug(area.label);
  return {
    ...query, publication, uf: 'BR', q: component || area ? undefined : term,
    component: both ? component.label : component?.value, area: component ? undefined : area?.value,
  };
}

const relaxFilters = [
  ['year', 'Buscar em todos os anos'],
  ['age_group', 'Buscar em todas as faixas etárias'],
  ['age_months', 'Buscar sem restringir a idade em meses'],
  ['component', 'Buscar sem restringir componente ou campo'],
  ['area', 'Buscar em todas as áreas'],
  ['uf', 'Buscar em todas as UFs e na BNCC'],
  ['q', 'Buscar sem este termo'],
] as const;

export async function searchRecovery(query: Query, publication: string) {
  const option = relaxFilters.find(([field]) => query[field]);
  if (!option) return null;
  const [field, label] = option;
  const next = { ...query, [field]: undefined, page: undefined };
  const filter = itemFilter(next, publication);
  const result = await pool.query(`SELECT 1 FROM items i WHERE ${filter.where} LIMIT 1`, filter.values);
  return result.rowCount ? { query: next, label } : null;
}
