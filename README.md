# Currículos Abertos

Consulta e integração de referenciais curriculares brasileiros, com portal em português, API REST, MCP oficial, downloads versionados e curadoria autenticada. Código de autoria do projeto sob MIT; dependências e materiais de terceiros têm condições próprias. Detalhes em [DATA-RIGHTS.md](DATA-RIGHTS.md) e em cada fonte.

O catálogo reúne os referenciais estaduais das 27 UFs. O Ensino Fundamental e o Ensino Médio partem de 54 arquivos estaduais e incluem capacidades, habilidades e objetivos com ou sem código impresso. A Educação Infantil reúne registros do acervo anterior e transcrições dos organizadores estaduais. Os índices de fontes e as tabelas de referência da BNCC estão em `data/catalogo/`. As associações e os localizadores disponíveis acompanham os registros. O [histórico das edições](docs/data-pipeline.md) descreve as incorporações e os limites documentais.

## Acesso público

O portal está em [curriculos-abertos.fundacao1bi.com.br](https://curriculos-abertos.fundacao1bi.com.br). A [prontidão da instalação](https://curriculos-abertos.fundacao1bi.com.br/api/ready) identifica a edição ativa. Consulte o [manual da implantação na AWS](infra/production/README.md) para publicar uma revisão ou recuperar o serviço.

## Executar

Use Docker Engine com Compose v2, Node.js 22, 24 ou 25, npm 11 e Make. Execute os comandos na raiz do repositório.

**Para experimentar a partir deste clone**, a edição histórica `ca-7d302a9c674a97b83278` acompanha o repositório com suas partes e checksums. Em uma instalação nova:

```sh
npm ci
make bootstrap DATA_BUNDLE=data/bundles/ca-7d302a9c674a97b83278.manifest.json
```

**Para instalar a edição nacional indicada em `data/bundles/latest.json`**, recupere o pacote de distribuição com acesso autorizado ao bucket de releases, seguindo as [instruções de instalação](docs/restaurar-catalogo-nacional.md). Em uma instalação nova:

```sh
npm ci
make bootstrap
```

Para criar uma conta local de administração:

```sh
make admin-create EMAIL=seu-email NAME='Seu nome' ACTOR_TYPE=human
```

A criação do administrador lê senha por stdin; nunca há senha padrão. Execute manualmente para uma pessoa; automações devem usar `ACTOR_TYPE=automated`. O bootstrap gera `.env` local privado com segredos aleatórios somente quando ausente, aplica migrations e importa o bundle pronto sem coletar novamente as fontes. Uma nova execução preserva publicações existentes. Não grave `.env` no Git.

- Portal: <http://localhost:3000>
- API: <http://localhost:3000/api/v1/publicacoes>
- OpenAPI navegável: <http://localhost:3000/desenvolvedores/openapi>
- MCP Streamable HTTP: <http://localhost:3000/mcp>
- Administração: <http://localhost:3000/admin>
- Liveness/readiness: `/api/health` e `/api/ready`.

```sh
make up
make verify
make down
```

## Dados e manutenção

Para reconstruir e servir o catálogo a partir das entradas locais, use os dois comandos abaixo.

```sh
make data-ingest
make data-import
```

O primeiro comando gera o artefato e atualiza `data/bundles/latest.json`. O segundo importa esse artefato no PostgreSQL e o torna a publicação consultada pelo portal, pela API e pelo MCP. Publicações anteriores continuam acessíveis pelo ID. O bootstrap de um banco vazio também usa `latest.json`. Em uma instalação que já tem dados, use `make data-import` para mudar a publicação servida.

A carga também pode receber a saída v1 de uma nova extração.

```sh
npm run data:ingest -- --input ../extracao-simples-bnccs-curriculos-nacional/jsons-v1
make data-import
```

Para usar outra seleção de Educação Infantil ou outras tabelas nacionais, passe `--infantil DIRETORIO` ou `--national DIRETORIO`. Para importar uma edição específica, use `make data-import DATA_BUNDLE=data/bundles/ID.manifest.json`. A atualização por PDF lê a camada de texto de uma única fonte e etapa. Consulte [os comandos e os requisitos de Python](docs/data-pipeline.md).

```sh
make sources-check
make backup
make restore BACKUP=var/backups/ARQUIVO.tar.gz RESTORE_DB=curriculos_restore_check
make admin-reset EMAIL=seu-email
```

As auditorias documentais históricas continuam disponíveis por perfil com `npm run release-check:progressive`, `npm run release-check:em` e `npm run release-check:integral`. São análises opcionais que podem orientar revisões posteriores.

## Integração

```sh
curl -fsS 'http://localhost:3000/api/v1/aprendizagens?q=EF01MA01&limit=2'
curl -fsS -H 'Content-Type: application/json' \
  -d '{"ufs":["SP","PE","MG"],"stage":"EF","limit":10}' \
  http://localhost:3000/api/v1/comparacoes
```

Fixe `publication` retornada nas próximas consultas, páginas e exports. Um código pode ocorrer em diversas fontes; o ID canônico é a chave de integração. Referência BNCC comum não demonstra equivalência integral nem ausência de ensino onde não houver mapeamento.

```sh
node --env-file=.env --import tsx scripts/mcp-verify.ts --stdio
```

Configurações do cliente, negociação, ferramentas e limites estão em [docs/api-mcp.md](docs/api-mcp.md). MCP é somente leitura; não há SQL, shell, proxy livre, importação de conteúdos privados ou diagnóstico de acervo.

## Desenvolvimento e verificação

Antes de executar os comandos abaixo, consulte a
[política de disco e ciclo de vida dos experimentos](docs/storage-policy.md)
e as [diretrizes operacionais do projeto](https://github.com/Fundacao-1Bi/curriculos-abertos/blob/ced5999383789c9f89b502f8187c4bef0305d6b8/AGENTS.md). Ela exige orçamento, uma operação pesada por vez,
registro dos recursos antes da criação e decisão de retenção ao encerrar.
O executor comum protege as entradas de QA listadas na política. Builds,
extrações e comandos manuais fora dessas entradas ainda exigem coordenação
explícita. Para inspecionar execuções e retenções:

```sh
node --import tsx scripts/qa-executor.ts list
```

```sh
npm run typecheck
npm run lint
npm test
npm run build
npx tsx scripts/api-verify.ts
node --env-file=.env --import tsx scripts/mcp-verify.ts --stdio
npx playwright test
npx tsx scripts/qa-performance.ts
npx tsx scripts/qa-production.ts
npx tsx scripts/qa-reimport.ts
npx tsx scripts/qa-recovery.ts
```

`npm test` cria banco isolado e executa integração PostgreSQL real. Instalação limpa/reinício/recuperação usam projetos Compose descartáveis separados. As evidências de QA ficam em `docs/evidence/`; existir um script não prova execução. Para desenvolvimento local com o banco Compose: `node --env-file=.env --import tsx scripts/local-run.ts -- npm run dev`.

Arquitetura e contratos: [docs/architecture.md](docs/architecture.md). Especificação de aceite por perfil: [docs/requirements.md](docs/requirements.md). Entrega e granularidade: [docs/delivery-policy.md](docs/delivery-policy.md). Progresso e ponto de retomada: [docs/progress.md](docs/progress.md). Contribuições: [CONTRIBUTING.md](CONTRIBUTING.md).
