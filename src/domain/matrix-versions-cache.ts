import { pool } from '../db/client';
import { LEARNING_KINDS } from './item-kinds';
import { queryCache } from './query-cache';
import { editionStateVersions, stateVersions, type LinkedState } from './state-versions';

const retainedEditions = 2;
const matrixVersionsForEdition = queryCache<Map<string, LinkedState[]>>(retainedEditions);

export async function cachedMatrixStateVersions(publication: string, ids: string[]): Promise<Map<string, LinkedState[]>> {
  if (!ids.length) return new Map();
  const pending = matrixVersionsForEdition(publication, () => editionStateVersions(publication));
  const edition = await pending?.catch((error: unknown) => {
    // A saturated database can still answer the smaller query for this page.
    if (typeof error === 'object' && error && 'code' in error && error.code === '57014') return undefined;
    throw error;
  });
  return edition ? new Map(ids.map(id => [id, edition.get(id) ?? []])) : stateVersions(publication, ids);
}

type Discipline = { stage: string; component: string | null; area: string | null };

async function readDisciplines(publication: string) {
  const { rows } = await pool.query<Discipline>(`
    SELECT DISTINCT p->>'stage' AS stage, p->>'component' AS component, p->>'area' AS area
    FROM items i CROSS JOIN LATERAL jsonb_array_elements(i.positions) p
    WHERE i.publication_id = $1 AND i.uf = 'BR' AND i.kind = ANY($2::text[])
  `, [publication, LEARNING_KINDS]);
  return rows;
}

const disciplinesForEdition = queryCache<Discipline[]>(retainedEditions);
const portuguese = new Intl.Collator('pt-BR');

export async function matrixDisciplines(publication: string, stage?: string) {
  const rows = await (disciplinesForEdition(publication, () => readDisciplines(publication)) ?? readDisciplines(publication));
  const components = new Set<string>();
  const areas = new Set<string>();
  for (const row of rows) {
    if (stage && row.stage !== stage) continue;
    if (row.component) components.add(row.component);
    if (row.area) areas.add(row.area);
  }
  return { components: [...components].sort(portuguese.compare), areas: [...areas].sort(portuguese.compare) };
}
