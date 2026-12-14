'use client';

import { useId, useState, type ReactNode } from 'react';
import styles from './compare.module.css';

export function MatrixRow({ code, title, columnCount, cells, children }: {
  code: string | null;
  title: string;
  columnCount: number;
  cells: ReactNode;
  children: ReactNode;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);

  return <>
    <tr>
      <th scope="row">
        <button type="button" className={styles.referenceButton} aria-expanded={open} aria-controls={id}
          aria-label={code ? (open ? 'Fechar referência ' : 'Ler referência ') + code : 'Sem código · ' + title}
          onClick={() => setOpen(value => !value)}>
          <span aria-hidden="true" className={styles.disclosure}>{open ? '▾' : '▸'}</span>
          <span>{code ?? 'Sem código'}</span>
        </button>
      </th>
      {cells}
    </tr>
    <tr id={id} hidden={!open} className={styles.expandedRow}>
      <td colSpan={columnCount}>{open && children}</td>
    </tr>
  </>;
}
