import Link from 'next/link';
import { panorama } from '@/domain/service';
import { panoramaPageQuery, panoramaHiddenFilters } from '@/domain/panorama-query';
import {
  canonicalParam, found, Heading, Publication, LearningCard, DataTable, rows, row,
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

export default async function Panorama({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: SearchParams }) {
  const id = canonicalParam((await params).id);
  const query = panoramaPageQuery(await queryFrom(searchParams));
  const result = await found(panorama(id, query));
  const data = row(result.data);
  const national = row(data.national_item);
  const fixed = { ...query, publication: result.publication };
  const types = new Set(rows(national.relations).map(r => String(r.relation_type)));
  if (query.relation_type) types.add(String(query.relation_type));

  return <>
    <Link className="back-link" href={url('/aprendizagens/' + encodeURIComponent(id), fixed)}>← Voltar ao texto da BNCC</Link>
    <Heading eyebrow="BNCC nos currículos estaduais" title={string(national.code, 'Referência nacional')}><p>{string(national.text)}</p></Heading>
    <div className="toolbar">
      <ShareButton publication={result.publication} /><PrintButton />
      <ExportButton query={{ ...fixed, view: 'panorama', item_id: id }} format="json" />
    </div>
    <section className="section">
      <div className="section-heading"><h2>Vínculos nas 27 UFs</h2>
        <p>A lista reúne os textos que o catálogo relaciona a esta referência da BNCC. Cada UF indica como o vínculo foi identificado.</p>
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
      {rows(data.ufs).map(uf => {
        const items = rows(uf.items);
        const count = Number(uf.total ?? items.length);
        const status = relationStatus[String(uf.status)] ?? label(String(uf.status));
        return <details key={String(uf.uf)}><summary>{string(uf.name)} <span className="muted">· {status}
          {count > 0 && <> · {format(count)} {count === 1 ? 'registro' : 'registros'}</>}</span></summary>
          <div>
            {items.length > 0 && <div className="learning-list">{items.map(item =>
              <LearningCard key={String(item.id)} item={item} publication={result.publication} />
            )}</div>}
            {rows(uf.relations).length > 0 && <details><summary>Detalhes dos vínculos</summary><div>
              <DataTable data={uf.relations} caption={'Vínculos de ' + string(uf.uf)}
                columns={['relation_type', 'origin', 'pedagogical_review_status', 'publication_status']} />
            </div></details>}
            {count > items.length && <p><Link href={url('/buscar', { ...fixed, uf: uf.uf, national_id: id, q: undefined })}>Ver todos os {format(count)} registros</Link></p>}
            <p><Link href={url('/ufs/' + string(uf.uf), { publication: result.publication })}>Consultar o currículo de {string(uf.name)}</Link></p>
          </div>
        </details>;
      })}
    </section>
    <Publication id={result.publication} />
  </>;
}
