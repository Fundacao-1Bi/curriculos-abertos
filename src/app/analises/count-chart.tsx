'use client';

import { useId, useState } from 'react';
import styles from './charts.module.css';

type CountRow = { label: string; count: number };
export type CountSeries = {
  name: string;
  rows: CountRow[];
  note: string;
};

const formatCount = new Intl.NumberFormat('pt-BR');
const previewSize = 6;

function Bars({ rows, maximum }: { rows: CountRow[]; maximum: number }) {
  return <ul className={styles.bars} role="list">
    {rows.map(row => <li className={styles.row} key={row.label}>
      <span className={styles.label}>{row.label}</span>
      <strong className={styles.value}>{formatCount.format(row.count)}<span className="sr-only">{row.count === 1 ? ' registro' : ' registros'}</span></strong>
      <span className={styles.track} aria-hidden="true">
        <span style={{ width: `${maximum ? 100 * row.count / maximum : 0}%` }} />
      </span>
    </li>)}
  </ul>;
}

export function CountChart({ title, series }: { title: string; series: [CountSeries, ...CountSeries[]] }) {
  const [index, setIndex] = useState(0);
  const headingId = useId();
  const { name, rows, note } = series[index];
  const maximum = rows.reduce((largest, row) => Math.max(largest, row.count), 0);
  return <figure className={styles.panel} aria-labelledby={headingId}>
    <div className={styles.header}>
      <h3 id={headingId}>{title}</h3>
      {series.length > 1 && <label className={styles.control}>
        <span>Agrupar registros por</span>
        <select value={index} onChange={event => setIndex(Number(event.target.value))}>
          {series.map((entry, i) => <option key={entry.name} value={i}>{entry.name}</option>)}
        </select>
      </label>}
    </div>
    {series.length > 1 && <p className="sr-only" role="status">
      {name}. {formatCount.format(rows.length)} {rows.length === 1 ? 'categoria' : 'categorias'}.
    </p>}
    {rows.length > 0 ? <>
      <Bars rows={rows.slice(0, previewSize)} maximum={maximum} />
      {rows.length > previewSize && <details className={styles.more} key={name}>
        <summary>{rows.length - previewSize === 1 ? 'Outra categoria' : 'Outras categorias'} de {name.toLocaleLowerCase('pt-BR')} ({formatCount.format(rows.length - previewSize)})</summary>
        <Bars rows={rows.slice(previewSize)} maximum={maximum} />
      </details>}
    </> : <p className={styles.empty}>Nenhum registro nesta distribuição para os filtros selecionados.</p>}
    <figcaption className={styles.caption}>{note}</figcaption>
  </figure>;
}
