import Link from 'next/link';
import { date, format, row, string, url, type Row } from '@/components/view';

function publicUrl(value: unknown): string | null {
  if (typeof value !== 'string') return null;
  try { return ['http:', 'https:'].includes(new URL(value).protocol) ? value : null; } catch { return null; }
}

export function SourceLinks({ source }: { source: Row }) {
  const links: [string, unknown][] = [
    ['Abrir arquivo', source.artifact_url],
    ['Consultar referência', source.official_url],
    ['Consultar catálogo de origem', source.catalogPage ?? source.catalog_page],
    ['Consultar fonte indicada', source.originalSource ?? source.original_source],
    ['Abrir cópia consultada', source.effective_url],
  ];
  const seen = new Set<string>();
  return <>{links.map(([title, value]) => {
    const href = publicUrl(value);
    if (!href || seen.has(href)) return null;
    seen.add(href);
    return <a key={href} href={href} target="_blank" rel="noreferrer">{title}<span className="sr-only">{typeof source.title === 'string' && ' — ' + source.title}</span> (nova aba)</a>;
  })}</>;
}

export function SourceProvenance({ source, publication }: { source: Row; publication: string }) {
  const edition = row(source.edition_vigencycheck ?? source.edition_vigency_check);
  const pages = source.document_pages ?? source.page_count ?? source.pdf_pages;
  const pendingEdition = source.current_normative_application_confirmed === false || String(edition.status ?? '').startsWith('pending');
  const pendingProvenance = source.provenance_status === 'pending_primary_distribution_chain';
  const relationship = row(source.source_relationship);
  const alternative = source.include_in_corpus === false &&
    ['alternative_binary_same_page_content', 'mirror_distribution_same_artifact'].includes(String(relationship.type));
  return <>
    <dl className="metadata-grid">
      {source.author ? <div><dt>Autoria</dt><dd>{string(source.author)}</dd></div> : null}
      {source.catalog_publisher ? <div><dt>Catálogo de origem</dt><dd>{string(source.catalog_publisher)}</dd></div> : null}
      {typeof pages === 'number' && <div><dt>Páginas</dt><dd>{format(pages)}</dd></div>}
      {typeof source.bytes === 'number' && <div><dt>Tamanho do arquivo</dt><dd>{format(source.bytes)} bytes</dd></div>}
      {source.capturedate && source.capturedate !== source.collected_at ? <div><dt>Data de acesso ao arquivo</dt><dd>{date(source.capturedate)}</dd></div> : null}
    </dl>
    {pendingEdition && <p>A vigência desta edição ainda não foi confirmada.</p>}
    {pendingProvenance && <p>Ainda não há confirmação de que o órgão emissor distribuiu esta cópia.</p>}
    {alternative && <p>Esta cópia apresenta o mesmo conteúdo de outra fonte do catálogo.
      {typeof relationship.related_source_id === 'string' && <> <Link href={url('/buscar', { publication, source_id: relationship.related_source_id })}>Consultar registros da fonte correspondente</Link></>}
    </p>}
  </>;
}
