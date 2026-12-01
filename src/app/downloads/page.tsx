import Link from 'next/link';
import { listPublications } from '@/domain/service';
import { Heading, Filters, queryFrom, url, type SearchParams } from '@/components/view';
import { ExportButton } from '@/components/actions';

export const dynamic = 'force-dynamic';
export const metadata = { title: 'Baixar dados' };

export default async function Downloads({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  const { publication } = await listPublications(query);
  const fixed = { ...query, publication };

  return <>
    <Heading title="Baixar dados">
      <p>Baixe os registros de uma edição inteira ou escolha quais entram no arquivo.</p>
    </Heading>
    <p>Edição selecionada · <Link href={url('/publicacoes', { publication }) + '#edicao-' + encodeURIComponent(publication)}>{publication}</Link></p>
    <Filters query={fixed} action="/downloads" compact/>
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
      <p>Os enunciados que usam o vocabulário da BNCC foram adaptados dos dados de bncc.dev, mantido pela Profy, sob a licença <a href="https://creativecommons.org/licenses/by/4.0/deed.pt-br">CC BY 4.0</a>.</p>
      <p><Link href={url('/fontes', { publication, uf: query.uf, stage: query.stage, edition: query.edition })}>Consultar fontes e condições de uso</Link></p>
    </section>
  </>;
}
