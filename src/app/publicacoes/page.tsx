import { isIndexableEdition } from '@/domain/seo';
import { pageMetadata } from '@/shared/seo';
import Link from 'next/link';
import { listPublications } from '@/domain/service';
import { Heading, date, format, rows, queryFrom, url, type SearchParams } from '@/components/view';

export const dynamic = 'force-dynamic';
export async function generateMetadata({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  return pageMetadata('/publicacoes', 'Edições do catálogo',
    'Consulte as edições publicadas de Currículos Abertos e confira o histórico, as fontes e os registros de cada edição.',
    await isIndexableEdition(query.publication));
}

export default async function Publications({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  const result = await listPublications(query);

  return <>
    <Heading title="Edições do catálogo">
      <p>Cada edição reúne os dados disponíveis em uma data. Guarde o identificador da edição para citar uma consulta ou repetir uma análise.</p>
    </Heading>
    {rows(result.data).map(p => {
      const edition = { publication: String(p.id) };
      const changes = rows(p.changelog).map(change => change.description ?? change.reason).filter((value): value is string => typeof value === 'string' && value.length > 0);
      const editionDate = p.created_at instanceof Date
        ? p.created_at.toLocaleString('pt-BR', { timeZone: 'America/Sao_Paulo', dateStyle: 'short', timeStyle: 'medium' })
        : date(p.created_at);
      const editionContext = <span className="sr-only"> de {editionDate}</span>;
      return <article className="detail-block" key={edition.publication}>
        <h2 id={'edicao-' + edition.publication} tabIndex={-1}>Edição de {editionDate}</h2>
        <p>{query.publication === edition.publication && <strong>Edição selecionada · </strong>}{p.is_default ? 'Edição padrão · ' : ''}<code>{edition.publication}</code></p>
        <p>{format(p.item_count)} registros · {format(p.source_count)} fontes · {format(p.relation_count)} relações</p>
        <div className="toolbar">
          <Link className="button" href={url('/buscar', edition)}>Buscar nesta edição{editionContext}</Link>
          <Link href={url('/downloads', edition)}>Baixar dados da edição{editionContext}</Link>
          <Link href={url('/analises', edition)}>Consultar cobertura da edição{editionContext}</Link>
        </div>
        <details>
          <summary>Histórico e informações da edição{editionContext}</summary>
          {changes.length > 0 && <ul>{changes.map((description, i) => <li key={i}>{description}</li>)}</ul>}
          <dl className="metadata-grid">
            <div><dt>Esquema dos dados</dt><dd>{String(p.schema_version)}</dd></div>
            <div><dt>Versão da extração</dt><dd>{String(p.extraction_revision)}</dd></div>
            <div><dt>Versão dos vínculos</dt><dd>{String(p.mapping_revision)}</dd></div>
          </dl>
          <a href={url('/api/v1/publicacoes', edition)}>Consultar metadados das edições em JSON</a>
        </details>
      </article>;
    })}
    {!result.data.length && <p className="empty">Ainda não há edições disponíveis.</p>}
  </>;
}
