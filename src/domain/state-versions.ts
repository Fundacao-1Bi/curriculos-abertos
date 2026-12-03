import { pool } from '../db/client';
import type { UF } from '../shared/contracts';
import { LEARNING_KINDS } from './item-kinds';
import { linkedStateStatus } from './service';

export interface StateVersion {
  id: string;
  code: string | null;
  text?: string;
  /** Null when the association comes only from the structure of the printed code. */
  status: ReturnType<typeof linkedStateStatus> | null;
}

export interface LinkedState {
  uf: UF;
  base: StateVersion[];
  variants: StateVersion[];
  related: StateVersion[];
}

type VersionKind = 'base' | 'variants' | 'related';
interface Link {
  type: string;
  origin: string;
  rejected: boolean;
}

const adaptationTypes = new Set(['desdobramento', 'ampliacao', 'contextualizacao', 'decomposition', 'expansion', 'contextualization']);
const nationalPattern = /^(?:EI|EF|EM)[0-9]{2}[A-Z]{2,3}[0-9]{2,3}$/;

function normalizedCode(code: string) {
  return code.toUpperCase().replace(/\s+/gu, '').replace(/[‐‑–—]/g, '-');
}

/** Match an entire local identifier. A topic, a compound list, or the beginning of a longer national code is insufficient. */
export function codeVersion(national: string | null, local: string | null, uf: UF): 'base' | 'variants' | null {
  if (!national || !local) return null;
  const reference = normalizedCode(national);
  const code = normalizedCode(local);
  if (code === reference) return 'base';
  if (!nationalPattern.test(reference)) return null;

  const prefixed = code.startsWith(uf);
  const bare = prefixed ? code.slice(2).replace(/^[-.]/, '') : code;
  if (!bare.startsWith(reference)) return null;
  const suffix = bare.slice(reference.length);
  if (!suffix) return prefixed ? 'variants' : null;
  if (/^[0-9]/.test(suffix)) return null;

  // Examples in the catalogue: -A (GO), B (MG), RS-1, .1PI, .RJ, APE,
  // .s.01 after the MS prefix, and discipline-qualified EM codes ending in the UF.
  const stateSuffix = new RegExp(
    '^(?:[-./\\\\]?(?:[A-Z]{1,4}[0-9]{0,2}|[0-9]{1,2})?[./-]?' + uf + '(?:[.-]?[0-9]{1,2}){0,2}\\*?|' +
    '[.-][0-9]{1,2}[.]?[A-Z]{1,3}[.]?' + uf + ')$',
  );
  if (stateSuffix.test(suffix)) return 'variants';
  if (/^-?[A-Z](?:P[0-9]{1,2})?\*?$/.test(suffix) || /^P[0-9]{1,2}$/.test(suffix)) return 'variants';
  if (/^[-.][0-9]{1,2}$/.test(suffix)) return 'variants';
  if (uf === 'MS' && prefixed && /^\.?[SNAC]\.?[0-9]{1,3}$/.test(suffix)) return 'variants';
  if (uf === 'RO' && prefixed && /^\.D\.?[0-9]{1,3}$/.test(suffix)) return 'variants';
  if (uf === 'GO' && /^-?[A-Z](?:\/[A-Z]){1,4}$/.test(suffix)) return 'variants';
  if (uf === 'MG' && /^(?:[AB]X|X[AB]|MG[A-Z]?P[0-9]{1,2})$/.test(suffix)) return 'variants';
  if (uf === 'PE' && /^(?:[A-Z]{1,3}[0-9]{1,2})?PE[0-9]{0,2}(?:-?[A-Z]|\([A-Z]\))$/.test(suffix)) return 'variants';
  return suffix === '-ADAPTADA' ? 'variants' : null;
}

export function versionEvidence(national: string | null, local: string | null, uf: UF, links: Link[]):
  {kind: VersionKind; status: StateVersion['status']} | null {
  const eligible = links.filter(link => !link.rejected);
  // A rejected association cannot be revived by a code-only match.
  if (links.length && !eligible.length) return null;
  const adaptations = eligible.filter(link => adaptationTypes.has(link.type));
  if (adaptations.length) return {kind: 'variants', status: linkedStateStatus(adaptations.map(link => link.origin))};
  const codeKind = codeVersion(national, local, uf);
  if (!codeKind && !eligible.length) return null;
  return {
    kind: codeKind ?? 'related',
    status: eligible.length ? linkedStateStatus(eligible.map(link => link.origin)) : null,
  };
}

const nationalCodeSql = "'^(EI|EF|EM)[0-9]{2}[A-Z]{2,3}[0-9]{2,3}$'";

async function readStateVersions(publication: string, nationalIds?: string[], includeText = false): Promise<Map<string, LinkedState[]>> {
  const versions = new Map<string, Map<UF, LinkedState>>();
  for (const id of nationalIds ?? []) versions.set(id, new Map());
  if (nationalIds?.length === 0) return new Map();
  const bulk = nationalIds === undefined;
  // The edition-wide read scans local codes once and joins on their possible prefixes.
  // Small lookups can use the existing trigram index for their few national codes.
  const codeCandidates = bulk ? `
    SELECT n.id, n.code, l.id, l.uf, l.code, NULL::jsonb
    FROM local_codes l
    CROSS JOIN LATERAL (VALUES (l.search_code), (
      CASE WHEN left(l.search_code, 2) = lower(l.uf)
        THEN regexp_replace(substr(l.search_code, 3), '^[-.‐‑–—]', '') END
    )) prefix(value)
    CROSS JOIN (SELECT DISTINCT length(search_code) AS size FROM references_by_code) lengths
    JOIN references_by_code n ON n.search_code = left(prefix.value, lengths.size)` : `
    SELECT n.id, n.code, l.id, l.uf, l.code, NULL::jsonb
    FROM references_by_code n
    JOIN items l ON l.publication_id = $1 AND l.uf <> 'BR' AND l.kind = ANY($2::text[])
      AND curriculum_search_code(l.code) LIKE '%' || n.search_code || '%'`;
  type Row = {national_id: string; national_code: string | null; local_id: string; uf: UF; code: string | null; links: Link[]; text?: string};
  const {rows} = await pool.query<Row>(`
    WITH national AS MATERIALIZED (
      SELECT id, code FROM items WHERE publication_id = $1 AND uf = 'BR'
        AND ${bulk ? 'kind = ANY($2::text[])' : 'id = ANY($3::text[])'}
    ), references_by_code AS MATERIALIZED (
      SELECT n.id, n.code, curriculum_search_code(n.code) AS search_code
      FROM national n
      WHERE n.code ~* ${nationalCodeSql}
        AND NOT EXISTS (SELECT 1 FROM items other WHERE other.publication_id = $1 AND other.uf = 'BR'
                        AND other.code = n.code AND other.id <> n.id)
    ), ${bulk ? `local_codes AS MATERIALIZED (
      SELECT id, uf, code, curriculum_search_code(code) AS search_code
      FROM items WHERE publication_id = $1 AND uf <> 'BR' AND kind = ANY($2::text[]) AND code IS NOT NULL
    ),` : ''} candidates AS (
      SELECT n.id AS national_id, n.code AS national_code, l.id AS local_id, l.uf, l.code,
        jsonb_build_object('type', r.relation_type, 'origin', r.origin, 'rejected', r.publication_status = 'rejected') AS link
      FROM national n
      JOIN relation_members nm ON nm.publication_id = $1 AND nm.item_id = n.id
      JOIN relations r ON r.publication_id = $1 AND r.id = nm.relation_id
      JOIN relation_members lm ON lm.publication_id = $1 AND lm.relation_id = nm.relation_id AND lm.role <> nm.role
      JOIN items l ON l.publication_id = $1 AND l.id = lm.item_id
      WHERE l.uf <> 'BR' AND l.kind = ANY($2::text[])
      UNION ALL
      ${codeCandidates}
    ), grouped AS (
      SELECT national_id, national_code, local_id, uf, code,
        coalesce(jsonb_agg(DISTINCT link) FILTER (WHERE link IS NOT NULL), '[]'::jsonb) AS links
      FROM candidates GROUP BY national_id, national_code, local_id, uf, code
    )
    SELECT g.* ${includeText ? ', occurrence.text' : ''}
    FROM grouped g
    ${includeText ? 'JOIN items occurrence ON occurrence.publication_id = $1 AND occurrence.id = g.local_id' : ''}
    ORDER BY g.national_id, g.uf, g.code NULLS LAST, g.local_id`, bulk ? [publication, LEARNING_KINDS] : [publication, LEARNING_KINDS, nationalIds]);

  for (const row of rows) {
    const evidence = versionEvidence(row.national_code, row.code, row.uf, row.links);
    if (!evidence) continue;
    const states = versions.get(row.national_id) ?? new Map<UF, LinkedState>();
    const state = states.get(row.uf) ?? {uf: row.uf, base: [], variants: [], related: []};
    state[evidence.kind].push({id: row.local_id, code: row.code, status: evidence.status, ...(includeText && {text: row.text})});
    states.set(row.uf, state);
    versions.set(row.national_id, states);
  }
  return new Map(Array.from(versions, ([id, states]) => [id, [...states.values()]]));
}

/** Read-only edition-wide inventory for national IDs in an already resolved public edition. */
export function stateVersions(publication: string, nationalIds: string[], { includeText = false } = {}) {
  return readStateVersions(publication, nationalIds, includeText);
}

/** Matrix inventory for all national learning records in the edition. */
export function editionStateVersions(publication: string) {
  return readStateVersions(publication);
}
