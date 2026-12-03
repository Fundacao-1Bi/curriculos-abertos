import Link from 'next/link';
import { Suspense } from 'react';
import { analysisItemCounts, analysisRelationCounts, boundedQuery, coverage, nationalMatrix, resolvePublication, searchLearnings } from '@/domain/service';
import { stateVersions } from '@/domain/state-versions';
import { ExportButton, PrintButton, ShareButton } from '@/components/actions';
import { UFS, type Query, type UF } from '@/shared/contracts';
import { CountChart, type CountSeries } from './count-chart';
import { CorrespondenceMatrix } from './correspondence-matrix';
import styles from './charts.module.css';
import {
  DataTable, Distribution, Filters, LearningCard, Pagination, Publication,
  format, label, queryFrom, url, type SearchParams,
} from '@/components/view';

export const dynamic = 'force-dynamic';
export const metadata = { title: 'Dados do catálogo' };

function ranked(rows: CountSeries['rows']) {
  return rows.sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, 'pt-BR'));
}

type EditionQuery = Query & { publication: string };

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
    </div> : <p className="muted">Tente retirar um filtro para visualizar a distribuição dos registros.</p>}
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

async function Matrix({ query, showLinks }: { query: EditionQuery; showLinks: boolean }) {
  const matrix = await nationalMatrix({ ...query, limit: query.limit ?? 5 }, query.publication);
  const versions = showLinks || !matrix.rows.length ? undefined
    : await stateVersions(query.publication, matrix.rows.map(row => row.national_item.id));
  const matrixQuery = { ...query, matriz: showLinks ? 'vinculos' : undefined };
  return <>
    {matrix.scope.mode === 'local_reference_projection' &&
      <p className="muted">A lista reúne aprendizagens da BNCC que têm vínculo com os registros locais selecionados.</p>}
    {matrix.rows.length > 0 ? <>
      <nav className={styles.matrixModes} aria-label="Comparação apresentada na matriz">
        <Link href={url('/analises', query) + '#bncc'} aria-current={!showLinks ? 'page' : undefined}>Base e adaptações</Link>
        <Link href={url('/analises', query, {matriz:'vinculos'}) + '#bncc'} aria-current={showLinks ? 'page' : undefined}>Evidência dos vínculos</Link>
      </nav>
      <p className="muted">{showLinks
        ? 'Cada célula mostra a evidência do vínculo para os registros que atendem aos filtros.'
        : 'Os filtros selecionam as aprendizagens das linhas. Para cada uma, as 27 colunas mostram a base e as adaptações encontradas em toda a edição.'}</p>
      <CorrespondenceMatrix rows={matrix.rows} query={query} versions={versions} />
      <Pagination total={matrix.total} page={matrix.page} limit={matrix.limit} path="/analises" query={matrixQuery} />
    </> : <p>Nenhuma aprendizagem da BNCC foi encontrada para estes filtros. <Link href={url('/buscar', query, { page: 1, exibir: 'registros' })}>Consultar os registros do catálogo</Link></p>}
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
    <summary>Ver cobertura por estado e etapa</summary>
    <DataTable data={coverageResult.data} caption="Registros incluídos na edição" columns={columns} />
  </details> : <p className="muted">A edição não detalha a cobertura para esta seleção.</p>;
}

function Loading({ children }: { children: string }) {
  return <p className="muted" role="status">{children}</p>;
}

export default async function Analyses({ searchParams }: { searchParams: SearchParams }) {
  const { matriz, ...query } = await queryFrom(searchParams);
  boundedQuery(query);
  const publication = await resolvePublication(query.publication);
  const fixed = { ...query, publication };
  return <>
    <header className="page-heading">
      <h1>Dados do catálogo</h1>
      <p className="lead">Consulte a distribuição dos registros curriculares e os vínculos com a BNCC.</p>
    </header>
    <Filters action="/analises" query={fixed} compact />
    <section className="section" aria-label="Distribuição dos registros">
      <Suspense fallback={<Loading>Carregando os gráficos…</Loading>}>
        <DistributionCharts query={fixed} />
      </Suspense>
      {query.q && <Suspense fallback={null}><SearchSample query={fixed} /></Suspense>}
    </section>
    <section className="section" aria-labelledby="bncc">
      <div className="section-heading">
        <h2 id="bncc">A BNCC nos currículos</h2>
        <p>Selecione uma aprendizagem para ler os textos estaduais e consultar suas fontes.</p>
      </div>
      <Suspense fallback={<Loading>Carregando a comparação da BNCC…</Loading>}>
        <Matrix query={fixed} showLinks={matriz === 'vinculos'} />
      </Suspense>
      <Suspense fallback={null}><RelationDistributions query={fixed} /></Suspense>
    </section>
    <section className="section" aria-labelledby="cobertura">
      <div className="section-heading">
        <h2 id="cobertura">Cobertura dos documentos</h2>
        <Link href={url('/fontes', { publication, uf: query.uf, stage: query.stage })}>Consultar fontes</Link>
      </div>
      <p>Os documentos disponíveis variam por estado, etapa e componente. A tabela considera apenas esses três filtros.</p>
      <Suspense fallback={null}><CoverageDetails query={fixed} /></Suspense>
    </section>
    <div className="toolbar">
      <ShareButton publication={publication} /><PrintButton /><ExportButton query={{ ...fixed, view: 'analyses' }} format="json" />
    </div>
    <Publication id={publication} />
  </>;
}
