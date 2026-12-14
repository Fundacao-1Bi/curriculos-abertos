import { isIndexableSection } from '@/domain/seo';
import { pageMetadata } from '@/shared/seo';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { coverage, listCurricula, listSources, searchLearnings } from '@/domain/service';
import { ufDetailQuery } from '@/domain/uf-detail-query';
import { UFS, type UF } from '@/shared/contracts';
import { comparisonHref } from '@/components/catalogue-scope';
import { LearningCard, Publication, format, label, queryFrom, url, type SearchParams } from '@/components/view';

export const dynamic = 'force-dynamic';

type UfPageProps = { params: Promise<{ uf: string }>; searchParams: SearchParams };

export async function generateMetadata({ params, searchParams }: UfPageProps) {
  const { uf } = await params;
  if (!Object.hasOwn(UFS, uf)) notFound();
  const name = UFS[uf as UF];
  return pageMetadata('/ufs/' + uf, `Currículos de ${name}`,
    `Consulte os referenciais curriculares de ${name}, com aprendizagens por etapa e links para as fontes oficiais.`,
    await isIndexableSection(await queryFrom(searchParams)));
}

export default async function Uf({ params, searchParams }: UfPageProps) {
  const { uf } = await params;
  if (!Object.hasOwn(UFS, uf)) notFound();
  const name = UFS[uf as UF];
  const query = ufDetailQuery(await queryFrom(searchParams), uf);
  const curricula = await listCurricula(query);
  const fixed = { ...query, publication: curricula.publication };
  const [sources, items, scope] = await Promise.all([
    listSources(fixed), searchLearnings({ ...fixed, limit: 3 }), coverage(fixed),
  ]);
  const hasCoverageIssue = scope.data.some(entry => Array.isArray(entry.critical_errors) && entry.critical_errors.length > 0);
  const missingPages = scope.data.some(entry => Number(entry.items_without_pdf_page) > 0);

  return <>
    <Link className="back-link" href={url('/', { publication: fixed.publication })}><span aria-hidden="true">← </span>Todos os estados</Link>
    <header className="page-heading">
      <h1>{name}</h1>
      <form className="catalogue-search" action="/buscar" role="search">
        <label htmlFor="uf-search">Código, palavra ou trecho do currículo</label>
        <input type="search" id="uf-search" name="q" />
        <input type="hidden" name="uf" value={uf} />
        <input type="hidden" name="publication" value={fixed.publication} />
        <button type="submit">Buscar</button>
      </form>
      <nav className="toolbar" aria-label="Buscar por etapa">
        {['EI', 'EF', 'EM'].map(stage =>
          <Link key={stage} href={url('/buscar', fixed, { stage })}>{label(stage)}</Link>
        )}
        <Link href={comparisonHref(fixed)}>Comparar currículos de {name}</Link>
      </nav>
    </header>

    <section className="detail-block" aria-labelledby="uf-registros">
      <div className="section-heading">
        <h2 id="uf-registros">Registros curriculares</h2>
        {items.data.length > 0 && <Link href={url('/buscar', fixed, { record_scope: 'all' })}>
          Consultar {format(items.total)} {items.total === 1 ? 'registro curricular' : 'registros curriculares'} ({name})
        </Link>}
      </div>
      {items.data.length ? <div className="learning-list">{items.data.map(item =>
        <LearningCard key={item.id} item={item} publication={fixed.publication} query={fixed} />
      )}</div> : <p>Ainda não há registros de {name} nesta edição do catálogo.</p>}
    </section>

    <section className="detail-block" aria-labelledby="uf-curriculos">
      <div className="section-heading">
        <h2 id="uf-curriculos">Currículos e referências</h2>
        {sources.data.length > 0 ? <Link href={url('/fontes', fixed)}>Consultar {format(sources.total)} {sources.total === 1 ? 'fonte' : 'fontes'} ({name})</Link>
          : <span>Nenhuma fonte nesta edição</span>}
      </div>
      {curricula.data.length ? <ul>{curricula.data.map(curriculum => {
        const description = [curriculum.issuer, curriculum.edition, ...curriculum.stages.map(label)].filter(Boolean).join(' · ');
        return <li key={curriculum.id}>
          <Link href={url('/curriculos/' + encodeURIComponent(curriculum.id), fixed)}>{curriculum.title}</Link>
          {description && <p className="muted">{description}</p>}
        </li>;
      })}</ul> : <p>Nenhum documento de {name} consta nesta edição.</p>}
      {hasCoverageIssue ? <p>Há lacunas conhecidas nos documentos desta edição.</p>
        : missingPages && <p>Parte dos registros ainda não indica a página do documento de origem.</p>}
      <p><Link href={url('/analises', fixed) + '#cobertura'}>Consultar a cobertura de {name}</Link></p>
    </section>
    <Publication id={fixed.publication} />
  </>;
}
