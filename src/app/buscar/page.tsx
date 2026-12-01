import Link from 'next/link';
import { listKindOptions } from '@/domain/filters';
import { searchLearnings } from '@/domain/service';
import {
  captureInput, Heading, Filters, LearningCard, Empty, Pagination, Publication,
  queryFrom, rows, format, type SearchParams, Notice, url,
} from '@/components/view';
import { ShareButton } from '@/components/actions';

export const dynamic = 'force-dynamic';
export const metadata = { title: 'Buscar aprendizagens' };

export default async function Search({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  const attempt = await captureInput(searchLearnings(query));
  if (!attempt.result) {
    return <>
      <Heading title="Buscar aprendizagens" />
      <Notice title="Revise os filtros">{attempt.error}</Notice>
      <section className="section"><Filters query={query} /></section>
    </>;
  }
  const result = attempt.result;
  const fixed = { ...query, publication: result.publication };
  const items = rows(result.data);
  const total = result.total ?? items.length;
  const kinds = await listKindOptions(result.publication);

  return <>
    <Heading title="Buscar aprendizagens" />
    <div className="two-column">
      <aside aria-label="Filtros da busca"><Filters query={fixed} kinds={kinds} /></aside>
      <section aria-label="Resultados da busca">
        <div className="result-summary">
          <h2>{format(total)} {total === 1 ? 'resultado' : 'resultados'}</h2>
          <Link href={url('/downloads', fixed)}>Baixar resultados</Link>
        </div>
        <div className="toolbar"><ShareButton publication={result.publication} /></div>
        {items.length ? <div className="learning-list">{items.map(item =>
          <LearningCard key={String(item.id)} item={item} publication={result.publication} query={fixed} />
        )}</div> : <Empty publication={result.publication}>
          Tente outro termo ou retire um filtro. Alguns documentos estão disponíveis apenas em parte no catálogo.
        </Empty>}
        {total > 0 && <Pagination path="/buscar" query={fixed} total={total} page={result.page ?? 1} limit={result.limit ?? 25} />}
        <Publication id={result.publication} />
      </section>
    </div>
  </>;
}
