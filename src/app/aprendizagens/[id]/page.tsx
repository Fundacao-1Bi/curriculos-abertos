import { cache } from 'react';
import { isIndexableEdition } from '@/domain/seo';
import { descriptionExcerpt, pageMetadata } from '@/shared/seo';
import Link from 'next/link';
import { hasPendingPrintedCode, hasPendingOcrCode, learningCodeLabel } from '@/shared/learning-code';
import { getLearning, listRelations, listSources } from '@/domain/service';
import { learningDetailQueries } from '@/domain/learning-detail-query';
import { UFS, type Learning, type Source } from '@/shared/contracts';
import {
  canonicalParam, found, learningTextOrigin, Heading, Publication, Pagination,
  EvidenceList, DataTable, rows, label, queryFrom, url, type SearchParams,
} from '@/components/view';
import { CopyButton, ShareButton } from '@/components/actions';
import { DocumentaryContext } from '@/components/documentary-context';
import { linkedLearnings } from '@/components/linked-learnings';

export const dynamic = 'force-dynamic';

type LearningPageProps = { params: Promise<{ id: string }>; searchParams: SearchParams };

const readLearning = cache((id: string, publication?: string) => found(getLearning(id, { publication })));

export async function generateMetadata({ params, searchParams }: LearningPageProps) {
  const id = canonicalParam((await params).id);
  const { publication, relation_page } = await queryFrom(searchParams);
  const [result, indexable] = await Promise.all([readLearning(id, publication), isIndexableEdition(publication)]);
  const item = result.data;
  const locality = item.uf === 'BR' ? 'BNCC' : UFS[item.uf];
  const position = item.positions[0];
  const subject = position?.component || position?.area;
  const title = [item.code || label(item.kind), subject || (position && label(position.stage)), locality]
    .filter(Boolean).join(' · ');
  return pageMetadata('/aprendizagens/' + encodeURIComponent(id), title,
    descriptionExcerpt(item.text) || `Consulte o registro curricular e sua fonte em ${locality}.`,
    indexable && (!relation_page || String(relation_page) === '1'));
}

export default async function LearningDetail({ params, searchParams }: LearningPageProps) {
  const id = canonicalParam((await params).id);
  const query = await queryFrom(searchParams);
  const result = await readLearning(id, query.publication);
  const item = result.data as Learning;
  const origin = learningTextOrigin(item);
  const pendingTranscription = item.publication_status === 'extracted_candidate'
    || item.extraction_status === 'pending_documentary_review'
    || item.technical_validation_status === 'source_locator_available_documentary_validation_pending';
  const detailQueries = learningDetailQueries(query, result.publication, id);
  const fixed = detailQueries.searchContext;
  const edition = { publication: result.publication };
  const [relations, sources] = await Promise.all([listRelations(detailQueries.relations), listSources(detailQueries.sources)]);
  const primarySource = item.source as Source | null;
  const documents = [...(primarySource ? [primarySource] : []), ...sources.data];
  const related = await linkedLearnings(relations.data.flatMap(r => r.members.map(m => m.item_id)).filter(other => other !== id), result.publication);
  const ageEvidence = [...new Map(item.positions.flatMap(p => p.age_evidence ?? []).map(e => [JSON.stringify(e), e])).values()];
  const positionColumns = ['stage', 'component', 'area', 'year_label', 'years', 'age_group', 'age_label', 'age_min_months', 'age_max_months', 'period']
    .filter(key => rows(item.positions).some(p => p[key] != null && p[key] !== '' && (!Array.isArray(p[key]) || p[key].length)));
  const area = item.uf === 'BR' ? 'BNCC' : UFS[item.uf];
  const kind = label(item.kind);
  const stages = [...new Set(item.positions.map(p => [label(p.stage), p.component || p.area].filter(Boolean).join(' · ')))];
  const pages = [...new Set(item.evidence.filter(e => e.source_id === item.source_id && e.page != null).map(e => e.page))];
  const page = pages.find((value): value is number => typeof value === 'number' && value > 0);
  const pdf = primarySource?.primary_document !== false && primarySource?.artifact_url && page
    ? `${primarySource.artifact_url.split('#')[0]}#page=${page}` : null;
  const reference = [
    area, origin, item.code, item.text, primarySource?.issuer, primarySource?.title, primarySource?.edition,
    pages.length ? 'PDF, p. ' + pages.join(', ') : null,
    primarySource?.artifact_url || primarySource?.official_url, 'Currículos Abertos, edição ' + result.publication, 'Registro ' + item.id,
  ].filter(Boolean).join(' — ');
  const recordPath = '/aprendizagens/' + encodeURIComponent(id);

  return <>
    <Link className="back-link" href={url('/buscar', fixed)}><span aria-hidden="true">← </span>Voltar à busca</Link>
    <Heading eyebrow={area} title={item.code || kind.charAt(0).toLocaleUpperCase('pt-BR') + kind.slice(1)}>
      {stages.length > 0 && <p>{stages.join(' / ')}</p>}
    </Heading>
    <section className="detail-block" aria-label="Texto da aprendizagem">
      {origin && <p className="muted">{origin}</p>}
      <p className="detail-text">{item.text}</p>
      {!item.code && <p className="muted">{learningCodeLabel(item)}.</p>}
      {item.code_origin === 'inferred' && <p className="muted">O código foi associado por inferência.</p>}
      {pendingTranscription && <p className="muted">A transcrição deste trecho aguarda conferência no documento.</p>}
      {(hasPendingPrintedCode(item) || hasPendingOcrCode(item)) && <a href="#fonte">Conferir o código na fonte</a>}
      {item.editorial_note && <details><summary>Nota sobre o texto</summary><div>{item.editorial_note}</div></details>}
      <div className="toolbar">
        {pdf && <a href={pdf} target="_blank" rel="noreferrer">
          Ver fonte na página {page}<span className="sr-only"> (abre em nova aba)</span> <span aria-hidden="true">↗</span>
        </a>}
        <CopyButton text={reference} /><ShareButton publication={result.publication} />
        {item.code && <CopyButton text={item.code}>Copiar código</CopyButton>}
        {item.uf === 'BR' && <Link href={url('/panorama/' + encodeURIComponent(id), edition)}>Consultar vínculos nos estados e no Distrito Federal</Link>}
      </div>
    </section>
    <section className="detail-block" id="fonte"><h2>Fonte do texto</h2>
      {item.evidence.length ? <EvidenceList evidence={item.evidence} sources={documents} publication={result.publication} />
        : <p>{primarySource?.title ?? 'Fonte não identificada.'} A localização deste trecho no documento ainda é desconhecida.</p>}
      <p><Link href={url('/curriculos/' + encodeURIComponent(item.curriculum_id), fixed)}>Consultar o currículo</Link></p>
    </section>
    <section className="detail-block"><h2>Etapa e organização curricular</h2>
      {positionColumns.length ? <DataTable data={item.positions} caption="Organização indicada no documento" columns={positionColumns} />
        : <p>A etapa e a posição deste trecho não estão identificadas no catálogo.</p>}
      {item.positions.length > 0 && !item.positions.some(p => p.year_label || p.years?.length || p.age_group || p.age_label || p.age_min_months != null) &&
        <p className="muted">Ano ou faixa etária não informado.</p>}
      {ageEvidence.length > 0 && <details><summary>Fonte da faixa etária</summary><div>
        <EvidenceList evidence={ageEvidence} sources={documents} publication={result.publication} />
      </div></details>}
    </section>
    <DocumentaryContext items={Array.isArray(item.documentary_context) ? item.documentary_context as Learning[] : []}
      hasMore={item.documentary_context_has_more === true} publication={result.publication} sources={documents} />
    <section className="detail-block"><h2>Relações curriculares</h2>
      {relations.data.length ? relations.data.map(relation => <article className="evidence" key={relation.id}>
        <h3>{label(relation.relation_type)}</h3>
        <p className="muted">{label(relation.origin)} · {label(relation.publication_status)} · {label(relation.pedagogical_review_status)}</p>
        <ul>{relation.members.filter(m => m.item_id !== id).map((member, index) => {
          const other = related.get(member.item_id);
          return <li key={index}><Link href={url('/aprendizagens/' + encodeURIComponent(member.item_id), edition)}>
            {other ? [other.uf === 'BR' ? 'BNCC' : other.uf, other.code, other.text].filter(Boolean).join(' · ') : member.item_id}
          </Link></li>;
        })}</ul>
      </article>) : <p className="muted">O catálogo não registra vínculos para este texto.</p>}
      {relations.data.length > 0 && <p><a href={url('/api/v1/correspondencias', detailQueries.relations)}>Dados dos vínculos em JSON</a></p>}
      {Number(relations.total) > 100 && <Pagination total={relations.total ?? 0} page={relations.page ?? 1} limit={relations.limit ?? 100}
        path={recordPath} query={{ ...fixed, relation_page: query.relation_page }} pageKey="relation_page" />}
    </section>
    <div className="toolbar"><Publication id={result.publication} />
      <Link href={url('/contribuir', { ...edition, record_url: url(recordPath, edition) })}>Sugerir uma correção</Link>
    </div>
  </>;
}
