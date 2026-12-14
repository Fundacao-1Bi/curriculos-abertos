import Link from 'next/link';
import { facetLabel, type FacetOptions } from '@/shared/curricular-facets';
import { UFS, type Query, type UF } from '@/shared/contracts';
import { label, url } from './view';
import styles from './catalogue-scope.module.css';

export const recordScopeLabels = {
  learning: 'Aprendizagens',
  documentary: 'Outros registros',
  all: 'Todos os registros',
} as const;

const fields = [
  'q', 'uf', 'stage', 'component', 'area', 'year', 'age_group', 'age_months', 'period',
  'include_unknown_positions', 'curriculum', 'edition', 'record_scope', 'kind',
  'source_id', 'parent_id', 'national_id', 'relation_type', 'origin',
  'technical_validation_status', 'pedagogical_review_status', 'publication_status',
] as const;

const fieldNames = {
  q: 'Busca', uf: 'Local', stage: 'Etapa', component: 'Componente ou campo', area: 'Área',
  year: 'Ano', age_group: 'Faixa etária', age_months: 'Idade em meses', period: 'Período',
  include_unknown_positions: 'Posições desconhecidas', curriculum: 'Currículo', edition: 'Edição do documento',
  record_scope: 'Categoria', kind: 'Tipo', source_id: 'Fonte', parent_id: 'Seção', national_id: 'Referência BNCC',
  relation_type: 'Vínculo', origin: 'Origem do vínculo', technical_validation_status: 'Validação técnica',
  pedagogical_review_status: 'Revisão pedagógica', publication_status: 'Publicação do vínculo',
} as const;

function scopeValue(field: typeof fields[number], query: Query, options?: FacetOptions): string {
  const value = String(query[field]);
  switch (field) {
    case 'uf': return value.split(',').map(uf => uf === 'BR' ? 'BNCC' : UFS[uf as UF] ?? uf).join(', ');
    case 'component': case 'area': case 'age_group': return facetLabel(field, value, options);
    case 'record_scope': return recordScopeLabels[query.record_scope ?? 'all'] ?? value;
    case 'include_unknown_positions': return 'Incluir';
    case 'q': case 'curriculum': case 'edition': case 'source_id': case 'parent_id': case 'national_id': return value;
    default: return label(value);
  }
}

export function activeScope(query: Query, includeCategory = true, options?: FacetOptions) {
  return fields.filter(field => {
    const value = query[field];
    if (field === 'include_unknown_positions') return value === true || value === 'true';
    if (field === 'record_scope') return includeCategory && Boolean(value) && value !== 'all';
    return Boolean(value);
  }).map(field => ({
    field,
    name: field === 'component' && query.stage === 'EI' ? 'Campo de experiência' : fieldNames[field],
    value: scopeValue(field, query, options),
  }));
}

export function scopeWithout(query: Query, field: string): Query {
  return {
    ...query, [field]: field === 'record_scope' ? 'all' : undefined,
    page: undefined, matriz_pagina: undefined,
  };
}

export function CatalogueScope({ path, query, includeCategory = true, options }: {
  path: string; query: Query; includeCategory?: boolean; options?: FacetOptions;
}) {
  const active = activeScope(query, includeCategory, options);
  if (!active.length) return null;
  return <nav aria-label="Filtros ativos" className={styles.scope}>
    <ul>{active.map(({ field, name, value }) => <li key={field}>
      <Link href={url(path, scopeWithout(query, field))} aria-label={`Remover filtro ${name}: ${value}`}>
        <span><strong>{name}</strong> · {value}</span><span aria-hidden="true">×</span>
      </Link>
    </li>)}</ul>
  </nav>;
}

/** A local curriculum or document edition only applies to its own UF. */
export function comparisonHref(query: Query) {
  const ufs = (query.uf ?? '').split(',').filter(uf => Object.hasOwn(UFS, uf));
  return url('/comparar', {
    publication: query.publication, uf1: ufs[0], uf2: ufs[1], uf3: ufs[2],
    curriculum1: ufs.length === 1 ? query.curriculum : undefined,
    edition1: ufs.length === 1 ? query.edition : undefined,
    q: query.q, stage: query.stage, component: query.component, area: query.area,
    year: query.year, age_group: query.age_group, age_months: query.age_months,
    include_unknown_positions: query.include_unknown_positions,
  });
}
