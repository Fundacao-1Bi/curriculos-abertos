import { isIndexableEdition } from '@/domain/seo';
import { pageMetadata } from '@/shared/seo';
import Link from 'next/link';
import { openapi } from '@/mcp/openapi';
import { Heading, queryFrom, row, rows, string, url, type SearchParams } from '@/components/view';

export const dynamic = 'force-dynamic';
export async function generateMetadata({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  return pageMetadata('/desenvolvedores/openapi', 'Referência da API',
    'Consulte os parâmetros, respostas e erros da API de Currículos Abertos.',
    await isIndexableEdition(query.publication));
}

export default async function OpenApiReference({ searchParams }: { searchParams: SearchParams }) {
  const { publication } = await queryFrom(searchParams);
  const paths = Object.entries(openapi.paths);
  const schemas = Object.entries(openapi.components.schemas);

  return <>
    <Link href={url('/desenvolvedores', { publication })} className="back-link"><span aria-hidden="true">← </span>Voltar à documentação da API e do MCP</Link>
    <Heading title="Referência da API">
      <p>Consulte os parâmetros, formatos de resposta e erros de cada operação. Todos os caminhos usam o prefixo <code>/api/v1</code>.</p>
    </Heading>
    <p><a href="/api/v1/openapi.json">Abrir especificação OpenAPI em JSON</a></p>
    <nav className="toolbar" aria-label="Índice das operações">
      {paths.map(([path]) => <a key={path} href={'#' + encodeURIComponent(path)}><code>{path}</code></a>)}
    </nav>
    {paths.map(([path, methods]) => <section className="detail-block" key={path}>
      <h2 id={path} tabIndex={-1}><code>{path}</code></h2>
      {Object.entries(methods).map(([method, value]) => {
        const op = row(value);
        const parameters = rows(op.parameters);
        const operation = method.toUpperCase() + ' ' + path;
        const context = <span className="sr-only"> de {operation}</span>;
        return <article key={method}>
          <h3><code>{method.toUpperCase()}</code> · {string(op.summary)}</h3>
          {method === 'get' && !path.includes('{') && <p><a href={url('/api/v1' + path, { publication })}>Consultar <code>{path}</code> em JSON</a></p>}
          {parameters.length > 0 && <details>
            <summary>Parâmetros{context}</summary>
            <div className="table-scroll" tabIndex={0} role="region" aria-label={'Parâmetros de ' + operation}>
              <table><caption>Parâmetros de {operation}</caption>
                <thead><tr><th scope="col">Nome</th><th scope="col">Local</th><th scope="col">Obrigatório</th><th scope="col">Esquema</th></tr></thead>
                <tbody>{parameters.map(p => <tr key={String(p.name)}>
                  <th scope="row"><code style={{ textTransform: 'none' }}>{string(p.name)}</code></th><td>{string(p.in)}</td>
                  <td>{p.required ? 'Sim' : 'Não'}</td><td><code>{JSON.stringify(p.schema)}</code></td>
                </tr>)}</tbody>
              </table>
            </div>
          </details>}
          {Boolean(op.requestBody) && <details><summary>Corpo da requisição{context}</summary><pre>{JSON.stringify(op.requestBody, null, 2)}</pre></details>}
          <details><summary>Respostas e erros{context}</summary><pre>{JSON.stringify(op.responses, null, 2)}</pre></details>
        </article>;
      })}
    </section>)}
    <section className="section">
      <h2>Esquemas de dados</h2>
      {schemas.map(([name, schema]) => <details key={name} id={'schema-' + name}><summary>{name}</summary><pre>{JSON.stringify(schema, null, 2)}</pre></details>)}
    </section>
  </>;
}
