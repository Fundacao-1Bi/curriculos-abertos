import Link from 'next/link';
import type { Learning, Source } from '../shared/contracts';
import { EvidenceList, url } from './view';

export function DocumentaryContext({ items, hasMore, publication, sources }: { items: Learning[]; hasMore: boolean; publication: string; sources: Source[] }) {
  if (!items.length) return null;
  return <section className="detail-block"><h2>Contexto no documento</h2>
    {items.map(item => <article className="evidence" key={item.id}>
      <p>{item.text}</p>
      {(item.publication_status === 'extracted_candidate' || item.extraction_status === 'pending_documentary_review'
        || item.technical_validation_status === 'pending_literal_and_documentary_verification') &&
        <p className="muted">O texto ou seu vínculo com esta aprendizagem aguarda conferência na fonte.</p>}
      {item.editorial_note && <details><summary>Nota sobre o trecho</summary><div>{item.editorial_note}</div></details>}
      <Link href={url('/aprendizagens/' + encodeURIComponent(item.id), { publication })}>Ler a ficha deste trecho</Link>
      <details><summary>Fonte do trecho</summary><div>
        <EvidenceList evidence={item.evidence} sources={sources} publication={publication} />
      </div></details>
    </article>)}
    {hasMore && <p className="muted">Mostrando os primeiros 50 trechos.</p>}
  </section>;
}
