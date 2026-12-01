import Link from 'next/link';
import { notFound } from 'next/navigation';
import { listCurricula, listSources, searchLearnings, coverage, listUfs } from '@/domain/service';
import { ufDetailQuery } from '@/domain/uf-detail-query';
import { UFS, type UF } from '@/shared/contracts';
import { Heading, Publication, Notice, Empty, LearningCard, DataTable, rows, string, format, queryFrom, url, type SearchParams, Badge } from '@/components/view';

export const dynamic='force-dynamic';

export default async function Uf({params,searchParams}:{params:Promise<{uf:string}>;searchParams:SearchParams}) {
 const {uf}=await params;
 if(!Object.hasOwn(UFS,uf))notFound();
 const name=UFS[uf as UF];
 const query=ufDetailQuery(await queryFrom(searchParams),uf);
 const curricula=await listCurricula(query);
 const fixed={...query,publication:curricula.publication};
 const [sources,items,cov,catalog]=await Promise.all([
  listSources(fixed),searchLearnings({...fixed,limit:5}),coverage(fixed),listUfs({publication:fixed.publication}),
 ]);
 const delivery=catalog.data.find(row=>row.uf===uf);
 const coverageRows=rows(cov.data);
 const coverageColumns=coverageRows.some(row=>'items_without_primary_source' in row)
  ? ['stage','item_count','items_without_primary_source','items_without_pdf_page','items_without_component']
  : ['stage','component','expected_parts_count','processed_parts_count','reconciled_parts_count','item_count','technical_verification','pending'];
 return <>
  <Link className="back-link" href={url('/',{publication:fixed.publication})}>← Catálogo nacional</Link>
  <Heading eyebrow={'Território / '+uf} title={name}><p>Consulte os registros curriculares e os documentos associados a esta UF.</p></Heading>
  <Publication id={fixed.publication}/>
  <div className="stats">
   <div className="stat"><strong>{format(items.total)}</strong><span>registros consultáveis</span></div>
   <div className="stat"><strong>{format(sources.total)}</strong><span>fontes inventariadas</span></div>
   <div className="stat"><strong>{format(delivery?.learning_item_count)}</strong><span>aprendizagens com evidência documental</span></div>
  </div>
  <section className="section">
   <div className="section-heading"><h2>Explorar registros</h2><Link href={url('/buscar',fixed)}>Ver todos os {format(items.total)} registros ↗</Link></div>
   {rows(items.data).length?<div className="learning-list">{rows(items.data).map(item=><LearningCard key={String(item.id)} item={item} publication={fixed.publication} query={fixed}/>)}</div>:<Empty publication={fixed.publication}/>}
  </section>
  <section className="section">
   <div className="section-heading"><h2>Referenciais e edições</h2><Link href={url('/fontes',fixed)}>Consultar fontes ↗</Link></div>
   {curricula.data.length?<div className="source-grid">{curricula.data.map(c=>
    <article className="source-card" key={c.id}>
     <Badge>{string(c.edition,'Edição não informada')}</Badge>
     <h3><Link href={url('/curriculos/'+encodeURIComponent(c.id),fixed)}>{c.title}</Link></h3>
     <p>{string(c.issuer)}</p><p>{string(c.stages)} · {format(c.item_count)} registros</p>
    </article>)}</div>:<Empty publication={fixed.publication}>Nenhum referencial disponível para esta UF na publicação selecionada.</Empty>}
  </section>
  <section className="section">
   <div className="section-heading"><h2>Cobertura documental</h2><Link href={url('/analises',fixed)}>Abrir análises ↗</Link></div>
   <DataTable data={coverageRows} caption={'Cobertura de '+name} columns={coverageColumns}/>
   <Notice title="Escopo da publicação">
    {delivery?.integral_ready?'A conferência integral desta UF foi concluída.':'A conferência integral desta UF está pendente. Pode haver lacunas nos registros e nos documentos catalogados.'}
   </Notice>
  </section>
 </>;
}
