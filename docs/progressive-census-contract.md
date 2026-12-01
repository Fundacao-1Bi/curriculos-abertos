# Censo independente do núcleo progressivo

Para cada fonte primária e recorte de etapa/componente do núcleo, o inventário
deve registrar um censo independente da extração. A ausência desse registro
impede o aceite progressivo. O censo divide a fonte em seções ou tabelas
localizáveis e registra, para cada unidade, o número esperado de aprendizagens
e os IDs correspondentes na publicação. Uma aprendizagem é uma redação
completa, inclusive continuações, conforme `delivery-policy.md`; blocos de
contexto e decoração não entram nessa contagem.

`progressive_census` é uma lista no registro da fonte no inventário corrente.
Cada entrada contém `stage`, `component` (ou `null` para organização integrada
declarada), `artifact_sha256`, `method`, `reviewer`,
`independent_of_extraction: true` e `units`. Cada unidade contém um `label`
único, `page_start`, `page_end`, `stratum`, `excerpt`, `evidence_page`,
`expected_learning_count` positivo e `item_ids`. A evidência da unidade deve
ser conferida literalmente na página do PDF com hash fixado. Estratos agrupam
unidades de risco semelhante; a amostragem exige cobertura de cada estrato,
não uma amostra para cada tabela.
O método e o responsável devem identificar a revisão de forma auditável; o
marcador de independência é uma declaração, não prova automática da qualidade
da revisão. O inventário deve ser confrontado com o PDF e registrar todas as
seções e tabelas aplicáveis, não apenas as encontradas pela extração.

Para um ensaio privado, `release_check.py --profile progressive --bundle ...
--output ... --inventory-overlay CAMINHO --inventory-overlay-sha256 SHA256`
aceita um overlay explícito sem alterar os manifests nacionais. O arquivo JSON
usa `version: "progressive-census-inventory-overlay/1"`, `inventory_sha256`
do array inteiro retornado por `load_sources()` codificado com `canonical` de
`ingest.py`, e `sources`, lista de objetos com `source_id`,
`source_preimage_sha256` do objeto corrente completo e `progressive_census`.
O gate confere o hash do arquivo, a pré-imagem integral do inventário e de cada
fonte, UF e hash do PDF, além da igualdade exata do censo com aquele na fonte
da candidata avaliada. A operação aceita somente esse campo e não altera o
inventário em disco. O relatório inclui o caminho e os hashes usados. Um overlay
autenticado não é parecer documental nem altera o resultado integral; os gates
de evidência, amostras e censo continuam aplicáveis.

O verificador exige hash da fonte correspondente, contagem e conjunto exato
dos IDs, ausência de duplicações, evidência de cada item no intervalo declarado
e pelo menos uma amostra literal já validada em cada estrato. A amostra deve
continuar vinculada ao texto, código, página, posição e hash da fonte. Falhas
de censo não alteram `ready` integral nem fabricam recibos SourceWhole. O
contrato não substitui revisão documental independente nem permite concluir
que uma fonte inteira foi reconciliada.

O hash vincula a amostra aos bytes do texto, mas não prova sozinho que houve
conferência literal desses bytes. Uma amostra literal pode apresentar
`literal_attestation: {path, sha256}` para revisão independente pinada: o
arquivo `curriculos/literal-visual-attestation-v1` fixa fonte, item, código,
hash de texto, página, etapa/componente, hashes de posições e evidências,
autor, data e método `independent-primary-region-visual-v1`. Seu recorte é
reproduzido em RGB a 144 dpi do PDF fixado e os bytes e dimensões do raster
são conferidos. A decisão textual é do revisor identificado, não é inferida
do hash da imagem; o revisor deve ser distinto dos atores de origem. O código,
quando impresso, e as dimensões declaradas de posição exigem âncoras próprias
ligadas a `evidence` ou `position_evidence`, com texto, página, caixa e recorte
do PDF. Quando o texto da âncora não está disponível nativamente, uma segunda
revisão visual independente e pinada ao recorte específico é obrigatória.
Toda amostra exige ainda prova do alcance da posição: revisão independente de
estrutura, com item, âncoras e recorte de abrangência pinados. Um cabeçalho ou
código existir na mesma página não prova sua associação à célula. A prova
tipográfica não substitui essa revisão independente de posição. A versão
genérica v1 exige fragmentos, âncoras e célula na mesma
página e recusa âncoras posteriores; outros layouts ficam pendentes até haver
prova suportada. Revisores automatizados são identificados, sem serem descritos
como humanos. Uma atestação explicitamente presente e inválida rejeita a
amostra; o fallback literal no PDF só é usado quando ela está ausente e não
dispensa a prova de posição. Nenhum corpus ou cache é reextraído. Amostras não
literais por equivalência tipográfica usam sua prova específica e mantêm
`literal_text_in_page: false`.

Uma alegação literal exige correspondência entre texto canônico e fragmentos
com apenas espaços normalizados, preservando acentos, caixa e pontuação. Hífen
de quebra ambíguo ou soft hyphen no texto/fragmento impede essa alegação até
revisão lexical; uma equivalência tipográfica revisada continua não literal.
No fallback nativo, o fragmento também precisa constar literalmente da página,
com fronteiras de palavra; se a evidência declara bbox, o fragmento deve
constar no recorte dessa própria caixa, sem fallback para a página inteira.
Esta verificação é conservadora e pode recusar
hífen legítimo ou layouts que exijam leitura visual; não é prova automática
de legibilidade ou equivalência lexical. O verificador de ingestão continua com
suas próprias regras e não deve ser confundido com essa conferência literal.

O contrato de alcance `curriculos/position-scope-review-v2`, com método
`independent-multipage-structure-scope-v1`, também admite uma âncora anterior
à página da célula. Para cada papel, `entries[].pages` enumera todas as páginas
entre âncora e célula, em ordem, no máximo 40. Cada uma precisa de revisão e
justificativa próprias, veredito `reviewed_for_scope_continuity` e `render`
RGB 144 dpi da página inteira, reproduzido do PDF pinado. O parecer independente
deve explicar por que o cabeçalho continua governando a célula, considerando
mudanças de seção, colunas e fronteiras intermediárias; o hash não realiza esse
juízo. Cada página também registra `native_text_sha256`, `column_rationale`
e `headings`: lista dos cabeçalhos encontrados com `excerpt`, `bbox`,
`assessment` e `rationale`. Trechos nativos são conferidos na caixa; a revisão
independente deve conferir a exaustividade da lista. O verificador não detecta
automaticamente fronteiras omitidas ou um parecer falso. Âncoras continuam
vinculadas às evidências reais da posição. Para parecer somente de posição,
fragmentos podem ocupar páginas consecutivas: `body_page_crops` fixa caixa e
raster de cada página de evidência; cada entrada do alcance fixa o hash do
conjunto de fragmentos e revisa todas as páginas até o último. Todas as âncoras
devem preceder o primeiro fragmento. A literalidade continua verificada à
parte. Uma revisão antiga em outra resolução não se converte em parecer v2.

Quando só a posição precisa de parecer, `position_attestation: {path, sha256}`
aponta para o mesmo contrato com veredito `position_scope_match`; a literalidade
do texto é conferida separadamente no PDF. A revisão deve incluir `anchors`
por dimensão e `scope_review` pinado, de ator distinto do criador e do revisor
do texto. O `scope_review` enumera cada relação âncora/célula, caixa de
abrangência e raster, e registra por que a estrutura governa aquela célula e
não há fronteira intermediária. O hash do raster fixa o que foi revisado, mas
não substitui esse juízo documental. Quando a âncora é imagem sem texto nativo,
`visual_review` pinado por âncora identifica o conteúdo visual verificado por
outro ator; arquivos ausentes, divergentes ou duplicados falham fechados.

## Dependências documentais declaradas

O gate examina `expected_related_documents` em todas as fontes da UF, inclusive
atos normativos fora do núcleo. Cada dependência declarada exige
`progressive_core_review` com `essential` booleano, `actor_id`, `method` e
`rationale`, além da evidência localizada na própria declaração. A ausência de
revisão não significa que a dependência é dispensável. O trecho que fundamenta a revisão deve ser conferido no PDF fixado da fonte
declarante, mesmo quando a decisão é não essencial. Uma dependência revisada
como não essencial não precisa ser baixada nem reconciliada para a beta.

Quando `essential` é verdadeiro, `affected_scopes` lista objetos `stage` e
`component` existentes no núcleo da UF; a fonte alvo deve existir no inventário
e na publicação, coincidir com `artifact_sha256`, e seu arquivo local deve
corresponder ao hash. O trecho documental que fundamenta o vínculo deve ser
conferido no PDF da fonte declarante, igualmente pinado. Pendências de dependências essenciais com recortes conhecidos afetam esses
recortes; classificação ausente ou inválida afeta a UF até adjudicação. Elas
não redefinem `ready` integral nem exigem SourceWhole da fonte.

O gate só examina dependências já declaradas. Essa verificação não prova que a
busca documental encontrou todas as dependências nem substitui a revisão da
classificação; estes continuam limites explícitos do aceite progressivo.

## Amostras com OCR derivado

Uma amostra com `ocr_reference_path` só pode ser aceita após validação da
proveniência e da geometria, mesmo quando já contém `text_sha256`. O método
`derived-ocr-region-word-order-v1` fixa o PDF e a página, OCR bruto e suas
coordenadas, seleção/ordem de palavras, caixa no PDF e parecer visual
independente que vincula texto, posição, imagem e região. A conferência visual
é obrigatória para grafia e pontuação: a normalização do OCR não as comprova.
Formatos não reconhecidos são reprovados até terem verificador próprio.

O parecer visual usa `geometry_review_path` e `geometry_review_sha256` na
evidência. A atestação identifica ator, método, página, PDF, recortes, texto,
posições, caixas e hashes das imagens e dos insumos revisados. Um parecer de
agente automatizado não é descrito como revisão humana. A regra é exclusiva do
perfil progressivo: não altera o verificador de ingestão nem seus fingerprints.
Portanto, sua aprovação não autoriza instalar ou publicar um delta cuja
validação de ingestão ainda não exija a mesma prova.

## Amostras com equivalência tipográfica revisada

Quando o texto canônico remove um hífen impresso apenas como quebra de linha,
a amostra mantém `literal_text_in_page: false`; não se reclassifica a redação
corrigida como transcrição literal. O campo `typographic_equivalence` usa a
versão `reviewed-line-wrap-spans/1` e fixa `candidate`, `review`, `sample` e
`source_sidecar`, além de `component_census`, cada um com `path` relativo e `sha256`. O PDF vem do caminho
e hash da própria fonte. O gate reexecuta a prova pinada de cada span contra o
PDF, exige parecer independente e compara texto corrigido, ID, código, UF,
escopo, página, posição e evidência da amostra com o item efetivamente avaliado.
Também relê a caixa do código e a célula de ano na mesma linha; a página e o
componente são confrontados com o inventário independente e o título impresso
no divisor do PDF. O componente não é inferido pelo formato do código.
O trecho impresso original permanece na evidência. Uma amostra genérica com
`literal_text_in_page: false`, hash isolado ou prova divergente é rejeitada.

A prova não decide outros hífens automaticamente nem substitui a revisão
lexical independente, o censo ou a validação do fluxo de ingestão. Os 19 drafts
em `docs/evidence/progressive-census-sp-eief-20261105/sample-review/` ainda
não estão vinculados a um recibo RAW: não devem ser tratados como amostras da
publicação ou usados antes da atualização efetiva dos itens.
