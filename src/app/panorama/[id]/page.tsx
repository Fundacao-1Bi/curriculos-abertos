import { cache } from 'react';
import { isIndexableSection } from '@/domain/seo';
import { pageMetadata } from '@/shared/seo';
import Link from 'next/link';
import { panorama } from '@/domain/service';
import { stateVersions, type LinkedState } from '@/domain/state-versions';
import { isLearningKind } from '@/domain/item-kinds';
import { panoramaPageQuery, panoramaHiddenFilters } from '@/domain/panorama-query';
import { stateVersionCategory, stateVersionLabels } from '@/shared/state-version-display';
import {
  canonicalParam, found, Heading, Publication, LearningCard, DataTable, rows,
  string, format, label, queryFrom, url, type SearchParams,
} from '@/components/view';
import { ShareButton, PrintButton, ExportButton } from '@/components/actions';

export const dynamic = 'force-dynamic';

const relationStatus: Record<string, string> = {
  correspondencia_documentada: 'Vínculo documentado na fonte',
  correspondencia_interpretativa: 'Vínculo por interpretação editorial',
  candidata_pendente: 'Possível vínculo, ainda em análise',
  nenhuma_correspondencia_localizada: 'Nenhum vínculo identificado',
  dados_insuficientes: 'Informação insuficiente',
};

const versionGroups = [
  ['base', 'Registros com o código-base'],
  ['variants', 'Adaptações estaduais'],
  ['related', 'Outros registros relacionados'],
] as const;

function VersionRecords({ state, publication }: { state: LinkedState; publication: string }) {
  return versionGroups.map(([key, heading]) => {
    const records = state[key];
    if (!records.length) return null;
    return <section key={key}>
      <h3>{heading}</h3>
      <ul>{records.map(record => <li key={record.id}>
        <Link href={url('/aprendizagens/' + encodeURIComponent(record.id), { publication })}>
          {record.code ?? 'Registro sem código'}<span className="sr-only"> — {state.uf}</span>
        </Link>
        <span className="muted"> · {record.status ? relationStatus[record.status] : 'Identificação pelo código estadual'}</span>
        {record.text?.trim() && <p className="official-text">{record.text}</p>}
      </li>)}</ul>
    </section>;
  });
}

type PanoramaPageProps = { params: Promise<{ id: string }>; searchParams: SearchParams };

const readPanorama = cache(async (id: string, searchParams: SearchParams) => {
  const query = await queryFrom(searchParams);
  const result = await found(panorama(id, panoramaPageQuery(query)));
  return { query, result };
});

export async function generateMetadata({ params, searchParams }: PanoramaPageProps) {
  const id = canonicalParam((await params).id);
  const { query, result } = await readPanorama(id, searchParams);
  const code = result.data.national_item.code;
  const title = code ? `${code} nos currículos estaduais` : 'Referência da BNCC nos currículos estaduais';
  return pageMetadata('/panorama/' + encodeURIComponent(id), title,
    `Compare os registros relacionados a ${code || 'esta referência da BNCC'} nos currículos dos estados e do Distrito Federal.`,
    await isIndexableSection(query));
}

export default async function Panorama({ params, searchParams }: PanoramaPageProps) {
  const id = canonicalParam((await params).id);
  const { query: filters, result } = await readPanorama(id, searchParams);
  const query = panoramaPageQuery(filters);
  const { national_item: national, ufs } = result.data;
  const fixed = { ...query, publication: result.publication };
  const filtered = Object.keys(query).some(key => !['publication', 'page', 'limit'].includes(key));
  const types = new Set(rows(national.relations).map(r => String(r.relation_type)));
  if (query.relation_type) types.add(String(query.relation_type));

  const compareVersions = Boolean(national.code && isLearningKind(national.kind));
  const states = compareVersions ? (await stateVersions(result.publication, [id], { includeText: true })).get(id) ?? [] : [];
  const versionsByUf = new Map(states.map(state => [state.uf, state]));

  return <>
    <Link className="back-link" href={url('/aprendizagens/' + encodeURIComponent(id), fixed)}><span aria-hidden="true">← </span>Voltar ao texto da BNCC</Link>
    <Heading eyebrow="BNCC nos currículos estaduais" title={string(national.code, 'Referência nacional')}><p>{national.text}</p></Heading>
    <div className="toolbar">
      <ShareButton publication={result.publication} /><PrintButton />
    </div>
    <section className="section">
      <div className="section-heading">
        <h2>{compareVersions ? 'Versões nas 27 UFs' : 'Vínculos nas 27 UFs'}</h2>
        <p>{compareVersions
          ? 'A classificação reúne os registros desta edição. Selecione um estado ou o Distrito Federal para comparar os textos e consultar suas fontes.'
          : 'A lista reúne os textos que o catálogo relaciona a esta referência da BNCC. Cada UF indica como o vínculo foi identificado.'}</p>
      </div>
      {types.size > 0 && <form method="get" className="toolbar">
        <input type="hidden" name="publication" value={result.publication} />
        {panoramaHiddenFilters(query).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
        <label>Tipo de vínculo<select name="relation_type" defaultValue={string(query.relation_type, '')}>
          <option value="">Todos os tipos</option>
          {[...types].sort().map(type => <option key={type} value={type}>{label(type)}</option>)}
        </select></label>
        <button type="submit">Filtrar vínculos</button>
      </form>}
      <div className="toolbar">
        <span>Vínculos do recorte</span>
        <ExportButton query={{ ...fixed, view: 'panorama', item_id: id }} format="json" />
      </div>
      {ufs.map(uf => {
        const { items, total: count } = uf;
        const status = relationStatus[uf.status] ?? label(uf.status);
        const version = versionsByUf.get(uf.uf as LinkedState['uf']);
        const evidence = <>
          {items.length > 0 && <div className="learning-list">{items.map(item =>
            <LearningCard key={item.id} item={item} publication={result.publication} />
          )}</div>}
          {uf.relations.length > 0 && <details><summary>Detalhes dos vínculos</summary><div>
            <DataTable data={uf.relations} caption={'Vínculos de ' + uf.name}
              columns={['relation_type', 'origin', 'pedagogical_review_status', 'publication_status']} />
          </div></details>}
          {count > items.length && <p><Link href={url('/buscar', { ...fixed, uf: uf.uf, national_id: id, q: undefined })}>Consultar {format(count)} registros ({uf.name})</Link></p>}
        </>;
        return <details id={'uf-' + uf.uf} key={uf.uf}>
          <summary>{uf.name} <span className="muted">· {compareVersions ? stateVersionLabels[stateVersionCategory(version)] : status}
            {(filtered || (!compareVersions && count > 0)) && <> · {format(count)} {count === 1 ? 'registro' : 'registros'} no recorte</>}
          </span></summary>
          <div>
            {compareVersions && version && <VersionRecords state={version} publication={result.publication} />}
            {compareVersions && !version && <p>O catálogo ainda não identificou o código-base ou uma adaptação nos registros desta UF.</p>}
            {compareVersions ? count > 0 ? <details>
              <summary>Vínculos do recorte · {status} · {format(count)} {count === 1 ? 'registro' : 'registros'}</summary>
              <div>{evidence}</div>
            </details> : <p className="muted">Vínculos do recorte · {status}</p> : evidence}
            <p><Link href={url('/ufs/' + uf.uf, { publication: result.publication })}>Consultar o currículo de {uf.name}</Link></p>
          </div>
        </details>;
      })}
    </section>
    <Publication id={result.publication} />
  </>;
}
