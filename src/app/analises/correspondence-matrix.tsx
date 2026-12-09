import Link from 'next/link';
import type { analyses } from '@/domain/service';
import type { LinkedState } from '@/domain/state-versions';
import type { Query } from '@/shared/contracts';
import { stateVersionCategory, stateVersionLabels } from '@/shared/state-version-display';
import { label, url } from '@/components/view';
import styles from './charts.module.css';

type MatrixRows = Awaited<ReturnType<typeof analyses>>['data']['matrix']['rows'];
type Mark = { symbol: string; tone: string; name: string };
const correspondenceMarks: Record<string, Mark> = {
  correspondencia_documentada: { symbol: 'D', tone: styles.documented, name: 'Vínculo documentado' },
  correspondencia_interpretativa: { symbol: 'I', tone: styles.interpreted, name: 'Vínculo por interpretação' },
  candidata_pendente: { symbol: 'S', tone: styles.suggested, name: 'Vínculo sugerido' },
  nenhuma_correspondencia_localizada: { symbol: '–', tone: styles.noMatch, name: 'Sem vínculo localizado nos documentos conferidos' },
  dados_insuficientes: { symbol: '?', tone: styles.insufficient, name: 'Documentação insuficiente' },
};

const versionMarks: Record<ReturnType<typeof stateVersionCategory>, Mark> = {
  base: {symbol: 'B', tone: styles.documented, name: stateVersionLabels.base},
  variant: {symbol: 'A', tone: styles.adapted, name: stateVersionLabels.variant},
  both: {symbol: 'B+A', tone: styles.both, name: stateVersionLabels.both},
  related: {symbol: 'V', tone: styles.interpreted, name: stateVersionLabels.related},
  absent: {symbol: '–', tone: styles.insufficient, name: stateVersionLabels.absent},
};

export function CorrespondenceMatrix({ rows, query, versions }: {
  rows: MatrixRows; query: Query; versions?: Map<string, LinkedState[]>;
}) {
  const marks = versions ? versionMarks : correspondenceMarks;
  const caption = versions ? 'Base e adaptações estaduais por aprendizagem nesta edição' : 'Tipo de vínculo por aprendizagem e UF nos filtros selecionados';
  const destination = versions ? {publication: query.publication} : query;
  const table = rows.map(({national_item: item, ufs}) => {
    const byUf = new Map(versions?.get(item.id)?.map(state => [state.uf, state] as const));
    const states = ufs.map(state => {
      const entry = byUf.get(state.uf as LinkedState['uf']);
      const mark = versions ? versionMarks[stateVersionCategory(entry)] : correspondenceMarks[state.status];
      return {
        uf: state.uf, name: state.name, mark,
        description: mark?.name ?? label(state.status),
        variants: entry?.variants ?? [],
        hasVersionEntry: Boolean(entry),
      };
    });
    const panorama = url('/panorama/' + encodeURIComponent(item.id), destination);
    return {item, states, panorama};
  });

  return <>
    <ul className={styles.legend} role="list" aria-label="Legenda da comparação">
      {Object.entries(marks).map(([key, mark]) => <li key={key}>
        <span aria-hidden="true" className={mark.tone}>{mark.symbol}</span>{mark.name}
      </li>)}
    </ul>
    <details>
      <summary>Lista por aprendizagem, com os enunciados e os estados por extenso</summary>
      {table.map(({item, states, panorama}) => {
        const groups = Map.groupBy(states, state => state.description);
        return <article className="detail-block" key={item.id}>
          <h3><Link prefetch={false} href={panorama}>{item.code || item.text}</Link></h3>
          {item.code && <p className="official-text">{item.text}</p>}
          <dl className="metadata-grid">{Array.from(groups, ([description, group]) =>
            <div key={description}><dt>{description} ({group.length})</dt>
              <dd>{group.map((state, index) => <span key={state.uf}>
                {index > 0 && ', '}{state.hasVersionEntry
                  ? <Link prefetch={false} href={panorama + '#uf-' + state.uf}>{state.name}<span className="sr-only"> · {item.code || item.text} · {description}</span></Link>
                  : state.name}
              </span>)}</dd>
            </div>
          )}</dl>
          {states.some(state => state.variants.length > 0) && <ul className={styles.variantList}>
            {states.filter(state => state.variants.length > 0).map(({uf, name, variants}) =>
              <li key={uf}><strong>{name}</strong>{' · '}
                {variants.map((record, index) => <span key={record.id}>
                  {index > 0 && ', '}<Link prefetch={false} href={url('/aprendizagens/' + encodeURIComponent(record.id), {publication: query.publication})}>
                    {record.code || `Adaptação sem código ${index + 1}`}<span className="sr-only"> · {name} · {item.code || item.text}</span>
                  </Link>
                </span>)}
              </li>)}
          </ul>}
        </article>;
      })}
    </details>
    <details open>
      <summary>Matriz de comparação das 27 UFs</summary>
      <div className={styles.matrixScroll} tabIndex={0} role="region" aria-label="Comparação da BNCC nas 27 UFs">
        <table className={styles.matrix}>
          <caption className="sr-only">{caption}</caption>
          <thead><tr><th scope="col">Aprendizagem</th>
            {rows[0].ufs.map(state => <th key={state.uf} scope="col"><abbr title={state.name}>{state.uf}</abbr><span className="sr-only"> · {state.name}</span></th>)}
          </tr></thead>
          <tbody>{table.map(({ item, states, panorama }) => <tr key={item.id}>
            <th scope="row"><Link prefetch={false} href={panorama}
              title={item.text} className={styles.reference}>{item.code || item.text}</Link></th>
            {states.map(({uf, name, description, mark, variants, hasVersionEntry}) => {
              const codes = [...new Set(variants.flatMap(version => version.code ? [version.code] : []))];
              const detail = [description, ...codes].join(' · ');
              return <td key={uf} className={mark?.tone} title={name + ' · ' + detail}>
                {hasVersionEntry ? <Link prefetch={false} className={styles.cellLink}
                  href={panorama + '#uf-' + uf}>
                  {mark.symbol}<span className="sr-only">{' · ' + name + ' · ' + (item.code || item.text) + ' · ' + detail}</span>
                </Link> : <><span aria-hidden="true">{mark?.symbol ?? description}</span><span className="sr-only">{detail}</span></>}
              </td>;
            })}
          </tr>)}</tbody>
        </table>
      </div>
    </details>
  </>;
}
