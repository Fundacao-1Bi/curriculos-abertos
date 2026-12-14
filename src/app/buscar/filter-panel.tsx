'use client';

import { useId, useState, type ReactNode } from 'react';
import styles from './search.module.css';

export function FilterPanel({ count, children }: { count: number; children: ReactNode }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  return <aside aria-label="Filtros da busca" className={styles.filtersAside}>
    <button className={styles.filterToggle} type="button" aria-controls={id} aria-expanded={open} onClick={() => setOpen(!open)}>
      Filtros{count ? ` (${count})` : ''}<span aria-hidden="true">{open ? '−' : '+'}</span>
    </button>
    <div id={id} className={styles.filterPanel} data-open={open}>{children}</div>
  </aside>;
}
