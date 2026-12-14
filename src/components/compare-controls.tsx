'use client';

import { useState } from 'react';
import Link from 'next/link';
import { FacetFields } from '@/components/facet-fields';
import type { FacetOptions } from '@/shared/curricular-facets';
import { UFS, type Query } from '@/shared/contracts';
import styles from '@/app/comparar/compare.module.css';

export interface CurriculumOption {
  id: string;
  uf: string;
  title: string;
  stages: string[];
  editions: { value: string; stages: string[] }[];
}

const slots = [1, 2, 3];
const states = Object.entries(UFS).sort((left, right) => left[1].localeCompare(right[1], 'pt-BR'));

function editionsFor(options: CurriculumOption[], curriculum: string, stage: string) {
  return [...new Set(options.filter(option => !curriculum || option.id === curriculum)
    .flatMap(option => option.editions
      .filter(edition => !stage || !edition.stages.length || edition.stages.includes(stage))
      .map(edition => edition.value)))].sort((a, b) => a.localeCompare(b, 'pt-BR'));
}

export function CompareControls({ query, publication, curricula, options }: {
  query: Query;
  publication: string;
  curricula: CurriculumOption[];
  options: FacetOptions;
}) {
  const [selection, setSelection] = useState(() => slots.map(i => ({
    uf: String(query['uf' + i] ?? ''),
    curriculum: String(query['curriculum' + i] ?? ''),
    edition: String(query['edition' + i] ?? query.edition ?? ''),
  })));
  const [stage, setStage] = useState(query.stage ?? '');
  const [notice, setNotice] = useState('');
  const limit = query.limit ?? 10;
  const selectedCurricula = Object.fromEntries(selection.filter(entry => entry.curriculum).map(entry => [entry.uf, entry.curriculum]));
  const selectedEditions = Object.fromEntries(selection.filter(entry => entry.edition).map(entry => [entry.uf, entry.edition]));

  function curriculaFor(uf: string, selectedStage: string) {
    return curricula.filter(option => option.uf === uf &&
      (!selectedStage || !option.stages.length || option.stages.includes(selectedStage)));
  }

  function changeStage(nextStage: string) {
    const nextSelection = selection.map(entry => {
      const available = curriculaFor(entry.uf, nextStage);
      const curriculum = available.some(option => option.id === entry.curriculum) ? entry.curriculum : '';
      const edition = editionsFor(available, curriculum, nextStage).includes(entry.edition) ? entry.edition : '';
      return { ...entry, curriculum, edition };
    });
    setNotice(nextSelection.some((entry, i) => entry.curriculum !== selection[i].curriculum || entry.edition !== selection[i].edition)
      ? 'A seleção de documentos foi ajustada para a nova etapa.' : '');
    setSelection(nextSelection);
    setStage(nextStage);
  }

  return <form action="/comparar" method="get" aria-label="Recorte da comparação" className={styles.controls}>
    <input type="hidden" name="publication" value={publication} />
    {typeof query.national_id === 'string' && <input type="hidden" name="national_id" value={query.national_id} />}
    <div className={styles.scopeFields}>
      {selection.map(({ uf }, index) => <label key={slots[index]}>
        {index === 2 ? 'Terceira UF (opcional)' : 'UF ' + slots[index]}
        <select name={'uf' + slots[index]} value={uf} required={index < 2} onChange={event => {
          const next = event.target.value;
          setSelection(current => current.map((entry, i) => i === index ? { uf: next, curriculum: '', edition: '' } : entry));
          setNotice('');
        }}>
          <option value="">Selecione uma UF</option>
          {states.map(([value, name]) => <option key={value} value={value}
            disabled={value !== uf && selection.some((entry, i) => i !== index && entry.uf === value)}>
            {name} ({value})
          </option>)}
        </select>
      </label>)}
      <label>Etapa
        <select name="stage" value={stage} onChange={event => changeStage(event.target.value)}>
          <option value="">Todas as etapas</option>
          <option value="EI">Educação Infantil</option>
          <option value="EF">Ensino Fundamental</option>
          <option value="EM">Ensino Médio</option>
        </select>
      </label>
      <FacetFields options={options} stage={stage} ufs={selection.map(entry => entry.uf).filter(Boolean)}
        curricula={selectedCurricula} editions={selectedEditions} initial={query} />
      <label>Código BNCC ou tema
        <input name="q" type="search" defaultValue={query.q} placeholder="Ex.: EF06LP02" maxLength={500} />
      </label>
    </div>
    <details className={styles.documents} open={selection.some(entry => Boolean(entry.curriculum || entry.edition)) || limit !== 10}>
      <summary>Documentos, edições e opções de exibição</summary>
      <div className={styles.scopeFields}>
        {selection.map(({ uf, curriculum, edition }, index) => {
          if (!uf) return null;
          const available = curriculaFor(uf, stage);
          const editions = editionsFor(available, curriculum, stage);
          return <fieldset key={slots[index]}>
            <legend>{uf}</legend>
            <label>Currículo de {uf}
              <select name={'curriculum' + slots[index]} value={curriculum} onChange={event => {
                const next = event.target.value;
                setSelection(current => current.map((entry, i) => i === index ? { ...entry, curriculum: next,
                  edition: editionsFor(available, next, stage).includes(entry.edition) ? entry.edition : '' } : entry));
              }}>
                <option value="">Todos os currículos</option>
                {curriculum && !available.some(option => option.id === curriculum) &&
                  <option value={curriculum}>Currículo indisponível no recorte</option>}
                {available.map(option => <option key={option.id} value={option.id}>{option.title}</option>)}
              </select>
            </label>
            {(edition || editions.length > 0) && <label>Edição do documento em {uf}
              <select name={'edition' + slots[index]} value={edition} onChange={event => {
                const next = event.target.value;
                setSelection(current => current.map((entry, i) => i === index ? { ...entry, edition: next } : entry));
              }}>
                <option value="">Todas as edições disponíveis</option>
                {edition && !editions.includes(edition) && <option value={edition}>{edition} (indisponível no recorte)</option>}
                {editions.map(value => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>}
          </fieldset>;
        })}
        <label className="checkbox-label">
          <input type="checkbox" name="include_unknown_positions" value="true"
            defaultChecked={query.include_unknown_positions === true || query.include_unknown_positions === 'true'} />
          Incluir posições sem ano ou faixa etária informados
        </label>
        <label>Referências por página
          <select name="limit" defaultValue={limit}>
            {[...new Set([10, 25, 50, 100, limit])].filter(Number.isInteger).sort((a, b) => a - b)
              .map(value => <option key={value} value={value}>{value}</option>)}
          </select>
        </label>
      </div>
    </details>
    {notice && <p className="muted" role="status">{notice}</p>}
    <div className="filter-actions">
      <button type="submit">Comparar currículos</button>
      <Link href={'/comparar?publication=' + encodeURIComponent(publication)} onClick={event => {
        if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.currentTarget.closest('form')?.reset();
        setSelection(slots.map(() => ({ uf: '', curriculum: '', edition: '' })));
        setStage('');
        setNotice('');
      }}>Limpar seleção</Link>
    </div>
  </form>;
}
