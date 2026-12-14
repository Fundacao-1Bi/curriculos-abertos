import Link from 'next/link';
import { FilterScopeFields } from './facet-fields';
import { FilterClear } from './filter-clear';
import { label, string, url } from './view';
import { filterFormKey } from '@/shared/filter-form';
import { UFS, type Query } from '@/shared/contracts';
import type { FacetOptions } from '@/shared/curricular-facets';

const additionalFilters = ['curriculum', 'edition', 'kind', 'relation_type', 'origin', 'pedagogical_review_status'];
export function Filters({ query, action = '/buscar', compact = false, kinds = [], facetOptions }: {
 query: Query; action?: string; compact?: boolean; kinds?: string[]; facetOptions?: FacetOptions;
}) {
 const hidden = ['parent_id', 'source_id', 'national_id', 'period', 'technical_validation_status', 'publication_status', 'record_scope'];
 if (action === '/buscar' && query.exibir === 'registros') hidden.push('exibir');
 const advanced = facetOptions ? additionalFilters : [...additionalFilters, 'area', 'age_group', 'age_months'];
 if (compact) hidden.push(...advanced);
 const includeUnknown = query.include_unknown_positions === true || query.include_unknown_positions === 'true';
 const ageControls = <label className="checkbox-label">
  <input type="checkbox" name="include_unknown_positions" value="true" defaultChecked={includeUnknown} />
  Incluir registros sem ano ou faixa etária informados
 </label>;
 return <form key={filterFormKey(query, action, compact)} action={action} className={'filters ' + (compact ? 'compact' : '')} role="search">
  <input type="hidden" name="publication" value={query.publication ?? ''} />
  {hidden.map(key => query[key] ? <input key={key} type="hidden" name={key} value={String(query[key])} /> : null)}
  {Boolean(query.parent_id) && <p className="muted">Exibindo registros de uma seção do documento. <Link href={url('/aprendizagens/' + encodeURIComponent(String(query.parent_id)), { publication: query.publication })}>Consultar seção do documento</Link></p>}
  <label className="search-field">Código, trecho ou tema<input type="search" name="q" defaultValue={query.q} /></label>
  {facetOptions ? <FilterScopeFields options={facetOptions} query={query} /> : <>
  <label>Estado ou BNCC<select name="uf" defaultValue={query.uf ?? ''}>
   <option value="">Todos</option><option value="BR">BNCC</option>
   {Object.entries(UFS).sort((a, b) => a[1].localeCompare(b[1], 'pt-BR')).map(([uf, name]) => <option key={uf} value={uf}>{name} ({uf})</option>)}
  </select></label>
  <label>Etapa<select name="stage" defaultValue={query.stage ?? ''}><option value="">Todas as etapas</option>
   {['EI', 'EF', 'EM'].map(v => <option key={v} value={v}>{label(v)}</option>)}
  </select></label>
  <label>Componente ou campo de experiência<input name="component" defaultValue={query.component} placeholder="Ex.: Matemática" /></label>
  <label>Ano escolar (por exemplo, 6 ou 6-9)<input name="year" defaultValue={query.year} /></label>
  </>}
  {compact ? ageControls : <details className="advanced-filters" open={advanced.some(key => Boolean(query[key])) || includeUnknown}>
   <summary>Mais filtros</summary>
   <div>
    {!facetOptions && <label>Área do conhecimento<input name="area" defaultValue={string(query.area, '')} /></label>}
    <label>Tipo de registro<select name="kind" defaultValue={string(query.kind, '')}><option value="">Todos os tipos</option>
     {[...new Set([...kinds, ...(query.kind ? [String(query.kind)] : [])])].map(value => <option key={value} value={value}>{label(value)}</option>)}
    </select></label>
    {!facetOptions && <>
     <label>Grupo etário<input name="age_group" defaultValue={query.age_group} /></label>
     <label>Idade em meses (por exemplo, 0-6 ou 18)<input name="age_months" defaultValue={query.age_months} /></label>
    </>}
    {ageControls}
    <label>Edição do documento<input name="edition" defaultValue={query.edition} /></label>
    <label>Currículo<input name="curriculum" defaultValue={query.curriculum} /></label>
    <label>Tipo de relação<select name="relation_type" defaultValue={string(query.relation_type, '')}><option value="">Todos os tipos</option>
     {['referencia_nacional','equivalencia_estabelecida','desdobramento','ampliacao','contextualizacao','sobreposicao_parcial','progressao_documentada','relacao_generica'].map(t => <option value={t} key={t}>{label(t)}</option>)}
    </select></label>
    <label>Origem da relação<select name="origin" defaultValue={string(query.origin, '')}><option value="">Todas as origens</option>
     {['declaracao_fonte','regra_fonte','interpretacao_editorial','sugestao_automatica'].map(t => <option value={t} key={t}>{label(t)}</option>)}
    </select></label>
    <label>Revisão pedagógica<select name="pedagogical_review_status" defaultValue={string(query.pedagogical_review_status, '')}><option value="">Todas</option>
     {['not_reviewed','automated_reviewed','human_reviewed'].map(t => <option value={t} key={t}>{label(t)}</option>)}
    </select></label>
   </div>
  </details>}
  <div className="filter-actions"><button type="submit">Aplicar filtros</button><FilterClear href={url(action,{publication:query.publication})}/></div>
 </form>;
}
