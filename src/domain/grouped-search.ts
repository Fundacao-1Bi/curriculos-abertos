import { pool } from '../db/client';
import type { Learning, Query } from '../shared/contracts';
import { LEARNING_KINDS, isLearningKind } from './item-kinds';
import { boundedQuery, itemFilter, relationFilterConditions, resolvePublication } from './service';

import { stateVersions, type LinkedState } from './state-versions';

export type { LinkedState } from './state-versions';

export interface GroupedLearning {
  item: Learning;
  /** Distinct UFs linked in this publication. Only coded national learnings have this comparison. */
  linkedUfs: LinkedState[] | null;
}

/** Public search cards. The API, downloads and documentary drilldowns still operate on source records. */
export async function searchGroupedLearnings(input: Query = {}) {
  const query = boundedQuery(input);
  const publication = await resolvePublication(query.publication);
  const filter = itemFilter(query, publication);
  const values = [...filter.values];
  const bind = (value: unknown) => {
    values.push(value);
    return '$' + values.length;
  };
  const kinds = bind(LEARNING_KINDS);
  const relationConditions = ["r.publication_status <> 'rejected'", ...relationFilterConditions(query, 'r', bind)];
  const limit = bind(query.limit);
  const offset = bind((query.page - 1) * query.limit);

  // Collapse only a local learning linked to a national learning with the same literal code.
  // Keep the local card if more than one national record matches the link and code.
  const results = await pool.query<{ payload: Learning | null; total: number; records_total: number }>(`
    WITH matches AS MATERIALIZED (
      SELECT i.id, i.code, i.uf, i.kind, ${filter.rank} AS score
      FROM items i WHERE ${filter.where}
    ), linked AS (
      SELECT m.id AS local_id, min(n.id) AS national_id
      FROM matches m
      JOIN relation_members lm ON lm.publication_id = $1 AND lm.item_id = m.id
      JOIN relations r ON r.publication_id = lm.publication_id AND r.id = lm.relation_id
      JOIN relation_members nm ON nm.publication_id = lm.publication_id AND nm.relation_id = lm.relation_id
        AND nm.role <> lm.role
      JOIN items n ON n.publication_id = nm.publication_id AND n.id = nm.item_id AND n.code = m.code
      WHERE m.uf <> 'BR' AND n.uf = 'BR' AND m.kind = ANY(${kinds}::text[])
        AND n.kind = ANY(${kinds}::text[]) AND ${relationConditions.join(' AND ')}
      GROUP BY m.id HAVING count(DISTINCT n.id) = 1
    ), cards AS MATERIALIZED (
      SELECT coalesce(l.national_id, m.id) AS id, m.code, max(m.score) AS score
      FROM matches m LEFT JOIN linked l ON l.local_id = m.id
      GROUP BY coalesce(l.national_id, m.id), m.code
    ), totals AS (
      SELECT (SELECT count(*)::int FROM cards) AS total, (SELECT count(*)::int FROM matches) AS records_total
    ), selected AS (
      SELECT * FROM cards ORDER BY score DESC, code NULLS LAST, id LIMIT ${limit} OFFSET ${offset}
    )
    SELECT i.payload, totals.total, totals.records_total
    FROM totals LEFT JOIN selected s ON true
    LEFT JOIN items i ON i.publication_id = $1 AND i.id = s.id
    ORDER BY s.score DESC, s.code NULLS LAST, s.id`, values);

  const items = results.rows.flatMap(row => row.payload ? [row.payload] : []);
  const nationalIds = items.filter(item => item.uf === 'BR' && item.code && isLearningKind(item.kind))
    .map(item => item.id);
  const linkedById = await stateVersions(publication, nationalIds);
  return {
    publication, page: query.page, limit: query.limit,
    total: results.rows[0].total, recordsTotal: results.rows[0].records_total,
    data: items.map((item): GroupedLearning => ({ item, linkedUfs: linkedById.get(item.id) ?? null })),
  };
}
