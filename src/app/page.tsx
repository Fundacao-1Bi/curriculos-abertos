import { isIndexableEdition } from '@/domain/seo';
import { pageMetadata } from '@/shared/seo';
import Link from 'next/link';
import { listUfs } from '@/domain/service';
import { queryFrom, url, type SearchParams } from '@/components/view';
import styles from './catalogue.module.css';

export const dynamic = 'force-dynamic';

export async function generateMetadata({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  return pageMetadata('/', 'Currículos Abertos | BNCC e currículos estaduais',
    'Consulte a Base Nacional Comum Curricular (BNCC) e os currículos dos 26 estados e do Distrito Federal. Encontre habilidades por código, etapa ou disciplina.',
    await isIndexableEdition(query.publication));
}

const regions = {
  Norte: ['AC', 'AP', 'AM', 'PA', 'RO', 'RR', 'TO'],
  Nordeste: ['AL', 'BA', 'CE', 'MA', 'PB', 'PE', 'PI', 'RN', 'SE'],
  'Centro-Oeste': ['DF', 'GO', 'MT', 'MS'],
  Sudeste: ['ES', 'MG', 'RJ', 'SP'],
  Sul: ['PR', 'RS', 'SC'],
};

export default async function Home({ searchParams }: { searchParams: SearchParams }) {
  const { publication } = await queryFrom(searchParams);
  const result = await listUfs({ publication });
  const edition = { publication: result.publication };

  return <>
    <section className={styles.intro}>
      <div>
        <h1>Encontre uma aprendizagem</h1>
        <p>Consulte a BNCC e os currículos dos estados e do Distrito Federal.</p>
        <form className={styles.search} action="/buscar" role="search">
          <label className="sr-only" htmlFor="home-search">Código, trecho ou tema</label>
          <input id="home-search" name="q" type="search" placeholder="Código, trecho ou tema" />
          <input type="hidden" name="publication" value={result.publication} />
          <button type="submit">Buscar</button>
        </form>
      </div>
      <nav className={styles.stages} aria-labelledby="etapa">
        <h2 id="etapa">Consultar por etapa</h2>
        <ul>
          <li><Link href={url('/buscar', edition, { stage: 'EI' })}>Educação Infantil</Link></li>
          <li><Link href={url('/buscar', edition, { stage: 'EF' })}>Ensino Fundamental</Link></li>
          <li><Link href={url('/ensino-medio', edition)}>Ensino Médio</Link></li>
        </ul>
      </nav>
    </section>
    <section className={styles.directory} aria-labelledby="estados">
      <div className={styles.directoryHeading}>
        <h2 id="estados">Currículos por estado</h2>
        <Link href={url('/buscar', edition, { uf: 'BR' })}>Consultar a BNCC</Link>
      </div>
      <div className={styles.regions}>
        {Object.entries(regions).map(([region, codes]) => <section key={region}>
          <h3>{region}</h3>
          <ul>{result.data.filter(state => codes.includes(state.uf))
            .sort((a, b) => a.name.localeCompare(b.name, 'pt-BR'))
            .map(state => <li key={state.uf}>
              <Link href={url('/ufs/' + state.uf, edition)}>
                <span>{state.name}{state.item_count === 0 && <small>Sem registros nesta edição</small>}</span>
                <abbr aria-hidden="true">{state.uf}</abbr>
              </Link>
            </li>)}</ul>
        </section>)}
      </div>
    </section>
  </>;
}
