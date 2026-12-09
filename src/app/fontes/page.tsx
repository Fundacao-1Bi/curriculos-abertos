import { isIndexableSection } from '@/domain/seo';
import { pageMetadata } from '@/shared/seo';
import Link from 'next/link';
import { SourceLinks, SourceProvenance } from '@/components/source-provenance';
import { date, Heading, label, Pagination, queryFrom, string, url, type SearchParams } from '@/components/view';
import { listSources } from '@/domain/service';
import { UFS } from '@/shared/contracts';
import { sourceFilterFormKey } from '@/shared/filter-form';

export const dynamic = 'force-dynamic';
export async function generateMetadata({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  return pageMetadata('/fontes', 'Fontes dos currículos',
    'Consulte os documentos oficiais que fundamentam o catálogo da BNCC e dos currículos estaduais, com órgão emissor e edição.',
    await isIndexableSection(query));
}

export default async function Sources({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  const result = await listSources(query);
  const { publication, data } = result;
  const fixed = { ...query, publication };

  return <>
    <Heading title="Fontes dos currículos">
      <p>Encontre o documento de origem de uma aprendizagem, consulte sua edição e confira as condições de uso.</p>
    </Heading>
    <form key={sourceFilterFormKey(query, publication)} className="toolbar" role="search">
      <input type="hidden" name="publication" value={publication}/>
      {query.edition && <input type="hidden" name="edition" value={query.edition}/>}
      <label>Estado ou referência nacional
        <select name="uf" defaultValue={query.uf ?? ''}>
          <option value="">Todos</option><option value="BR">BNCC</option>
          {Object.entries(UFS).map(([uf, name]) => <option key={uf} value={uf}>{name}</option>)}
        </select>
      </label>
      <label>Etapa
        <select name="stage" defaultValue={query.stage ?? ''}>
          <option value="">Todas</option>
          {['EI', 'EF', 'EM'].map(stage => <option key={stage} value={stage}>{label(stage)}</option>)}
        </select>
      </label>
      <label>Título ou órgão responsável<input type="search" name="q" defaultValue={query.q}/></label>
      <button type="submit">Buscar fontes</button>
      {(query.uf || query.q || query.stage || query.edition) && <Link href={url('/fontes', { publication })}>Limpar filtros</Link>}
    </form>
    {data.length ? <section className="source-grid" aria-label="Fontes encontradas">
      {data.map(source => {
        const excluded = source.publication_eligible === false || source.processing_scope === 'private_research_only';
        return <article className="source-card" key={source.id} id={source.id}>
          <div className="learning-meta">
            <span>{source.uf === 'BR' ? 'Referência nacional' : UFS[source.uf]}</span>
            {source.stages.map(stage => <span key={stage}>{label(stage)}</span>)}
          </div>
          <h2>{source.title}</h2>
          <p>{source.issuer}{source.edition ? ' · ' + source.edition : ''}</p>
          {source.primary_document === false && <p>O documento original deste registro ainda não foi identificado.</p>}
          {excluded && <p>Esta fonte está catalogada. Seus registros estão fora desta edição.</p>}
          <div className="source-links">
            <SourceLinks source={source}/>
            {!excluded && <Link href={url('/buscar', { publication, stage: query.stage, source_id: source.id })}>Consultar registros da fonte<span className="sr-only"> {source.title}</span></Link>}
          </div>
          <details className="source-provenance">
            <summary>Dados da fonte e condições de uso</summary>
            <dl className="metadata-grid">
              <div><dt>Edição</dt><dd>{string(source.edition, 'Não informada')}</dd></div>
              {source.document_date && <div><dt>Data do documento</dt><dd>{date(source.document_date)}</dd></div>}
              {source.homologation_date && <div><dt>Homologação</dt><dd>{date(source.homologation_date)}</dd></div>}
              <div><dt>Período de aplicação</dt><dd>{string(source.application_period, 'Não confirmado')}</dd></div>
              {source.collected_at && <div><dt>Data de consulta</dt><dd>{date(source.collected_at)}</dd></div>}
              {source.normative_parts?.length > 0 && <div><dt>Partes normativas</dt><dd>{string(source.normative_parts)}</dd></div>}
            </dl>
            <p>{string(source.redistribution, 'Consulte o órgão responsável pelas condições de uso deste documento.')}</p>
            <SourceProvenance source={source} publication={publication}/>
            {source.sha256 && <p className="checksum">SHA-256 <code>{source.sha256}</code></p>}
          </details>
        </article>;
      })}
    </section> : <p className="empty">Nenhuma fonte encontrada. <Link href={url('/fontes', { publication })}>Consultar todas as fontes</Link></p>}
    {result.page && result.limit && <Pagination path="/fontes" query={fixed} total={result.total ?? data.length} page={result.page} limit={result.limit}/>}
  </>;
}
