import { Filters } from '@/components/filters';
import { isIndexableSection } from '@/domain/seo';
import { pageMetadata } from '@/shared/seo';
import Link from 'next/link';
import { Suspense } from 'react';
import { analysisItemCounts, analysisRelationCounts, boundedQuery, coverage, nationalMatrix, resolvePublication, searchLearnings } from '@/domain/service';
import { cachedMatrixStateVersions, matrixDisciplines } from '@/domain/matrix-versions-cache';
import { normalize } from '@/domain/normalize';
import { listFacetOptions } from '@/domain/facet-options';
import { CatalogueScope, comparisonHref } from '@/components/catalogue-scope';
import { ExportButton, PrintButton, ShareButton } from '@/components/actions';
import { MAX_PAGE, UFS, type Query, type UF } from '@/shared/contracts';
import { AnalysisFilterNavigation, AnalysisResultRegion, MatrixNavigationLink } from './analysis-navigation';
import { AnalysisChartsSkeleton, AnalysisLoadingNotice, AnalysisMatrixSkeleton } from './analysis-skeleton';
import { CountChart, type CountSeries } from './count-chart';
import { CorrespondenceMatrix } from './correspondence-matrix';
import styles from './charts.module.css';
import {
  DataTable, Distribution, LearningCard, Publication,
  format, label, queryFrom, url, type SearchParams,
} from '@/components/view';

export const dynamic = 'force-dynamic';
export async function generateMetadata({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  return pageMetadata('/analises', 'Dados do catálogo',
    'Explore a cobertura dos currículos estaduais por etapa e disciplina e consulte os dados de correspondência com a BNCC.',
    await isIndexableSection(query));
}

function ranked(rows: CountSeries['rows']) {
  return rows.sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, 'pt-BR'));
}

type EditionQuery = Query & { publication: string };
type MatrixSelection = { discipline?: string; showLinks: boolean; page: number; limit: number };

const matrixPath = '/analises';
const matrixAnchor = '#bncc';
const matrixPageSizes = [10, 20, 40];
const defaultMatrixPageSize = 20;
const legacyMatrixPageSize = 5;

function matrixLink(query: Query, overrides: Query = {}) {
  return url(matrixPath, query, overrides) + matrixAnchor;
}

async function DistributionCharts({ query }: { query: EditionQuery }) {
  const data = await analysisItemCounts(query, query.publication);
  const byUf = ranked(data.by_uf.filter(entry => entry.value !== 'BR').map(entry => ({
    label: `${UFS[entry.value as UF]} (${entry.value})`, count: entry.count,
  })));
  const nationalCount = data.by_uf.find(entry => entry.value === 'BR')?.count ?? 0;
  const curricularSeries = [
    { name: 'Etapa de ensino', rows: data.by_stage.map(entry => ({
      label: entry.value ? label(entry.value) : 'Sem informação', count: entry.count,
    })), note: 'Cada registro conta uma vez em cada etapa em que aparece.' },
    { name: 'Componente ou campo', rows: ranked(data.by_component.map(entry => ({
      label: entry.value ?? 'Sem informação', count: entry.count,
    }))), note: 'Cada registro conta uma vez em cada componente ou campo de experiência em que aparece.' },
    { name: 'Ano ou bloco de anos', rows: ranked(data.by_year.map(entry => ({
      label: entry.value ?? 'Sem informação', count: entry.count,
    }))), note: 'Cada registro conta uma vez por ano ou bloco de anos indicado. Os blocos seguem a organização do documento.' },
  ] satisfies [CountSeries, ...CountSeries[]];
  return <>
    <div className="section-heading">
      <h2 id="distribuicao">{format(data.unique_items)} {data.unique_items === 1 ? 'registro encontrado' : 'registros encontrados'}</h2>
      <Link href={url('/buscar', query, { page: 1, exibir: 'registros' })}>Consultar os registros</Link>
    </div>
    {data.unique_items > 0 ? <div className={styles.charts}>
      <CountChart title="Distribuição curricular" series={curricularSeries} />
      <CountChart title="Registros por UF" series={[{
        name: 'Unidade federativa', rows: byUf,
        note: 'Somente UFs com registros na seleção. A cobertura documental varia por UF.'
          + (nationalCount ? ` A seleção inclui ainda ${format(nationalCount)} ${nationalCount === 1 ? 'registro nacional' : 'registros nacionais'} da BNCC.` : ''),
      }]} />
    </div> : <p className="muted">Retire um filtro para consultar a distribuição dos registros.</p>}
  </>;
}

async function SearchSample({ query }: { query: EditionQuery }) {
  const sample = await searchLearnings({ ...query, page: 1, limit: 3 });
  if (!sample.data.length) return null;
  return <details>
    <summary>Textos que correspondem à busca</summary>
    <div className="learning-list">{sample.data.map(item =>
      <LearningCard key={item.id} item={item} publication={query.publication} query={query} />
    )}</div>
  </details>;
}

function MatrixPagination({ query, page, limit, total, label = 'Páginas da matriz da BNCC' }: {
  query: Query; page: number; limit: number; total: number; label?: string;
}) {
  const pages = Math.min(MAX_PAGE, Math.ceil(total / limit));
  return <nav className={styles.matrixPagination} aria-label={label}>
    <span>Página {format(page)} de {format(pages)}</span>
    {pages > 1 && <div>
      {page > 1 && <MatrixNavigationLink rel="prev" href={matrixLink(query, { matriz_pagina: page - 1 })}>← Anterior</MatrixNavigationLink>}
      {page < pages && <MatrixNavigationLink rel="next" href={matrixLink(query, { matriz_pagina: page + 1 })}>Próxima →</MatrixNavigationLink>}
    </div>}
  </nav>;
}

async function MatrixTable({ query, rows, showLinks }: {
  query: EditionQuery; rows: Awaited<ReturnType<typeof nationalMatrix>>['rows']; showLinks: boolean;
}) {
  const versions = showLinks ? undefined : await cachedMatrixStateVersions(query.publication, rows.map(row => row.national_item.id));
  return <CorrespondenceMatrix rows={rows} query={query} versions={versions} />;
}

async function MatrixFilters({ query, controlQuery, selection, legacyLimit }: {
  query: EditionQuery; controlQuery: Query; selection: MatrixSelection; legacyLimit?: number;
}) {
  const { discipline, limit } = selection;
  const disciplines = await matrixDisciplines(query.publication, query.stage);
  const components = new Set(disciplines.components.map(normalize));
  const areas = disciplines.areas.filter(value => !components.has(normalize(value)));
  const selectedDiscipline = [...disciplines.components, ...areas].find(value => discipline && normalize(value) === normalize(discipline));
  const formFields = [...new URLSearchParams(url('', controlQuery))];
  return <AnalysisFilterNavigation scope="matrix">
    <form action={matrixPath + matrixAnchor} className={styles.matrixFilters} aria-label="Filtros da matriz da BNCC">
      {formFields.map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
      <label className={styles.matrixDiscipline}>Disciplina, área ou campo
        <select name="matriz_disciplina" defaultValue={selectedDiscipline ?? discipline ?? ''}>
          <option value="">Todas no recorte</option>
          {discipline && !selectedDiscipline && <option value={discipline}>{discipline}</option>}
          {disciplines.components.length > 0 && <optgroup label="Disciplinas e campos de experiência">
            {disciplines.components.map(value => <option key={value} value={value}>{value}</option>)}
          </optgroup>}
          {areas.length > 0 && <optgroup label="Áreas do conhecimento">
            {areas.map(value => <option key={value} value={value}>{value}</option>)}
          </optgroup>}
        </select>
      </label>
      <label>Linhas por página
        <select name="matriz_limite" defaultValue={legacyLimit ? '' : limit}>
          {legacyLimit && <option value="">{format(legacyLimit)}</option>}
          {matrixPageSizes.map(size => <option key={size} value={size}>{size}</option>)}
        </select>
      </label>
      <button type="submit">Aplicar à matriz</button>
    </form>
  </AnalysisFilterNavigation>;
}

async function MatrixResults({ query, matrixQuery, selection }: {
  query: EditionQuery; matrixQuery: Query; selection: MatrixSelection;
}) {
  const { discipline, showLinks, page, limit } = selection;
  const matrix = await nationalMatrix({ ...query, page, limit }, query.publication, { discipline, versionsOnly: !showLinks });
  const found = matrix.rows.length;
  return <>
    {matrix.scope.mode === 'local_reference_projection' &&
      <p className="muted">A lista reúne aprendizagens da BNCC que têm vínculo com os registros locais selecionados.</p>}
    {found > 0 ? <>
      <p className="muted">{showLinks
        ? 'Cada célula mostra a evidência do vínculo para os registros que atendem aos filtros.'
        : 'As 27 colunas mostram a base e as adaptações encontradas em toda a edição.'}</p>
      <div className={styles.matrixHeader}>
        <p>Mostrando {format((page - 1) * limit + 1)}–{format((page - 1) * limit + found)} de {format(matrix.total)} {matrix.total === 1 ? 'aprendizagem' : 'aprendizagens'}</p>
        <MatrixPagination query={matrixQuery} page={page} limit={limit} total={matrix.total} />
      </div>
      <AnalysisResultRegion scope="matrix">
        <Suspense fallback={<AnalysisMatrixSkeleton label="Carregando as versões nas UFs…" />}>
          <MatrixTable rows={matrix.rows} query={query} showLinks={showLinks} />
        </Suspense>
      </AnalysisResultRegion>
      {matrix.total > limit && <div className={styles.matrixFooter}>
        <MatrixPagination query={matrixQuery} page={page} limit={limit} total={matrix.total} label="Páginas da matriz após a tabela" />
      </div>}
    </> : matrix.total > 0 ? <p>Esta página está fora do recorte. <MatrixNavigationLink href={matrixLink(matrixQuery, { matriz_pagina: undefined })}>Ir para a primeira página</MatrixNavigationLink></p>
      : <p>Nenhuma aprendizagem da BNCC foi encontrada para estes filtros. <Link href={url('/buscar', query, { page: 1, exibir: 'registros' })}>Consultar os registros do catálogo</Link></p>}
  </>;
}

function Matrix({ query, selection }: { query: EditionQuery; selection: MatrixSelection }) {
  const { discipline, showLinks, page, limit } = selection;
  const legacyLimit = matrixPageSizes.includes(limit) ? undefined : limit;
  const controlQuery = { ...query, matriz: showLinks ? 'vinculos' : undefined, limit: legacyLimit };
  const matrixQuery = { ...controlQuery, matriz_disciplina: discipline, matriz_limite: legacyLimit ? undefined : limit, matriz_pagina: page > 1 ? page : undefined };
  return <>
    <nav className={styles.matrixModes} aria-label="Comparação apresentada na matriz">
      <MatrixNavigationLink href={matrixLink(matrixQuery, { matriz: undefined })} aria-current={!showLinks ? 'page' : undefined}>Base e adaptações</MatrixNavigationLink>
      <MatrixNavigationLink href={matrixLink(matrixQuery, { matriz: 'vinculos' })} aria-current={showLinks ? 'page' : undefined}>Evidência dos vínculos</MatrixNavigationLink>
    </nav>
    <Suspense fallback={<AnalysisLoadingNotice>Carregando os filtros da matriz…</AnalysisLoadingNotice>}>
      <MatrixFilters query={query} controlQuery={controlQuery} selection={selection} legacyLimit={legacyLimit} />
    </Suspense>
    <Suspense fallback={<AnalysisMatrixSkeleton />}>
      <MatrixResults query={query} matrixQuery={matrixQuery} selection={selection} />
    </Suspense>
  </>;
}

async function RelationDistributions({ query }: { query: EditionQuery }) {
  const data = await analysisRelationCounts(query, query.publication);
  const linkDistributions = [
    ['Tipo de vínculo', data.by_relation_type], ['Origem', data.by_origin], ['Revisão pedagógica', data.by_review],
  ] as const;
  return <details>
    <summary>Tipos e origens dos vínculos</summary>
    <p>{format(data.relations)} {data.relations === 1 ? 'vínculo identificado' : 'vínculos identificados'} nos registros selecionados.</p>
    {data.relations > 0 && <div className="analysis-grid">{linkDistributions.map(([title, entries]) => <div key={title}>
      <h3>{title}</h3><Distribution data={entries} title={title} />
    </div>)}</div>}
    <nav className="toolbar" aria-label="Buscar por tipo de vínculo">
      {['ampliacao', 'contextualizacao', 'desdobramento'].map(type =>
        <Link key={type} href={url('/buscar', query, { relation_type: type, page: 1 })}>{label(type)}</Link>
      )}
    </nav>
  </details>;
}

async function CoverageDetails({ query }: { query: EditionQuery }) {
  const { uf, stage, component, publication } = query;
  const coverageResult = await coverage({ uf, stage, component, publication });
  const columns = ['uf', 'stage', 'component', 'item_count'];
  const coverageFields = ['items_without_primary_source', 'items_without_pdf_page', 'items_without_component', 'items_without_year'];
  columns.push(...coverageFields.filter(key => coverageResult.data.some(entry => key in entry)));
  return coverageResult.data.length ? <details>
    <summary>Cobertura por estado e etapa</summary>
    <DataTable data={coverageResult.data} caption="Registros incluídos na edição" columns={columns} />
  </details> : <p className="muted">A edição não detalha a cobertura para esta seleção.</p>;
}

async function AnalysisScope({ query }: { query: EditionQuery }) {
  const options = await listFacetOptions(query.publication);
  return <>
    <AnalysisFilterNavigation scope="page">
      <Filters action="/analises" query={query} facetOptions={options} compact />
    </AnalysisFilterNavigation>
    <CatalogueScope path="/analises" query={query} options={options} />
  </>;
}

export default async function Analyses({ searchParams }: { searchParams: SearchParams }) {
  const { matriz, matriz_disciplina, matriz_limite, matriz_pagina, page: legacyPage, limit: legacyLimit, ...query } = await queryFrom(searchParams);
  boundedQuery({ ...query, page: legacyPage, limit: legacyLimit });
  const matrixPage = Number(matriz_pagina ?? legacyPage ?? 1);
  const defaultPageSize = legacyPage !== undefined && matriz_pagina === undefined ? legacyMatrixPageSize : defaultMatrixPageSize;
  const selection: MatrixSelection = {
    discipline: typeof matriz_disciplina === 'string' && matriz_disciplina.length <= 500 ? matriz_disciplina.trim() || undefined : undefined,
    showLinks: matriz === 'vinculos',
    limit: matrixPageSizes.find(size => String(size) === matriz_limite) ?? legacyLimit ?? defaultPageSize,
    page: Number.isSafeInteger(matrixPage) && matrixPage >= 1 && matrixPage <= MAX_PAGE ? matrixPage : 1,
  };
  const publication = await resolvePublication(query.publication);
  const fixed = { ...query, publication };
  return <>
    <header className="page-heading">
      <h1>Dados do catálogo</h1>
      <p className="lead">Consulte a distribuição dos registros curriculares e os vínculos com a Base Nacional Comum Curricular (BNCC).</p>
    </header>
    <Suspense fallback={<AnalysisLoadingNotice>Carregando os filtros…</AnalysisLoadingNotice>}>
      <AnalysisScope query={fixed} />
    </Suspense>
    <p><Link href={comparisonHref(fixed)}>Comparar este recorte</Link></p>
    <section className="section" aria-label="Distribuição dos registros">
      <AnalysisResultRegion scope="page">
        <Suspense fallback={<AnalysisChartsSkeleton />}>
          <DistributionCharts query={fixed} />
        </Suspense>
        {query.q && <Suspense fallback={null}><SearchSample query={fixed} /></Suspense>}
      </AnalysisResultRegion>
    </section>
    <section className="section" aria-labelledby="bncc">
      <div className="section-heading">
        <h2 id="bncc">A BNCC nos currículos</h2>
        <p>Selecione uma aprendizagem para ler os textos estaduais e consultar suas fontes.</p>
      </div>
      <Matrix query={fixed} selection={selection} />
      <AnalysisResultRegion scope="page">
        <Suspense fallback={<AnalysisLoadingNotice>Carregando os vínculos…</AnalysisLoadingNotice>}>
          <RelationDistributions query={fixed} />
        </Suspense>
      </AnalysisResultRegion>
    </section>
    <section className="section" aria-labelledby="cobertura">
      <div className="section-heading">
        <h2 id="cobertura">Cobertura dos documentos</h2>
        <Link href={url('/fontes', { publication, uf: query.uf, stage: query.stage })}>Consultar fontes</Link>
      </div>
      <p>Os documentos disponíveis variam por estado, etapa e componente. A tabela considera apenas esses três filtros.</p>
      <AnalysisResultRegion scope="page">
        <Suspense fallback={<AnalysisLoadingNotice>Carregando a cobertura dos documentos…</AnalysisLoadingNotice>}>
          <CoverageDetails query={fixed} />
        </Suspense>
      </AnalysisResultRegion>
    </section>
    <div className="toolbar">
      <ShareButton publication={publication} /><PrintButton /><ExportButton query={{ ...fixed, view: 'analyses' }} format="json" />
    </div>
    <Publication id={publication} />
  </>;
}
