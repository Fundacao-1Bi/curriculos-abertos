'use client';
import { useState } from 'react';
import Link from 'next/link';
import { UFS, type Query } from '@/shared/contracts';

interface CurriculumOption { id: string; uf: string; title: string; edition: string | null }

export function CompareControls({ query, publication, curricula }: { query: Query; publication: string; curricula: CurriculumOption[] }) {
  const [ufs, setUfs] = useState([1, 2, 3].map(i => String(query['uf' + i] ?? '')));
  const [selected, setSelected] = useState([1, 2, 3].map(i => String(query['curriculum' + i] ?? '')));
  return <form method="get" className="compare-controls">
    <input type="hidden" name="publication" value={publication} />
    {[0, 1, 2].map(index => <div key={index}>
      <label>{index === 2 ? 'Terceira UF (opcional)' : 'UF ' + (index + 1)}
        <select name={'uf' + (index + 1)} value={ufs[index]} required={index < 2} onChange={event => {
          const uf = event.target.value;
          setUfs(current => current.map((value, i) => i === index ? uf : value));
          setSelected(current => current.map((value, i) => i === index ? '' : value));
        }}>
          <option value="">Selecione uma UF</option>
          {Object.entries(UFS).map(([uf, name]) => <option key={uf} value={uf} disabled={uf !== ufs[index] && ufs.includes(uf)}>{name} ({uf})</option>)}
        </select>
      </label>
      {ufs[index] && <label>Currículo de {ufs[index]}<select name={'curriculum' + (index + 1)} value={selected[index]} onChange={event => {
        const id = event.target.value;
        setSelected(current => current.map((value, i) => i === index ? id : value));
      }}>
        <option value="">Todos os currículos</option>
        {curricula.filter(c => c.uf === ufs[index]).map(c => <option key={c.id} value={c.id}>{c.title}{c.edition && ' · ' + c.edition}</option>)}
      </select></label>}
    </div>)}
    <label>Código, trecho ou tema<input name="q" defaultValue={query.q} /></label>
    <label>Etapa<select name="stage" defaultValue={query.stage ?? ''}>
      <option value="">Todas as etapas</option><option value="EI">Educação Infantil</option>
      <option value="EF">Ensino Fundamental</option><option value="EM">Ensino Médio</option>
    </select></label>
    <details className="advanced-filters" open={Boolean(query.component || query.year || (query.limit && query.limit !== 10))}>
      <summary>Mais filtros de comparação</summary><div>
        <label>Componente ou campo<input name="component" defaultValue={query.component} placeholder="Ex.: Matemática" /></label>
        <label>Ano ou faixa de anos<input name="year" defaultValue={query.year} placeholder="Ex.: 6 ou 6-9" /></label>
        <label>Resultados por UF<select name="limit" defaultValue={query.limit ?? 10}>
          {[10, 25, 50, 100].map(limit => <option key={limit} value={limit}>{limit}</option>)}
        </select></label>
      </div>
    </details>
    <div className="filter-actions">
      <button type="submit">Comparar currículos</button>
      <Link href={'/comparar?publication=' + encodeURIComponent(publication)} onClick={event => {
        if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        setUfs(['', '', '']);
        setSelected(['', '', '']);
        const form = event.currentTarget.closest('form');
        if (!form) return;
        for (const name of ['q', 'stage', 'component', 'year', 'limit']) {
          const control = form.elements.namedItem(name);
          if (control instanceof HTMLInputElement || control instanceof HTMLSelectElement) control.value = name === 'limit' ? '10' : '';
        }
      }}>Limpar seleção</Link>
    </div>
  </form>;
}
