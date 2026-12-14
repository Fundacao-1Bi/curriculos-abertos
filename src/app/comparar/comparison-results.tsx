import Link from 'next/link';
import { ExportButton, ShareButton, PrintButton } from '@/components/actions';
import { TextDiffPicker } from '@/components/diff';
import { format, label, learningTextOrigin, url } from '@/components/view';
import type { compareAligned } from '@/domain/aligned-comparison';
import { comparisonSearchFilters } from '@/domain/comparison-filters';
import { linkedStateStatus } from '@/domain/service';
import { MAX_PAGE, UFS, type Learning, type Query, type Relation, type Source, type UF } from '@/shared/contracts';
import { MatrixRow } from './matrix-row';
import styles from './compare.module.css';

type Comparison = Awaited<ReturnType<typeof compareAligned>>;
type Reference = Comparison['rows'][number];
type ComparisonColumn = Comparison['columns'][number];
type ChartItem = { key: string; label: string; count: number; shared?: number };
type ScopeEntry = { label: string; value: string };

const cellStatuses: Record<Reference['cells'][number]['status'], {
  label: string;
  short: string;
  tone: string;
  explanation: string;
}> = {
  correspondencia_documentada: {
    label: 'Vínculo documentado', short: 'Documentado', tone: styles.documented,
    explanation: 'A relação está documentada na fonte.',
  },
  correspondencia_interpretativa: {
    label: 'Vínculo por interpretação', short: 'Interpretação', tone: styles.interpretation,
    explanation: 'A relação depende de interpretação editorial.',
  },
  candidata_pendente: {
    label: 'Vínculo sugerido', short: 'Sugestão', tone: styles.suggestion,
    explanation: 'A relação aguarda confirmação.',
  },
  nenhuma_correspondencia_localizada: {
    label: 'Sem vínculo localizado', short: 'Sem vínculo', tone: styles.noLink,
    explanation: 'O catálogo não localizou um vínculo nos documentos conferidos para este recorte.',
  },
  dados_insuficientes: {
    label: 'Dados insuficientes', short: 'Dados insuficientes', tone: styles.insufficient,
    explanation: 'A documentação deste recorte não permite avaliar se há um vínculo.',
  },
};

function comparisonUrl(query: Query, overrides: Query, anchor = 'matriz') {
  return url('/comparar', query, overrides) + '#' + anchor;
}

function joinedUfs(ufs: UF[]) {
  return new Intl.ListFormat('pt-BR', { type: 'conjunction' }).format(ufs);
}

function BarItems({ items, total, filter, query }: {
  items: ChartItem[];
  total: number;
  filter: 'presence' | 'group';
  query: Query;
}) {
  return <ul className={styles.barList}>
    {items.map(({ key, label: name, count, shared }) => <li key={key}>
      <Link href={comparisonUrl(query, { [filter]: query[filter] === key ? undefined : key, page: 1 })}
        aria-current={query[filter] === key ? 'true' : undefined} prefetch={false} className={styles.barLink}>
        <span>{name}</span>
        <strong>{format(count)}</strong>
        <span className={styles.barTrack} aria-hidden="true">
          <span style={{ width: (100 * (shared ?? count) / Math.max(1, total)) + '%' }} />
          {shared !== undefined && <span className={styles.otherGroups}
            style={{ width: (100 * (count - shared) / Math.max(1, total)) + '%' }} />}
        </span>
        {shared !== undefined && <small>{format(shared)} em todas · {format(count - shared)} nos demais casos</small>}
      </Link>
    </li>)}
  </ul>;
}

function ComparisonCharts({ comparison, query }: { comparison: Comparison; query: Query }) {
  const { summary, columns } = comparison;
  const ufs = columns.map(column => column.uf);
  const presence = summary.presence.map(entry => ({
    key: entry.key,
    label: entry.pending ? 'Sem vínculo identificado' : 'Vínculos em ' + joinedUfs(ufs.filter(uf => entry.ufs.includes(uf))),
    count: entry.count,
  }));
  const groups = summary.groups.toSorted((a, b) => b.count - a.count || a.label.localeCompare(b.label, 'pt-BR'));
  const shared = summary.presence.find(entry => !entry.pending && entry.ufs.length === ufs.length)?.count ?? 0;
  const breakdown = groups.length > 1 && !query.component;
  const groupLabel = query.stage === 'EI' ? 'campo de experiência' : query.stage ? 'componente ou área' : 'componente, área ou campo';

  return <section className={styles.overview} aria-labelledby="resumo">
    <div className={styles.overviewHead}>
      <div>
        <h2 id="resumo">Referências no recorte</h2>
        <p>{format(summary.total)} {summary.total === 1 ? 'referência BNCC analisada' : 'referências BNCC analisadas'}.{' '}
          {format(shared)} {shared === 1 ? 'com vínculo identificado' : 'com vínculos identificados'} em {joinedUfs(ufs)}.</p>
      </div>
      <div className="toolbar"><ShareButton publication={comparison.publication} /><PrintButton /></div>
    </div>
    {summary.total > 0 && <div className={styles.charts}>
      <figure className={styles.chart}>
        <h3>Vínculos identificados por UF</h3>
        <BarItems items={presence} total={summary.total} filter="presence" query={query} />
        <figcaption>Cada referência conta uma vez, pela combinação de UFs em que há vínculo documentado ou editorial. Selecione uma barra para filtrar a matriz.</figcaption>
      </figure>
      {breakdown && <figure className={styles.chart}>
        <h3>Referências por {groupLabel}</h3>
        <BarItems items={groups.slice(0, 6)} total={summary.total} filter="group" query={query} />
        {groups.length > 6 && <details open={groups.slice(6).some(group => group.key === query.group)}>
          <summary>Ver mais ({format(groups.length - 6)})</summary>
          <BarItems items={groups.slice(6)} total={summary.total} filter="group" query={query} />
        </details>}
        <figcaption>A parte escura da barra mostra vínculos em todas as UFs. A outra reúne as referências sem vínculo identificado em todas as UFs. O total do recorte é {format(summary.total)}.</figcaption>
      </figure>}
    </div>}
  </section>;
}

function DocumentScope({ columns, query, scope }: { columns: ComparisonColumn[]; query: Query; scope: ScopeEntry[] }) {
  return <section className={styles.activeScope} aria-label="Recorte aplicado">
    <div className={styles.scopeHeadline}>
      <strong>{columns.map(column => column.uf).join(' × ')}</strong>
      <div>{scope.length > 0 ? <ul className={styles.scopePills}>
        {scope.map(entry => <li key={entry.label}><span>{entry.label}</span> {entry.value}</li>)}
      </ul> : <span className="muted">Todas as etapas</span>}</div>
    </div>
    <details>
      <summary>Documentos e edições deste recorte</summary>
      <ul className={styles.scopeSources}>
        {columns.map(column => <li key={column.uf}>
          <strong>{UFS[column.uf]}</strong>
          {column.sources.length ? <ul>{column.sources.map(source => <li key={source.id}>
            <Link href={url('/fontes', { publication: query.publication, q: source.id, uf: column.uf })}>{source.title}</Link>
            <span className="muted"> · {source.edition || 'Edição não informada'}</span>
          </li>)}</ul> : <p className="muted">Nenhum registro deste recorte para listar as fontes.</p>}
        </li>)}
      </ul>
    </details>
  </section>;
}

function SourceReference({ item, source, publication }: { item: Learning; source: Source | null; publication: string }) {
  const pages = [...new Set(item.evidence.flatMap(entry =>
    entry.source_id === item.source_id && entry.page !== null && entry.page > 0 ? [entry.page] : []))].sort((a, b) => a - b);
  const artifact = documentLink(source?.artifact_url);
  const document = artifact ?? documentLink(source?.official_url);
  const primary = source?.primary_document !== false;
  const itemUrl = url('/aprendizagens/' + encodeURIComponent(item.id), { publication });

  return <div className={styles.recordSource}>
    {source && <p>{source.title}{source.edition && <span className="muted"> · {source.edition}</span>}</p>}
    <ul>
      {artifact && primary && pages.length > 0 ? pages.map(page => <li key={page}>
        <a href={artifact.split('#')[0] + '#page=' + page} target="_blank" rel="noreferrer">PDF, p. {page}<span className="sr-only"> (abre em nova aba)</span></a>
      </li>) : document && primary ? <li>
        <a href={document} target="_blank" rel="noreferrer">{artifact ? 'Abrir documento' : 'Abrir referência da fonte'}<span className="sr-only"> (abre em nova aba)</span></a>
      </li> : null}
      <li><Link prefetch={false} href={itemUrl + '#fonte'}>Ficha e evidências</Link></li>
    </ul>
  </div>;
}

function documentLink(href: string | null | undefined) {
  if (!href) return null;
  try {
    return ['http:', 'https:'].includes(new URL(href).protocol) ? href : null;
  } catch {
    return null;
  }
}

function LearningOccurrence({ item, source, publication, relations }: {
  item: Learning;
  source: Source | null;
  publication: string;
  relations?: Relation[];
}) {
  const origin = learningTextOrigin(item);
  const relationshipLabels = [...new Set(relations?.map(relation => [
    label(relation.relation_type), label(relation.origin), label(relation.pedagogical_review_status),
  ].join(' · ')))];

  return <article className={styles.occurrence}>
    <div className={styles.occurrenceMeta}>
      <strong>{item.code ?? 'Sem código'}</strong>
      {origin && <span>{origin}</span>}
    </div>
    <p className="official-text">{item.text}</p>
    {relationshipLabels.length > 0 && <ul className={styles.relations}>
      {relationshipLabels.map(text => <li key={text}>{text}</li>)}
    </ul>}
    <SourceReference item={item} source={source} publication={publication} />
  </article>;
}

function AlignedReferenceDetails({ reference, publication }: { reference: Reference; publication: string }) {
  const { national, cells } = reference;
  const diffCandidates = cells.flatMap(cell => cell.occurrences
    .filter(({ relations }) => linkedStateStatus(relations
      .filter(relation => relation.publication_status !== 'contested')
      .map(relation => relation.origin)) !== 'candidata_pendente')
    .map(({ item }) => ({ id: item.id, uf: cell.uf, code: item.code, text: item.text })));

  return <div className={styles.referenceDetail}>
    <div className={styles.nationalText}>
      <h3>Enunciado da BNCC{national.code && ' · ' + national.code}</h3>
      <p className="official-text">{national.text}</p>
      <Link prefetch={false} href={url('/panorama/' + encodeURIComponent(national.id), { publication })}>Ver vínculos nas 27 UFs</Link>
    </div>
    <div className={styles.detailColumns} style={{ '--comparison-columns': cells.length } as React.CSSProperties}>
      {cells.map(({ uf, status, occurrences }) => <section key={uf} className={styles.detailColumn}>
        <h4>{UFS[uf]}</h4>
        <p className={styles.statusDescription}>{cellStatuses[status].explanation}</p>
        {occurrences.map(({ item, source, relations }) =>
          <LearningOccurrence key={item.id} item={item} source={source} relations={relations} publication={publication} />)}
      </section>)}
    </div>
    {new Set(diffCandidates.map(item => item.uf)).size > 1 && <details className={styles.diff}>
      <summary>Comparar redações nesta referência</summary>
      <p className="muted">Os destaques mostram as diferenças de redação.</p>
      <TextDiffPicker items={diffCandidates} />
    </details>}
  </div>;
}

function ComparisonPages({ total, limit, page, query, pageKey, anchor, name }: {
  total: number;
  limit: number;
  page: number;
  query: Query;
  pageKey: 'page' | 'localPage';
  anchor: string;
  name: string;
}) {
  const pages = Math.ceil(total / limit);
  const next = page < Math.min(pages, MAX_PAGE);
  if (pages < 2 && page === 1) return null;

  return <nav aria-label={name} className="pagination">
    <span>Página {format(page)} de {format(Math.max(1, pages))}</span>
    <div>
      {page > 1 && <Link prefetch={false} rel="prev" href={comparisonUrl(query, { [pageKey]: page - 1 }, anchor)}>← Anterior</Link>}
      {next && <Link prefetch={false} rel="next" href={comparisonUrl(query, { [pageKey]: page + 1 }, anchor)}>Próxima →</Link>}
    </div>
  </nav>;
}

function ReferenceMatrix({ comparison, query }: { comparison: Comparison; query: Query }) {
  const { publication, columns, rows, page, limit, total, summary } = comparison;
  const presence = summary.presence.find(entry => entry.key === query.presence);
  const group = summary.groups.find(entry => entry.key === query.group);
  const filtered = Boolean(query.presence || query.group);
  const selectedPresence = presence?.pending ? 'Sem vínculo identificado'
    : presence ? 'Vínculos em ' + joinedUfs(columns.filter(column => presence.ufs.includes(column.uf)).map(column => column.uf)) : '';
  const usedStatuses = new Set(rows.flatMap(reference => reference.cells.map(cell => cell.status)));

  return <section aria-labelledby="matriz" className={styles.resultSection}>
    <div className={styles.matrixHeading}>
      <div>
        <h2 id="matriz">Matriz por referência BNCC</h2>
        <p role="status">{format(total)} {total === 1 ? 'referência' : 'referências'}{selectedPresence && ' · ' + selectedPresence}{group && ' · ' + group.label}</p>
      </div>
      {filtered && <Link href={comparisonUrl(query, { presence: undefined, group: undefined, page: 1 })} prefetch={false}>Limpar filtros dos gráficos</Link>}
    </div>
    {rows.length > 0 ? <>
      <p className="muted">Abra um código para ler o enunciado, as redações estaduais e suas fontes.</p>
      <div className={styles.matrixFrame}>
        <table className={styles.matrix}>
          <caption className="sr-only">Situação de cada referência da BNCC nas UFs selecionadas</caption>
          <thead><tr><th scope="col">BNCC</th>{columns.map(({ uf }) =>
            <th scope="col" key={uf}><abbr title={UFS[uf]}>{uf}</abbr></th>)}</tr></thead>
          <tbody>{rows.map(reference => <MatrixRow key={columns.map(column => column.uf).join(',') + ':' + reference.national.id} code={reference.national.code}
            title={reference.national.text} columnCount={columns.length + 1}
            cells={reference.cells.map(({ uf, status, occurrences }) => <td key={uf}>
              <span className={styles.status + ' ' + cellStatuses[status].tone} aria-hidden="true">{cellStatuses[status].short}</span>
              <span className="sr-only">{cellStatuses[status].label}</span>
              {occurrences.length > 0 && <small>{occurrences.length} {occurrences.length === 1 ? 'texto' : 'textos'}</small>}
            </td>)}>
            <AlignedReferenceDetails reference={reference} publication={publication} />
          </MatrixRow>)}</tbody>
        </table>
      </div>
      <ul className={styles.legend} aria-label="Legenda dos vínculos">
        {Object.entries(cellStatuses).filter(([status]) => usedStatuses.has(status as Reference['cells'][number]['status']))
          .map(([status, mark]) => <li key={status}>
            <span className={styles.swatch + ' ' + mark.tone} aria-hidden="true" />{mark.label}
          </li>)}
      </ul>
      <p className={styles.methodNote}>Um vínculo pode ser uma referência, um desdobramento ou outro tipo de relação. Uma célula sem vínculo localizado descreve a busca no catálogo e pode mudar com a documentação da edição.</p>
    </> : <div className="empty">
      <h3>{filtered ? 'Nenhuma referência com esses filtros' : 'Nenhuma referência neste recorte'}</h3>
      <p>{filtered ? 'Retire um filtro dos gráficos para voltar às referências do recorte.' : 'Experimente outro componente, ano ou código, ou consulte as aprendizagens locais quando disponíveis.'}</p>
      {total > 0 && <Link href={comparisonUrl(query, { page: 1 })}>Ir para a primeira página</Link>}
    </div>}
    <ComparisonPages total={total} limit={limit} page={page} query={query}
      pageKey="page" anchor="matriz" name="Páginas da matriz" />
  </section>;
}

function LocalLearnings({ comparison, query }: { comparison: Comparison; query: Query }) {
  const { columns, publication, localPage, localLimit } = comparison;
  const total = Math.max(0, ...columns.map(column => column.local.total));
  if (total === 0) return null;

  return <section className={styles.resultSection} aria-labelledby="locais">
    <h2 id="locais">Aprendizagens locais sem vínculo BNCC registrado</h2>
    <p>Registros do mesmo recorte documental. Os filtros dos gráficos se aplicam à matriz BNCC.</p>
    <div className={styles.detailColumns} style={{ '--comparison-columns': columns.length } as React.CSSProperties}>
      {columns.map(({ uf, local }) => <div className={styles.detailColumn} key={uf}>
        <h3>{UFS[uf]} <span>· {format(local.total)}</span></h3>
        {local.items.length ? local.items.map(({ item, source }) =>
          <LearningOccurrence key={item.id} item={item} source={source} publication={publication} />)
          : <p className="muted">{local.total ? 'Sem registros nesta página.' : 'Sem registros locais sem vínculo neste recorte.'}</p>}
      </div>)}
    </div>
    <ComparisonPages total={total} limit={localLimit} page={localPage} query={query}
      pageKey="localPage" anchor="locais" name="Páginas das aprendizagens locais" />
  </section>;
}

export function ComparisonResults({ comparison, query, scope, curricula, editions }: {
  comparison: Comparison;
  query: Query;
  scope: ScopeEntry[];
  curricula: Partial<Record<UF, string>>;
  editions: Partial<Record<UF, string>>;
}) {
  const exportQuery: Query = { ...comparisonSearchFilters(query), record_scope: 'learning', view: 'comparison',
    ufs: comparison.columns.map(column => column.uf).join(','), curricula, editions };
  return <div aria-label="Resultados da comparação" role="region" className={styles.results}>
    <DocumentScope columns={comparison.columns} query={query} scope={scope} />
    <ComparisonCharts comparison={comparison} query={query} />
    <ReferenceMatrix comparison={comparison} query={query} />
    <LocalLearnings comparison={comparison} query={query} />
    <details className={styles.download}>
      <summary>Exportar dados por UF</summary>
      <p className="muted">O arquivo contém os registros por UF. A busca por código ou tema é aplicada ao texto local.</p>
      <ExportButton query={exportQuery} format="json" label="Baixar registros por UF (JSON)" />
    </details>
  </div>;
}
