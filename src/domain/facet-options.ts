import { unstable_cache } from 'next/cache';
import { pool } from '../db/client';
import { buildFacetOptions, type FacetPosition } from '../shared/curricular-facets';

/** The caller has already resolved the public publication used by the results. */
export const listFacetOptions = unstable_cache(async (publication: string) => {
  const { rows } = await pool.query<FacetPosition>(`
    SELECT DISTINCT i.uf, i.curriculum_id AS curriculum, s.payload->>'edition' AS edition,
      p->>'stage' AS stage, p->>'component' AS component, p->>'area' AS area,
      p->>'age_group' AS age_group, p->>'age_label' AS age_label, p->'years' AS years
    FROM items i
    LEFT JOIN sources s ON s.publication_id = i.publication_id AND s.id = i.source_id
    CROSS JOIN LATERAL jsonb_array_elements(i.positions) p
    WHERE i.publication_id = $1 AND p->>'stage' IN ('EI', 'EF', 'EM')
    ORDER BY i.uf, curriculum, edition, stage, component, area, age_group, age_label, years
  `, [publication]);
  return buildFacetOptions(rows);
}, ['curricular-facet-options-v1'], { revalidate: 3600 });
