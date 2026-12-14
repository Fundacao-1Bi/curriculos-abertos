import { Filters } from '@/components/filters';
import { isIndexableSection } from '@/domain/seo';
import { pageMetadata } from '@/shared/seo';
import Link from 'next/link';
import { listPublications } from '@/domain/service';
import { listFacetOptions } from '@/domain/facet-options';
import { CatalogueScope } from '@/components/catalogue-scope';
import { Heading, queryFrom, url, type SearchParams } from '@/components/view';
import { ExportButton } from '@/components/actions';

export const dynamic = 'force-dynamic';
export async function generateMetadata({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  return pageMetadata('/downloads', 'Baixar dados',
    'Baixe os dados curriculares da BNCC, dos estados e do Distrito Federal em formatos para análise e reutilização.',
    await isIndexableSection(query));
}

export default async function Downloads({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  const { publication } = await listPublications(query);
  const fixed = { ...query, publication };
  const facetOptions = await listFacetOptions(publication);

  return <>
    <Heading title="Baixar dados">
      <p>Baixe os registros de uma edição inteira ou escolha quais entram no arquivo.</p>
    </Heading>
    <p><Link href={url('/publicacoes', { publication }) + '#edicao-' + encodeURIComponent(publication)}>Detalhes da edição selecionada <code>{publication}</code></Link></p>
    <Filters query={fixed} action="/downloads" facetOptions={facetOptions} compact />
    <CatalogueScope path="/downloads" query={fixed} options={facetOptions} />
    <section className="export-grid" aria-label="Formatos disponíveis">
      <article className="export-card">
        <h2>CSV para planilhas</h2>
        <p>Cada linha contém o tipo de registro, seu identificador e uma célula com os dados em JSON.</p>
        <ExportButton query={fixed} format="csv"/>
      </article>
      <article className="export-card">
        <h2>JSON para integração</h2>
        <p>Consulte a estrutura dos registros, as relações entre aprendizagens e as referências aos documentos.</p>
        <ExportButton query={fixed} format="json"/>
      </article>
    </section>
    <section className="prose">
      <h2>Como citar e reutilizar</h2>
      <p>Identifique o órgão responsável, o documento curricular, a página quando disponível e a edição do catálogo utilizada. As condições de uso dos textos variam conforme a fonte.</p>
      <p>Os enunciados que usam o vocabulário da Base Nacional Comum Curricular (BNCC) foram adaptados dos dados de bncc.dev, mantido pela Profy, sob a licença <a href="https://creativecommons.org/licenses/by/4.0/deed.pt-br">Creative Commons Atribuição 4.0 (CC BY 4.0)</a>.</p>
      <p><Link href={url('/fontes', { publication, uf: query.uf, stage: query.stage, edition: query.edition })}>Consultar fontes e condições de uso</Link></p>
    </section>
  </>;
}
