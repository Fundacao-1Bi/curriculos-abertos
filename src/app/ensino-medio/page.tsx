import { isIndexableEdition } from '@/domain/seo';
import { pageMetadata } from '@/shared/seo';
import Link from 'next/link';
import { listUfs } from '@/domain/service';
import { Publication, format, queryFrom, url, type SearchParams } from '@/components/view';

export const dynamic = 'force-dynamic';
export async function generateMetadata({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  return pageMetadata('/ensino-medio', 'Currículos do Ensino Médio',
    'Explore referências curriculares do Ensino Médio, áreas de conhecimento e fontes da Formação Geral Básica.',
    await isIndexableEdition(query.publication));
}

export default async function EnsinoMedio({ searchParams }: { searchParams: SearchParams }) {
  const { publication } = await queryFrom(searchParams);
  const result = await listUfs({ publication, stage: 'EM' });
  const query = { publication: result.publication, stage: 'EM' };
  const ufs = [...result.data].sort((a, b) => a.name.localeCompare(b.name, 'pt-BR'));
  const available = ufs.filter(uf => uf.item_count > 0).length;
  const total = ufs.reduce((sum, uf) => sum + uf.item_count, 0);

  return <>
    <Link className="back-link" href={url('/', { publication: result.publication })}>← Todas as etapas</Link>
    <header className="page-heading">
      <h1>Ensino Médio</h1>
      <form className="hero-search" action="/buscar" role="search">
        <label className="sr-only" htmlFor="em-search">Código, trecho ou tema no Ensino Médio</label>
        <input id="em-search" name="q" type="search" placeholder="Código, palavra ou trecho do currículo" />
        <input type="hidden" name="publication" value={result.publication} />
        <input type="hidden" name="stage" value="EM" />
        <button type="submit">Buscar no Ensino Médio</button>
      </form>
    </header>
    <section aria-labelledby="em-ufs">
      <div className="section-heading">
        <h2 id="em-ufs">Currículos por estado</h2>
        <p>{format(total)} {total === 1 ? 'registro' : 'registros'} em {available} das 27 unidades federativas.</p>
      </div>
      <div className="uf-grid">{ufs.map(uf =>
        <Link className="uf-card" key={uf.uf} href={url('/buscar', query, { uf: uf.uf })}>
          <span className="uf">{uf.uf}</span>
          <span className="uf-name">{uf.name}</span>
          <span className="uf-count">{uf.item_count > 0
            ? format(uf.item_count) + (uf.item_count === 1 ? ' registro' : ' registros')
            : 'Sem registros nesta edição'}</span>
          {uf.delivery_status === 'blocked' && <span className="uf-status">Há lacunas nos documentos</span>}
        </Link>
      )}</div>
    </section>
    <section className="section" aria-label="Fontes e comparação">
      <p className="muted">A cobertura de componentes e séries varia entre as UFs. O catálogo também pode incluir itinerários formativos.</p>
      <nav className="toolbar" aria-label="Consultar o Ensino Médio">
        <Link href={url('/fontes', query)}>Consultar fontes do Ensino Médio</Link>
        <Link href={url('/comparar', query)}>Comparar currículos do Ensino Médio</Link>
      </nav>
    </section>
    <Publication id={result.publication} />
  </>;
}
