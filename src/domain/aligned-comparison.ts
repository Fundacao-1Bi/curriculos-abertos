import { pool } from '../db/client';
import { UFS, type Learning, type Position, type Query, type Relation, type Source, type UF } from '../shared/contracts';
import { facetValueMatches } from '../shared/curricular-facets';
import { comparisonColumnFilters, comparisonSearchFilters } from './comparison-filters';
import { coverageRowReadiness } from './coverage-inventory';
import { DomainError } from './errors';
import { LEARNING_KINDS } from './item-kinds';
import { normalize } from './normalize';
import { boundedQuery, itemFilter, linkedStateStatus, relationFilterConditions, resolvePublication } from './service';

export interface AlignedComparisonQuery extends Query {
  ufs: UF[];
  curricula?: Partial<Record<UF, string>>;
  editions?: Partial<Record<UF, string>>;
  presence?: string;
  group?: string;
  localPage?: number;
}

export type ComparisonCellStatus = ReturnType<typeof linkedStateStatus>
  | 'nenhuma_correspondencia_localizada' | 'dados_insuficientes';

interface SourcedLearning { item: Learning; source: Source | null }
export interface ComparisonOccurrence extends SourcedLearning { relations: Relation[] }
export interface AlignedComparisonCell { uf: UF; status: ComparisonCellStatus; occurrences: ComparisonOccurrence[] }
export interface AlignedComparisonRow {
  national: Learning;
  cells: AlignedComparisonCell[];
  presence: string;
  group: string;
}

export interface AlignedComparisonResult {
  publication: string;
  rows: AlignedComparisonRow[];
  summary: {
    total: number;
    presence: { key: string; ufs: UF[]; count: number; pending: boolean }[];
    groups: { key: string; label: string; count: number; shared: number }[];
  };
  columns: { uf: UF; total: number; sources: Source[]; local: { items: SourcedLearning[]; total: number } }[];
  total: number;
  page: number;
  limit: number;
  localPage: number;
  localLimit: number;
}

interface LocalEntry { id: string; uf: UF; code: string | null; source_id: string }
interface ReferenceEntry { id: string; code: string | null; positions: Position[] }
interface LinkEntry { local_id: string; relation_id: string; origin: string; publication_status: string }
interface ReferenceWithLinks extends ReferenceEntry { links: LinkEntry[] }
interface WorkingCell { uf: UF; status: ComparisonCellStatus; links: LinkEntry[] }
interface WorkingRow { national: ReferenceEntry; cells: WorkingCell[]; presence: string; group: string }

const LOCAL_LIMIT = 10;
const PENDING = 'pendente';
const NO_GROUP = 'sem-componente';
const pt = new Intl.Collator('pt-BR', { numeric: true });

function learningOrder(a: { id: string; code: string | null }, b: { id: string; code: string | null }) {
  if (a.code !== null && b.code !== null) return pt.compare(a.code, b.code) || pt.compare(a.id, b.id);
  if (a.code === b.code) return pt.compare(a.id, b.id);
  return a.code === null ? 1 : -1;
}

function linkStatus(links: LinkEntry[]): ComparisonCellStatus {
  // Candidate status can describe pending pedagogical review even for a documentary link.
  // An explicitly contested link remains visible as pending and does not support a chart count.
  return linkedStateStatus(links.filter(link => link.publication_status !== 'contested').map(link => link.origin));
}

function groupLabel(positions: Position[], stage?: string) {
  const eligible = stage ? positions.filter(position => position.stage === stage) : positions;
  const primary = [...new Set(eligible.flatMap(position => position.component ? [position.component] : []))].sort(pt.compare);
  const broader = [...new Set(eligible.flatMap(position => position.area ? [position.area] : []))].sort(pt.compare);
  const labels = primary.length ? primary : broader;
  // Count each national reference only once, even when its placement is interdisciplinary.
  return labels.length ? { key: normalize(labels.join(' / ')), label: labels.join(' / ') }
    : { key: NO_GROUP, label: 'Sem componente ou área informados' };
}

/** Reference selection and pagination operate on complete rows, independently of column order. */
export function alignComparison({ references, locals, ufs, matches, isCovered, query }: {
  references: ReferenceWithLinks[];
  locals: LocalEntry[];
  ufs: UF[];
  matches: Set<string> | null;
  isCovered: (uf: UF, reference: ReferenceEntry) => boolean;
  query: { page: number; limit: number; stage?: string; nationalId?: string; presence?: string; group?: string };
}) {
  const localById = new Map(locals.map(local => [local.id, local]));
  const linkedLocalIds = new Set<string>();
  const presence = new Map<string, AlignedComparisonResult['summary']['presence'][number]>();
  const groups = new Map<string, AlignedComparisonResult['summary']['groups'][number]>();
  const rows: WorkingRow[] = [];

  for (const national of references) {
    const byUf = new Map<UF, LinkEntry[]>();
    for (const link of national.links) {
      const local = localById.get(link.local_id);
      if (!local || ['rejected', 'draft'].includes(link.publication_status)) continue;
      linkedLocalIds.add(local.id);
      const current = byUf.get(local.uf) ?? [];
      current.push(link);
      byUf.set(local.uf, current);
    }
    if (query.nationalId && query.nationalId !== national.id) continue;
    if (matches && !matches.has(national.id) && ![...byUf.values()].some(links =>
      links.some(link => matches.has(link.local_id)))) continue;
    if (!byUf.size && !matches?.has(national.id) && query.nationalId !== national.id) continue;

    const cells: WorkingCell[] = ufs.map(uf => {
      const links = byUf.get(uf) ?? [];
      const status = links.length ? linkStatus(links) : isCovered(uf, national)
        ? 'nenhuma_correspondencia_localizada' : 'dados_insuficientes';
      return { uf, status, links };
    });
    const linked = cells.filter(cell => cell.status === 'correspondencia_documentada'
      || cell.status === 'correspondencia_interpretativa').map(cell => cell.uf).sort();
    const key = linked.length ? linked.join(',') : PENDING;
    const category = presence.get(key) ?? { key, ufs: linked, count: 0, pending: !linked.length };
    category.count++;
    presence.set(key, category);

    const group = groupLabel(national.positions, query.stage);
    const grouped = groups.get(group.key) ?? { ...group, count: 0, shared: 0 };
    grouped.count++;
    if (linked.length === ufs.length) grouped.shared++;
    groups.set(group.key, grouped);
    rows.push({ national, cells, presence: key, group: group.key });
  }

  const selected = rows.filter(row => (!query.presence || row.presence === query.presence)
    && (!query.group || row.group === query.group));
  const start = (query.page - 1) * query.limit;
  return {
    rows: selected.sort((a, b) => learningOrder(a.national, b.national)).slice(start, start + query.limit),
    total: selected.length,
    summary: {
      total: rows.length,
      presence: [...presence.values()].sort((a, b) => b.ufs.length - a.ufs.length || a.key.localeCompare(b.key)),
      groups: [...groups.values()].sort((a, b) => b.count - a.count || pt.compare(a.label, b.label)),
    },
    localsWithoutLinks: query.nationalId ? [] : locals.filter(local => !linkedLocalIds.has(local.id)
      && (!matches || matches.has(local.id))).sort(learningOrder),
  };
}

function comparisonMaps(input: AlignedComparisonQuery) {
  for (const map of [input.curricula, input.editions]) {
    if (map === undefined) continue;
    if (!map || typeof map !== 'object' || Array.isArray(map) || Object.entries(map).some(([uf, value]) =>
      !input.ufs.includes(uf as UF) || typeof value !== 'string' || !value || value.length > 500)) {
      throw new DomainError(400, 'INVALID_COMPARISON_EDITION', 'Currículos e edições devem pertencer às UFs selecionadas.');
    }
  }
}

function addFilter(values: unknown[], filter: ReturnType<typeof itemFilter>) {
  const offset = values.length;
  values.push(...filter.values);
  return filter.where.replace(/\$(\d+)/g, (_, index: string) => '$' + (Number(index) + offset));
}

async function readLocals(publication: string, scopes: Query[]) {
  const values: unknown[] = [[...LEARNING_KINDS]];
  const where = scopes.map(scope => addFilter(values, itemFilter({ ...scope, q: undefined, national_id: undefined }, publication)))
    .map(where => '(' + where + ')').join(' OR ');
  const { rows } = await pool.query<LocalEntry>(`SELECT i.id, i.uf, i.code, i.source_id
    FROM items i WHERE i.kind = ANY($1::text[]) AND (${where})`, values);
  return rows;
}

async function readReferences(publication: string, locals: LocalEntry[], query: Query) {
  if (!locals.length) return [];
  const values: unknown[] = [publication, locals.map(local => local.id), [...LEARNING_KINDS]];
  const conditions = relationFilterConditions(query, 'r', value => '$' + values.push(value));
  const { rows } = await pool.query<ReferenceWithLinks>(`
    WITH links AS (
      SELECT DISTINCT nm.item_id AS national_id, lm.item_id AS local_id, r.id AS relation_id, r.origin, r.publication_status
      FROM relation_members lm
      JOIN relations r ON r.publication_id = lm.publication_id AND r.id = lm.relation_id
      JOIN relation_members nm ON nm.publication_id = lm.publication_id AND nm.relation_id = lm.relation_id AND nm.role <> lm.role
      WHERE lm.publication_id = $1 AND lm.item_id = ANY($2::text[])
        AND r.publication_status NOT IN ('rejected', 'draft')
        ${conditions.map(condition => 'AND ' + condition).join('\n')}
    )
    SELECT n.id, n.code, n.positions, jsonb_agg(to_jsonb(l) - 'national_id' ORDER BY l.local_id, l.relation_id) AS links
    FROM links l JOIN items n ON n.publication_id = $1 AND n.id = l.national_id
    WHERE n.uf = 'BR' AND n.kind = ANY($3::text[])
    GROUP BY n.publication_id, n.id`, values);
  return rows;
}

/** Search selects rows. All in-scope state versions of those rows remain available. */
async function readTextSelection(publication: string, query: Query, ufs: UF[]) {
  const q = normalize(query.q ?? '') ? query.q : undefined;
  const nationalId = query.national_id;
  if (!q && !nationalId) return { matches: null, national: [] };
  const common = { stage: query.stage, component: query.component, area: query.area, year: query.year,
    age_group: query.age_group, age_months: query.age_months, period: query.period,
    include_unknown_positions: query.include_unknown_positions };
  const values: unknown[] = [publication, [...LEARNING_KINDS]];
  const nationalWhere = nationalId ? `i.id = $${values.push(nationalId)}`
    : addFilter(values, itemFilter({ uf: 'BR', q }, publication));
  const inScope = nationalId ? 'true' : addFilter(values, itemFilter(common, publication));
  const local = q && !nationalId ? itemFilter({ q, uf: ufs.join(',') }, publication) : null;
  const [national, localMatches] = await Promise.all([
    pool.query<ReferenceEntry & { in_scope: boolean }>(`SELECT i.id, i.code, i.positions, (${inScope}) AS in_scope FROM items i
      WHERE i.publication_id = $1 AND i.uf = 'BR' AND i.kind = ANY($2::text[]) AND (${nationalWhere})`, values),
    local ? pool.query<{ id: string }>(`SELECT i.id FROM items i WHERE ${local.where}`, local.values) : null,
  ]);
  return { matches: new Set([...national.rows, ...(localMatches?.rows ?? [])].map(row => row.id)),
    national: national.rows.filter(row => row.in_scope) };
}

async function readScopeDocuments(publication: string, ufs: UF[]) {
  const values = [publication, ufs];
  const [sources, coverage, metadata] = await Promise.all([
    pool.query<{ payload: Source }>('SELECT payload FROM sources WHERE publication_id = $1 AND uf = ANY($2::text[]) ORDER BY id', values),
    pool.query<{ payload: Record<string, unknown> }>('SELECT payload FROM publication_coverage WHERE publication_id = $1 AND uf = ANY($2::text[])', values),
    pool.query<{ content_identity: unknown }>("SELECT payload->'content_identity' AS content_identity FROM publications WHERE id = $1", [publication]),
  ]);
  return { sources: sources.rows.map(row => row.payload), coverage: coverage.rows.map(row => row.payload),
    contentIdentity: metadata.rows[0]?.content_identity };
}

function coverageCheck(documents: Awaited<ReturnType<typeof readScopeDocuments>>, scopes: Query[], locals: LocalEntry[]) {
  const hasLocal = new Set(locals.map(local => local.uf));
  const allowed = new Set(scopes.filter(scope => hasLocal.has(scope.uf as UF) && !scope.curriculum && !scope.edition
    && !scope.source_id && !scope.parent_id).map(scope => scope.uf));
  const key = (uf: unknown, stage: unknown, component: unknown) => JSON.stringify([uf, stage, component]);
  const verified = new Set(documents.coverage.filter(row => allowed.has(String(row.uf))
    && coverageRowReadiness(documents.coverage, documents.sources, documents.contentIdentity, row))
    .map(row => key(row.uf, row.stage, row.component)));
  return (uf: UF, reference: ReferenceEntry) => {
    const scope = scopes.find(scope => scope.uf === uf)!;
    const positions = reference.positions.filter(position => (!scope.stage || position.stage === scope.stage)
      && (!scope.component || [position.component, position.area].some(value =>
        value && facetValueMatches('component', value, scope.component!, position.stage)))
      && (typeof scope.area !== 'string' || Boolean(position.area && facetValueMatches('area', position.area, scope.area, position.stage))));
    return positions.length > 0 && positions.every(position => verified.has(key(uf, position.stage, position.component ?? null)));
  };
}

function hydrateOccurrence(
  localId: string, links: LinkEntry[], itemById: Map<string, Learning>, sourceById: Map<string, Source>, relationById: Map<string, Relation>,
): ComparisonOccurrence | null {
  const item = itemById.get(localId);
  return item ? { item, source: sourceById.get(item.source_id) ?? null,
    relations: links.flatMap(link => relationById.get(link.relation_id) ?? []) } : null;
}

/** Server view for the site. The record-oriented API, MCP and legacy exports keep their contracts. */
export async function compareAligned(input: AlignedComparisonQuery): Promise<AlignedComparisonResult> {
  if (!Array.isArray(input.ufs) || input.ufs.length < 2 || input.ufs.length > 3 || new Set(input.ufs).size !== input.ufs.length
    || input.ufs.some(uf => !Object.hasOwn(UFS, uf))) {
    throw new DomainError(400, 'INVALID_COMPARISON', 'Selecione duas ou três UFs distintas.');
  }
  comparisonMaps(input);
  const query = boundedQuery(comparisonSearchFilters(input));
  const localPage = boundedQuery({ page: input.localPage, limit: LOCAL_LIMIT }).page;
  const publication = await resolvePublication(query.publication);
  const scopes = input.ufs.map(uf => comparisonColumnFilters(query, publication, uf, input.curricula, input.editions));

  const localsRead = readLocals(publication, scopes);
  const [locals, references, selection, documents] = await Promise.all([
    localsRead, localsRead.then(locals => readReferences(publication, locals, query)),
    readTextSelection(publication, query, input.ufs), readScopeDocuments(publication, input.ufs),
  ]);
  const referenceById = new Map(references.map(reference => [reference.id, reference]));
  for (const reference of selection.national) {
    if (!referenceById.has(reference.id)) referenceById.set(reference.id, { ...reference, links: [] });
  }
  const aligned = alignComparison({ references: [...referenceById.values()], locals, ufs: input.ufs,
    matches: selection.matches, isCovered: coverageCheck(documents, scopes, locals),
    query: { page: query.page, limit: query.limit, stage: query.stage, nationalId: typeof query.national_id === 'string' ? query.national_id : undefined,
      presence: input.presence, group: input.group } });
  const localStart = (localPage - 1) * LOCAL_LIMIT;
  const localPages = new Map(input.ufs.map(uf => {
    const items = aligned.localsWithoutLinks.filter(local => local.uf === uf);
    return [uf, { items: items.slice(localStart, localStart + LOCAL_LIMIT), total: items.length }];
  }));

  const visibleLinks = aligned.rows.flatMap(row => row.cells.flatMap(cell => cell.links));
  const itemIds = [...new Set([...aligned.rows.map(row => row.national.id), ...visibleLinks.map(link => link.local_id),
    ...[...localPages.values()].flatMap(page => page.items.map(local => local.id))])];
  const relationIds = [...new Set(visibleLinks.map(link => link.relation_id))];
  const [itemRows, relationRows] = await Promise.all([
    itemIds.length ? pool.query<{ payload: Learning }>('SELECT payload FROM items WHERE publication_id = $1 AND id = ANY($2::text[])', [publication, itemIds]) : null,
    relationIds.length ? pool.query<{ payload: Relation }>('SELECT payload FROM relations WHERE publication_id = $1 AND id = ANY($2::text[])', [publication, relationIds]) : null,
  ]);
  const itemById = new Map(itemRows?.rows.map(({ payload }) => [payload.id, payload]));
  const relationById = new Map(relationRows?.rows.map(({ payload }) => [payload.id, payload]));
  const sourceById = new Map(documents.sources.map(source => [source.id, source]));
  const columns = input.ufs.map(uf => {
    const scoped = locals.filter(local => local.uf === uf);
    const sourceIds = new Set(scoped.map(local => local.source_id));
    const local = localPages.get(uf)!;
    return { uf, total: scoped.length, sources: documents.sources.filter(source => sourceIds.has(source.id)),
      local: { total: local.total, items: local.items.flatMap(({ id }) => {
        const occurrence = hydrateOccurrence(id, [], itemById, sourceById, relationById);
        return occurrence ? [{ item: occurrence.item, source: occurrence.source }] : [];
      }) } };
  });
  const rows = aligned.rows.flatMap((row): AlignedComparisonRow[] => {
    const national = itemById.get(row.national.id);
    if (!national) return [];
    const cells = row.cells.map(cell => {
      const byLocal = new Map<string, LinkEntry[]>();
      for (const link of cell.links) {
        const entries = byLocal.get(link.local_id) ?? [];
        entries.push(link);
        byLocal.set(link.local_id, entries);
      }
      const occurrences = [...byLocal].flatMap(([id, links]) => hydrateOccurrence(id, links, itemById, sourceById, relationById) ?? [])
        .sort((a, b) => learningOrder(a.item, b.item));
      return { uf: cell.uf, status: cell.status, occurrences };
    });
    return [{ national, cells, presence: row.presence, group: row.group }];
  });
  return { publication, rows, columns, summary: aligned.summary, total: aligned.total, page: query.page, limit: query.limit,
    localPage, localLimit: LOCAL_LIMIT };
}
