import Link from 'next/link';
import type { Learning, Source } from '../shared/contracts';
import { EvidenceList, Notice, url } from './view';

/** Displays only explicit documentary pointers returned for this publication. */
export function DocumentaryContext({items,hasMore,publication,sources}:{items:Learning[];hasMore:boolean;publication:string;sources:Source[]}) {
 if (!items.length) return null;
 return <section className="detail-block"><h2>Contexto documental associado</h2>
  <p className="muted">O vínculo consta no registro; consulte a evidência da fonte para conferi-lo. Ele não indica hierarquia nem revisão pedagógica humana.</p>
  {items.map(item=><article className="evidence" key={item.id}>
   {item.publication_status==='extracted_candidate'||item.extraction_status==='pending_documentary_review'||item.technical_validation_status==='pending_literal_and_documentary_verification'?<Notice title="Conferência documental pendente">O texto ou seu vínculo ainda precisa ser conferido na fonte.</Notice>:null}
   <p className="detail-text">{item.text}</p>
   {item.editorial_note?<Notice title="Anotação do projeto">{item.editorial_note}</Notice>:null}
   <Link href={url('/aprendizagens/'+encodeURIComponent(item.id),{publication})}>Abrir registro de contexto</Link>
   <EvidenceList evidence={item.evidence} sources={sources} publication={publication}/>
  </article>)}
  {hasMore?<p className="muted">São exibidos os primeiros 50 registros de contexto.</p>:null}
 </section>;
}
