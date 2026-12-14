# Consolidação do catálogo nacional

O catálogo usa um arquivo JSON v1 por UF e etapa de Ensino Fundamental ou Ensino Médio. A cópia de entrada fica em `data/catalogo/estados`. Os arquivos de Educação Infantil em `data/catalogo/infantil` reúnem registros do acervo anterior e transcrições diretas dos organizadores estaduais. As três tabelas nacionais da BNCC e seu complemento de Computação ficam em `data/catalogo/br`. Para incorporar uma revisão, atualize os arquivos correspondentes e gere uma edição.

Um objetivo local pode ter `codigo: null` em qualquer etapa. Preserve o `id` da ocorrência, o `tipo` documental, a redação estadual, a fonte e as páginas físicas. `posicoes` e `evidencias` podem registrar os cabeçalhos, os fragmentos e as caixas de uma célula multipágina. A mesma redação pode ter ocorrências distintas por ano, fonte ou célula. O catálogo distingue o código impresso na habilidade, a referência em coluna própria, a adoção coletiva pela UF e a associação inferida a partir de uma capacidade.

```sh
make data-ingest
make data-import
```

Em uma máquina nova, a consolidação precisa de Python e jsonschema. Para preparar o ambiente, use `python3.11 -m venv .venv` e `.venv/bin/pip install jsonschema==4.25.1`. A atualização por PDF também usa PyMuPDF, disponível com `.venv/bin/pip install PyMuPDF==1.26.7`.

A primeira etapa roda no host e produz o artefato de distribuição indicado em `data/bundles/latest.json`. A importação instala a edição como padrão no PostgreSQL. Em um banco vazio, `make bootstrap` instala o mesmo artefato. Em um banco com dados, `make data-import` faz a troca mantendo as edições anteriores.

Para usar outra cópia dos dados, informe o diretório com os 54 JSONs v1 em `--input` ou o diretório das tabelas nacionais em `--national`. Use `--infantil DIRETORIO` para substituir também a seleção de EI. Cada diretório estadual contém seu `fontes.json` e os arquivos por UF e etapa. As opções também funcionam com `scripts/data-ingest.sh`.

```sh
npm run data:ingest -- --input ../extracao-simples-bnccs-curriculos-nacional/jsons-v1
```

A Educação Infantil começou pela seleção de objetivos e direitos de aprendizagem da publicação `ca-072b72d738a73f0c9603`. As correções e transcrições posteriores ficam nos arquivos de `data/catalogo/infantil` e entram em `make data-ingest`. Para comparar com a seleção inicial, execute `python3 scripts/catalogo-infantil.py` com o acervo histórico disponível. O resultado dessa reprodução fica em `var/catalogo-infantil-historico`.

## Conteúdo da edição inicial

| Etapa | UFs com registros | Registros estaduais |
| --- | ---: | ---: |
| Educação Infantil | 27 | 7.195 |
| Ensino Fundamental | 27 | 41.352 |
| Ensino Médio | 27 | 8.305 |

A contagem é por ocorrência. Uma habilidade pode aparecer em mais de um ano, documento ou UF. Na EI, a edição inicial tinha 7.165 objetivos e 30 direitos de aprendizagem do Rio de Janeiro. O vocabulário nacional tem outros 1.721 registros. Nas entradas iniciais, 275 ocorrências estavam sem página física e, entre elas, 236 estavam sem documento primário identificado. O EF do Distrito Federal cobria apenas Língua Inglesa. No EF do Acre, 193 códigos distintos foram associados por inferência a capacidades estaduais.

## Recuperação documental de 30 de novembro de 2026

Em 1º de dezembro de 2026, a instalação local passou a servir a edição `ca-681dc2f1b59d4492c64b`. A API confirmou os totais das três etapas nas 27 UFs. No portal, as páginas do Acre e de Santa Catarina exibiram 1.167 e 2.057 registros, respectivamente. A edição anterior, `ca-72affecd7639bc158e19`, segue consultável pelo parâmetro `publication`. [Registro da ativação e das verificações](evidence/catalogo-ativacao-20261201.json)

Os arquivos estaduais passaram de 56.852 para 65.156 ocorrências. Os 56.852 identificadores anteriores foram preservados. Os cinco maiores acréscimos ocorreram no Fundamental de PR (+2.029), DF (+2.006), SC (+1.342), PB (+1.239) e AC (+648). Os quadros dessas redes trazem objetivos, capacidades e habilidades com redação própria, inclusive em células sem código.

| Etapa | Antes | Acréscimo | Após a revisão |
| --- | ---: | ---: | ---: |
| Educação Infantil | 7.195 | 115 | 7.310 |
| Ensino Fundamental | 41.352 | 7.997 | 49.349 |
| Ensino Médio | 8.305 | 192 | 8.497 |

Todos os registros estaduais passaram a ter fonte e página física. Na revisão de Alagoas e Pernambuco, a fonte identificada é um exemplar que contém a redação e o código. Quando há mais de um exemplar, o registro indica a escolha documental da curadoria. O balanço inclui as contagens das 27 UFs por etapa e os hashes dos 37 PDFs conferidos para os registros incorporados ou corrigidos. [Balanço e fontes](https://github.com/Fundacao-1Bi/curriculos-abertos/blob/ced5999383789c9f89b502f8187c4bef0305d6b8/docs/evidence/catalogo-recuperacao-20261130.json)

A mediana das 27 UFs, somadas as três etapas, passou de 2.023 para 2.171 ocorrências. Santa Catarina chegou a 2.057, e o Acre a 1.167. Acre, Tocantins (1.346) e Roraima (1.485) têm os três menores totais após a revisão. Na edição ativada, o Fundamental tinha 905 de 1.213 ocorrências de Roraima e 434 de 1.065 do Tocantins sem componente identificado.

Em 1º de dezembro, a revisão dos arquivos de entrada identificou o componente das 1.339 ocorrências. A sigla do código orientou a busca, e a seção ou o cabeçalho nas páginas físicas confirmou a disciplina estadual. Em Roraima, 84 habilidades com a sigla local `LE` pertencem a Língua Espanhola. No Tocantins, foram preservados cinco códigos com sufixo estadual. O carregador reconheceu todas as disciplinas corrigidas. [Contagens, páginas e fontes da revisão](evidence/catalogo-componentes-rr-to-20261201.json)

Em 3 de dezembro, a comparação entre os enunciados estaduais e a BNCC nacional em EF e EM motivou uma revisão de 41 textos e a recuperação de 26 ocorrências. O arquivo `revisoes-texto.json` acompanha as entradas estaduais. A consolidação verifica o hash do registro original e da edição da fonte antes de aplicar cada alteração. Uma entrada com `"tipo_revisao": "quebra_de_linha"` vale também para registros com `evidencias`. Ela só remove separações `X- y` que o `raw_text` da evidência mostra em fim de linha e conserva os trechos literais. [Método, contagens e fontes conferidas](evidence/auditoria-enunciados-bncc-20261203.md)

Na EI do Rio de Janeiro, as páginas físicas 35 a 110 do referencial apresentam seis direitos em cada um dos cinco campos de experiência e remetem à BNCC para as faixas etárias. No Acre, 291 capacidades ainda preservavam separações tipográficas de linha do PDF. Em 14 de dezembro, 279 delas foram revisadas, com cada separação conferida no trecho bruto da página. As demais continuam pendentes. [Método e pendências](evidence/acre-quebras-linha-20261214.md) Nessa rodada, a aquisição dos quadros integrais de Educação Digital do Maranhão e do Acre ficou pendente. No caderno maranhense de Ensino Médio, as buscas tampouco localizaram as grafias `EM13CHS405` e `EM13CH101`.

## Associações à BNCC no Distrito Federal

O catálogo atribui o código nacional quando os enunciados coincidem após normalização de caixa, acentos, espaços e pontuação, com etapa e posição curricular compatíveis. Para equivalências com outra redação, o catálogo acrescenta o sufixo `DF` ao código nacional. Os registros mantêm o enunciado, o identificador e a página de origem. No Ensino Médio, o código impresso continua no campo principal, e o código associado pode ser usado na busca.

A rodada de dezembro de 2026 incorporou 53 coincidências e 58 equivalências na Educação Infantil, 225 e 184 no Ensino Fundamental, e 2 e 32 no Ensino Médio. A busca por similaridade priorizou candidatos, e a análise comparou ação, conteúdo e condições de aprendizagem. A cobertura de paráfrases é parcial, e as equivalências aguardam revisão pedagógica humana.

O [registro das associações do DF](../data/catalogo/associacoes-df.json) guarda o identificador, a referência nacional, os hashes de conferência e a justificativa de cada equivalência. A consolidação aplica o registro às entradas do DF e interrompe em caso de divergência.

## Revisão nacional de dezembro de 2026

A revisão toma como referência a edição publicada em 8 de dezembro, `ca-2c6f150778708bcfbc05`. A cobertura da revisão compreende as três etapas em todas as UFs. Os dados de origem, a revisão de enunciados e as 554 associações do Distrito Federal entram antes dos novos metadados de posição.

A candidata `ca-9d67b8b14a905967d647` incorpora 1.896 ocorrências estaduais. Entre as fontes recuperadas está o documento de Educação Digital e Midiática do Maranhão publicado pela SEDUC em 3 de dezembro. [Balanço da revisão e pendências](evidence/catalogo-revisao-20261209.md)

`data/catalogo/revisoes-posicao.json` fixa o hash do registro de entrada, a edição do PDF e os cabeçalhos ou as células que sustentam cada complemento. O carregador preenche as posições usadas nos filtros do catálogo. Em tabelas com várias ocorrências legítimas, as combinações de componente, ano e período são registradas na própria posição. Os seguintes usos têm tratamentos diferentes:

- A área de conhecimento fica no campo `area`. Quando a fonte só traz a área, o componente pode continuar vazio.
- O ano ou faixa estadual segue a posição no organizador da UF. O código nacional pode identificar uma habilidade destinada a um bloco de anos.
- Os direitos gerais da Educação Infantil podem se aplicar a todas as faixas e campos de experiência.
- A origem das relações inferidas continua identificada na edição, com revisão pedagógica pendente.

O arquivo `data/catalogo/br/metadados-bncc.json` fixa as tabelas licenciadas da BNCC e identifica as páginas nas duas fontes nacionais. Os objetivos da EI recebem a faixa e o intervalo em meses da BNCC. As áreas do EF seguem a estrutura nacional. O anexo de Computação traz a grafia `EF05CO011` na página física 36. A busca pelo código é preservada onde ele está impresso, e o vínculo à chave nacional `EF05CO11` exige etapa, componente e redação compatíveis.

Para preparar e verificar uma edição privada com os dados atuais, execute `sh scripts/data-ingest.sh --private`. O comando grava o manifesto e as partes imutáveis. O comando `python3 scripts/auditar-consolidacao-catalogo.py BASE.manifest.json CANDIDATA.manifest.json` confere a preservação de registros e vínculos e mede a cobertura por UF e etapa.

## Atualização por PDF

Para atualizar uma fonte, escolha o ID em `fontes.json` e informe um PDF com camada de texto, a UF e a etapa. O comando abaixo ilustra uma nova fonte de EF em São Paulo.

```sh
.venv/bin/python pipeline/simple_pdf.py documento.pdf SP EF --id sp-exemplo --titulo 'Currículo paulista de exemplo'
make data-ingest
make data-import
```

O primeiro comando grava as aprendizagens reconhecidas, as páginas e o hash do PDF em `data/catalogo/atualizacoes`. Use `--url` para registrar o endereço oficial. Quando o PDF tem o mesmo hash, a consolidação acrescenta ou atualiza os registros reconhecidos e conserva os anteriores que a leitura deixou de localizar. Quando o PDF é uma nova edição, ela substitui os registros da fonte e etapa pela nova leitura. Confira o arquivo gerado antes da importação, especialmente as omissões em tabelas complexas. Documentos digitalizados podem exigir transcrição para os JSONs. Se a leitura não encontrar nenhuma aprendizagem, o comando encerra sem substituir a revisão anterior.

Use `--output DIRETORIO` no leitor de PDF para preparar a revisão em outro local e `--updates DIRETORIO` na consolidação para aplicá-la. Ao usar `--input` externo, indique `--updates` explicitamente se quiser incorporar revisões de PDF.

## Extração documental histórica

As seções a seguir descrevem a reconstrução por PDF e os critérios das antigas rodadas de revisão. Esses procedimentos servem a auditorias documentais específicas.

O corpus é construído de fontes identificadas em `data/manifests/*.json`. A aquisição de um PDF, sua extração, a conferência literal e a reconciliação de todas as partes são estados diferentes. Uma fonte obrigatória indisponível continua no inventário e no denominador do aceite integral. A entrega beta usa o núcleo progressivo da [política de entrega](delivery-policy.md), com lacunas complementares explícitas e sem converter disponibilidade em reconciliação integral. `include_in_corpus:false` ou `publication_eligible:false` impedem a emissão de registros; somente uma exclusão documental explícita com `mandatory:false` retira uma fonte do requisito integral. Para a beta, `Source.delivery_role="complementary"` ou o tipo `complemento_curricular` permite manter um complemento fora do núcleo, com justificativa/evidência de escopo e preservando `mandatory`, etapas e componentes do aceite integral. Esse papel não autoriza esconder uma fonte ou recorte indispensável ao núcleo.

## Execução

Use Python 3.11 e as versões de `pipeline/requirements.txt`. O ambiente local verificado é `var/venv-pipeline/bin/python`; o antigo `.venv` Python 3.9 não é o ambiente de produção.

```sh
python3.11 -m venv var/venv-pipeline
var/venv-pipeline/bin/pip install -r pipeline/requirements.txt
var/venv-pipeline/bin/python -m unittest discover -s pipeline/tests -v
TESSDATA_PREFIX="$PWD/var/tessdata" var/venv-pipeline/bin/python pipeline/ingest.py ingest --source fonte-id --job-id revisao-fonte
TESSDATA_PREFIX="$PWD/var/tessdata" var/venv-pipeline/bin/python pipeline/batch.py --workers 4
var/venv-pipeline/bin/python pipeline/preflight.py
var/venv-pipeline/bin/python pipeline/ingest.py ingest --cached-only --job-id empacotamento-consolidado
var/venv-pipeline/bin/python pipeline/release_check.py --profile integral --json
# Perfil de dados da beta, sempre com relatório separado ao usar --bundle:
var/venv-pipeline/bin/python pipeline/release_check.py --profile progressive --bundle CAMINHO_IMUTAVEL --output RELATORIO_NOVO.json --json
```

`--cached-only` não adquire nem extrai documentos faltantes. O empacotamento enumera também as fontes não processadas. `--skip-ocr` é uma opção diagnóstica e deixa digitalizações pendentes. Cada job mantém checkpoint próprio em `var/jobs/{id}.json`; falhas preservam o último ponteiro válido. O worker importa o artefato desse checkpoint como preparado, usando seu hash. A promoção administrativa é uma ação separada.

## Segurança e procedência

O downloader permite HTTPS nos hosts registrados, verifica cada redirecionamento, limita tamanho/tempo/tentativas e fixa a conexão ao endereço público validado. PDFs são dados não confiáveis; o worker não executa seu conteúdo. Os originais e caches privados ficam fora do Git. Evidências públicas identificam fonte, hash, página e caixa; não redistribuem automaticamente todos os PDFs ou suas imagens.

O parser usa PyMuPDF 1.26.7. O OCR registra versão real do Tesseract, hash do modelo português e de orientação, configuração e rasterizador. Modelos Debian e tessdata_fast podem diferir: a chave de cache incorpora esses dados, sem reutilização silenciosa entre ambientes distintos. A instalação do portal consome o corpus distribuído; reconstruir a partir dos PDFs é um processamento explícito e auditável.

Os direitos das fontes permanecem com seus titulares. O conjunto reutilizado `bncc-dev/bncc-dados` é atribuído sob CC BY 4.0. A biblioteca PyMuPDF tem licenciamento AGPL/comercial; os avisos e obrigações de distribuição da dependência não são substituídos pela licença MIT do código próprio.

## Texto, códigos e estruturas

Texto canônico conserva redação, grafia e pontuação. Normalização de busca é um campo derivado. Códigos locais, sufixos e anomalias impressas são preservados. Uma convenção de código não demonstra equivalência curricular. Regras documentadas produzem relações com origem e evidência próprias; sugestões lexicais automáticas permanecem candidatas sem validação pedagógica.

Adaptadores de documentos sem código conservam tipos, hierarquia, posição explícita e fragmentos multipágina. Relações de parentesco estrutural não se transformam em pré-requisitos pedagógicos. Um `secao_normativa` conserva contexto e não conta como habilidade estruturada. Orientações, introduções e bibliografia podem ser blocos localizados, com listas e relações de contexto preservadas, sem um nó por bullet. Brasões, logotipos e rodapés ornamentais não precisam de transcrição ou contagem para a beta. Infográficos com conteúdo curricular indispensável continuam exigindo leitura e evidência. Fixe essa granularidade antes de dividir um documento entre agentes. Revisores automatizados são identificados como automatizados.

Controles NUL no texto canônico, código ou evidência bloqueiam a publicação. Quando aparecem apenas em contexto técnico secundário de um PDF com codificação defeituosa, são transportados por escape literal reversível, com caminho, original UTF-8 em base64 e SHA-256. Isso conserva a informação original e não declara uma interpretação de glifo oficial.

## Artefato imutável

O formato `curriculos-abertos/sharded-v1` usa um manifesto JSON e partes JSONL gzip. Cada parte contém no máximo 5.000 registros e 20 MiB decodificados; um registro não pode ultrapassar 8 MiB. Gzip usa `mtime=0`. O manifesto fixa schema e hash, fontes, cobertura, contagens e hashes compactados/decodificados. Itens precedem relações. A identidade é calculada a partir dos metadados e hashes das coleções, sem criar uma string nacional gigante.

Antes de atualizar `data/bundles/latest.json`, o validador verifica schema, todos os hashes/contagens, identidades, referências e ausência de ciclos. Esse sucesso é integridade técnica. O perfil progressivo exige inventário curricular do núcleo, aprendizagens reais, amostras ancoradas e ausência de erros críticos nesse núcleo nas 27 UFs; contexto e complementos fora dele podem permanecer pendentes. O perfil integral continua exigindo todas as partes reconciliadas e suas provas SourceWhole. `ready` legado conserva esse último significado. `pipeline/preflight.py` agrega falhas sem escrever publicação ou esconder fontes inválidas.

## Contratos de posição e papel documental

`position_contexts` usa `page` ou `page_start`/`page_end`, etapa explícita e anos válidos quando documentados. Formatos não suportados, como `pages` e `item_positions`, bloqueiam o processamento em vez de serem ignorados. Esses contextos são fallback de itens genéricos: não sobrescrevem posições de adaptadores documentais que já identificaram a célula original.

`document_role_adapter` seleciona um enum do registry interno `pipeline/document_roles.py`; o manifesto não fornece caminhos Python ou expressões executáveis. Cada handler vincula regras geométricas a IDs e hashes de artefato conhecidos. As regras declarativas de PE FGB em `layout_rules` exigem hash, largura, limites e evidência literal do cabeçalho, inclusive sua semântica. Habilidades nacionais impressas na coluna de aprendizagem permanecem aprendizagens; articulações e citações em colunas secundárias conservam seu papel de referência e a redação integral em contexto.

A identidade do cache contém a revisão de extração, configuração da fonte, sidecars e revisão de posição, arquivos efetivos do parser e dependências transitivas do handler, Python, PyMuPDF e Pillow. Uma mudança durante o processamento é rejeitada. O cache OCR possui identidade própria com engine e modelos efetivamente usados. Uma extração encerrada sem erro de OCR ainda pode ter códigos impressos não transcritos e revisão literal pendente.

O inventário de lacunas `pipeline/denominator.py` parte dos glifos e células do PDF, compara definições, referências e papéis desconhecidos ao artefato informado e mantém páginas raster sem denominador independente como pendência. Seu diagnóstico compartilha parte da geometria com o parser e não substitui reconciliação editorial independente. Ausência de ocorrências reconhecidas nunca comprova ausência de aprendizagens.

O manifesto também fixa `producer_fingerprint`, separado do cache por fonte: hashes do parser, associações, writer, leitor de contexto, validador e schema. Alterar o writer não exige fingir uma nova extração de itens, mas o novo artefato identifica os bytes do gerador usado.

## Redução de retrabalho

A regra de granularidade da política de entrega aplica-se às próximas rodadas; não reescreve os caches ou os artefatos históricos. Correções só de classificação, recibo ou diagnóstico devem usar os dados imutáveis compatíveis existentes. Não repetir uma extração integral ou composição nacional apenas para atualizar provas, nem exigir nova contagem de elementos decorativos. Mudanças de texto, OCR, geometria ou inputs usados exigem revalidação e eventual reextração do recorte afetado conforme os fingerprints atuais. A separação física entre cache de extração e curadoria é uma otimização de implementação; esta política não declara que caches incompatíveis passaram a ser reutilizáveis.

A entrada `npm run release-check` usa o perfil progressivo por padrão; `--profile integral` avalia o fechamento completo e `--help` mostra as opções sem executar o gate. Há atalhos `npm run release-check:progressive` e `npm run release-check:integral`. Os relatórios usam os sufixos `-progressive` ou `-integral` em `docs/evidence/release-check-<perfil>.json` e `docs/verification-<perfil>.md`, preservando `docs/verification.md` histórico. `make release-check` aceita `RELEASE_PROFILE`, com padrão `progressive`. Chamadas Python sem perfil preservam o comportamento integral para compatibilidade com os fluxos de QA e recibos. Uma aprovação de dados é separada da prova de instalação, jornadas, backup/restauração, promoção e implantação.

Amostras novas podem informar `text_sha256`; amostras legadas sem o campo usam conferência literal contra o PDF original com identidade validada. A reconferência gera diagnóstico, sem nova publicação/corpus. O marcador booleano de verificação, sozinho, não aprova a amostra. Schema, IDs, referências e integridade continuam obrigatórios para todos os registros publicados, incluindo contexto e complementos.

O monitoramento remoto `sources-check` de todo o catálogo é diagnóstico complementar no release progressivo; o resultado e os erros continuam no relatório com `required: false`, e a matriz identifica `deferred_inspections`. No perfil integral continua obrigatório. Essa distinção não dispensa as fontes/artefatos do núcleo nem as verificações operacionais.
