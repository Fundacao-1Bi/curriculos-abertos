'use client';

import { useEffect, useEffectEvent, useId, useMemo, useRef, useState, type RefObject } from 'react';
import { UFS, type Query } from '@/shared/contracts';
import {
  choicesInScope, facetLabel, facetSlug, searchFacetChoices,
  type FacetChoice, type FacetField, type FacetOptions,
} from '@/shared/curricular-facets';
import styles from './facet-fields.module.css';

const catalogueStates = Object.entries(UFS).sort((a, b) => a[1].localeCompare(b[1], 'pt-BR'));
const scopedFields = ['area', 'component', 'age_group', 'year', 'age_months'] as const;
type ScopeField = typeof scopedFields[number];
type Values = Record<ScopeField, string>;
type Choices = Record<FacetField, FacetChoice[]>;

function currentValues(query: Query): Values {
  return Object.fromEntries(scopedFields.map(field => [field, String(query[field] ?? '')])) as Values;
}

function useClearFields<T extends HTMLElement>(ref: RefObject<T | null>, clear: () => void) {
  const onClear = useEffectEvent(clear);
  useEffect(() => {
    const form = ref.current?.closest('form');
    function handleClear() { onClear(); }
    form?.addEventListener('clear-curricular-facets', handleClear);
    form?.addEventListener('reset', handleClear);
    return () => {
      form?.removeEventListener('clear-curricular-facets', handleClear);
      form?.removeEventListener('reset', handleClear);
    };
  }, [ref]);
}

function canRetain(field: ScopeField, value: string, stage: string, choices: Choices): boolean {
  if (field === 'year') {
    const [start, stop] = value.split('-').map(Number);
    return stage !== 'EI' && choices.year.some(choice =>
      Number(choice.value) >= start && Number(choice.value) <= (stop ?? start));
  }
  if (field === 'age_months') return !stage || stage === 'EI';
  if (field === 'age_group' && stage && stage !== 'EI') return false;
  if (field === 'area' && stage === 'EI') return false;
  const available = field === 'component' ? [...choices.component, ...choices.area] : choices[field];
  return available.some(choice => choice.value === value || choice.aliases.some(alias => facetSlug(alias) === facetSlug(value)));
}

function choiceValue(options: FacetChoice[], field: FacetField, value: string): FacetChoice | undefined {
  if (!value) return undefined;
  return options.find(option => option.value === value) ?? {
    value, label: facetLabel(field, value), aliases: [],
  };
}

function SearchableComponent({ label, value, options, onSelect }: {
  label: string;
  value: string;
  options: FacetChoice[];
  onSelect: (value: string) => void;
}) {
  const id = useId();
  const listId = `${id}-opcoes`;
  const input = useRef<HTMLInputElement>(null);
  const [draft, setDraft] = useState<string>();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const selected = choiceValue(options, 'component', value);
  const matches = searchFacetChoices(options, draft ?? '');
  const all = { value: '', label: 'Todos', aliases: [] };
  const available = draft ? matches : [all, ...matches];

  function select(choice: FacetChoice) {
    input.current?.setCustomValidity('');
    setDraft(undefined);
    setOpen(false);
    setActive(-1);
    onSelect(choice.value);
  }

  function focusOption(index: number) {
    setOpen(true);
    setActive(index);
    document.getElementById(`${listId}-${index}`)?.scrollIntoView({ block: 'nearest' });
  }

  return <div className={styles.picker}>
    <label htmlFor={id}>{label}</label>
    <input type="hidden" name="component" value={value} />
    <div className={styles.inputWrap}>
      <input ref={input} id={id} role="combobox" autoComplete="off"
        value={draft ?? selected?.label ?? ''} placeholder="Buscar opção"
        aria-autocomplete="list" aria-controls={listId} aria-expanded={open}
        aria-activedescendant={open && available[active] ? `${listId}-${active}` : undefined}
        onFocus={() => setOpen(true)} onClick={() => setOpen(true)} onBlur={() => setOpen(false)}
        onChange={event => {
          const text = event.target.value;
          setDraft(text || undefined);
          setOpen(true);
          setActive(text ? 0 : -1);
          event.target.setCustomValidity(text ? 'Selecione uma opção da lista.' : '');
          if (!text) onSelect('');
        }}
        onKeyDown={event => {
          const last = available.length - 1;
          if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault();
            if (last < 0) return;
            const next = event.key === 'ArrowDown'
              ? Math.min(active + 1, last)
              : active <= 0 ? last : active - 1;
            focusOption(next);
          } else if (event.key === 'Enter' && open && available[active]) {
            event.preventDefault();
            select(available[active]);
          } else if (event.key === 'Escape' && (open || draft)) {
            event.preventDefault();
            select(selected ?? all);
          }
        }} />
      {Boolean(value || draft) && <button type="button" className={styles.clear}
        aria-label={`Limpar ${label.toLocaleLowerCase('pt-BR')}`}
        onClick={() => {
          select(all);
          input.current?.focus();
        }}>×</button>}
    </div>
    <ul id={listId} className={styles.options} role="listbox" aria-label={label} hidden={!open}>
      {available.map((choice, index) => <li id={`${listId}-${index}`} key={choice.value}
        role="option" aria-selected={choice.value === value} className={index === active ? styles.active : undefined}
        onMouseDown={event => event.preventDefault()} onClick={() => select(choice)}>{choice.label}</li>)}
    </ul>
    {open && !available.length && <p className={styles.noOptions} role="status">Nenhuma opção corresponde ao termo.</p>}
  </div>;
}

function NamedSelect({ field, label, all, options, value, onChange }: {
  field: Exclude<FacetField, 'component'>;
  label: string;
  all: string;
  options: FacetChoice[];
  value: string;
  onChange: (value: string) => void;
}) {
  return <label>{label}<select name={field} value={value} onChange={event => onChange(event.target.value)}>
    <option value="">{all}</option>
    {value && !options.some(choice => choice.value === value) && <option value={value}>{facetLabel(field, value)}</option>}
    {options.map(choice => <option key={choice.value} value={choice.value}>{choice.label}</option>)}
  </select></label>;
}

function yearOptions(choices: FacetChoice[], stage: string): FacetChoice[] {
  const ranges = choices.flatMap((start, index) => choices.slice(index + 1).map(stop => ({
    value: `${start.value}-${stop.value}`,
    label: stage === 'EM' ? `${start.value}ª a ${stop.value}ª série` : `${start.value}º ao ${stop.value}º ano`,
    aliases: [],
  })));
  return [...choices, ...ranges];
}

export function FacetFields({ options, initial, stage, ufs, curricula, editions }: {
  options: FacetOptions;
  initial: Query;
  stage: string;
  ufs?: string[];
  curricula?: Record<string, string>;
  editions?: Record<string, string>;
}) {
  const marker = useRef<HTMLDivElement>(null);
  const scope = { stage, ufs, curricula, editions, curriculum: initial.curriculum, edition: initial.edition };
  const scopeKey = JSON.stringify(scope);
  const [state, setState] = useState(() => ({ scopeKey, values: currentValues(initial), removed: [] as string[], reset: 0 }));
  const choices = useMemo(() => {
    const current = JSON.parse(scopeKey) as typeof scope;
    return {
      component: choicesInScope(options, 'component', current),
      area: choicesInScope(options, 'area', current),
      age_group: choicesInScope(options, 'age_group', current),
      year: choicesInScope(options, 'year', current),
    };
  }, [options, scopeKey]);
  useClearFields(marker, () => setState(current => ({
    scopeKey, values: currentValues({}), removed: [], reset: current.reset + 1,
  })));

  if (state.scopeKey !== scopeKey) {
    const values = { ...state.values };
    const removed = [];
    for (const field of scopedFields) {
      if (!values[field] || canRetain(field, values[field], stage, choices)) continue;
      removed.push(field === 'age_months' ? `idade em meses (${values[field]})` : facetLabel(field, values[field], options));
      values[field] = '';
    }
    setState({ scopeKey, values, removed, reset: state.reset + 1 });
  }

  const { values, removed } = state;
  function change(field: ScopeField, value: string) {
    setState(current => ({ ...current, values: { ...current.values, [field]: value }, removed: [] }));
  }
  const componentLabel = stage === 'EI' ? 'Campo de experiência' : stage ? 'Componente' : 'Componente ou campo de experiência';
  const showArea = Boolean(values.area || (stage === 'EM' && choices.area.length));
  const showGroup = stage === 'EI' || Boolean(values.age_group);
  return <div ref={marker} className={styles.scope} data-curricular-facets>
    {showArea && <NamedSelect field="area" label="Área do conhecimento" all="Todas as áreas" options={choices.area}
      value={values.area} onChange={value => change('area', value)} />}
    <SearchableComponent key={state.reset} label={componentLabel} value={values.component}
      options={choices.component} onSelect={value => change('component', value)} />
    {(stage !== 'EI' || values.year) && <NamedSelect field="year" label={stage === 'EM' ? 'Série' : 'Ano escolar'}
      all={stage === 'EM' ? 'Todas as séries' : 'Todos os anos'} options={yearOptions(choices.year, stage)}
      value={values.year} onChange={value => change('year', value)} />}
    {showGroup && <NamedSelect field="age_group" label="Faixa etária"
      all="Todas as faixas" options={choices.age_group} value={values.age_group} onChange={value => change('age_group', value)} />}
    {(stage === 'EI' || values.age_months) && <label>Idade em meses
      <input name="age_months" value={values.age_months} placeholder="Ex.: 0-6 ou 18"
        onChange={event => change('age_months', event.target.value)} />
    </label>}
    <p role="status" className={styles.scopeNotice}>{removed.length > 0
      ? `O novo recorte removeu a seleção de ${removed.join(', ')}.` : ''}</p>
  </div>;
}

export function FilterScopeFields({ options, query }: { options: FacetOptions; query: Query }) {
  const marker = useRef<HTMLDivElement>(null);
  const [uf, setUf] = useState(query.uf ?? '');
  const [stage, setStage] = useState(query.stage ?? '');
  useClearFields(marker, () => {
    setUf('');
    setStage('');
  });
  return <div ref={marker} className={styles.scope} data-curricular-facets>
    <label>Estado ou BNCC<select name="uf" value={uf} onChange={event => setUf(event.target.value)}>
      <option value="">Todos</option><option value="BR">BNCC</option>
      {uf.includes(',') && <option value={uf}>{uf.split(',').join(', ')}</option>}
      {catalogueStates.map(([value, name]) => <option key={value} value={value}>{name} ({value})</option>)}
    </select></label>
    <label>Etapa<select name="stage" value={stage} onChange={event => setStage(event.target.value)}>
      <option value="">Todas as etapas</option>
      {stage && !['EI', 'EF', 'EM'].includes(stage) && <option value={stage}>{stage}</option>}
      <option value="EI">Educação Infantil</option>
      <option value="EF">Ensino Fundamental</option>
      <option value="EM">Ensino Médio</option>
    </select></label>
    <FacetFields options={options} initial={query} stage={stage} ufs={uf ? uf.split(',') : undefined} />
  </div>;
}
