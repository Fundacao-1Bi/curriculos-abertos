# Beta nacional de ensino médio — contrato de entrega

Desde 30/11/2026, a entrega das 27 UFs segue o [fluxo do catálogo nacional](data-pipeline.md). Os critérios abaixo documentam as auditorias históricas de completude.

Marco autorizado em 16/11/2026: implementar a base cumulativa única e o aceite
separado da Formação Geral Básica do Ensino Médio nas 27 UFs. A implementação
não significa que a beta nacional foi validada, publicada ou implantada.

**Checkpoint documental de 16/11/2026:** a resolução de AM/PB avançou a
delimitação do envelope declarado para **24/27 UFs e 128/131 fontes**, em um
sucessor privado que só atualiza a aquisição de PB e reutiliza os 86 shards.
AP, BA e MA conservam lacunas de edição ou artefato. A revisão nacional
permanece incompleta; não há novo aceite de conteúdo. Consulte o
[checkpoint atual](evidence/em-delivery-20261116/fgb-resolution-20261116.md)
e o [levantamento anterior 22/27](evidence/em-delivery-20261116/fgb-boundary-20261116.md)
antes de repetir leituras ou preparar uma partição de fontes mistas.

## Base cumulativa e consulta

Todas as etapas continuam nos mesmos bundles e publicações. Fontes, IDs,
relações, contextos, censos, amostras e provas compatíveis são reutilizados.
Não há extração, corpus, banco ou cópia nacional exclusivos do ensino médio.
Uma alteração de item/fonte exige conferir portabilidade das provas afetadas;
aprovações antigas não são transportadas por flag.

A entrada `/ensino-medio` consulta `stage=EM` na publicação selecionada. Busca,
comparação, fontes e API usam a identidade dessa mesma publicação. Os cartões
das 27 UFs mostram disponibilidade de consulta, inclusive estados sem itens.
Esses indicadores não representam aprovação documental. O catálogo completo,
API e MCP mantêm o acesso às demais etapas. Os campos históricos `ready` e
`integral_ready` continuam avaliando a reconciliação integral de todas as
etapas, mesmo quando as contagens de `/api/v1/ufs?stage=EM` estão filtradas.

## Perfis independentes

| Perfil | Etapas exigidas | Contrato |
| --- | --- | --- |
| `progressive-em` | EM nas 27 UFs | Beta FGB, com delimitação documental pinada, núcleo validado e jornadas/operação verificadas |
| `progressive` | EI + EF + EM nas 27 UFs | Programa progressivo completo, preservado |
| `integral` | Todas as partes exigidas | Reconciliação integral e SourceWhole, preservados |

Os defaults antigos das CLIs são conservados para compatibilidade. A entrada
explícita do novo marco é `npm run release-check:em` ou `make release-check-em`.
Cada perfil escreve arquivos próprios. Nenhum deles muda `latest.json`,
`continuation.json`, o default do runtime ou o estado de publicação.

O denominador vem das declarações curriculares de fontes, nunca dos registros
que conseguiram ser extraídos. Uma UF sem EM continua no relatório como
pendência. Uma declaração de etapa adiada não dispensa schema, unicidade de
IDs, referências, hierarquia ou integridade das relações do corpus completo.

## MVP EM: posição dispensada e texto nacional reutilizável — 17/11/2026

O usuário autorizou dispensar posição detalhada no MVP `progressive-em` e
reutilizar os textos canônicos da BNCC para acelerar o trabalho. Esta revisão
não altera `progressive`, `integral`, `ready`, SourceWhole nem recibos históricos.
O corpus cumulativo, o inventário FGB e as 27 UFs continuam exigidos.

**Origem rastreável:** cada ocorrência estadual conserva fonte, hash do
artefato, página no PDF, seção quando disponível e código quando impresso, com
a associação à aprendizagem. Amostras PDF, censos e reutilização canônica
exigem página nesta implementação; seção isolada não é uma rota de aceite.
Etapa e área/componente necessários ao recorte continuam
identificados. Série, semestre, ordem de linha/célula e coordenadas não são
gates da beta EM. Preservar valores existentes; registrar valores desconhecidos
como tais, sem inferir organização estadual pelo código nacional. Geometria
fica disponível para resolver ambiguidade de associação ou defeito real.

**Reutilização canônica:** resolver o código por pertencimento exato ao catálogo
nacional versionado já presente no bundle, com vínculo ao registro nacional e
hash do texto. O registro distingue a origem nacional do enunciado da ocorrência
estadual, conserva a prova local e identifica o método/ator de confirmação.
Essa rota dispensa retranscrição e OCR integral do corpo nacional em cada UF.
Uma correspondência de formato, um booleano de sucesso ou a presença do código
num índice/contexto não comprovam que a fonte reproduz a habilidade.

Variantes locais, sufixos estaduais, ampliações, redações divergentes e
contextos conservam seus dados e passam por revisão dirigida. Não sobrescrever
o texto estadual pela mera igualdade de código. Comparação automática do texto
nativo ajuda a separar reproduções e exceções; texto do catálogo tem origem
nacional explícita, sem alegação de transcrição literal estadual não realizada.

Os verificadores devem reconhecer estas regras exclusivamente no perfil EM e
informar qual método sustentou cada aprovação. Provas inválidas continuam
inválidas; a dispensa de posição detalhada não resolve fonte incorreta, código
ambíguo, lacuna de conteúdo ou ausência de revisão FGB. As rotas históricas
documentadas abaixo conservam suas versões e significado; não é necessário
produzir uma atestação geométrica histórica para usar o novo contrato EM.

### Declaração de reutilização BNCC

A amostra declara `canonical_bncc_reuse`, versão
`national-bncc-reference/1`. A declaração vincula código nacional exato,
registro nacional atual, hash do texto, versão/commit do catálogo e ocorrência
estadual à amostra. Os métodos são:

- `native-page-code-and-canonical-text/1`: conferir o hash do PDF estadual,
  o código como token completo e o corpo canônico na mesma página nativa;
- `reviewed-national-occurrence/1`: conferir uma revisão externa pinada da
  ocorrência estadual, inclusive em fonte imagem, sem exigir bbox ou ordinal.

As funções de preparação `prepare_native_reuse` e `prepare_native_proposal`
preparam declarações/propostas contra o catálogo e o PDF; `prepare_native_proposal`
retorna `proposed_not_applied`. Não alteram o corpus nem concedem aceite.
Redação estadual divergente exige proposta e revisão
próprias. A avaliação deve validar a declaração completa; sua presença isolada
não é prova e não permite substituir silenciosamente um texto local.

### Migração da entrada e limites da implementação

Alterações no código ou nos documentos pinados tornam a entrada de 16/11
incompatível com a retomada automática pelo verificador. Conservar o JSON e
suas evidências originais e preparar um **novo checkpoint reconciliado**, com
hashes atuais, linhagem, candidato/base explícitos e provas compatíveis com o
perfil. Falha de hash não autoriza regravar o pin histórico. O último sucessor
deve ser escolhido por linhagem verificada, sem reaplicar deltas já integrados.

A implementação desta revisão não equivale a executá-la contra o candidato,
aprovar novos recortes ou concluir as 27 UFs. Uma avaliação posterior precisa
gravar novo relatório com o perfil e o contrato usados. Publicação, banco,
`latest`, `continuation` e default conservam suas autorizações próprias.

### PDFs para revisão e OCR em EM

Selecione a fonte pelo ID e pelo manifesto pinado do lote. Prepare uma cópia de
trabalho antes de abrir um visualizador ou executar OCR.

```sh
var/venv-pipeline/bin/python pipeline/source_pdf_workspace.py review \
  --manifest MANIFESTO --manifest-sha256 SHA256 --source FONTE --job-id REVISAO

TESSDATA_PREFIX="$PWD/var/tessdata" var/venv-pipeline/bin/python pipeline/source_pdf_workspace.py ocr \
  --manifest MANIFESTO --manifest-sha256 SHA256 --source FONTE --job-id OCR \
  --page 118 --page 121
```

O primeiro uso verifica o hash e conserva a versão em
`var/source-pdfs/<sha256>/source.pdf`, em uma pasta sem permissão de escrita.
O caminho de uso fica em `var/jobs/<job-id>/source-work.pdf`, com cópia
independente e retenção registrada. Rotacione e anote somente essa cópia.
O OCR cria uma cópia nova e usa apenas páginas indicadas. Seus resultados ficam
em `ocr.jsonl`. Aplique a política de recursos antes de iniciar extração ou OCR.

O gate EM prefere a versão protegida. Enquanto uma versão ainda estiver por
migrar, ele confere o caminho declarado pelo manifesto. Se houver diferença,
compare as versões em cópias de trabalho e verifique se houve mudança na edição
ou apenas na apresentação. Uma cópia recuperada conhecida pode ser indicada
explicitamente com `--recovered-copy`, desde que corresponda byte a byte ao
manifesto. Uma edição distinta precisa de declaração e evidência próprias.

## Delimitação FGB: versões do contrato

A versão 1 exige todos os recortes EM do inventário existente. Itinerários,
eletivas e formação técnica continuam no envelope até uma futura partição
documental provar a completude de sua separação. Classificar uma parte como
`outside_fgb` nesta versão documenta seu papel; **não a exclui do aceite**.
Isso evita reduzir silenciosamente o denominador e mantém o trabalho existente.

A delimitação é uma revisão independente por fonte e recorte, vinculada a:

- identidade e SHA-256 do bundle cumulativo;
- hash canônico do inventário efetivo, após aplicar o overlay de censo;
- lista exata das UFs, fontes EM e componentes ou organizações equivalentes;
- hash do PDF, páginas e trechos de evidência conferidos no original;
- responsável, método, data e justificativa da classificação FGB/mista/externa.

O arquivo JSON de revisão usa `schema: "curriculos/em-delivery-scope/1"` e
campos obrigatórios:

```json
{
  "schema": "curriculos/em-delivery-scope/1",
  "profile": "progressive-em",
  "curriculum_part": "formacao_geral_basica",
  "publication": "ID_DA_PUBLICACAO_AVALIADA",
  "bundle_sha256": "SHA256_DOS_BYTES_DO_MANIFESTO",
  "inventory_sha256": "SHA256_DO_INVENTARIO_EFETIVO_CANONICO",
  "required_ufs": ["LISTA_COMPLETA_DAS_27_UFS"],
  "reviewer": "RESPONSAVEL_PELA_REVISAO_DOCUMENTAL",
  "method": "METODO_REAL_DA_REVISAO",
  "reviewed_at": "DATA_REAL_DA_REVISAO",
  "independent_of_extraction": true,
  "sources": [{
    "source_id": "ID_DA_FONTE",
    "artifact_sha256": "SHA256_DO_PDF",
    "scopes": [{
      "component": "COMPONENTE_EXATO_OU_NULL",
      "part": "mixed",
      "rationale": "JUSTIFICATIVA_DOCUMENTAL_DA_CLASSIFICACAO",
      "evidence": [{"source_id": "ID_DA_FONTE", "page": 1, "excerpt": "TRECHO_CONFERIDO"}]
    }]
  }]
}
```

O exemplo é somente estrutural e não constitui revisão válida. `part` aceita
`fgb`, `mixed` ou `outside_fgb`; `component` usa `null` JSON quando o inventário
declara organização integrada. Todas as fontes e recortes EM devem constar,
sem duplicação. Cada UF precisa de uma fonte com FGB ou conteúdo misto. O hash
do inventário usa JSON UTF-8, chaves ordenadas, separadores `,`/`:`, sem espaços
extras e sem escape ASCII; ele vincula a ordem integral da lista de fontes.
O hash fixa a revisão, mas não substitui o juízo documental do responsável.

`reviewed_at` usa a data ISO `AAAA-MM-DD`. Não use uma data fictícia para
representar revisão ainda não realizada.

Revisão ausente produz `delivery_scope.status=pending`; inválida produz
`invalid`. Ambas reprovam `EM-SCOPE/ESC-02` e o aceite FGB. As contagens técnicas
dos recortes EM continuam visíveis e separadas desse aceite. Não foi fabricada
uma revisão FGB das 27 UFs nesta implementação de software.

### Partição revisada por declaração de fonte — versão 2

A preparação da long run de 16/11 usa `curriculos/em-delivery-scope/2`.
A estrutura da versão 1 é conservada; o campo opcional
`additional_fgb_sources` lista complementos curriculares EM que a revisão
comprovou indispensáveis à FGB. Eles precisam estar vinculados ao mesmo PDF
no inventário e no candidato e ter todas as declarações revisadas como FGB
ou mistas. Não há mudança automática de papel no inventário nem no corpus.
Os doze organizadores FGB de PE entram dessa forma no aceite.

Somente uma declaração exata `fonte + UF + EM + componente`, revisada como
`outside_fgb` com âncoras válidas, pode ser adiada. Documentos mistos continuam
integralmente exigidos nessa unidade; esta versão não aplica filtros por
página ou item. Uma fonte sem revisão continua obrigatória. No gate v2, um PDF
ausente ou com SHA-256 divergente invalida a delimitação daquela fonte. O
relatório emite aviso com fonte, UF, caminho, hash esperado e observado quando
disponível. A fonte permanece exigida e pendente, sem autorizar exclusões. As
provas válidas das demais UFs continuam contando. Uma partição inconsistente
ou outra falha na verificação da evidência continua sujeita à rejeição integral.

O relatório registra `deferred_source_scopes`, `additional_fgb_sources`,
`reviewed_ufs`, fontes ausentes, denominador anterior e declarações exigidas.
`source_partition_validated` comprova a aplicação das provas apresentadas;
não significa revisão completa das 27 UFs. O `status` nacional permanece
`pending` enquanto houver fonte ou UF sem revisão. Os indicadores FGB por UF
exigem conjuntamente revisão daquela UF e seus recortes tecnicamente aprovados.
Integridade estrutural e dependências continuam verificadas no universo completo.

O baseline real dessa preparação preservou os 14 recortes de CE/PA/SP e
passou a exigir 129 recortes FGB conservadores (155 declarações de fonte),
com 102 declarações comprovadamente externas adiadas. O envelope ampliado
com PE tinha 144 recortes/257 declarações. A diferença é escopo documentado,
não novo conteúdo consolidado. A entrada executável e os resultados finais
ficam no [roteiro EM](long-run-em-20261116.md).

### Evidência de organização documental em imagem

Uma âncora pode declarar explicitamente
`visual_boundary_attestation: {"path": "...", "sha256": "..."}`. O contrato
`curriculos/fgb-visual-boundary-attestation/1` fixa fonte, hash do PDF, página,
região, transcrição e raster RGB144dpi reproduzível, mais um parecer pinado de
revisor distinto. O parecer identifica seu juízo textual e o hash do conteúdo
completo da atestação. Datas, dimensões e pixels são conferidos pelo verificador.

Essa prova se restringe a cabeçalho ou parágrafo de organização documental.
Não substitui censo, amostras ou SourceWhole, nem transforma a fonte imagem em
texto nativo. Literalidade e posição continuam sujeitas ao contrato histórico
da rota; a beta EM pode usar a reutilização canônica e a dispensa de posição
detalhada descritas acima. Uma
prova visual explicitamente presente e inválida reprova a âncora, mesmo se
outro fallback poderia encontrar texto. Âncoras sem o campo visual conservam
o fluxo nativo/OCR anterior. O pacote AM desta rodada usa autor e peer reais,
ambos identificados como agentes automatizados.

Dependências são validadas contra o universo documental completo. Somente uma
dependência com revisão e alcance explícito exclusivamente em EI/EF pode ser
adiada. As ambíguas, transversais e essenciais a EM continuam bloqueantes.

## Atestações de amostra SE EM — rota versionada preservada

Esta seção registra a rota específica anterior à revisão MVP de 17/11; seus
recibos e campos continuam preservados. Novas avaliações EM podem usar o
contrato acima, sem produzir posição detalhada para satisfazer esta rota.

O perfil progressivo reconhece uma rota específica para atestação fonte-nível
da candidata ca-b955 (manifest SHA-256
`9b59ceb5a26733cd1dadaed8cfc874ea49a873a5e3d3f4120aee96773825dc5f`). Os
registros externos não reescrevem `verification.samples`: prendem o hash
canônico da amostra e do item atuais, texto, posições, evidências, fonte/PDF,
escopo, página, censo/unidade, método e ator originais, além da revisão visual
independente com data e veredito. Qualquer divergência, pin obsoleto, versão
desconhecida ou escopo diferente reprova a prova. As rotas aceitas são
`source-census-position-visual/1` e `source-visual-transcription/1`; ambas são
específicas para SE/EM e não alteram as rotas genéricas.

Posição documental não seleciona uma amostra. Para contar cobertura, a prova
precisa também vincular o item ao replay pinado do seletor sobre o universo
completo atual. CHS101 p.150 não está no replay; pode aparecer como
`supplemental_manual_not_for_stratum_coverage`, sem ser contado em qualquer
estrato e sem inventar método, ator ou justificativa histórica de seleção.
Uma nova seleção manual só pode contar com contrato próprio aceito. A validação
completa de `progressive_census` e a presença de amostra em cada estrato
declarado continuam obrigatórias.

As transcrições fonte-visuais de p.40, p.79 e p.80 mantêm
`literal_text_in_page=false` e prendem ocorrência/localizador visual, texto e
item atuais, pacote de proposta e parecer independente item-a-item do pós-
imagem. Para LP40 p.79, o travessão confirmado visualmente prevalece sobre a
transcrição antiga discrepante; o registro antigo permanece como evidência
superada. A revisão visual/censo não substitui a prova tipográfica aceita nem
o censo integral de escopo.

Este código define e testa o contrato; não há sidecar de aceite fonte-nível
admitido para ca-b955. Os dossiês e pareceres atuais continuam evidência
detached, não aprovação. Sem sidecar completo e aceito, as amostras SE EM
permanecem pendentes e o perfil não fica verde por essa rota.

## Comandos

Somente diagnóstico de dados, reutilizando um bundle e overlay existentes,
sem extração ou composição:

```sh
var/venv-pipeline/bin/python pipeline/release_check.py \
  --profile progressive-em \
  --bundle CAMINHO_DO_MANIFESTO_CUMULATIVO \
  --inventory-overlay CAMINHO_DO_OVERLAY \
  --inventory-overlay-sha256 SHA256_DO_OVERLAY \
  --delivery-scope CAMINHO_DA_REVISAO_FGB \
  --delivery-scope-sha256 SHA256_DA_REVISAO_FGB \
  --as-of AAAA-MM-DD \
  --output CAMINHO_NOVO_DO_RELATORIO.json --json
```

O overlay é necessário quando o candidato depende dele. A ausência de revisão
FGB pode ser diagnosticada omitindo as duas opções `--delivery-scope*`; não
concede aprovação. Use a data real, caminhos e hashes conferidos. Uma saída
EM existente é recusada para preservar evidência histórica.

Para avaliar o produto e suas jornadas, passe os mesmos inputs ao wrapper:

```sh
npm run release-check:em -- \
  --bundle CAMINHO_DO_MANIFESTO_CUMULATIVO \
  --inventory-overlay CAMINHO_DO_OVERLAY \
  --inventory-overlay-sha256 SHA256_DO_OVERLAY \
  --delivery-scope CAMINHO_DA_REVISAO_FGB \
  --delivery-scope-sha256 SHA256_DA_REVISAO_FGB \
  --data-output CAMINHO_NOVO_DO_DIAGNOSTICO.json \
  --output CAMINHO_NOVO_DO_ACEITE.json
```

O wrapper conserva as exigências operacionais. O JSON/Markdown separa etapas
exigidas e adiadas, contadores técnicos, estado da delimitação FGB, identidade
da publicação e resultado de entrega. A aprovação EM não concede ACE-01,
aprovação do programa completo ou implantação.

## Continuidade preservada

A entrada histórica da long run FGB EM é o [roteiro de 16/11](long-run-em-20261116.md),
com sucessor privado e baseline pinados em seu checkpoint. Após a revisão de
17/11, a retomada exige o novo checkpoint reconciliado descrito acima.
A origem progressiva
`ca-072b72d738a73f0c9603` e seu overlay continuam preservados em
[progressive-resume-20261108.json](evidence/progressive-resume-20261108.json).
O relatório histórico desse pin registra CE/PA/SP, 73/494 recortes completos
e 14/132 recortes EM. São números históricos, não resultado de um novo gate.

A base comum de 05/11 e o aceite integral de SP conservam seus papéis. Os
deltas SE preparados na rodada encerrada também permanecem preservados e
pendentes de integração. A mudança de perfil não resolve automaticamente o
produtor de recibos nem dispensa as guardas de recursos para uma futura run.

## Verificação da implementação original das etapas 1 e 2

Este registro antecede a preparação da long run e sua prova real de composição.
Os resultados posteriores estão no [roteiro atual](long-run-em-20261116.md).

Em 16/11/2026 passaram 66 testes Python e 22 testes TypeScript selecionados,
checagem de tipos e ESLint nos arquivos alterados. Os testes incluem
contraexemplos de UF/etapa ausente, duplicações, dependências transversais,
inventário FGB ausente ou divergente, preservação dos perfis anteriores,
imutabilidade dos relatórios e renderização do catálogo EM com SQL simulado.
A revisão cruzada foi automatizada por agentes distintos dos autores.

Os hashes de 12 inputs/pins foram comparados antes e depois e permaneceram
iguais. Não houve extração, composição, candidato, export, banco, build,
execução de gate nacional real, publicação ou deploy nesta implementação.
Não há evidência nova de validação FGB das 27 UFs ou de jornada no runtime.
O [registro da verificação](evidence/em-delivery-20261116/implementation-verification.json)
fixa comandos, hashes e limites para a próxima retomada.
