import { pool } from '@/db/client';
import { normalize } from '@/domain/normalize';
import { resolvePublication } from '@/domain/service';
import type { Query } from '@/shared/contracts';

export function isRecordDrilldown(query: Query): boolean {
  return Boolean((query.uf && query.uf !== 'BR') || query.curriculum || query.edition ||
    query.source_id || query.parent_id || query.national_id);
}

// Interpret an explicit BNCC search using component and area names from the selected edition.
export async function searchQuery(query: Query): Promise<Query> {
  if (!query.q || query.q.length > 500 || query.component || isRecordDrilldown(query)) return query;
  const match = /^bncc(?:\s+(?:de|da|do)\s+(.+))?$/iu.exec(query.q.trim());
  if (!match) return query;
  if (!match[1]) return { ...query, q: undefined, uf: 'BR' };

  const publication = await resolvePublication(query.publication);
  const term = match[1].trim();
  const options = await pool.query<{ name: string }>(`
    SELECT DISTINCT field.name
    FROM items i
    CROSS JOIN LATERAL jsonb_array_elements(i.positions) p
    CROSS JOIN LATERAL (VALUES (p->>'component'), (p->>'area')) field(name)
    WHERE i.publication_id = $1 AND i.uf = 'BR' AND lower(unaccent(field.name)) = $2
    ORDER BY field.name LIMIT 1`, [publication, normalize(term)]);
  const component = options.rows[0]?.name;
  return { ...query, publication, uf: 'BR', q: component ? undefined : term, component };
}
