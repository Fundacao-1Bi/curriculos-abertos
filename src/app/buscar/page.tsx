import { noIndex } from '@/shared/seo';
import Link from 'next/link';
import { listKindOptions } from '@/domain/filters';
import { searchLearnings } from '@/domain/service';
import { searchGroupedLearnings } from '@/domain/grouped-search';
import {
  captureInput, Heading, Filters, LearningCard, Empty, Pagination, Publication,
  queryFrom, format, type SearchParams, Notice, url,
} from '@/components/view';
import { ShareButton } from '@/components/actions';
import type { Query } from '@/shared/contracts';
import { isRecordDrilldown, searchQuery } from './search-query';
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
  const query = await searchQuery(filters);
  const drilldown = isRecordDrilldown(query);
  const individual = mode === 'registros' || drilldown;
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
      <section className="section"><Filters query={filters} /></section>
    </>;
  }
  const { query, drilldown, individual, result } = attempt.result;
  const fixed = { ...query, publication: result.publication };
  const displayQuery = exibir === 'registros' ? { ...fixed, exibir } : fixed;
  const kinds = await listKindOptions(result.publication);

  return <>
    <Heading title="Buscar aprendizagens" />
    <div className="two-column">
      <aside aria-label="Filtros da busca"><Filters query={displayQuery} kinds={kinds} /></aside>
      <section aria-label="Resultados da busca">
        <div className="result-summary">
          <h2>{format(result.total)} {result.total === 1 ? 'resultado' : 'resultados'}</h2>
          <div className={styles.actions}>
            <Link href={url('/analises', fixed, { page: 1 })}>Consultar gráficos da busca</Link>
            <Link href={url('/downloads', fixed)}>Baixar registros</Link>
          </div>
        </div>
        {!individual && result.recordsTotal > result.total && <p className={styles.context}>
          {format(result.recordsTotal)} registros encontrados. Ocorrências estaduais vinculadas ao mesmo código da BNCC aparecem juntas.
        </p>}
        <div className={styles.controls}>
          {!drilldown && <nav className={styles.modes} aria-label="Agrupamento dos resultados">
            <Link href={url('/buscar', fixed, { page: 1 })} aria-current={!individual ? 'page' : undefined}>Agrupar por referência da BNCC</Link>
            <Link href={url('/buscar', fixed, { exibir: 'registros', page: 1 })} aria-current={individual ? 'page' : undefined}>Listar cada registro</Link>
          </nav>}
          <div><ShareButton publication={result.publication} /></div>
        </div>
        {result.data.length ? <div className="learning-list">{result.data.map(({ item, linkedUfs }) =>
          <LearningCard key={item.id} item={item} publication={result.publication} query={displayQuery}>
            {linkedUfs && item.code && <StateLinks linkedUfs={linkedUfs} nationalId={item.id} nationalCode={item.code} publication={result.publication} />}
          </LearningCard>
        )}</div> : <Empty publication={result.publication}>
          Tente outro termo ou retire um filtro. Alguns documentos estão disponíveis apenas em parte no catálogo.
        </Empty>}
        {result.total > 0 && <Pagination path="/buscar" query={displayQuery} total={result.total} page={result.page} limit={result.limit} />}
        <Publication id={result.publication} />
      </section>
    </div>
  </>;
}
