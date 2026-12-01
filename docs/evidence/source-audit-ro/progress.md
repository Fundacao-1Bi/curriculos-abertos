# Rondônia: processamento documental em andamento

Esta frente possui somente os novos sidecars `data/manifests/uncoded/ro-*` e as evidências deste diretório. O manifesto `north.json` é integrado serialmente por `data_north`; não foi editado por esta frente. Nenhum banco ou contêiner foi usado. Runtime: `var/venv-pipeline/bin/python`, Python 3.11.15 / PyMuPDF 1.26.7; contratos reais `source_uncoded_items`, `finalize_items` e schema 1.1.0.

## Escopo e censo

`physical-census.json` abre integralmente as oito fontes, verifica os hashes e enumera 2.060 páginas: EI173, EF591, EM860, Eletivas119, Educação Digital267 e atos de matrizes/itinerários11+13+26. Aquisição, menção de código e seção de página não são usados como prova de currículo completo. Todos os estados de conclusão continuam `ready:false` / `reconciled:false`.

## Entregas verificadas

- EI: `ro-ei-complete-primary.json`, SHA `614d26c2a9ef233ad290d0b879a934954a7eaa9be0eca209c31177b539e9d8a7`; 773 registros, todos verificados literalmente e após finalização/schema. Denominadores: 497 definições codificadas +1 exemplo da legenda, 10 competências gerais, 35 direitos (6 gerais +29 por campo), 19 objetivos de síntese, 17 capítulos, 5 campos e 15 grupos etários. As variantes de códigos impressas são preservadas; a página85 realmente imprime cinco direitos para Traços/Sons/Cores/Formas. A página5 preserva o parágrafo normativo completo; os créditos não curriculares com sobreposições/artefatos nativos continuam separados como pendência.
- Portaria246/2026: `ro-matrizes-2026-native-structure.json`, SHA `04788ff9cba9478e3adf1c1f573b89d6321f5acad932c31d027779938455c7e2`; 42 registros, 20 artigos literais e 10 células nativas. A fonte trata de EF Anos Finais, não EI/EM; data do ato06/01/2026. A numeração salta12/13/15/16; artigos inexistentes não foram fabricados. Onze matrizes rasterizadas continuam pendentes.
- Portaria12518: `ro-itinerarios-2026-native-structure.json`, SHA `ba08814d55062873d00d470ff7f85fe945cb0ccd4435c3a35e67b3041cd2620d`; 32 registros, 18 artigos; ato29/12/2025, publicado08/01/2026. Uma região rasterizada permanece pendente.
- Portaria1328/2025: `ro-matrizes-2025-native-structure.json`, SHA `546b2190502a5eacbb3940792239e9eb8afb05b66d721190714c7bfb0a5b0589`; 381 registros, 24 artigos e 330 células nativas. Doze regiões rasterizadas permanecem pendentes.
- Progressão EM, páginas120–122: `ro-rcem-progressions.json`, SHA `faffba4c01ca9e85a2edf4201dc6bf96474e8deee7b441f38e63e3e161b2ae2c`; 159 registros. As156 referências documentais incluem128 células com ano explícito e28 entradas da coluna-índice sem ano. Os91 agrupamentos page/code são prova técnica, não sobrepõem as posições por ocorrência. Nenhuma referência foi promovida a definição de aprendizagem; não há propagação de anos para todo o livro.
- Incremento EM LGG/LP: `ro-rcem-lgg-organizer.json`, SHA `a6ae34de74db85aac316c6568f4c1f3c6cf5bd41483a6ae5a05435af6d5be6a4`; 620 registros, preservando os159 anteriores. Inclui133 definições completas com cabeçalhos de ano (47/47/39),31 fragmentos de continuação entre páginas,262 objetivos locais sem código do Quadro5,27 referências documentais e hierarquia. O censo bruto fecha todos os316 códigos primários no recorte120–236. A releitura cobre todos os caracteres de todas as células de aprendizagem, sem truncamento. Há156 associações documentais índice→definição local da mesma Source/edição e ano compatível, sem equivalência ou pré-requisito. A proposta serial está em `ro-rcem-lgg-proposed-source-fields.json`.

Os cinco primeiros vínculos de fonte foram confirmados por `data_north` em `docs/evidence/north-source-bindings-verification.json` (1.387 registros). A integração do incremento620 deve ser confirmada separadamente; não é presumida por este documento.

## Trabalho atual e pendências

- EF Espanhol: `ro-ef-spanish-complete.json`, SHA `38a049fbe79b2a6a588fc1ac352d953ca16c6a85ddc147aab177ef017838fba4`;149 registros,144 definições locais `LE`,142 códigos distintos e10 continuações. Todas as evidências e todos os caracteres das colunas258–278 foram conferidos, além do finalizador/schema reais. Não há alias para `LI`. Os códigos EF07LE24(p273) e EF09LE28(p274) aparecem sob o cabeçalho explícito8º ano: o conflito é preservado, sem inferência pelos dígitos. Integração serial solicitada. Outros componentes, competências/eixos/objetos permanecem pendentes.
- EM: outras áreas da formação geral, competências/objetos, itinerários, projeto de vida e modalidades ainda exigem censo/extração completos. O incremento LGG/LP não equivale à conclusão das860 páginas.
- Eletivas2026: primeiro incremento `ro-eletivas-objectives-primary.json`, SHA `30f45aa4bc9ed3d3ad7f925cf1d5aa65d0be73b905bc2a4a56e846558f766bf2`,415 registros após finalizador/schema e releitura integral:43 projetos,126 campos físicos preservados,157 objetivos de aprendizagem,75 finalidades organizacionais,2 competências e contexto. Denominadores físicos41 campos de objetivos,42 cabeçalhos acentuados de competências e43 habilidades; MAT8/MAT9 não imprimem campo de objetivos. O censo ampliado encontrou o43º campo de competência em MAT10 p70, grafado sem acento (`COMPETENCIA GERAL`): a afirmação anterior de ausência foi explicitamente retratada em `eletivas-field-census-correction.json`; os artefatos históricos permanecem íntegros e o novo campo entra no próximo incremento. Todos caracteres dos41 campos conferidos; teste negativo de truncamento de um caractere é rejeitado. Integração serial solicitada. Incremento de274 enunciados codificados e58 referências sem enunciado está em verificação; não usar antes do gate. Competências/objetos/rubricas/contexto completo continuam pendentes; nenhum código de projeto vira código oficial e nenhuma equivalência pedagógica é presumida.
- Educação Digital: texto nativo disponível nas267 páginas, mas há avisos de recursos XObject ausentes em algumas páginas. Tratar como integridade visual em investigação, não causa externa confirmada; delimitação por página e confirmação por outro parser/aquisição ainda pendentes. Não foi feito novo download grande durante a recuperação de disco.
- Matrizes rasterizadas: OCR legível e conferência primária pendentes; os artigos/células nativas já extraídos não encerram o escopo dos anexos.
- Imagens de conferência ficam em `var/private-evidence/source-audit-ro/`, fora do Git, com caminhos/hashes em `private-evidence-inventory.json`. Nenhuma imagem-fonte é distribuída neste diretório.

## Reprodução

```sh
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_ei_sidecar.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_normative_sidecars.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_em_progression_positions.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_em_lgg_organizer.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/verify_em_lgg_organizer.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_ef_spanish.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/verify_ef_spanish.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/census_eletivas_fields.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_eletivas_objectives.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/verify_eletivas_objectives.py
```

Os dois passos geométricos compartilham PyMuPDF; não se afirma independência absoluta de engine. Censos brutos, comparação exata de fragmentos e cobertura de caracteres de células são verificações adicionais. Nunca publicar uma proposta cujo gate ainda não passou.

## Checkpoint posterior: Eletivas, Digital e fechamento documental de EI

Este checkpoint atualiza os estados parciais acima. O manifesto atual e `data_north` confirmam os vínculos EM620, Espanhol149 e Eletivas915.

- Eletivas v3: `ro-eletivas-competency-fields-v3.json`, SHA `6feac57d112b6ee10ab26eb26533728c9d95b29cd95055b9f62a6da35d5e8a95`,915 registros. Preserva809 anteriores exatamente. Todos caracteres dos43campos de habilidades e43campos de competências foram relidos. Totais274enunciados codificados locais,40habilidades sem código,9capacidades,80competências gerais,2específicas,157objetivos,85finalidades e66referências, além de contextos. O43ºcampo de competência, MAT10p70, imprime `COMPETENCIA GERAL` sem acento: a afirmação anterior de ausência foi retratada em `eletivas-field-census-correction.json`, sem alterar os artefatos históricos. Objetos/eixos/rubricas/contexto integral e normativa introdutória continuam pendentes.
- Digital: escopo EI/EF corrigido na fonte após conferência da capa1 e dos parágrafos7/14. Diagnósticos XObject delimitados em39/267p, causa externa não confirmada. `ro-digital-ei-primary-organizer.json`, SHA `244252c9163f77d1665718b0a1e4af1a9d3516428b7ef2d7443d03c43e4772af`,168registros e7relações documentais passaram loader/finalizer/schema e releitura integral. Todos131códigos físicos70–101 estão contabilizados:11objetivos dos alunos,1finalidade literal “Ensinar”,32células de experiências e119referências. Três corpos transversais p74 são fisicamente cortados na MediaBox, confirmado em recorte privado28KB; ficam SOMENTECÓDIGO canônico e fragmentos candidatos explicitamente incompletos em metadata, sem recompor palavras.112outros corpos de referência são literais. Completude visual/EF/outroscontextos permanecem pendentes.
- EI: `verify_ei_whole_primary.py` derivou773chaves/páginas diretamente da fonte ANTES de ler o adapter, confrontando TODOS173p,3.747blocos e246.117caracteres não brancos curriculares/contextuais. As48entradas do índice e17capítulos estão contabilizados. Somente12blocos de créditos/overlays/footer p5 são exclusões explícitas não curriculares; a abertura normativa de8blocos está integralmente preservada. Prova `ei-whole-primary-inventory.json`, SHA `9d6d9d942a64a65b64434bd92c418ed48d0c55aef7a9f1a5faf1de45ecca3339`. As18partes reais propostas em `ro-ei-whole-source-parts-proposal.json` já foram aplicadas serialmente por `data_north` (prova `ro-ei-whole-parts-actual-binding.json`). Aguarda refresh seletivo do cache1.5 coordenado com FULL antes de executar `reconcile_ei_whole_source.py`. O writer exige cache/config/parser/runtime atuais e valida773registros/fragments/pais/schema, além de cinco mutações negativas. Nenhum receipt ou OwnSourceV2 foi presumido; vigência/dependências/UF/produção seguem separados.

Comandos adicionais:

```sh
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_eletivas_skills.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/verify_eletivas_skills.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_eletivas_competencies.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/verify_eletivas_competencies.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/census_digital_resources.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_digital_ei.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/verify_digital_ei.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/verify_ei_whole_primary.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/reconcile_ei_whole_source.py
```

## Incremento EF: competências completas e teste contra primeira linha

`ro-ef-spanish-and-competencies-v2.json`, SHA `a8cc77cdd1570d1578f6d8d17840dc20f25d8347197022f619398120b2d8d487`,262registros: preserva os149de Espanhol exatamente e acrescenta13grupos/100competências completas (10gerais e90específicas). O censo fonte-primeiro cobre as tabelas de competências de Linguagens, LP, LI, Espanhol, Arte, Educação Física, Matemática, Ciências, Humanas, Geografia, História, Ensino Religioso e as gerais. Todos os números/corpos foram confrontados com células completas, réguas físicas pretas desenhadas no PDF e intervalo até próximo número na mesma coluna; nenhuma primeira linha foi aceita como corpo inteiro. O rótulo impresso `09` de Educação Física é preservado em metadata; nenhum código oficial ou ano foi criado.

O loader/finalizador/schema real passou262, assim como a releitura literal e pais acíclicos. O teste negativo REAL reduz texto canônico e evidência à primeira linha: o `evidence_check` genérico ainda passa por substring, mas a conferência integral rejeita a cópia alterada. Prova `ef-competencies-negative-first-line.json`. A cópia privada temporária foi removida; originais e adapter não foram alterados pelo teste. Proposta serial `ro-ef-competencies-proposed-source-fields.json`; nenhum cache, DB ou extrator global foi usado. Continua sem `ready/reconciled`; demais organizadores/objetos/contextos do EF ainda pendentes. A reconciliaçãoEI fica com North após refresh coordenado; esta frente segue os demais recortesRO conforme orientação do coordenador.

```sh
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_ef_competencies.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/verify_ef_competencies.py
```

## Fechamento EI e próximos organizadores EF

- EI OwnSourceV2 foi executado por North contra cache/config/parser/runtime atuais:773/773registros,18partes e4.251fragmentos. Receipt instalado em `data/manifests/reconciliation/ro-rcro-ei.json`, SHA `d8450d857c31cf2501518caefc9b39c333948b719befe886107bd08ebbac8c83`; `ingest.source_reconciliation_reports` real também passou. `WholeSource=true` refere-se à fonte própria sob o inventário declarado; não comprova vigência/UF/produção/revisão pedagógica humana. O primeiro writer falhou por acessar página top-level ausente no canônico; corrigido para `evidence[0].page` antes de emitir o receipt. Nenhum recibo foi emitido naquela tentativa falha.
- ER: `ro-ef-spanish-competencies-er-v3.json`,429registros, SHA `29242fcafeae43b526a4a40978829f0cae1fd065d4a67caf93e4a971692281f7`,preserva262. São63habilidades,9cabeçalhos de ano,30células de objetos e63temáticas, todos corpos/réguas conferidos. EF09ER04 tem continuação550→551 antes de EF09ER05;145caracteres completos. O teste negativo remove continuação do texto e da evidência: o prefixo62passa no checker genérico, mas falha no verificador integral. O cache1.5 já tinha145; não se alegou bug de API/produção. Pacote entregue para BASE429.
- Geo, dados novos sem MF/cache: `ro-ef-with-geografia-v4.json`,694registros, SHA `c5ddcaba1cadb7c0f62160d20fb6a03541d6416b0dcb1f9af8d6f93bea37073c`,preserva429. São127habilidades,9cabeçalhos reais de ano,7continuações,45células temáticas e82objetos. As123habilidades de código nacional literal e4locais são separadas sem alias: `EF01GEO3. 1RO`, `EF01GE05.2RO`, `EF01GE11   -  3RO`, `EF03GE05 – 4RO`. O O, espaços/hífens e ausência de parêntese em EF08GE05 são preservados. Domínio confirmou code raw arbitrário; IDs são ASCII por Fonte/locator. Censo de TODOS caracteres e loader/finalizer/schema PASS694.
- História, dados novos sem MF/cache: `ro-ef-with-historia-v5.json`,1.003registros, SHA `7d1739d8eefba5aadabc0e19de65851248c21067c652dd0792e1602bc4493eb8`,preserva694. São156habilidades (151códigos nacionais literais e5locais RO),9cabeçalhos e11continuações, além dos objetos/temas físicos. Releitura de todos os corpos/células por próximo código, réguas preenchidas/traçadas e loader/finalizer/schema PASS1.003. Cinco sufixos RO permanecem brutos; EF06HI14 sem parêntese de abertura é preservado. Não inclui a menção de legenda p41 como aprendizagem.

North pediu segurar novas propostas/bindings ROEF enquanto fecha BASE429. Geo/História foram produzidos em arquivos novos, sem mutação de MF/cache/DB nem extrator global; os relatórios ficam `binding_ready:false` somente pelo checkpoint, com `independent_readback_passed:true`. Demais organizadores, rubricas/contextos/atos rasterizados continuam em execução. Isso é trabalho interno pendente, não bloqueio externo.

```sh
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_ef_religioso.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/verify_ef_religioso.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_ef_geografia.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/verify_ef_geografia.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_ef_historia.py
var/venv-pipeline/bin/python docs/evidence/source-audit-ro/verify_ef_historia.py
```


### Ciências1190 e Matemática1725 — candidatos data-only, sem binding

`build_ef_ciencias.py` e `verify_ef_ciencias.py` passaram1190 registros no loader/finalizer/schema1.1.0, preservando exatamente os1003 anteriores. Foram confrontados120 identificadores únicos (111 nacionais na forma e9 locais literais), todos os corpos/objetos/unidades por célula e5 continuações. Os9 anos usam cabeçalhos físicos; os de4º/9º estão fora das tabelas no rodapé447/454, e o cabeçalho de colunas450/451 é dividido entre páginas. A área é Ciências da Natureza. SHA89edb5cdf279236cbebbb8203a781466fc7ddfb3a12aff33155ff6343d4265ae.

`build_ef_matematica.py` e `verify_ef_matematica.py` passaram1725 registros no loader/finalizer/schema1.1.0, preservando exatamente os1190 anteriores. Censo247 definições,9 anos explícitos,5 continuações; EF03MA13 sem parêntese inicial é preservado. Cabeçalhos literais “TEMÁTICA –1º ANO” e “MATEMÁTICA –2º AN0” não foram corrigidos. As quatro linhas verticais de cada quadro são verificadas nos desenhos físicos do PDF; as pequenas bordas internas não são promovidas a colunas. O cotejo integral do corpo verifica também que os espaços de até8pt entre a caixa interna e a régua externa não escondem caracteres. A bibliografia fora do quadro final433 não foi incorporada à habilidade. SHA03030e29c47eb7c129690c2473092b2ef66cea4f50edb7794eab5250f0a7374a.

Comandos: `var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_ef_ciencias.py`, `.../verify_ef_ciencias.py`, `.../build_ef_matematica.py`, `.../verify_ef_matematica.py`. Relatórios ef-ci-readback.json/ef-ma-readback.json e censos ef-ci-primary-census.json/ef-ma-primary-census.json. Reader de novos campos utiliza os centros dos clusters de glifos nativos, preservando o texto canônico sem correção ortográfica. É o mesmo motor PyMuPDF, não um segundo motor independente.

Nenhum manifesto/cache/DB foi alterado e nenhuma nova proposta/binding foi escrita durante o checkpoint429 do proprietário North. São incrementos do organizador; EF591p e as8 fontes RO não estão declarados completos. WholeSourceEI está reconciliado separadamente; vigência, adoção, dependências, UF e produção permanecem dimensões distintas.


### Língua Inglesa1818 — censo e readback integrais do quadro238–251

`build_ef_ingles.py` e `verify_ef_ingles.py` passaram1818 registros no loader/finalizer/schema, preservando1725 anteriores. Todas88 ocorrências/88códigos distintos do quadro local e10 fragmentos de continuação foram cotejados; distribuição por cabeçalho explícito6º26/7º23/8º20/9º19, sem conflito de código/ano. Cada caractere não branco das colunas de habilidades está coberto por identificador ou corpo canônico, com evidências página/bbox e fontes originais intactas. Sidecar ro-ef-with-ingles-v8.json SHA41aaec0ea6c0082604cdedd30e12dea3a469c929fd4414bbf099ac1b3dd18cb3; relatório ef-english-readback.json. Colunas de eixos/objetos/unidades e contextos conceituais ainda exigem tipagem própria; esta entrega não declara a fonte inteira reconciliada.

Comandos: `var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_ef_ingles.py` e `.../verify_ef_ingles.py`. Nenhum manifesto/cache/proposta/DB foi alterado durante o checkpoint do proprietário.


### Arte2096 —268 ocorrências completas sob9 anos explícitos

`build_ef_arte.py` e `verify_ef_arte.py` passaram2096 registros no loader/finalizer/schema, preservando1818 anteriores. O quadro291–339 possui268 ocorrências e61 códigos distintos. As redações/posições repetidas são ocorrências locais preservadas, sem dedução por código ou equivalência nacional; há26/26/25/26/25/36/35/35/34 definições nos anos1–9 conforme os títulos reais.3º/5º têm títulos no rodapé298/307 e colunas na página seguinte;8º aparece literalmente8ºANO. Foram cotejados todos os caracteres das colunas e19 continuações. Dois identificadores sem parêntese inicial (EF15AR18/EF69AR27) e o espaço antes do fechamento emEF69AR24 permanecem documentados como impressos. Sidecar ro-ef-with-arte-v9.json SHA76cc0d609243bc711e9f7c3b6a452d6da142c4ad7c1d7a9fa79df04f897b07d2. Provas ef-art-readback.json e ef-art-negative-first-line.json (primeira linha literal passa substring, mas falha completude).

Os campos de linguagens artísticas/objetos e capítulos contextuais ainda exigem tipagem integral; as9competências específicas de Arte já estão na base262 preservada. Não houve manifesto/cache/proposta/DB alterado. Comandos runtime fixado: `var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_ef_arte.py` e `.../verify_ef_arte.py`.


### Educação Física2179 —78 definições,69 prefixos nacionais e9 códigos locais

`build_ef_fisica.py` e `verify_ef_fisica.py` passaram2179 registros no loader/finalizer/schema, preservando2096 anteriores. Todas78 definições/códigos completos do quadro366–384 foram conferidas por caractere da coluna, com2 continuações. O censo inicial de69 únicos era apenas de prefixos de formato nacional: existem9 códigos locais sufixo.1RO, incluindo o literal EF67EF11. 1RO. Não foram suprimidos como duplicatas nem normalizados para códigos nacionais. Os títulos documentam4blocos:1º/2º12definições,3º–5º15,6º/7º28,8º/9º23; os blocos são preservados como arrays, sem repartição anual. Sidecar ro-ef-with-fisica-v10.json SHA500edf5d813830feeb1e6586a8579de172c476cfb09f9efd808f50a9f8e52aa7. Prova ef-fisica-readback.json; nunca foi executado import para produção deste candidato.

Comandos runtime fixado: `var/venv-pipeline/bin/python docs/evidence/source-audit-ro/build_ef_fisica.py` e `.../verify_ef_fisica.py`. Eixos/objetos e capítulos contextuais/EJA ainda não estão integralmente tipados. Dez competências específicas de Educação Física já constam da base262 preservada. MF/cache/proposta/DB intactos; North confirmou que429permanece pinado até checkpointRoot/pipeline.

### Continuação de 03/11/2026 — refresh da cache EI

A cache `data/extracted/ab2d01a92bf251cd0f6177013a840543eb3ca837ede374f74b2c2d2f0abd355d-page-cell-v1.5.0.json` foi refeita sob PyMuPDF 1.26.7/runtime atual: 173/173 páginas, 661 itens do extrator, zero avisos; SHA `dc1be956210077212b698cc84b24a62660fab63054d884c116fea770d27dafd9`. A preimagem foi preservada em `var/jobs/ro-ei-current-cache-refresh-20261103/preimages/` (SHA anterior `891044bb504c7398300d9a72be05f16d6df414ff3d052d8a66f4777ea489872e`). O recibo ativo `ro-rcro-ei` segue reconciliado no avaliador atual, sem issues ou itens sem conta. O dry-run RO permanece 5/18 recortes prontos e não declara a UF pronta; sete caches de outras fontes seguem stale/missing, com EF/EM e recortes agregados sem cobertura estruturada. Relatório: `var/jobs/ro-ei-current-cache-refresh-20261103/ro-ei-cache-refresh-result.json`. Nenhum manifesto, receipt, bundle, QA ou publicação foi alterado.

### Continuação de 03/11/2026 — refresh da fonte de Educação Digital

A cache da fonte `ro-educacao-digital-2026` foi refeita sob PyMuPDF 1.26.7: 267 páginas e 844 itens do extrator; SHA `499f36d4ebe11d98154822cff63efc46b6c9701d1cc70a9f64cc9a3099473c4e`. MuPDF ainda emitiu falhas para XObjects ausentes (já delimitadas em 39/267 páginas). O avaliador detectou `receipt_source_artifact_or_revision_mismatch`, 890 itens sem conta e três amostras literais com falha. A UF continua em 5/18 recortes, sem ganho de prontidão; seis outras caches obrigatórias seguem stale/missing. Não reemitir receipt até fechar o inventário visual e a correspondência dos itens. Relatório e hashes em `var/jobs/ro-digital-current-cache-refresh-20261103/result.json`; a preimagem está em `var/jobs/ro-digital-current-cache-refresh-20261103/preimages/`. Nenhum manifesto, receipt, bundle, QA ou publicação foi alterado.

### Continuação de 03/11/2026 — refresh do currículo EF

A cache ativa `ro-rcro-ef` foi refeita sob o parser/runtime atual: 591 páginas, 2.195 itens do extrator e dois avisos; SHA `a3aa0d220203feb27f1f4dda860a8f107c9d802b0e0fab0ef95e75ce931c888e`. O sidecar ativo de 429 itens foi avaliado junto à extração: isso reduz lacunas sem aprendizagem estruturada de 11 para uma (EM), mas não aumenta os recortes prontos, que continuam 5/18. SourceWhole EF falha com `ocr_processing_pending`, `receipt_source_artifact_or_revision_mismatch` e 2.461 itens sem conta; manter as propostas de outros componentes fora do manifesto até fechar a reconciliação de todas as páginas e itens. Relatório: `var/jobs/ro-ef-current-cache-refresh-20261103/result.json`; preimagem preservada em `var/jobs/ro-ef-current-cache-refresh-20261103/preimages/`. Nenhum manifesto, adapter, receipt, bundle, QA ou publicação foi alterado.

### Continuação de 03/11/2026 — refresh do currículo EM

A cache ativa `ro-rcem-2022` foi refeita: 860 páginas, 1.651 itens do extrator e zero avisos; SHA `c87a831661a13fac75b356c8ce2a3bc04a7049dfd70e8621622fcf68fb1a9645`. O sidecar ativo de 620 itens foi avaliado junto à extração. Com EI, EF e EM agora há aprendizagem estruturada nas 18 linhas e nenhuma amostra estratificada faltante; ainda assim, o gate permanece 5/18 porque as fontes de Digital, EF e EM não têm reconciliação integral atual. Para `ro-rcem-2022`, há `receipt_source_artifact_or_revision_mismatch` e 2.138 itens sem conta. Quatro caches obrigatórias continuam stale/missing (`ro-eletivas-2026`, `ro-matrizes-2026`, `ro-itinerarios-2026`, `ro-matrizes-2025`). Monitor registrou 10 amostras, pico agregado observado de RSS 89.325.568 bytes e mínimo de disco livre 24.746.070.016 bytes; delta `df` sujeito a atividade concorrente. Relatório e preimagem: `var/jobs/ro-em-current-cache-refresh-20261103/`. Nenhum manifesto, adapter, receipt, bundle, QA ou publicação foi alterado.

### Continuação de 03/11/2026 — refresh das quatro caches restantes

As caches de `ro-eletivas-2026` (119 páginas), `ro-matrizes-2026` (11), `ro-itinerarios-2026` (13) e `ro-matrizes-2025` (26) foram refeitas sequencialmente sob o parser/runtime atual. Agora as oito fontes obrigatórias de RO têm cache compatível. O diagnóstico contém aprendizagem estruturada em 18/18 linhas e nenhum estrato/amostra faltante; continuam apenas 5/18 linhas prontas, pois sete fontes ainda não têm reconciliação SourceWhole atual. O gate registra três falhas literais amostradas (duas em Digital e uma em EM). Relatório e preimages em `var/jobs/ro-remaining-caches-refresh-20261103/`. Nenhum manifesto, adapter, receipt, bundle, QA ou publicação foi alterado.

### Continuação de 03/11/2026 — auditoria visual das matrizes rasterizadas da Portaria 246/2026

A inspeção visual cobre as 11 regiões dos Anexos I–XI nas páginas 6–11 do PDF, com páginas renderizadas e crops preservados em `var/jobs/ro-matrices-2026-raster-review-20261103/`. As regiões são quadros de carga horária/organização por modalidade; não identifiquei nelas definições de aprendizagem. O relatório `ro-matrizes-2026-raster-visual-review-20261103.json` registra página, xref, identificação visual e hashes das imagens/crops. O OCR local tem somente o modelo `eng` e é ruidoso em português/números; portanto não foi tratado como transcrição probatória.

Este censo visual não é leitura primária integral de todas as células nem prova de denominador SourceWhole. O gate segue sem reconciliação para `ro-matrizes-2026`, com 42 registros não reconciliados por divergência de artefato/revisão; RO permanece 5/18 linhas e não pronta. Não houve alteração no PDF, manifesto, adapter, receipt, bundle, QA ou publicação. Retenção e hashes: `var/jobs/ro-matrices-2026-raster-review-20261103/retention.json`.

### Continuação de 03/11/2026 — SourceWhole candidato de Itinerários Formativos

A auditoria primária de `ro-itinerarios-2026` censusou as 13 páginas, a sequência dos 18 artigos, os quatro anexos (I–IV), o brasão rasterizado da p.1 e os 16 hyperlinks (incluindo os dois modelos Google Docs). Os 32 registros atuais foram agrupados por unidade documental e página de continuação; todas as evidências literais, schema e cadeias passaram. O recibo candidato SourceWhole V2 passou com 32/32 registros contados, zero issues, zero falhas literais e seis probes negativos rejeitados. Artefatos: `ro-itinerarios-2026-primary-census-20261103.json` e `ro-itinerarios-2026-whole-source-candidate-20261103/`.

A emissão é candidata: não foi instalada em `data/manifests/reconciliation`, não alterou manifesto/binding, bundle ou publicação, e não declara cobertura de UF. O checkpoint de integração BASE429 segue como limite do dono North. O recibo ativo e o diagnóstico de prontidão permanecem inalterados; RO não foi declarado pronta.

### Continuação de 03/11/2026 — leitura primária das 11 matrizes rasterizadas

As 11 matrizes dos Anexos I–XI foram transcritas visualmente, linha a linha (114 linhas de componentes), com confirmação independente por peer readback nas imagens da fonte. A verificação aritmética identificou uma divergência que permanece exatamente como impressa: Anexo I/Eletiva contém quatro valores anuais de 64h (soma 256h), mas o total impresso é 192h. Nenhuma correção foi aplicada.

A transcrição de células, cargas por ano/módulo e totais está em `ro-matrizes-2026-primary-raster-readback-20261103.json`, com hashes das regiões e páginas. Os blocos explicativos de indicadores/fórmulas ainda estão apenas resumidos; não há recibo SourceWhole e a fonte não foi declarada reconciliada. Manifesto, adapter, recibo ativo, bundle e publicação seguem intactos. Registro da execução: `var/jobs/ro-matrices-2026-raster-review-20261103/retention.json`.

### Atualização de 04/11/2026 — transcrição integral dos indicadores das matrizes RO

Os blocos de indicadores e fórmulas dos Anexos I–XI foram transcritos linha a linha das renderizações preservadas e receberam leitura independente. A transcrição está em `ro-matrizes-2026-primary-raster-readback-20261103.json`; o status anterior “resumidos” foi substituído por transcrição visual completa com quebras de linha normalizadas. Permanecem literalmente as divergências: Anexo I/Eletiva total 192 versus soma das células 256; Anexo III bloco direito CHS/20 semanas em tabela anual; Anexos VI/VIII título CHACCP e fórmula CHSCCP; grafia p/P ambígua nas siglas de VI–VIII.

Relatório SHA-256: `8e75b8d3e57c1fd3df12ed7d80849c2c003a98c8a31c2c31320a8c0d29b72baa`. Isso fecha o readback visual dos 11 anexos, mas não a reconciliação SourceWhole: a verificação literal corrente não aceita esses blocos raster sem prova OCR reconhecida, não foi criado receipt e nenhum adapter/manifesto ativo foi alterado.

### Atualização de 04/11/2026 — recibo SourceWhole de Itinerários instalado e reavaliado

Instalei sem sobrescrita o recibo candidato de `ro-itinerarios-2026` em `data/manifests/reconciliation/ro-itinerarios-2026.json`; o SHA instalado coincide com o candidato (`84f6f4ef4be0dfd6e14b0ad7b88470ad50f71548b46b56f0b3bedc36605a7047`). O dry-run oficial `scripts/uf-readiness-dryrun.py RO` confirmou a reconciliação da fonte (32/32, zero issues), mantendo 2/8 fontes obrigatórias reconciliadas e **5/18** recortes prontos. RO ainda não está pronta; seis fontes seguem sem SourceWhole, três escopos UF permanecem sem inventário e há três falhas literais de amostragem. Não houve ganho de prontidão neste passo.

Relatório de instalação: `ro-itinerarios-2026-receipt-installation-20261104.json`. Diagnóstico pós-instalação: `ro-readiness-after-itinerarios-20261104.json`, SHA-256 `38db44a3211804c64b418f58a861ff13dbec1bf1c75a7c5cb4a35f0384b5fff3`. O manifesto North, adapter, bundle e publicação não mudaram.

### Atualização de 04/11/2026 — censo visual delimitado de Eletivas RO

O censo primário cobre 119 páginas (201 posicionamentos de imagem, 231 links, 394 itens de cache); o sidecar ativo tem 915 registros, com evidência de página em 51/119 páginas. A leitura visual pré-registrada das 25 páginas de abertura, fechamento e sumário foi concluída, com peer readback independente de pp.7–15, 16–23 e 118–119. As páginas 7 e 9–22 trazem apresentação curricular, conceitos, orientações, estrutura de projeto e duas rubricas completas; p.23 é índice de dez unidades LGG; p.119 sintetiza o escopo curricular. Essas páginas não têm evidência direta no sidecar. A lacuna material impede tratar o sidecar/cache atual como prova SourceWhole. Páginas do corpo do referencial sem evidência de página também seguem sem inspeção visual individual, portanto o censo é diagnóstico e não recibo.

Relatório: `ro-eletivas-whole-source-census-20261104.json`, SHA-256 `29bd1d3cef0034c38bd4387756fdc375f1deaa40123cd731b9cd60a013301f57`. Retenção, hashes dos 25 renders e decisão de preservação: `var/jobs/ro-eletivas-whole-census-20261104/retention.json`. Nenhum manifesto, adapter, sidecar, cache, receipt, bundle, publicação ou gate foi alterado; prontidão permanece sem avanço.

### Priorização pós-instalação de Itinerários — 04/11/2026

A leitura atual de `ro-readiness-after-itinerarios-20261104.json` (SHA-256 `38db44a3211804c64b418f58a861ff13dbec1bf1c75a7c5cb4a35f0384b5fff3`) mantém RO em 5/18 recortes, com 13 pendentes; 2/8 fontes reconciliadas (EI e Itinerários); seis fontes sem recibo compatível; EI/EF/EM sem inventário top-level no release gate; e três falhas literais amostradas. A comparação dos snapshots disponíveis não identifica outra UF mais próxima com prova atual que RO.

Entre as fontes RO restantes, `ro-matrizes-2026` é o menor próximo escopo (11 páginas, 42 registros nativos), mas as 11 tabelas rasterizadas não estão materializadas no adapter e a conferência visual, embora transcrita e revisada por peer, não satisfaz a validação literal corrente. Não se emitiu recibo incompleto: a fonte não pode ser tratada como SourceWhole. Mesmo uma solução para essa fonte não basta para 18/18: ainda são obrigatórias as cinco outras fontes abertas, os três inventários top-level e a resolução das falhas literais. Este estado não altera 1/27 para 2/27.

### Atualização de 04/11/2026 — SourceWhole candidato de Matrizes RO 2026

A leitura visual completa das 11 matrizes foi materializada como 11 registros estruturais com 114 linhas, resumos e fórmulas; a divergência impressa da Anexo I foi preservada. O candidato SourceWhole V2 passou com 53/53 registros, 194 fragmentos literais, cobertura das 11 páginas, zero falhas e seis probes negativos rejeitados; revisão independente confirmou o denominador e o conteúdo. Artefatos imutáveis em `var/jobs/ro-matrices-2026-raster-sourcewhole-20261104/`.

A instalação fica suspensa pelo checkpoint serial North registrado em `ro-matrizes-2026-raster-visual-review-20261103.json`: “do not bind candidates during the active BASE429 checkpoint”. Como esta fonte é EF, nenhum adapter/receipt ativo ou manifesto foi alterado sem clareza de liberação do hold. O candidato não altera o 5/18 nem 1/27.

### Atualização de 04/11/2026 — candidato SourceWhole de Matrizes RO 2025 (EM)

O readback visual cobriu os 12 anexos rasterizados I–XII das pp.8–19: 330 linhas e resumos impressos, conferidos por pares. O Anexo VIII foi completado pelo render integral; os indicadores e observações nativos das páginas 1–26 foram vinculados a registros de contexto por texto nativo integral. O inventário nomeia os 16 anexos: XIII=79, XIV=127, XV=64 e XVI=60 células nativas (330 no total), além das 12 matrizes rasterizadas.

A candidata SourceWhole V2 de attempt 05 passou com 393/393 registros, páginas 1–26, zero falhas literais e seis probes negativos rejeitados. O recibo candidato é `var/jobs/ro-matrices-2025-raster-sourcewhole-20261104/candidate-attempt-05/whole-source-candidate/ro-matrizes-2025-whole-source-receipt.json` (SHA-256 `cc11ad2409227a91b4ba35a630ac6dd81436e4f9c38a1b9d44d493c77bf24723`). Revisão independente confirmou a cobertura e a alocação dos anexos. `UF_ready=false`; reconciliação da fonte não prova prontidão de RO.

O binding segue sem execução enquanto o checkpoint BASE429 permanece sem sinal de encerramento. A rechecagem não encontrou processo de integração ativo, mas a instrução North de 03/11 diz para não vincular candidatos durante o checkpoint sem limitar explicitamente o escopo a EF; o estado North continua datado de 28/10. A sidecar ativa permanece SHA-256 `546b2190502a5eacbb3940792239e9eb8afb05b66d721190714c7bfb0a5b0589`, o manifesto North `49dedc98c65374cf9e8a4aaaba4298fbbf5e8453bf5e5050bd2b673473daffd8`; não há recibo ativo de `ro-matrizes-2025`. O dry-run pré-binding mantém **5/18** linhas de RO prontas e 2/8 fontes obrigatórias reconciliadas, portanto 1/27 não mudou.

Readback, candidato, provas, diagnósticos e retenção ficam preservados em `var/jobs/ro-matrices-2025-raster-sourcewhole-20261104/`. A autorização para binding desta fonte EM aguarda confirmação sobre o checkpoint.


### Atualização de 04/11/2026 — inventário documental dos escopos de etapa RO

A evidência da capa do referencial de Educação Digital fixa o escopo EI/EF; a capa do RCEM fixa EM. Registrei `organization_type=integrated` e `inventory_evidence` para esses dois documentos em `data/manifests/north.json`, sem alterar `stages`, componentes, partes normativas, hashes de artefato ou fonte, caches, recibos ou bindings. A validação confirmou que os campos não alteram `extraction_config_hash` nem `source_scope_sha256`.

O diagnóstico oficial posterior reduziu os escopos de etapa sem inventário de 3 para 0. RO permanece em **5/18** recortes prontos e `UF_ready=false`; seis fontes obrigatórias seguem sem reconciliação compatível, há três falhas literais de amostragem, e as candidatas de Matrizes 2025/2026 continuam sem receipt instalado. Evidência e preimage: `var/jobs/ro-stage-inventory-metadata-20261104/` (`scope-inventory-result.json`, `readiness-after.json`, `before-north.json`). Esta alteração fecha apenas o inventário documental top-level; não declara uma UF pronta.


### Atualização de 04/11/2026 — readback visual integral de Eletivas RO

A leitura visual das pp.24–117 foi concluída nas 94 páginas adicionais; somada às pp.1–23 e 118–119 do censo anterior, há revisão de todas as 119 páginas do PDF `709c00a8…39217ddb`. Os três readbacks cobrem pp.24–55, 56–87 e 88–117 com hashes por render e comparação com cache/sidecar, em `var/jobs/ro-eletivas-whole-readback-20261104/readbacks/`.

A revisão encontrou diferenças que bloqueiam SourceWhole: p.35 é uma nova eletiva LGG6; divergência de paginação no índice MAT1 (p.53/54); contagem divergente de habilidades na p.57; três habilidades do cache sem sidecar na p.67; CHSAIF10 visível sem registro na p.70; classificação divergente para EM13CNT302 na p.74; EM13CNT106 visível no sidecar/imagem mas ausente no cache na p.80; e dois blocos visualmente repetidos de culminância na p.113. Os registros são observações para revisão, não correções automáticas nem alegação de erro de currículo.

A reconciliação integral não foi emitida: o censo visual identifica conteúdo e discrepâncias, mas não fecha o denominador das estruturas nem o vínculo literal. Resumo e retenção: `var/jobs/ro-eletivas-whole-readback-20261104/readback-summary.json` e `retention.json`. RO permanece em 5/18 linhas e 1/27 UFs prontas.

### 2026-11-04 — Eletivas MAT10, página 70: candidato de split validado, sem binding

A leitura visual integral das páginas 1–119 identificou na p.70 dois códigos locais na mesma faixa. O adapter ativo havia unido o texto de CHSAIF10 ao registro CN11IF. O candidato v2, preservado em `var/jobs/ro-eletivas-mat10-skill-split-20261104/adapter-candidate-v2.json` (SHA-256 `268a9b9c6e512f03bfb809cba09179d29a22acc01d7c1d80e7d819657e2fb3ae`), separa as redações completas com fragmentos literais consecutivos e caixas sem sobreposição; revisão independente visual/geométrica: `peer-review-geometry.json` (SHA-256 `9166fceebca2e4796205133ceba094a2403d3400c18641289f2ab568f583a0a5`). O registro pai `projeto-MAT10-p70-campo-56` é `secao_normativa`, enquanto os filhos são habilidades; a cobertura exclui seções normativas e referências da contagem de aprendizagem (`pipeline/build_coverage_manifest.py`), preservando o pai apenas como contexto hierárquico. O delta continua isolado: nenhum adapter ativo, manifesto, recibo, bundle ou publicação foi alterado. Eletivas ainda não está SourceWhole; a UF não está pronta. A integração fica retida pelo checkpoint BASE429 até sinal de encerramento/liberação.

### Atualização de 04/11/2026 — diagnóstico visual das três falhas literais amostradas

A reexecução do diagnóstico no ambiente Python fixado confirmou novamente RO em 5/18, sem caches stale, inventários ausentes ou estratos faltantes; as mesmas três falhas literais persistem. Em renders registrados e revisão visual independente, os itens `ca:ro-educacao-digital-2026:f241507aa85d9acc555d` (p.109, impressa 10) e `...:c17d82cbbd7a868c7c75` (p.120) são menções explicativas/lista de códigos confundidas com habilidades: nenhum contém a redação oficial da habilidade indicada. O item `ca:ro-rcem-2022:7122c6d5d68e42fb36b6` (p.475, impressa 474) corresponde à habilidade EM13CNT101, mas o cache perde palavras materiais e mistura a habilidade com os comentários de Biologia, Física e Química. Readback, hashes das renders e revisões: `var/jobs/ro-literal-sample-readback-20261104/visual-readback.json` e `retention.json`. Não houve alteração de cache, adapter, recibo ou binding. Corrigir essas amostras requer deltas de extração/reconciliação validáveis; o trabalho de RO ainda exige SourceWhole das demais fontes obrigatórias e não muda a contagem de UFs prontas.

### 2026-11-04 — candidatos de extração RO para as falhas literais

Em caches isolados, uma configuração de página para Educação Digital (pp.109 e 120 como páginas com menções explicativas, sem habilidades impressas) removeu os três itens falsos sem perda de habilidades definidas nessas páginas. Para o RCEM p.475 (impressa 474), regras `combined_code_text` delimitadas aos corpos antes dos comentários disciplinares recuperaram integralmente EM13CNT101 e EM13CNT102 e substituíram as transcrições cortadas nessa extração candidata. O diagnóstico somente leitura com os caches candidatos e os demais caches atuais conferiu 150 amostras RO, zero falhas literais e zero caches stale. Relatório: `var/jobs/ro-native-order-cache-candidate-20261104/readiness-candidate-ro.json`; retenção e hashes em `var/jobs/ro-native-order-cache-candidate-20261104/retention.json`. Revisão independente dos deltas está pendente. Nenhum manifesto/cache ativo, recibo ou binding mudou; RO continua 5/18 e não está pronta.

### Revisão independente dos candidatos de extração — 04/11/2026

A revisão dos artefatos corretos confirmou os dois ajustes. Em Educação Digital, o candidato v2 não deixa códigos das pp.109/120 como habilidades e preserva as menções e o texto explicativo em `secao_normativa`; em RCEM, o candidato de layout substitui os itens corrompidos por EM13CNT101 e EM13CNT102 completos, com caixas encerradas antes dos comentários disciplinares. `comparison-v2.json` (SHA-256 `350ea01bf75048f6cf4b5995cf5947f62fea8945a802085da7fc9c3f5d3f8417`) e `readiness-candidate-ro.json` (150 amostras, zero falhas) foram conferidos. São ainda candidatos: o hold BASE429 continua sem confirmação, os caches/manifests ativos e recibos seguem intactos, e não há novo aceite de prontidão de UF.


### 2026-11-04 — revisão da candidata SourceWhole de Eletivas RO

A revisão independente rejeitou a alegação SourceWhole da candidata em `var/jobs/ro-eletivas-sourcewhole-candidate-20261104/`. As contagens declaradas conferem (1.035 IDs únicos; 916 registros do adapter; 394 itens de cache; 211 unidades; 119 páginas), mas isso não fecha a reconciliação documental: a única parte do recibo ainda se chama “Documento integral; reconciliação de índice e partes pendente”, apesar de `pending_parts=[]` e do resultado automatizado `whole_source_reconciled=true`. O resumo visual existente continua listando diferenças nas pp.35, 53/54, 57, 67, 70, 74, 80 e 113; o candidato v2 da p.70 não resolve as demais. A evidência de leitura visual também não equivale à confirmação de todos os campos curriculares do documento.

A adjudicação e retenção atualizadas estão em `var/jobs/ro-eletivas-sourcewhole-candidate-20261104/sourcewhole-adjudication.json` e `retention.json`. O recibo/candidato permanecem isolados; manifesto, cache, bindings e publicação ativos não foram alterados. Eletivas segue sem reconciliação integral, RO permanece 5/18 recortes, e o total continua **1/27 UFs prontas**. Próximo passo: resolver os deltas por página e estabelecer um inventário de partes baseado nos títulos/estrutura do documento antes de emitir nova prova SourceWhole.


### Atualização — revisão independente dos deltas de Eletivas RO

A revisão por página distingue o que já avançou do que segue aberto: p.35 ainda perde EMIFLGG02 no cache; pp.53–54 preservam uma divergência de paginação sem correção inferida; p.57 tem 13/13 habilidades na cache candidata, mas redação/vínculo por ocorrência não validados; p.67 mantém mistura de colunas no cache e dez códigos sem registros de habilidade no sidecar; p.74 mantém EM13CNT302 no sidecar sem habilidade no cache. O delta v2 de p.70 passou revisão visual/geométrica, e a cache candidata contém EM13CNT106 na p.80, ainda sem peer específico. Na p.113 a duplicação textual existe na fonte, mas sua intenção editorial permanece indeterminada; não duplicar item. Relatório: `var/jobs/ro-eletivas-sourcewhole-candidate-20261104/page-delta-audit.json`. Esses ganhos/deltas não fecham SourceWhole nem alteram prontidão: 1/27.

### Candidata isolada — página 67 de Eletivas RO

A extração isolada com `non_curricular_code_pages=[67]` removeu dez habilidades formadas por códigos do bloco de objetos do conhecimento e preservou a seção documental que contém esses códigos e o restante do texto. As 383 entradas de cache fora da p.67 são semanticamente idênticas às caches ativa e candidata anterior, desconsiderados somente timestamps de geração. Cache SHA `dab23cff5b5fb29fe9dcc2a4556dd0d72b641ccf043167fa45bcfe9ad66375c7`; comparação em `var/jobs/ro-eletivas-p67-noncurricular-candidate-20261104/comparison.json`. Revisão independente pendente; candidato não instalado, RO segue 1/27.


### Revisão independente da candidata da p.67 — aprovada em 04/11

A revisão visual confirmou que os dez códigos estão sob “Objetos de Conhecimento” e não apresentam redações de habilidades. A candidata remove os dez itens incorretamente classificados, mantém a seção documental completa com todos os códigos e não altera semanticamente registros das outras páginas. Parecer: `var/jobs/ro-eletivas-p67-noncurricular-candidate-20261104/peer-review.json`. O delta da p.67 está aprovado como candidato isolado; Eletivas ainda não tem SourceWhole válido e RO continua 1/27.


### Atualização de 04/11/2026 — Matrizes RO 2025 integradas

Após o encerramento de BASE429 confirmado pelo usuário, integrei `ro-matrizes-2025` serialmente. O placeholder de parte única foi substituído por Portaria, Anexos I–XVI e uma unidade separada de contexto documental (explicitamente não normativa). O adapter ativo é proveniente da attempt-05 revisada; a cache foi refeita com a configuração atual. O receipt ativo em `data/manifests/reconciliation/ro-matrizes-2025.json` reconcilia 393/393 registros em 18 partes/unidades; 0 falhas literais; 6 controles negativos rejeitados. Anomalias aritméticas impressas foram mantidas.

O diagnóstico oficial `scripts/uf-readiness-dryrun.py RO` reconhece a fonte com `whole_source_reconciled=true`, mas mantém Rondônia em **5/18 recortes** e `uf_ready_diagnostic=false`; as demais fontes obrigatórias ainda impedem a prontidão. Relatório: `var/jobs/ro-matrices-2025-integration-20261104/ro-readiness-after.json` (SHA-256 `faf87b05a91795b9e448d2c1967d6218edb17ef41d2ff4336d63bd91e7241d5a`). A base nacional/publicação não foi recomposta; nenhuma contagem foi alterada: **1/27 UFs prontas** até uma confirmação de gate nacional atual. Preimagens e recibos de execução estão preservados em `var/jobs/ro-matrices-2025-integration-20261104/`.


### Atualização de 04/11/2026 — Matrizes RO 2026 integradas

Integrei `ro-matrizes-2026` depois de Matrizes 2025. O placeholder de parte única foi substituído por Portaria, Anexos I–XI e contexto documental separado (explicitamente não normativo); a cache foi refeita com o adapter e a lista de partes atuais. O receipt ativo em `data/manifests/reconciliation/ro-matrizes-2026.json` reconcilia 53/53 registros em 13 partes/unidades, zero falhas literais e seis controles negativos rejeitados. A revisão independente foi `pass_with_limits`: corroborou as 11 matrizes, escopo, legibilidade e anomalia impressa do Anexo I, mas não fez uma segunda transcrição célula a célula. A divergência 192 versus soma 256 foi preservada.

O diagnóstico oficial continua em **5/18 recortes**, com `uf_ready_diagnostic=false`; quatro fontes obrigatórias ainda não têm SourceWhole ativo (RCEM, Eletivas, RCRO-EF e Educação Digital). Relatório: `var/jobs/ro-matrices-2026-integration-20261104/ro-readiness-after.json` (SHA-256 `f3fc94f9f526cd2a1a4f79eee7d224a248c878ada546ecba13b99fa49c132fa4`). A contagem nacional segue **1/27**; não houve composição nem publicação nacional. Registros, preimagens e revisão estão em `var/jobs/ro-matrices-2026-integration-20261104/`.


### Atualização de 04/11/2026 — Delta Eletivas RO p.67 integrado

Após confirmação de encerramento de BASE429, integrei somente a correção revisada da p.67 de `ro-eletivas-2026`. A extração integral (119 páginas) foi refeita com Python 3.11.15, PyMuPDF 1.26.7 e Pillow 13.0.0, usando o adapter ativo; a configuração calculada confere com a cache. O cache candidato isolado não foi copiado. Comparação com a preimagem: fora da p.67, os 383 IDs e o conteúdo permanecem iguais, e o histórico de revisão foi preservado; na p.67, os dez códigos permanecem na seção documental e não geram registros `habilidade` (antes havia dez falsos registros). Cache ativo SHA-256: `6389f4d007dbd7f07b4cede94da7e6630277ada8cbab07dc8be4557b917f139c`. Parecer limitado à página: `var/jobs/ro-eletivas-p67-noncurricular-candidate-20261104/peer-review.json`; integração e retenção: `var/jobs/ro-eletivas-2026-p67-delta-integration-20261104/`.

O diagnóstico oficial atualizado confirmou caches atuais, 150 amostras sem falhas literais e **5/18 recortes prontos**, porém `uf_ready_diagnostic=false`. Só 4/8 fontes obrigatórias têm SourceWhole ativo; Eletivas, RCEM e Educação Digital ainda falham a reconciliação por ausência/divergência de recibo, e RCRO-EF também tem OCR pendente. O diagnóstico sinaliza 1.024 itens de Eletivas sem conta no recibo; portanto a revisão p.67 não fecha SourceWhole. Nenhuma composição/publicação nacional ocorreu e a contagem permanece **1/27 UFs prontas**. Relatório: `var/jobs/ro-eletivas-2026-p67-delta-integration-20261104/readiness-after.json` (SHA-256 `40a06504d181a2f9aa50802a6d78df612f63df703f834354137f1224462b1c3a`).


### Complemento read-only — adjudicação de páginas Eletivas após a reextração

Três revisões independentes atualizaram achados antigos do page-delta audit: p.35 tem 8/8 habilidades na união adapter+cache (embora faltem campos estruturais visíveis); p.74 fornece EM13CNT302 pelo adapter ativo e pela finalização; p.80 tem EM13CNT106 integral na cache ativa e adapters, então a antiga alegação de ausência na cache está obsoleta. A p.67 já foi corrigida e reextraída. Relatórios: `var/jobs/ro-eletivas-sourcewhole-candidate-20261104/peer-page35.json` (`a497620b5915084ea589beced4f38770a897b73a3f544322cbea726271dafff3`), `peer-page74.json` (`0b72ff6ba31ba099e8a8bddd50aa14041c94b6ccd534f3d30ed366b7476c3057`), `peer-page80.json` (`128cc7ce557560d49a298e4b2dae48a2f42877410526375dff557e42b64e6264`). Consolidação imutável: `var/jobs/ro-eletivas-2026-p67-delta-integration-20261104/supplemental-page-reviews.json` (SHA-256 `7888de74572dd2dd62699083a56c7523b49b59c14b565522300d733de183b897`).

Esses resultados corrigem lacunas específicas do cache e não validam todos os campos das páginas. Continuam abertos, entre outros, pp.53–54, 57 e 113; o recibo SourceWhole de Eletivas segue rejeitado pelo denominador visual incompatível e parte genérica pendente. Não houve novo diagnóstico porque nenhum dado ativo mudou desde `readiness-after.json`: Rondônia continua em 5/18 e **1/27 UFs prontas**.


### Atualização de 04/11/2026 — Eletivas RO p.56 estruturada e integrada

A p.56 de `ro-eletivas-2026` tinha grandes lacunas de campos visíveis. O candidato acrescentou 36 nós: justificativa, unidade curricular, eixos, nove objetos do conhecimento, sequência, recursos, quatro critérios de avaliação, seis opções de culminância, quatro referências, carga horária e autoria. A revisão visual independente foi `pass_with_limits`; os 36 registros passaram por `source_uncoded_items` e finalização sem falhas literais/IDs duplicados. Um relatório corretivo substituiu apenas a lista de chaves duplicada do relatório inicial; o adapter de 36 adições é único. Referências foram transcritas, sem validação externa.

O adapter ativo e a cache foram integrados serialmente, com preimagens preservadas. A cache foi refeita nas 119 páginas (Python 3.11.15/PyMuPDF 1.26.7/Pillow 13.0.0), configuração conferida, conteúdo extraído e IDs mantidos; históricos de revisão preservados. Adapter SHA-256: `f3b473169381552f3b192ce957942493d918c1e185091ec1a9955d6f25af8b77`; cache SHA-256: `38a371d1124b29cb8ba9358791655279d1a295187c27e00ee8efbd04611338a1`. Evidências e retenção: `var/jobs/ro-eletivas-p56-structured-fields-20261104/`.

Readback oficial após a integração: 18 recortes, **5 prontos**, 150 amostras e zero falhas literais, mas `uf_ready_diagnostic=false`. Eletivas continua sem recibo SourceWhole válido (1.060 registros ainda sem vínculo documental aceito); RCEM, RCRO-EF e Educação Digital também seguem pendentes, com OCR pendente em RCRO-EF. Sem composição/publicação nacional, Rondônia não conta como segunda UF: total segue **1/27**. Diagnóstico: `var/jobs/ro-eletivas-p56-structured-fields-20261104/readiness-after.json` (SHA-256 `014364019918db3a49d1a10d22498e77e5252e998b742dc838e754b1e6efeb43`).


### Reconciliação do denominador de Eletivas — 04/11/2026

A adjudicação independente da candidata anterior permanece válida: o recibo SourceWhole de Eletivas não pode ser instalado porque declara uma parte genérica com reconciliação de índice pendente, e os inventários visuais anteriores usavam denominadores diferentes. A revisão de pp.24–55 contou 289 unidades; a recontagem harmonizada de pp.56–87 registra 355; a recontagem de pp.88–117 registra 402. O inventário independente das pp.1–23 e 118–119 documenta as partes editoriais, os índices de pp.8/23/53/73/99 e o fim bibliográfico, mas ainda não fornece um denominador atômico completo compatível com as outras faixas. Os quatro relatórios cobrem as 119 páginas como leitura visual parcial, porém não formam ainda um censo homogêneo nem sustentam um recibo integral.

Relatórios novos: `var/jobs/ro-eletivas-sourcewhole-candidate-20261104/independent-inventory-edges-001-023-118-119.json` (SHA-256 `79549115d7b03f73152b12b7752282f9bb96d7d9e08b8bf8d576321eecdf25ed`), `var/jobs/ro-eletivas-whole-readback-20261104/independent-inventory-harmonized-056-087.json` (SHA-256 `dcc36b2baf98407125894d09967e97249bdfafc3c58a30713865327524d42241`) e `var/jobs/ro-eletivas-sourcewhole-candidate-20261104/harmonized-inventory-088-117-v2.json` (SHA-256 `b12224dcc0623cc43f2c6b46bb0026fae03d78429a352cab7275a2e4ffc65240`). O inventário anterior de pp.24–55 é `independent-inventory-024-055.json`. A recontagem preserva as duas ocorrências de CULMINÂNCIA em p.113; referências e listas foram mantidas como contexto/contêineres conforme a regra de cada inventário, o que ainda requer harmonização final.

O diagnóstico local continua em **5/18 recortes e 4/8 fontes SourceWhole**. RCEM tem 2.138 itens sem vínculo aceito, Eletivas 1.060, RCRO-EF 2.461 e Educação Digital 887; a cache RCRO-EF ainda reporta `ocr_processing_pending` no nível global, apesar de zero itens individuais marcados pendentes. Não houve mudança de cache, manifesto, recibo ou bundle nesta etapa. Sem SourceWhole e reavaliação da UF, RO não conta como segunda UF e o total permanece **1/27**.


### RCRO-EF RO — OCR de páginas 1 e 43 concluído, transcrição pendente — 04/11/2026

A cache ativa de `ro-rcro-ef` tinha `ocr_pending=true` porque Tesseract não encontrava o modelo português `por` nas páginas físicas 1 e 43. Registrei uma execução candidata isolada, usei `tessdata_best` oficial (modelo SHA-256 `711de9dbb8052067bd42f16b9119967f30bada80d57e2ef24f65d09f531adb04`, licença Apache-2.0) e mantive o modelo no job para reprodução. A extração candidata processou 591/591 páginas; depois de revisão visual independente, integrei a cache e os dois resultados OCR, preservando a preimagem SHA `a3aa0d220203feb27f1f4dda860a8f107c9d802b0e0fab0ef95e75ce931c888e`. Cache ativa SHA `94293a5d6e13d12f41ce04d7ccd82cb6d4e2f901672bb1070a528bc419d77827`; `ocr_pending=false`, 2.196 itens e cinco avisos. Os 429 registros do adapter passaram pelo finalizador em memória sem falhas literais ou IDs duplicados.

A revisão independente não aprovou a transcrição literal: p.1 é uma capa com título visível que o OCR não recuperou; p.43 contém confusões no código EI02TS01, números e rótulos do infográfico. A cache mantém `ocr_transcription_review_pending=true`; nenhum texto OCR foi corrigido manualmente. O modelo, os caches OCR, os relatórios e a preimagem permanecem retidos em `var/jobs/ro-rcro-ef-ocr-candidate-20261104/`. Provas: `candidate-extraction.json` (SHA `8b8af6a8c594cb418a944f1ac79239b00cf9635ab5856e0d9e4f2963b835940a`), `visual-review-pages-001-043.json` (SHA `acc3ea08f7d1005b1f6585479921f370393ce20843da39c692b1ef73d645737a`), `active-integration-readback.json` (SHA `44db1ec9b2dfda90fe52140a3c7a87895aabdca74964e561b68893e7701d2396`) e monitor de recursos `var/jobs/ro-rcro-ef-ocr-candidate-20261104-resources.json`.

O dry-run oficial depois da integração permanece em **5/18 recortes** e **4/8 fontes SourceWhole**. O bloqueio `ocr_processing_pending` foi removido, mas RCRO-EF ainda não tem recibo SourceWhole compatível e tem 2.462 itens sem conta aceita. O diagnóstico geral segue `uf_ready_diagnostic=false`; nenhuma composição nacional ocorreu e o total segue **1/27 UFs prontas**. Relatório: `var/jobs/ro-rcro-ef-ocr-candidate-20261104/readiness-after-integration.json` (SHA `e3700d49c4231b8a49318d376a744a6378ebee6f9d01189753fecefbde798037`).
