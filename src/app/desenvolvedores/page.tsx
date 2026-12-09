import { isIndexableEdition } from '@/domain/seo';
import { pageMetadata } from '@/shared/seo';
import Link from 'next/link';
import { listPublications } from '@/domain/service';
import { Heading, queryFrom, url, type SearchParams } from '@/components/view';

export const dynamic = 'force-dynamic';
export async function generateMetadata({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  return pageMetadata('/desenvolvedores', 'API e MCP',
    'Acesse a documentação da API e do servidor MCP para integrar dados da BNCC e dos currículos estaduais.',
    await isIndexableEdition(query.publication));
}

function configuredPublicUrl() {
  const parsed = new URL(process.env.PUBLIC_URL ?? 'http://localhost:3000');
  if (!['http:', 'https:'].includes(parsed.protocol) || parsed.username || parsed.password) {
    throw new Error('PUBLIC_URL deve ser uma URL pública http(s) sem credenciais.');
  }
  return parsed.origin;
}

function configuredLimit(name: string, fallback: number) {
  const value = Number(process.env[name] ?? fallback);
  return Number.isSafeInteger(value) && value > 0 ? value.toLocaleString('pt-BR') : 'indisponível';
}

export default async function Developers({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  const { publication } = await listPublications(query);
  const origin = configuredPublicUrl();
  const exampleUrl = url('/api/v1/aprendizagens', { publication, uf: 'SP', stage: 'EF', limit: 5 });
  const limits = {
    read: configuredLimit('PUBLIC_RATE_LIMIT', 600),
    exports: configuredLimit('EXPORT_RATE_LIMIT', 30),
    contributions: configuredLimit('CONTRIBUTION_RATE_LIMIT', 10),
  };

  return <>
    <Heading title="API e MCP">
      <p>Use a interface de programação (API) para consultar o catálogo em um aplicativo. Para conectar um assistente de inteligência artificial, use o <span lang="en">Model Context Protocol</span> (MCP). A consulta é pública e dispensa cadastro.</p>
    </Heading>
    <div className="prose">
      <section>
        <h2>Buscar aprendizagens pela API</h2>
        <p>Este exemplo retorna até cinco registros do Ensino Fundamental de São Paulo. Acrescente <code>q</code> para buscar um termo ou código da BNCC.</p>
        <pre><code>{`curl '${origin}${exampleUrl}'`}</code></pre>
        <p><a href={exampleUrl}>Consultar o exemplo de São Paulo em JSON</a> · <Link href={url('/desenvolvedores/openapi', { publication })}>Consultar a referência da API</Link></p>
      </section>
      <section>
        <h2>Identificar registros e percorrer resultados</h2>
        <p>Use <code>id</code> para identificar uma aprendizagem. O mesmo <code>code</code> pode aparecer em currículos diferentes. O parâmetro <code>publication</code> fixa a edição para que consultas e exportações usem os mesmos dados.</p>
        <p>Os registros estão em <code>data</code>. A busca retorna 25 por página e aceita até 100 com <code>limit</code>. Quando houver outra página, siga o endereço de <code>next</code>, que conserva os filtros e a edição.</p>
        <details>
          <summary>Exemplo de paginação em JavaScript</summary>
          <pre><code>{`let next = '${origin}${exampleUrl}';
while (next) {
  const response = await fetch(next);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error.message);
  for (const item of result.data) console.log(item.id, item.text);
  next = result.next ? new URL(result.next, next).href : '';
}`}</code></pre>
        </details>
      </section>
      <section>
        <h2>Conectar um cliente MCP</h2>
        <p>Adicione <code>{origin}/mcp</code> como servidor remoto com transporte Streamable HTTP. As ferramentas permitem buscar aprendizagens, comparar currículos e consultar fontes.</p>
        <details>
          <summary>Exemplo de configuração do cliente MCP</summary>
          <pre><code>{JSON.stringify({ mcpServers: { 'curriculos-abertos': { url: origin + '/mcp' } } }, null, 2)}</code></pre>
        </details>
      </section>
      <section>
        <h2>Limites de uso</h2>
        <ul>
          <li>{limits.read} consultas por minuto para a API e {limits.read} para o MCP.</li>
          <li>{limits.exports} pedidos de exportação por minuto.</li>
          <li>{limits.contributions} contribuições por hora.</li>
        </ul>
        <p>{process.env.TRUST_PROXY === 'true' ? 'Os limites se aplicam por cliente.' : 'Os clientes desta instalação compartilham os limites de cada operação.'} Em caso de resposta HTTP 429, aguarde o intervalo indicado em <code>Retry-After</code>.</p>
      </section>
      <section>
        <h2>Relações entre aprendizagens</h2>
        <p><code>relation_type</code> descreve o vínculo. Consulte <code>origin</code> para saber se o documento o declara ou se a associação vem de uma regra, interpretação ou sugestão automática. O campo <code>pedagogical_review_status</code> informa se houve revisão pedagógica.</p>
        <p><Link href={url('/publicacoes', { publication }) + '#edicao-' + encodeURIComponent(publication)}>Edições disponíveis</Link> · <Link href={url('/downloads', { publication })}>Baixar dados em CSV ou JSON</Link></p>
      </section>
    </div>
  </>;
}
