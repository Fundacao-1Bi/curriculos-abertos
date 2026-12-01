# Entrega progressiva e granularidade documental

Desde 30/11/2026, a entrega das 27 UFs segue o [fluxo do catálogo nacional](data-pipeline.md). Os critérios abaixo documentam as auditorias históricas de completude.

Desde 30/11/2026, a entrega das 27 UFs usa o [catálogo consolidado](data-pipeline.md). Os perfis documentais e os marcos de aceite descritos abaixo são referências históricas para auditorias.

## Marco autorizado em 16/11/2026: ensino médio

A primeira beta nacional passa a priorizar **Formação Geral Básica do Ensino
Médio nas 27 UFs**, com aceite próprio `progressive-em`. O programa completo
EI + EF + EM continua disponível em `progressive`; `integral`, `ready` e os
recibos SourceWhole conservam seus significados. A seleção de etapa para
consulta não concede nenhum desses aceites.

O corpus continua único e cumulativo. A consulta `/ensino-medio` seleciona EM
na mesma publicação; não cria publicação reduzida, não remove EI/EF e não
copia fontes ou aprendizagens. Busca, API e MCP continuam podendo consultar
as demais etapas. Identidade da publicação e fontes acompanham o recorte.

O perfil novo começa com um **envelope conservador de todo EM inventariado** (contrato v1). A versão 2 permite adiar somente declarações de fonte e componente comprovadamente fora da FGB; fontes mistas e sem revisão permanecem exigidas, e complementos FGB indispensáveis podem ser acrescentados por revisão pinada. Nenhum dado é removido.
Até existir revisão documental explícita, não se deduz FGB por nome de arquivo,
sigla, código ou sucesso de extração, nem se excluem itinerários ou formação
técnica automaticamente. Um inventário FGB ausente ou inválido impede o aceite
FGB mesmo quando existirem recortes EM tecnicamente aprovados. A revisão pinada
é fornecida por `--delivery-scope` e `--delivery-scope-sha256`; seu contrato e
os comandos estão em [em-delivery.md](https://github.com/Fundacao-1Bi/curriculos-abertos/blob/ced5999383789c9f89b502f8187c4bef0305d6b8/docs/em-delivery.md).

Os relatórios separam escopo exigido EM, etapas adiadas EI/EF, pendências FGB,
disponibilidade e aceite. Integridade do corpus completo permanece obrigatória:
uma etapa adiada não dispensa schema, IDs, hierarquia e relações dos registros
publicados. Dependências transversais ou sem alcance comprovado continuam
bloqueando o núcleo; as exclusivamente fora do alvo permanecem identificadas.

O trabalho previamente validado é reutilizado quando fonte, texto, código e
vínculos exigidos pelo perfil continuarem compatíveis. Mudanças exigem revalidação
dirigida; não se copiam flags históricas como aprovação do novo perfil. Os
marcos existentes continuam registrados separadamente. Jornadas e operação
continuam necessárias para uma entrega, além do gate documental.

## Aceleração do MVP EM autorizada em 17/11/2026

Para `progressive-em`, localização da origem e posicionamento curricular são
informações distintas. Manter fonte, hash do artefato, página no PDF, seção
quando disponível e código quando impresso, com associação da ocorrência à
aprendizagem. Amostras PDF, censos e reutilização canônica exigem página nesta
implementação; não há aceite desses registros somente por seção. Série, semestre,
ordem de linha/célula e coordenadas do PDF não condicionam o aceite do MVP.
Uma posição detalhada ausente permanece explicitamente desconhecida; valores
existentes são preservados e não se inventa distribuição local a partir do
código nacional. Etapa e área/componente necessários ao recorte continuam
identificados. Geometria pode ser usada para resolver uma ambiguidade concreta,
sem obrigar sua produção para cada registro.

O texto de habilidade nacional pode vir do catálogo BNCC versionado, inclusive
dos dados estruturados BNCC.dev já importados. Vincular código exato existente
no catálogo, registro nacional e hash do texto à ocorrência estadual rastreável.
Identificar a origem nacional do texto e o método de confirmação local. Essa
rota dispensa OCR/transcrição integral repetida do enunciado nacional por UF;
não transforma o texto obtido do catálogo em transcrição literal do PDF estadual.

Primeiro classificar a ocorrência: código em índice, referência ou contexto
não conta como habilidade reproduzida. Códigos locais, sufixos, redações
divergentes, extensões e contextos estaduais conservam conteúdo e identidade
próprios. Comparação de texto nativo e similaridade ajudam a localizar exceções;
similaridade isolada não resolve código ambíguo nem comprova uma ocorrência.
OCR e leitura dirigida ficam para essas exceções e os riscos encontrados.

Esta revisão se aplica somente ao MVP `progressive-em`. Os itens seguintes
conservam o contrato de `progressive` e o contrato integral; exigências de
posição e transcrição ali descritas têm, em EM, as exceções acima e o contrato
de reutilização documentado em [em-delivery.md](https://github.com/Fundacao-1Bi/curriculos-abertos/blob/ced5999383789c9f89b502f8187c4bef0305d6b8/docs/em-delivery.md). Aceites e pins
históricos permanecem imutáveis. A mudança de software exige novo checkpoint
reconciliado antes da retomada e não concede aprovação nacional automaticamente.

Revisão autorizada em 05/11/2026 para acelerar a implementação de um MVP funcional nas 27 UFs. Esta política detalha ESC-02, ING-03, ING-05 e ACE-02 de `requirements.md`. Ela substitui instruções históricas que subordinavam a primeira entrega ao fechamento de cada elemento visual de todas as fontes. As regras de preservação, capacidade, exclusividade e promoção continuam vigentes.

## Marcos independentes

| Marco | O que demonstra | O que ainda pode estar pendente |
| --- | --- | --- |
| Conteúdo disponível | Há aprendizagens reais com fonte e localizadores na publicação consultada | Verificação documental, partes e complementos, vigência, jornadas |
| Núcleo progressivo validado | Dados curriculares reais no núcleo inventariado, integridade e amostras estratificadas aprovadas, sem erro crítico conhecido nesse núcleo | Reconciliação integral de fontes, partes complementares e contexto editorial fora do núcleo |
| UF integralmente reconciliada | Contrato completo de ACE-01 e provas integrais compatíveis com a publicação | Verificações operacionais ainda são comprovadas separadamente |
| MVP beta progressivo entregue | Núcleo aprovado nas 27 UFs e produto integrado com jornadas e operação verificadas | Aprofundamento documental e semântico explicitamente identificado |

`ready` e os recibos SourceWhole existentes conservam o significado integral. Não preencher esses campos com a aprovação progressiva. O perfil e a identidade da publicação devem acompanhar qualquer resultado. Disponibilidade tampouco equivale a núcleo validado ou lançamento executado.

## Núcleo do programa progressivo completo

O núcleo inclui aprendizagens/objetivos reais de EI, EF e EM das 27 UFs, nas etapas e componentes ou organizações equivalentes identificados pelo inventário de fontes curriculares. Não construir um denominador somente dos registros extraídos: confrontar os recortes curriculares esperados, seções e tabelas com o material efetivamente disponível.

Preservar o inventário das fontes complementares. Atos exclusivamente normativos, introduções, bibliografia, instruções editoriais e elementos decorativos não precisam ser atomizados nem integralmente reconciliados para validar as aprendizagens do núcleo. Complementos que definem um código, uma redação, uma etapa ou uma associação indispensável ao núcleo precisam estar disponíveis e verificáveis nesse recorte. Itinerários, anexos e complementos adicionais avançam em lotes posteriores com lacunas explicitadas; não podem ser apresentados como já processados.

### Papel de uma fonte na entrega

A convenção de metadados de `Source` permite `delivery_role: "complementary"` para um documento complementar fora do núcleo progressivo. O campo não substitui `mandatory`, `include_in_corpus`, `stages`, `components` ou `stage_component_inventory`: essas declarações e a obrigação integral permanecem preservadas. Fontes curriculares sem esse marcador continuam candidatas ao núcleo. O tipo documental `complemento_curricular` também identifica um complemento fora do núcleo na avaliação progressiva; atos exclusivamente normativos continuam separados das aprendizagens.

Antes de marcar um complemento, registrar a justificativa e a evidência documental que demonstram seu papel, os recortes cobertos pelas fontes do núcleo e as partes que permanecem pendentes. Não usar esse metadado para retirar uma etapa, componente, fonte primária ou complemento indispensável à interpretação do núcleo. A classificação é uma decisão explícita de escopo, não uma permissão genérica para reduzir o denominador. Nenhum dado existente recebe essa classificação automaticamente apenas por ter falhado no gate.

Exemplo de metadado, sem alterar o significado integral da fonte:

```json
{
  "delivery_role": "complementary",
  "mandatory": true
}
```

O inventário de componentes precisa ser explícito. Uma fonte multi-etapa não se torna integrada apenas por faltar `stage_component_inventory`: a organização sem componentes requer declaração e evidência primária localizável da própria fonte.

A beta não aceita apenas siglas, links, PDFs, registros sintéticos, cópias de outra UF ou um exemplo isolado por UF. Uma seção genérica de página, uma referência a código ou contexto sem aprendizagem não contam como conteúdo curricular do núcleo. Falta de uma UF/etapa/recorte curricular esperado permanece bloqueio desse núcleo; maior volume em outra UF não a compensa.

## Granularidade comum antes de delegar

| Conteúdo | Unidade de trabalho | Critério |
| --- | --- | --- |
| Habilidade, objetivo ou aprendizagem | Redação completa com código quando impresso, posição e evidência | Preservar continuações e contexto indispensável; não resumir o enunciado canônico |
| Campo, componente, etapa e cabeçalhos | Estrutura necessária à navegação e interpretação | Registrar o vínculo documental, sem inferir pelo formato do código |
| Orientação, introdução, referência e contexto | Bloco localizado de seção/página/tabela | Preservar listas e informação útil no bloco; não exigir nó para cada bullet ou palavra |
| Brasão, logotipo, marca, repetição ornamental e decoração | Nenhuma unidade curricular obrigatória | O original continua preservado; não exigir transcrição ou contagem de inscrições |
| Infográfico ou imagem com conteúdo curricular | Região significativa com texto/contexto e localizador | Não descartar uma aprendizagem ou orientação indispensável por estar em imagem |

A mesma regra vale para todos os agentes e faixas de páginas do lote. Definir a unidade antes do censo evita recontar o documento sob granularidades incompatíveis. Listas de contexto agrupadas não se tornam habilidades, nem contam como múltiplas aprendizagens. Não remover registros históricos ou únicos apenas para reduzir o denominador: novas regras se aplicam ao trabalho futuro e aos perfis declarados, com preservação e migração explícitas quando necessárias.

## Verificação proporcional ao risco

Validar integralmente IDs, referências, hierarquia, schema, identidade dos artefatos e localizadores. Posições e literalidade seguem o contrato do perfil: `progressive-em` aplica a revisão de 17/11 acima; `progressive` e `integral` mantêm a verificação de posição e de texto-fonte. Conferir documentalmente por amostras estratificadas do núcleo e revisar de forma dirigida os casos de risco: código/texto, tabelas multipágina, colunas, continuação, OCR, faixas etárias e códigos locais. A amostra precisa apontar o item e seu código, fonte, hash e localização atuais, mais a posição nos perfis que a exigem. Uma marca `literal=true` sem esses vínculos não comprova a amostra. O texto exato da amostra deve estar pinado por hash, conferido contra o PDF ou validado pela rota canônica EM com origem nacional explícita; um booleano de sucesso isolado não valida texto nem código. Novas amostras podem incluir `text_sha256`, correspondente ao texto atual. Amostras legadas sem esse campo passam por nova conferência compatível com o perfil, sem produzir outro corpus ou fingir uma nova extração. Não se transportam flags de aceite histórico para o novo contrato.

Erro sistemático exige corrigir o conjunto afetado. Troca de código/texto, mistura de fontes ou omissão relevante no núcleo continuam impeditivas. Dúvida de vigência é publicada como dúvida; nenhuma aprovação progressiva certifica automaticamente aplicabilidade normativa atual. Revisão automatizada ou por agentes deve ser identificada como tal.

Texto nativo íntegro continua sendo a primeira opção de extração. OCR e leitura visual são meios complementares: usar regiões difíceis e imagem original para resolver divergências, sem obrigar uma transcrição visual a reproduzir um erro do OCR. O perfil de entrega não depende da contratação de um modelo de visão.

## Monitoramento e pendências complementares

O job de monitoramento continua implementado, executável e auditável. Links indisponíveis ou mudanças abrem avaliação e preservam a publicação válida. Na beta, a execução remota de `sources-check` sobre todo o catálogo é diagnóstico complementar: falha, ausência de execução ou indisponibilidade de um complemento não substituem nem bloqueiam a verificação do núcleo já fixado. O relatório conserva o resultado e os erros desse diagnóstico com `required: false` e registra `sources` em `deferred_inspections` da matriz. Isso não declara que o monitoramento remoto passou ou que uma fonte está atual.

O perfil integral mantém essa evidência como obrigatória. Em ambos os perfis, integridade dos dados, schema e contratos de todos os registros publicados, fontes e artefatos necessários ao núcleo, jornadas e operação continuam verificados. Um documento complementar já incluído na publicação não recebe dispensa de schema, IDs, referências ou erros críticos porque seu papel é complementar.

## Rodadas e critérios de parada

1. Escolher um delta delimitado que entregue ou corrija aprendizagens do núcleo.
2. Conferir base, hashes, recursos e concorrência conforme `storage-policy.md` antes de qualquer operação pesada.
3. Registrar a regra de granularidade, os recortes e as evidências necessárias antes de distribuir a leitura.
4. Reutilizar dados imutáveis compatíveis para revisar classificação, inventário e recibos; extrair novamente quando os dados físicos ou inputs usados realmente mudarem.
5. Validar os riscos e amostras do delta, integrar serialmente e acumular deltas antes de uma composição nacional.
6. Encerrar o lote com núcleo validado ou lacuna objetiva identificada. Não abrir rodadas extras para transcrever brasões, ornamentação ou contar cada elemento editorial.

Não interromper uma execução alheia, cancelar jobs, alterar caches, sobrescrever recibos ou promover candidatos apenas porque a política mudou. Consumir os checkpoints existentes e aplicar o novo critério na próxima etapa coordenada. Uma mudança de perfil não concede autorização de deploy, publicação, exclusão ou limpeza.

## Comandos e compatibilidade

A entrada de entrega `npm run release-check` avalia o perfil `progressive` por padrão. Usar `npm run release-check -- --profile integral` ou `npm run release-check:integral` para o selo integral; `npm run release-check:progressive` explicita a beta. `npm run release-check -- --help` mostra as opções sem executar o gate.

O perfil progressivo grava `docs/evidence/release-check-progressive.json` e `docs/verification-progressive.md`; o integral grava `docs/evidence/release-check-integral.json` e `docs/verification-integral.md`. O relatório histórico `docs/verification.md` é preservado. Com Make, `RELEASE_PROFILE` é `progressive` por padrão; `make release-check RELEASE_PROFILE=integral` seleciona o fechamento completo. Os relatórios devem identificar o perfil avaliado.

A API Python `evaluate(...)` e a CLI `pipeline/release_check.py` conservam `integral` por padrão para compatibilidade com QA, recibos e revalidação histórica. Para pedir explicitamente a avaliação progressiva dos dados:

```sh
var/venv-pipeline/bin/python pipeline/release_check.py --profile progressive --bundle CAMINHO_IMUTAVEL --output RELATORIO_NOVO.json --json
```

Esse comando gera diagnóstico de dados; a aprovação final do produto continua exigindo evidências de jornadas e operação. Não execute novamente extração, banco, export ou instalação nacional apenas para trocar o perfil do relatório.
