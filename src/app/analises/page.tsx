import Link from 'next/link';
import { analyses, coverage, searchLearnings } from '@/domain/service';
import { ExportButton, PrintButton, ShareButton } from '@/components/actions';
import {
  DataTable, Distribution, Filters, LearningCard, Pagination, Publication,
  format, label, queryFrom, url, type SearchParams,
} from '@/components/view';

export const dynamic = 'force-dynamic';
export const metadata = { title: 'Dados do catálogo' };

const correspondenceLabels: Record<string, string> = {
  correspondencia_documentada: 'Vínculo documentado',
  correspondencia_interpretativa: 'Vínculo por interpretação',
  candidata_pendente: 'Vínculo sugerido',
  nenhuma_correspondencia_localizada: 'Sem vínculo localizado nos documentos conferidos',
  dados_insuficientes: 'Documentação insuficiente',
};

export default async function Analyses({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  const result = await analyses({ ...query, limit: query.limit ?? 5 });
  const fixed = { ...query, publication: result.publication };
  const scope = { uf: query.uf, stage: query.stage, component: query.component, publication: result.publication };
  const [coverageResult, sample] = await Promise.all([
    coverage(scope),
    query.q ? searchLearnings({ ...fixed, page: 1, limit: 3 }) : null,
  ]);
  const data = result.data;
  const matrix = data.matrix;
  const columns = ['uf', 'stage', 'component', 'item_count'];
  const coverageFields = ['items_without_primary_source', 'items_without_pdf_page', 'items_without_component', 'items_without_year'];
  columns.push(...coverageFields.filter(key => coverageResult.data.some(entry => key in entry)));
  const searchHref = url('/buscar', fixed, { page: 1 });
  const distributions = [
    ['Etapa de ensino', data.by_stage], ['Componente ou campo de experiência', data.by_component],
    ['Ano ou bloco de anos', data.by_year], ['Estado ou Distrito Federal', data.by_uf],
  ] as const;
  const linkDistributions = [
    ['Tipo de vínculo', data.by_relation_type], ['Origem', data.by_origin], ['Revisão pedagógica', data.by_review],
  ] as const;

  return <>
    <header className="page-heading">
      <h1>Dados do catálogo</h1>
      <p className="lead">Consulte a distribuição dos registros curriculares e os vínculos com a BNCC.</p>
    </header>
    <Filters action="/analises" query={fixed} compact />
    <section className="section" aria-labelledby="distribuicao">
      <div className="section-heading">
        <h2 id="distribuicao">{format(data.unique_items)} {data.unique_items === 1 ? 'registro encontrado' : 'registros encontrados'}</h2>
        <Link href={searchHref}>Consultar os registros</Link>
      </div>
      <p>Um registro pode aparecer em mais de um ano, componente ou etapa.</p>
      {distributions.map(([title, entries]) => <details key={title} open={title === 'Etapa de ensino'}>
        <summary>{title}</summary>
        <Distribution data={entries.map(entry => ({ label: entry.value ?? 'Sem informação', count: entry.count }))} title={title} />
      </details>)}
      {sample && sample.data.length > 0 && <details>
        <summary>Textos que correspondem à busca</summary>
        <div className="learning-list">{sample.data.map(item =>
          <LearningCard key={item.id} item={item} publication={result.publication} query={fixed} />
        )}</div>
      </details>}
    </section>

    <section className="section" aria-labelledby="bncc">
      <div className="section-heading">
        <h2 id="bncc">A BNCC nos currículos</h2>
        <p>Selecione uma aprendizagem para ler os textos estaduais e consultar suas fontes.</p>
      </div>
      {matrix.scope.mode === 'local_reference_projection' &&
        <p className="muted">A lista reúne aprendizagens da BNCC que têm vínculo com os registros locais selecionados.</p>}
      {matrix.rows.length > 0 ? <>
        {matrix.rows.map(({ national_item: item, ufs }) => {
          const statesByStatus = new Map<string, string[]>();
          for (const state of ufs) {
            const group = statesByStatus.get(state.status) ?? [];
            group.push(state.uf);
            statesByStatus.set(state.status, group);
          }
          return <article className="detail-block" key={item.id}>
            <h3><Link href={url('/panorama/' + encodeURIComponent(item.id), fixed)}>{item.code || item.text}</Link></h3>
            {item.code && <p className="official-text">{item.text}</p>}
            <dl className="metadata-grid">{Array.from(statesByStatus, ([status, states]) =>
              <div key={status}><dt>{correspondenceLabels[status] ?? label(status)}</dt>
                <dd>{states.length === 27 ? 'Todas as 27 unidades federativas' : states.join(', ')}</dd>
              </div>
            )}</dl>
          </article>;
        })}
        <Pagination total={matrix.total} page={matrix.page} limit={matrix.limit} path="/analises" query={fixed} />
      </> : <p>Nenhuma aprendizagem da BNCC foi encontrada para estes filtros. <Link href={searchHref}>Consultar os registros do catálogo</Link></p>}
      <details>
        <summary>Tipos e origens dos vínculos</summary>
        <p>{format(data.relations)} {data.relations === 1 ? 'vínculo identificado' : 'vínculos identificados'} nos registros selecionados.</p>
        {data.relations > 0 && <div className="analysis-grid">{linkDistributions.map(([title, entries]) => <div key={title}>
          <h3>{title}</h3><Distribution data={entries} title={title} />
        </div>)}</div>}
        <nav className="toolbar" aria-label="Buscar por tipo de vínculo">
          {['ampliacao', 'contextualizacao', 'desdobramento'].map(type =>
            <Link key={type} href={url('/buscar', fixed, { relation_type: type, page: 1 })}>{label(type)}</Link>
          )}
        </nav>
      </details>
    </section>

    <section className="section" aria-labelledby="cobertura">
      <div className="section-heading">
        <h2 id="cobertura">Cobertura dos documentos</h2>
        <Link href={url('/fontes', { publication: result.publication, uf: query.uf, stage: query.stage })}>Consultar fontes</Link>
      </div>
      <p>Os documentos disponíveis variam por estado, etapa e componente. A tabela considera apenas esses três filtros.</p>
      {coverageResult.data.length ? <details>
        <summary>Ver cobertura por estado e etapa</summary>
        <DataTable data={coverageResult.data} caption="Registros incluídos na edição" columns={columns} />
      </details> : <p className="muted">A edição não detalha a cobertura para esta seleção.</p>}
    </section>
    <div className="toolbar">
      <ShareButton publication={result.publication} /><PrintButton /><ExportButton query={{ ...fixed, view: 'analyses' }} format="json" />
    </div>
    <Publication id={result.publication} />
  </>;
}
