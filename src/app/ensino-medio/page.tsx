import Link from 'next/link';
import { listUfs } from '@/domain/service';
import { Heading, Notice, Publication, format, number, queryFrom, rows, string, url, type SearchParams } from '@/components/view';

export const dynamic='force-dynamic';
export const metadata={title:'Ensino Médio'};

export default async function EnsinoMedio({searchParams}:{searchParams:SearchParams}){
 const incoming=await queryFrom(searchParams);
 const result=await listUfs({publication:incoming.publication,stage:'EM'});
 const query={publication:result.publication,stage:'EM'};
 const ufs=rows(result.data);
 const available=ufs.filter(uf=>number(uf.item_count)>0).length;
 return <>
  <Heading eyebrow="Consulta nacional por etapa" title="Ensino Médio">
   Pesquise por código ou trecho e escolha uma UF para consultar seus registros de Ensino Médio.
  </Heading>
  <Publication id={result.publication}/>
  <div className="stats">
   <div className="stat"><strong>{format(available)} / 27</strong><span>UFs com registros de Ensino Médio</span></div>
   <div className="stat"><strong>{format(ufs.reduce((sum,uf)=>sum+number(uf.item_count),0))}</strong><span>registros de Ensino Médio</span></div>
   <div className="stat"><strong>{format(ufs.reduce((sum,uf)=>sum+number(uf.source_count),0))}</strong><span>fontes catalogadas nesta etapa</span></div>
  </div>
  <form className="hero-search" action="/buscar" role="search">
   <label className="sr-only" htmlFor="em-search">Código, trecho ou tema no ensino médio</label>
   <input id="em-search" name="q" type="search" placeholder="Código, trecho ou tema"/>
   <input type="hidden" name="publication" value={result.publication}/>
   <input type="hidden" name="stage" value="EM"/>
   <button type="submit">Buscar no ensino médio</button>
  </form>
  <section className="section" aria-labelledby="em-ufs">
   <div className="section-heading"><h2 id="em-ufs">As 27 unidades federativas</h2><p>Selecione uma UF para ver os registros desta etapa.</p></div>
   <div className="uf-grid">{ufs.map(uf=><Link className="uf-card" key={string(uf.uf)} href={url('/buscar',query,{uf:uf.uf})}>
    <span className="uf">{string(uf.uf)}</span><span className="uf-name">{string(uf.name)}</span>
    <span className="uf-count">{format(uf.item_count)} registros · {format(uf.source_count)} fontes</span>
    <span className="uf-status">{uf.delivery_status==='blocked'?'Problemas críticos de cobertura registrados':number(uf.item_count)>0?'Consultar registros':'Sem registros nesta etapa'}</span>
   </Link>)}</div>
  </section>
  <Notice title="Cobertura do Ensino Médio">A cobertura de componentes e séries varia entre as UFs. Os registros podem incluir aprendizagens além da Formação Geral Básica.</Notice>
  <section className="path-grid" aria-label="Explorar ensino médio">
   <article className="path-card"><h3>Compare os referenciais.</h3><Link href={url('/comparar',query)}>Comparar UFs no ensino médio →</Link></article>
   <article className="path-card"><h3>Confira as fontes.</h3><Link href={url('/fontes',query)}>Consultar documentos de ensino médio →</Link></article>
   <article className="path-card"><h3>Explore a base completa.</h3><Link href={url('/',{publication:result.publication})}>Consultar todas as etapas →</Link></article>
  </section>
 </>;
}
