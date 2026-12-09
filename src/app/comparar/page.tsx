import { noIndex } from '@/shared/seo';
import Link from 'next/link';
import { compare, listPublications, listCurricula } from '@/domain/service';
import { comparisonColumnFilters } from '@/domain/comparison-filters';
import { UFS } from '@/shared/contracts';
import { Heading, Publication, LearningCard, Empty, row, rows, string, format, queryFrom, url, type SearchParams } from '@/components/view';
import { ShareButton, PrintButton, ExportButton } from '@/components/actions';
import { TextDiffPicker } from '@/components/diff';
import { CompareControls } from '@/components/compare-controls';
import { linkedLearnings } from '@/components/linked-learnings';

export const dynamic = 'force-dynamic';
export const metadata = { title: 'Comparar currículos', robots: noIndex };

export default async function Compare({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  const selected = [query.uf1, query.uf2, query.uf3].filter((uf): uf is string => typeof uf === 'string' && Object.hasOwn(UFS, uf));
  const ufs = [...new Set(selected)];
  const publications = await listPublications(query);
  const fixed = { ...query, publication: publications.publication };
  const curricula = await listCurricula({ publication: fixed.publication, limit: 100 });
  const curriculaMap: Record<string, string> = {};
  for (const i of [1, 2, 3]) {
    const uf = query['uf' + i];
    const curriculum = query['curriculum' + i];
    if (typeof uf === 'string' && typeof curriculum === 'string' && curriculum) curriculaMap[uf] = curriculum;
  }
  const result = ufs.length >= 2 ? await compare({ ...fixed, ufs, curricula: curriculaMap }) : null;
  const data = row(result?.data);
  const columns = rows(data.columns);
  const references = rows(data.shared_references);
  const national = await linkedLearnings(references.map(ref => String(ref.item_id)), fixed.publication);
  const comparisonViewKey = JSON.stringify([fixed.publication, ...['uf1', 'uf2', 'uf3', 'curriculum1', 'curriculum2', 'curriculum3', 'q', 'stage', 'component', 'year', 'limit'].map(key => query[key] ?? (key === 'limit' ? 10 : ''))]);
  const displayedItems = columns.flatMap(column => rows(column.items).map(item => ({
    id: String(item.id), uf: String(column.uf), code: item.code ? String(item.code) : null, text: String(item.text),
  })));

  return <>
    <Heading title="Comparar currículos"><p>Escolha duas ou três unidades federativas (UFs) para comparar os textos dos currículos.</p></Heading>
    <CompareControls key={comparisonViewKey} query={query} publication={fixed.publication}
      curricula={rows(curricula.data).map(c => ({ id: String(c.id), uf: String(c.uf), title: string(c.title), edition: c.edition ? String(c.edition) : null }))} />
    {selected.length !== ufs.length && <p role="alert" className="notice">Escolha UFs diferentes para comparar.</p>}
    {result && <>
      <div className="toolbar">
        <ShareButton publication={result.publication} /><PrintButton />
        <ExportButton query={{ ...fixed, view: 'comparison', ufs: ufs.join(','), curricula: curriculaMap }} format="json" />
      </div>
      <section className="section" aria-label="Resultados da comparação">
        <div className="compare-grid" style={{ '--cols': columns.length || 2 } as React.CSSProperties}>
          {columns.map(column => {
            const items = rows(column.items);
            const total = Number(column.total);
            const columnQuery = comparisonColumnFilters(fixed, result.publication, String(column.uf), curriculaMap);
            return <section className="compare-column" key={String(column.uf)}>
              <h2>{string(column.name)}</h2>
              <p className="column-summary">{format(total)} {total === 1 ? 'registro' : 'registros'}</p>
              {items.length ? items.map(item =>
                <LearningCard key={String(item.id)} item={item} publication={result.publication} query={columnQuery} />
              ) : <Empty publication={result.publication}>A busca não encontrou registros desta UF com os filtros selecionados.</Empty>}
              {total > items.length && <Link href={url('/buscar', { ...columnQuery, page: 1 })}>Consultar todos os registros de {string(column.uf)}</Link>}
            </section>;
          })}
        </div>
      </section>
      <section className="section"><h2>Referências da BNCC em comum</h2>
        {references.length ? <>
          <p>Os textos exibidos remetem às referências abaixo. O vínculo pode indicar uma citação, uma interpretação ou uma sugestão de correspondência.</p>
          {references.map(ref => {
            const id = String(ref.item_id);
            const item = national.get(id);
            return <details key={id}><summary>{item?.code || item?.text || id} · {string(ref.ufs)}</summary><div>
              {item?.code && <p>{item.text}</p>}
              <Link href={url('/panorama/' + encodeURIComponent(id), { publication: result.publication })}>Consultar vínculos por UF<span className="sr-only"> de {item?.code || item?.text || id}</span></Link>
            </div></details>;
          })}
        </> : <p className="muted">Os registros exibidos não têm referências da BNCC em comum no catálogo.</p>}
      </section>
      {displayedItems.length >= 2 && <section className="section"><h2>Diferenças de redação</h2>
        <TextDiffPicker key={comparisonViewKey} items={displayedItems} />
      </section>}
    </>}
    <Publication id={fixed.publication} />
  </>;
}
