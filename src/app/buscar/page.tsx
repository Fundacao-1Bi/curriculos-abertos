import { Filters } from '@/components/filters';
import { noIndex } from '@/shared/seo';
import Link from 'next/link';
import { listKindOptions } from '@/domain/filters';
import { listFacetOptions } from '@/domain/facet-options';
import { isLearningKind } from '@/domain/item-kinds';
import { searchLearnings } from '@/domain/service';
import { searchGroupedLearnings } from '@/domain/grouped-search';
import {
  captureInput, Heading, LearningCard, Pagination, Publication,
  queryFrom, format, type SearchParams, Notice, url,
} from '@/components/view';
import { ShareButton } from '@/components/actions';
import { activeScope, CatalogueScope, comparisonHref, recordScopeLabels } from '@/components/catalogue-scope';
import type { Query } from '@/shared/contracts';
import { isRecordDrilldown, searchQuery, searchRecovery, searchScope } from './search-query';
import { FilterPanel } from './filter-panel';
import { StateLinks } from './state-links';
import styles from './search.module.css';

export const dynamic = 'force-dynamic';
export const metadata = { title: 'Buscar aprendizagens', robots: noIndex };

async function searchRecords(query: Query) {
  const result = await searchLearnings(query);
  const total = result.total ?? result.data.length;
  return { ...result, total, recordsTotal: total, data: result.data.map(item => ({ item, linkedUfs: null })) };
}

async function searchResults(filters: Query, mode: unknown) {
  const query = await searchQuery({ ...filters, record_scope: searchScope(filters, mode) });
  const drilldown = isRecordDrilldown(query);
  const individual = mode === 'registros' || drilldown || query.record_scope === 'documentary';
  const result = individual ? await searchRecords(query) : await searchGroupedLearnings(query);
  return { query, drilldown, individual, result };
}

export default async function Search({ searchParams }: { searchParams: SearchParams }) {
  const { exibir, ...filters } = await queryFrom(searchParams);
  const attempt = await captureInput(searchResults(filters, exibir));
  if (!attempt.result) {
    return <>
      <Heading title="Buscar aprendizagens" />
      <Notice title="Revise os filtros">{attempt.error}</Notice>
      <CatalogueScope path="/buscar" query={filters} />
      <section className="section"><Filters query={filters} /></section>
    </>;
  }
  const { query, drilldown, individual, result } = attempt.result;
  const fixed = { ...query, publication: result.publication };
  const displayQuery = exibir === 'registros' ? { ...fixed, exibir } : fixed;
  const [kinds, facetOptions, recovery] = await Promise.all([
    listKindOptions(result.publication), listFacetOptions(result.publication),
    result.total === 0 ? searchRecovery(displayQuery, result.publication) : null,
  ]);
  const scope = query.record_scope ?? 'learning';
  const availableKinds = kinds.filter(kind => scope === 'all' || isLearningKind(kind) === (scope === 'learning'));
  const resultLabel = individual ? 'registro' : 'grupo de resultados';
  const pluralLabel = individual ? 'registros' : 'grupos de resultados';
  const filterCount = activeScope(displayQuery, false).length;

  return <>
    <Heading title="Buscar aprendizagens" />
    <div className="two-column">
      <FilterPanel key={JSON.stringify(activeScope(displayQuery, false))} count={filterCount}>
        <Filters query={displayQuery} kinds={availableKinds} facetOptions={facetOptions} />
      </FilterPanel>
      <section aria-label="Resultados da busca" className={styles.results}>
        <CatalogueScope path="/buscar" query={displayQuery} includeCategory={false} options={facetOptions} />
        <nav className={styles.scopes} aria-label="Categoria de registros">
          {Object.entries(recordScopeLabels).map(([key, name]) => <Link key={key}
            href={url('/buscar', displayQuery, { record_scope: key, page: undefined, kind: key === scope ? query.kind : undefined })}
            aria-current={scope === key ? 'page' : undefined}>{name}</Link>)}
        </nav>
        <div className="result-summary">
          <div role="status" aria-atomic="true"><h2>{format(result.total)} {result.total === 1 ? resultLabel : pluralLabel}</h2></div>
          <div className={styles.actions}>
            <Link href={comparisonHref(fixed)}>Comparar este recorte</Link>
            <Link href={url('/analises', fixed, { page: 1 })}>Consultar gráficos da busca</Link>
            <Link href={url('/downloads', fixed)}>Baixar registros</Link>
          </div>
        </div>
        {!individual && result.recordsTotal > result.total && <p className={styles.context}>
          {format(result.recordsTotal)} registros encontrados. Ocorrências estaduais vinculadas ao mesmo código da BNCC aparecem juntas.
        </p>}
        <div className={styles.controls}>
          {!drilldown && scope !== 'documentary' && <nav className={styles.modes} aria-label="Agrupamento dos resultados">
            <Link href={url('/buscar', fixed, { page: 1 })} aria-current={!individual ? 'page' : undefined}>Agrupar por referência da BNCC</Link>
            <Link href={url('/buscar', fixed, { exibir: 'registros', page: 1 })} aria-current={individual ? 'page' : undefined}>Listar cada registro</Link>
          </nav>}
          <div><ShareButton publication={result.publication} /></div>
        </div>
        {result.data.length ? <div className="learning-list">{result.data.map(({ item, linkedUfs }) =>
          <LearningCard key={item.id} item={item} publication={result.publication} query={displayQuery}>
            {linkedUfs && item.code && <StateLinks linkedUfs={linkedUfs} nationalId={item.id} nationalCode={item.code} publication={result.publication} />}
          </LearningCard>
        )}</div> : <div className="empty">
          <h2>{result.total ? 'Esta página está vazia' : 'Nenhum resultado neste recorte'}</h2>
          {result.total ? <Link href={url('/buscar', displayQuery, { page: 1 })}>Voltar à primeira página</Link> : <>
            <p>Remova um dos filtros acima ou escolha outra categoria. A disponibilidade de registros depende dos documentos incluídos nesta edição.</p>
            {recovery && <Link href={url('/buscar', recovery.query)}>{recovery.label}</Link>}
          </>}
        </div>}
        {result.total > 0 && <Pagination path="/buscar" query={displayQuery} total={result.total} page={result.page} limit={result.limit} />}
        <Publication id={result.publication} />
      </section>
    </div>
  </>;
}
