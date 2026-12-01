import Link from 'next/link';
import { listUfs } from '@/domain/service';
import { DELIVERY_STATUS_LABELS } from '@/domain/delivery-status';
import { format, Publication, Notice, queryFrom, url, type SearchParams } from '@/components/view';

export const dynamic='force-dynamic';

export default async function Home({searchParams}:{searchParams:SearchParams}) {
 const {publication}=await queryFrom(searchParams);
 const result=await listUfs({publication});
 const linkQuery={publication:result.publication};
 const ufs=result.data;
 const available=ufs.filter(uf=>uf.item_count>0).length;
 const verified=ufs.filter(uf=>uf.integral_ready).length;
 const records=ufs.reduce((sum,uf)=>sum+uf.item_count,0);
 const sources=ufs.reduce((sum,uf)=>sum+uf.source_count,0);
 return <>
  <section className="hero">
   <div>
    <h1>Os currículos<br/><em>das UFs.</em></h1>
    <p className="lead">Busque aprendizagens nos currículos estaduais e do Distrito Federal. Consulte a redação de cada registro, suas fontes e os vínculos com a BNCC.</p>
    <form className="hero-search" action="/buscar" role="search">
     <label className="sr-only" htmlFor="home-search">Código, trecho ou tema</label>
     <input id="home-search" name="q" placeholder="Busque um código, trecho ou tema" type="search"/>
     <input type="hidden" name="publication" value={result.publication}/>
     <button type="submit">Buscar <span aria-hidden="true">↗</span></button>
    </form>
    <p><Link href={url('/ensino-medio',linkQuery)}>Consultar o Ensino Médio →</Link></p>
   </div>
   <aside className="hero-aside"><span className="big-number">{format(available)}</span><p>de 27 UFs com registros disponíveis para consulta</p></aside>
  </section>
  <div className="stats">
   <div className="stat"><strong>{format(records)}</strong><span>registros estaduais e distritais</span></div>
   <div className="stat"><strong>{format(sources)}</strong><span>fontes catalogadas nas UFs</span></div>
  </div>
  <Publication id={result.publication}/>
  <section className="section" aria-labelledby="catalogo">
   <div className="section-heading"><h2 id="catalogo">Consultar por UF</h2><p>Escolha o estado ou o Distrito Federal para ver as aprendizagens e os documentos disponíveis.</p></div>
   <div className="uf-grid">{ufs.map(uf=>
    <Link className="uf-card" key={uf.uf} href={url('/ufs/'+uf.uf,linkQuery)}>
     <span className="uf">{uf.uf}</span><span aria-hidden="true" className="arrow">↗</span>
     <span className="uf-name">{uf.name}</span><span className="uf-count">{format(uf.item_count)} registros · {format(uf.source_count)} fontes</span>
     {uf.delivery_status==='blocked'&&<span className="uf-status">{DELIVERY_STATUS_LABELS.blocked}</span>}
    </Link>)}</div>
  </section>
  <section className="section"><Notice title="Cobertura dos documentos">
   As contagens incluem os registros presentes nesta publicação. Podem faltar componentes, anos ou páginas de origem. A conferência integral dos documentos foi concluída para {verified} de 27 UFs. <Link href={url('/analises',linkQuery)}>Consultar cobertura por recorte →</Link>
  </Notice></section>
  <section className="path-grid" aria-label="Outras formas de explorar">
   <article className="path-card"><h3>Comparar UFs</h3><p>Veja lado a lado as redações, contextos e referências à BNCC.</p><Link href={url('/comparar',linkQuery)}>Abrir o comparador ↗</Link></article>
   <article className="path-card"><h3>Consultar fontes</h3><p>Encontre os documentos, as edições e as condições de reutilização.</p><Link href={url('/fontes',linkQuery)}>Ver fontes ↗</Link></article>
   <article className="path-card"><h3>Usar os dados</h3><p>Consulte o catálogo por API, MCP ou download.</p><Link href={url('/desenvolvedores',linkQuery)}>Ver integrações ↗</Link></article>
  </section>
 </>;
}
