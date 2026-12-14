import Link from 'next/link';
import { notFound } from 'next/navigation';
import {sourceDate} from '@/shared/dates';
import {learningCodeLabel} from '@/shared/learning-code';
import {filterFormKey} from '@/shared/filter-form';
import {FilterClear} from '@/components/filter-clear';
import {FilterScopeFields} from '@/components/facet-fields';
import type {FacetOptions} from '@/shared/curricular-facets';
import type { Query, Learning, Source } from '@/shared/contracts';
import { UFS, paginationLimit } from '@/shared/contracts';

export type Row = Record<string, unknown>;
export function row(value: unknown): Row { return value && typeof value === 'object' && !Array.isArray(value) ? value as Row : {}; }
export function rows(value: unknown): Row[] { return Array.isArray(value) ? value.map(row) : []; }
export function string(value: unknown, empty = 'Não informado'): string { if (value === null || value === undefined || value === '') return empty; if (Array.isArray(value)) return value.map(v=>string(v,'')).filter(Boolean).join(', '); if(typeof value === 'object') return Object.entries(row(value)).map(([k,v])=>`${label(k)}: ${string(v,'—')}`).join(' · '); return String(value); }
export function number(value: unknown): number { return typeof value === 'number' ? value : Number(value) || 0; }
export function format(value: unknown): string { return number(value).toLocaleString('pt-BR'); }
export const date=sourceDate;
const labels: Record<string,string> = {candidate_pending:'Aguardando confirmação',declared_by_source:'Declaração da fonte',years:'Anos',area:'Área de conhecimento',period:'Período',age_group:'Grupo etário',items_without_year:'Sem ano indicado',delivery_status:'Disponibilidade',learning_item_count:'Aprendizagens com evidência documental',items_without_primary_source:'Sem fonte primária',items_without_pdf_page:'Sem página no PDF',items_without_component:'Sem componente',available_stages:'Etapas com aprendizagens',integral_ready:'Reconciliação integral verificada',integral:'Reconciliação integral verificada',available:'Aprendizagens disponíveis; reconciliação em andamento',age_label:'Faixa etária na fonte',age_min_months:'Idade mínima (meses)',age_max_months:'Idade máxima (meses)',experience_items:'Experiências e propostas pedagógicas',acquired:'Arquivo obtido',unavailable:'Fonte indisponível',research_pending:'Pesquisa de fonte pendente',extracted_pending_reconciliation:'Extraído; reconciliação pendente',pending_primary_distribution_chain:'Procedência ainda não confirmada',private_research_only:'Pesquisa restrita; fora do corpus público',incomplete_documentary_candidate:'Publicação candidata incompleta',regra_explicada_fonte:'Regra explicada pela fonte',referencia_nacional:'Referência nacional',equivalencia_estabelecida:'Equivalência estabelecida',desdobramento:'Desdobramento',ampliacao:'Ampliação',contextualizacao:'Contextualização',sobreposicao_parcial:'Sobreposição parcial',progressao_documentada:'Progressão documentada',relacao_generica:'Relação genérica',declaracao_fonte:'Declaração da fonte',regra_fonte:'Regra explicada pela fonte',interpretacao_editorial:'Interpretação editorial',sugestao_automatica:'Sugestão automática',human_reviewed:'Revisão humana',automated_reviewed:'Revisão automatizada',documented_reference:'Referência documentada',literal_code_checked:'Código literal conferido',secao_normativa:'Seção normativa',extracted_candidate:'Extração candidata',correspondencia_documentada:'Correspondência documentada',correspondencia_interpretativa:'Correspondência interpretativa',candidata_pendente:'Candidata pendente',nenhuma_correspondencia_localizada:'Nenhuma correspondência localizada no recorte processado',dados_insuficientes:'Dados insuficientes ou processamento pendente',expected_parts_count:'Partes esperadas',processed_parts_count:'Partes processadas',reconciled_parts_count:'Partes reconciliadas',editorial_completeness:'Completude editorial',technical_verification:'Verificação técnica',pending:'Pendências',not_processed:'Não processado',items_with_evidence:'Itens com evidência',EI:'Educação Infantil',EF:'Ensino Fundamental',EM:'Ensino Médio',BR:'Referência nacional',not_started:'Não iniciado',processing:'Em processamento',processed:'Processado',verified:'Verificado tecnicamente',ready:'Pronto',blocked:'Bloqueado',insufficient_data:'Dados insuficientes',pending_processing:'Processamento pendente',documented:'Correspondência documentada',interpretative:'Correspondência interpretativa',candidate:'Candidata pendente',no_match_located:'Nenhuma correspondência localizada no recorte',not_applicable:'Não aplicável',source_declaration:'Declaração da fonte',source_rule:'Regra da fonte',editorial_interpretation:'Interpretação editorial',automatic_suggestion:'Sugestão automática',national_reference:'Referência nacional',established_equivalence:'Equivalência estabelecida',expansion:'Ampliação',contextualization:'Contextualização',decomposition:'Desdobramento',partial_overlap:'Sobreposição parcial',documented_progression:'Progressão documentada',generic:'Relação genérica',not_reviewed:'Sem revisão pedagógica',automated:'Revisão automatizada',human:'Revisão humana',published:'Publicado',draft:'Em preparação',contested:'Contestado',accepted:'Aceito',rejected:'Rejeitado',item_count:'Itens',source_count:'Fontes',unique_items:'Itens únicos',position_occurrences:'Ocorrências por posicionamento',relation_count:'Relações',relations:'Relações',by_uf:'Por UF',by_stage:'Por etapa',by_component:'Por componente',by_relation_type:'Por tipo de relação',by_origin:'Por origem',by_review:'Por revisão',by_year:'Por ano ou bloco',count:'Quantidade',uf:'UF',name:'Nome',stage:'Etapa',component:'Componente',kind:'Tipo',year_label:'Ano ou bloco',status:'Situação',technical_validation_status:'Validação técnica',pedagogical_review_status:'Revisão pedagógica',publication_status:'Publicação',origin:'Origem',relation_type:'Tipo de relação',complete:'Completo',incomplete:'Incompleto',not_reconciled:'Não reconciliado',unprocessed:'Não processado',not_located_in_processed_scope:'Nenhuma correspondência localizada no recorte processado',documented_correspondence:'Correspondência documentada',interpretative_correspondence:'Correspondência interpretativa',pending_candidate:'Candidata pendente'};
export function label(value: string): string { return labels[value] ?? value.replaceAll('_',' '); }
export function url(path: string, query: Query|Row = {}, overrides: Row = {}): string { const params = new URLSearchParams(); for(const [k,v] of Object.entries({...query,...overrides})) if(v!==undefined && v!==null && v!=='' && !Array.isArray(v) && typeof v!=='object') params.set(k,String(v)); return path+(params.size?'?'+params:''); }
export type SearchParams = Promise<Record<string,string|string[]|undefined>>;
export async function queryFrom(params: SearchParams): Promise<Query> { const p=await params; const q: Query={}; for(const [k,v] of Object.entries(p)) if(typeof v==='string' && v!=='') q[k]=['page','limit'].includes(k)?Number(v):v; return q; }
export function Heading({ eyebrow, title, children }: { eyebrow?: string; title: string; children?: React.ReactNode }) {
 return <div className="page-heading">
  {eyebrow && <span className="eyebrow">{eyebrow}</span>}<h1>{title}</h1>
  {children && <div className="lead">{children}</div>}
 </div>;
}

export function Publication({ id }: { id: string }) {
 return <p className="publication"><Link href={url('/publicacoes', { publication: id }) + '#edicao-' + encodeURIComponent(id)}>Consultar edição do catálogo</Link></p>;
}

export function Notice({children,title='Sobre os dados'}:{children:React.ReactNode;title?:string}) {
 return <aside className="notice"><strong>{title}</strong><div>{children}</div></aside>;
}

export function Empty({children='Tente outro termo ou retire um dos filtros.',publication}:{children?:React.ReactNode;publication?:string}) {
 return <div className="empty"><h2>Nenhum resultado</h2><p>{children}</p>
  <Link href={url('/buscar',{publication})}>Consultar todas as aprendizagens</Link>
 </div>;
}
export function Badge({children}:{children:React.ReactNode}) { return <span className="badge">{children}</span>; }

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

export function learningTextOrigin(item:Learning):string|undefined {
 if(item.uf==='BR'&&item.extraction_revision==='bncc-vocabulario-v1')return 'Vocabulário nacional da BNCC';
 if(item.origem_texto==='bncc')return 'Redação da BNCC';
 if(item.origem_texto==='curriculo')return 'Redação do currículo estadual ou distrital';
 if(item.origem_texto===null)return 'Origem da redação indeterminada';
}

export function LearningCard({item,publication,query={},children}:{item:Learning|Row;publication:string;query?:Query;children?:React.ReactNode}) {
 const v=item as Learning;
 const origin=learningTextOrigin(v);
 const territory = v.uf === 'BR' ? 'BNCC' : UFS[v.uf];
 const pages = Array.isArray(v.paginas_pdf) ? v.paginas_pdf : undefined;
 const positions = v.positions ?? [];
 const href = url('/aprendizagens/' + encodeURIComponent(v.id), { ...query, publication });
 const years = [...new Set(positions.map(p => p.year_label || p.age_label || p.age_group).filter(Boolean))];
 return <article className="learning-card">
  <div className="learning-meta">
   <span>{territory}</span>
   {positions.slice(0, 2).map((p, i) => <span key={i}>{label(p.stage)}{p.component && ' · ' + p.component}</span>)}
   {years.length > 0 && <span>{years.join(' · ')}</span>}
  </div>
  {v.code ? <>
   <h3><Link href={href}>{v.code}<span className="sr-only"> — {territory}</span></Link></h3>
   <p className="official-text">{v.text}</p>
  </> : <h3 className="uncoded-title"><Link href={href}>{v.text || label(v.kind ?? 'Aprendizagem')}</Link></h3>}
  <div className="card-foot">
   <span>{label(v.kind ?? 'Aprendizagem')}</span>
   {origin && <span>{origin}</span>}
   {!v.code && <span>{learningCodeLabel(v)}</span>}
   {v.code_origin === 'inferred' && <span>Código associado por inferência</span>}
   {v.publication_status === 'extracted_candidate' && <span>Texto a conferir no documento</span>}
   {pages && <span>{pages.length ? 'PDF, p. ' + pages.join(', ') : 'Página do PDF não identificada'}</span>}
  </div>
  {children}
 </article>;
}
export function Pagination({total,page=1,limit=25,path,query,pageKey='page'}:{total:number;page?:number;limit?:number;path:string;query:Query;pageKey?:string}) { const pages=Math.max(1,Math.ceil(total/limit));const boundary=paginationLimit(page,limit,total);return <nav className="pagination" aria-label="Páginas de resultados"><span>Página {format(page)} de {format(pages)}</span><div>{page>1?<Link rel="prev" href={url(path,query,{[pageKey]:page-1})}><span aria-hidden="true">← </span>Página anterior</Link>:null}{page<pages&&!boundary?<Link rel="next" href={url(path,query,{[pageKey]:page+1})}>Próxima página<span aria-hidden="true"> →</span></Link>:null}</div>{boundary?<p role="status">{boundary.message}</p>:null}</nav>; }
export function EvidenceList({evidence,sources,publication}:{evidence:unknown;sources:Source[];publication:string}) {
 const sourceById=new Map(sources.map(source=>[source.id,source]));
 return <div className="evidence-list">{rows(evidence).map((entry,i)=>{
  const source=sourceById.get(String(entry.source_id));
  const vocabulary=source?.document_type==='vocabulario_bncc';
  const catalogue=source?.primary_document===false;
  const href=source?.artifact_url||source?.official_url;
  const pdfLink=Boolean(source?.artifact_url&&entry.page);
  return <article key={i} className="evidence">
   <h3>{source?.title??'Fonte sem título'}</h3>
   <p>{entry.page?'Página PDF '+entry.page:catalogue||vocabulary?'Registro digital':'Página não identificada'}
    {entry.printed_page?' · Página impressa '+entry.printed_page:''}{!catalogue && entry.section?' · '+entry.section:''}</p>
   {!catalogue && entry.excerpt ? <blockquote>{String(entry.excerpt)}</blockquote> : null}
   {catalogue?<><p>O documento original ainda não foi identificado.</p>{(entry.section || entry.excerpt) ? <details><summary>Referência no catálogo</summary>{Boolean(entry.section) && <p>{String(entry.section)}</p>}{Boolean(entry.excerpt) && <blockquote>{String(entry.excerpt)}</blockquote>}</details> : null}</>:href?
    <a href={pdfLink?href.split('#')[0]+'#page='+entry.page:href} target="_blank" rel="noreferrer">
     {vocabulary?'Consultar vocabulário da BNCC':pdfLink?'Abrir página '+entry.page+' do documento':source?.artifact_url?'Abrir documento':'Consultar referência da fonte'}<span className="sr-only">{source?.title && ' — ' + source.title}</span> (nova aba)
    </a>:<Link href={url('/fontes',{publication,q:entry.source_id})}>Consultar fonte<span className="sr-only">{source?.title && ' — ' + source.title}</span></Link>}
  </article>;
 })}</div>;
}
export function DataTable({data,caption,columns}:{data:unknown;caption:string;columns?:string[]}) { const rr=rows(data); const cc=columns??Array.from(new Set(rr.flatMap(r=>Object.keys(r)))).filter(k=>!['items','relations','sources','evidence','local_path','normalized_text'].includes(k)).slice(0,7); if(!rr.length) return <p className="muted">Sem registros para esta distribuição.</p>; return <div className="table-scroll" tabIndex={0} role="region" aria-label={caption}><table><caption>{caption}</caption><thead><tr>{cc.map(c=><th scope="col" key={c}>{label(c)}</th>)}</tr></thead><tbody>{rr.map((r,i)=><tr key={String(r.id??i)}>{cc.map(c=><td key={c}>{typeof r[c]==='string'?label(String(r[c])):string(r[c],'—')}</td>)}</tr>)}</tbody></table></div>; }
export function Distribution({data,title}:{data:unknown;title:string}) { const rr:Row[]=Array.isArray(data)?rows(data):Object.entries(row(data)).map(([key,value])=>({label:key,count:value})); if(!rr.length)return <p className="muted">Sem registros para esta distribuição.</p>;const max=Math.max(1,...rr.map(r=>number(r.count??r.item_count??r.total)));return <div className="distribution" role="list" aria-label={title}>{rr.map((r,i)=>{const name=string(r.label??r.key??r.uf??r.stage??r.component??r.relation_type??r.origin??r.review??r.year??r.year_label??r.name??Object.values(r)[0]);const n=number(r.count??r.item_count??r.total??Object.values(r)[1]);return <div role="listitem" className="bar-row" key={i}><div><span>{label(name)}</span><strong>{format(n)}</strong></div><span className="bar-track" aria-hidden="true"><span style={{width:`${100*n/max}%`}}/></span></div>})}</div>; }

export async function found<T>(operation:Promise<T>):Promise<T>{try{return await operation;}catch(error){if(error&&typeof error==='object'&&'status' in error&&error.status===404)notFound();throw error;}}
export async function captureInput<T>(operation:Promise<T>):Promise<{result:T;error:null}|{result:null;error:string}>{try{return{result:await operation,error:null};}catch(error){if(error&&typeof error==='object'&&'status'in error&&error.status===400)return{result:null,error:error instanceof Error?error.message:'Revise os parâmetros da consulta.'};throw error;}}

export function canonicalParam(value:string):string{try{return decodeURIComponent(value);}catch{notFound();}}
