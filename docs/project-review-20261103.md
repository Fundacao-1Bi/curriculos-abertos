> **Atualização 03/11/2026 — SP:** consulte [o checkpoint operacional](sp-checkpoint.md). O checkpoint operacional foi fechado na continuação de 03/11; os registros abaixo permanecem como histórico.

# Estado do projeto, retenção e próxima execução — 03/11/2026

Auditoria a pedido do usuário: leitura do checkout, evidências, hashes de
manifestos/provas, inventário de recursos e HTTP local. Não executou build,
extração, teste com banco, exportação, composição, promoção ou alteração de
default. O inventário é um snapshot; refazer verificações antes de operar.

## Estado do produto

O projeto tem portal Next.js/React, API REST e MCP sobre domínio compartilhado,
PostgreSQL, worker de ingestão/exportação e pipeline Python. Bundles imutáveis
permitem instalar dados já extraídos; não é necessário reextrair fontes para
validar um ajuste de software. A infraestrutura funcional e a prontidão
documental do currículo têm estados distintos.

O checker do ECA, com data de corte **02/11**, passou integridade do manifesto,
IDs/schema (zero duplicações), BNCC e revisão do parser. Permanecem reprovados:

| Dimensão | Evidência no mesmo checker |
| --- | --- |
| Cobertura pronta | 23/565 escopos; 51 sem inventário e 89 sem aprendizagem estruturada; nenhuma linha de recorte obrigatória ausente |
| Aplicabilidade APP-01 | Cinco de 283 fontes obrigatórias passam; 278 erros restantes |
| Reconciliação ING-03 | 289 erros; não interpretar todos como a mesma causa |
| Literalidade J03 | 5.680 amostras, 122 falhas literais e 90 estratos sem amostra; zero erros de âncora |
| Aceite nacional | 1/27 UFs; fechado |

Esses são resultados persistidos do artefato pinado, não uma nova avaliação
com data de 03/11. A run seguinte deve reproduzir causas por fonte, usando
relatórios pequenos, e não apenas reduzir contadores alterando gates.

## SP: o que está consolidado

**SP tem consolidação técnica verificável e publicamente consultável por pin
no QA. Não é a publicação padrão atual do portal principal ou do QA.**

| Papel | Identidade / estado confirmado |
| --- | --- |
| Referência técnica SP | `ca-update-eca79f490623fc39addc954989d5e83f` (ECA); 9.071 registros SP, cinco fontes, 23/23 escopos SP prontos |
| Manifesto ECA | `data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json`; SHA `b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952` |
| Base da continuação anterior | `ca-41c0553542d47d558786`; manifesto SHA `23e96c1871d109c424a1f279ad30ad465bce82a6bcf0d9e1ae85d3e77ffff850` |
| RAW pinado SP | `ca-6322847fcb22f153fcd1`; manifesto SHA `fbdc9c37556e0ce5946db2dd8d8550ad28b9b27a650d94c3cbd2a1e3c4166a41` |
| Publicação filesystem | `latest.json` continua apontando `ca-7d302a9c674a97b83278`; manifesto SHA `be4427301b0300d3ac751f9bb0627216ad84e5be16b9b733273e71522ec5360d` |
| Principal `localhost:3000` | `/api/ready` serve `ca-77fb8076598b567e1ba3`; SP não pronta (1.327 itens / três fontes) |
| QA `localhost:3111` | Default `ca-41c0553542d47d558786`; SP não pronta sem pin. ECA permanece publicada e SP pronta quando consultada explicitamente |
| Gate nacional do ECA | 23/565 escopos; 1/27 UFs; nacional reprovado. O sucesso de SP não é aceite nacional |

Consulta reproduzível, somente leitura:

```sh
curl --fail --silent 'http://localhost:3111/api/v1/ufs?publication=ca-update-eca79f490623fc39addc954989d5e83f'
```

O ECA contém 303 fontes, 207.285 itens, 57.423 relações e 75 shards. Os hashes
dos manifestos e das provas compactas foram relidos nesta auditoria; não foi
repetido o hash integral de todos os shards nem reexecutado o QA completo.
O closeout v6 documenta preservação das 298 fontes fora do alvo, 55.621 relações
e 542 linhas de cobertura. Use ECA como referência técnica SP e ca41 como base
anterior comprovada; ao derivar uma continuação, registrar explicitamente a
base escolhida e os deltas herdados. Não modificar `latest` ou defaults como
efeito dessa designação documental.

As cinco fontes reconciliadas no overlay do aceite são:

| Fonte | Registros | Páginas |
| --- | ---: | ---: |
| Currículo Paulista EI/EF | 6.311 | 401 |
| Currículo Paulista EM, incluindo a parte curricular FTP | 1.423 | 301 |
| Educação Digital e Midiática 2026 | 1.211 | 74 |
| Resolução SEDUC 156/2025, corpo | 88 | 1 |
| Resolução SEDUC 156/2025, anexos | 38 | 15 |

SourceWhole V2 passou para as cinco fontes no overlay, sem partes pendentes.
As provas de 02/11 no mesmo candidato incluem publicação administrativa real,
aplicabilidade com controles negativos, API, MCP HTTP/stdio, navegação
desktop/mobile sem violações axe nos percursos observados, export JSON/CSV e
reimportação SP com igualdade integral e idempotência. A reimportação incluiu
10.888 itens / oito fontes por dependências e ancestrais; isso não contradiz
os 9.071 registros das cinco fontes SP.

O índice [project-review-20261103.json](evidence/project-review-20261103.json)
registra hashes e caminhos exatos das 15 provas/artefatos centrais e respostas
HTTP atuais. Os resultados de reimportação são
`docs/evidence/reimport-qa-reimport-07efd986-ac89-43c5-9274-5e2aca67eed8.json`.
As demais provas API/MCP/browser/publicação estão enumeradas no índice.

Não houve revisão pedagógica humana: os recibos declaram `not_reviewed` e a
prova declara `human_pedagogical_approval=false`. Relatar esse limite com
clareza. `requirements.md`, ACE-01, não exige revisão humana de cada registro;
não adicionar esse bloqueio artificialmente. A conclusão técnica também não
promete cobertura integral das matrizes específicas EPT nem da edição 2027.
Os sucessores 103/2026 e 99/2026 estão inventariados em
`docs/evidence/source-audit-sp-ace01/future-successor-inventory-20261102.md`;
sua ingestão/anexos de 2027 continuam pendentes.

## Retomada: corrigir o mapa antes de produzir mais dados

Os checkpoints de 01/11 e o de 02/11 12:40Z antecedem provas posteriores.
Preservar esses documentos como história, mas usar este adendo e as evidências
efetivas para decidir trabalho pendente. O checkout está em
`checkpoint/2026-10-29-j11-diagnostic`, HEAD `dcc7612`, com 36 arquivos
rastreados modificados e muitos não rastreados. Não resetar, fazer checkout,
limpar o Git ou sobrescrever trabalho existente.

O fluxo de candidato preparado já está implementado no working tree em
`src/admin/candidates.ts` e na rota administrativa. Não implementá-lo de novo.
A última tentativa, `qa-sp-acceptance-ab37faf5-0fd8-402b-b355-43d31a2eead3`,
falhou porque o harness exigiu `prepared`, mas ECA já estava `published`, com
default ca41 e três publicações. Abortou antes de criar outra publicação/conta.
Isso pede revisão de replay/reconciliação, sem mudar visibilidade via SQL e
sem produzir outra cópia nacional para repetir o cenário.

Preservação obrigatória adicional:

- ECA completo, ca41 completo, RAW ca632 e base publicada completos, com os
  manifestos/checksums e proveniência necessários à cadeia anterior.
- Overlay `var/jobs/qa-sp-overlay-normalized-20261101t1752z/reconciliation/`
  e `overlay-normalization.json`; manifesto SHA
  `a937d0e13c587bd5fe18edbe1535e2332f2d0c028e69c7f1ec8b39f6bca5827c`.
  Os cinco recibos SP desse overlay diferem dos ativos em
  `data/manifests/reconciliation`; não são duplicatas intercambiáveis.
- Closeout v6 em
  `var/jobs/qa-sp-acceptance-34fbb57d-57d0-4667-b60b-430680f3da70/ca-632-private-composition-closeout-v6.json`,
  SHA `616f301dbe1884e28862fd2602899e8e9aee468b49e32cf1845d6be5b8e4710e`.
- Checker original em `var/ingestion-revalidation/ca-update-eca79f490623fc39addc954989d5e83f.json`,
  SHA `363c4f1302bbe89df210e7ddc055e73aeb5fef2e2d1dba856c981e4e1155cab2`.
- Checker corrente na cópia do job
  `var/jobs/qa-sp-acceptance-9bfb4a76-46a4-4dac-afb8-678f66cc9b14/ingestion-revalidation/ca-update-eca79f490623fc39addc954989d5e83f-current-b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952.json`,
  SHA `df6866e707ab4319d52279fb5840e5739231f5fab9315fc8d2982e8ddeb5122a`.
  O path equivalente diretamente em `var/ingestion-revalidation` não existe.
  Não remover a cópia do job alegando que a prova está no path original.
- PDFs originais, caches e sidecars pinados, recibos, estados, histórico
  administrativo, provas de rollback e pacotes privados. Manter imagens e
  volumes de runtime/rollback até decisão específica.

## Storage: medição e decisão desta intervenção

Inventário inicial:
`docs/evidence/storage-inventory-20261103-before.json` (13:56 UTC / 10:56 BRT).
Havia **38,94 GiB livres**. Tamanhos aparentes, sem somar como ganho possível:

| Diretório | GiB aparentes aproximados | Decisão |
| --- | ---: | --- |
| `var` | 44,84 | Classificar por execução, sem apagar árvore inteira |
| `data` | 12,01 | Preservar originais, caches, manifests e bundles canônicos |
| `var/qa-toei-candidate-data-20261101` | 10,55 | Preservado: VM mantém diretório aberto |
| `var/qa-ingestion-data-20261031` | 9,98 | Preservado: VM mantém diretório aberto |
| `var/backups` | 8,07 | Preservado; não é resíduo por ter restore aprovado |
| `var/jobs` | 5,40 | Preservado nesta limpeza; contém provas únicas e mounts ativos |
| `docs` / `.git` | 1,97 / 2,08 | Preservados; evidência e histórico |

Docker informa imagens 34,13 GB, volumes 22,12 GB e build cache 36,23 GB.
Essas medidas se sobrepõem e não equivalem a bytes físicos recuperáveis.
Há principal, QA SP `3cdaa4`, recursos remanescentes do QA `a3f8cd` e outro
projeto (ContentiZAP). Não remover por estar parado ou por ausência de links.
Não iniciar/reiniciar Docker para resolver handles ou limpeza.

As duas maiores árvores sem mount atual falharam na guarda `lsof`: a VM
Virtualization mantinha FDs de diretório. Foram retidas integralmente.
Os jobs principais tinham apenas exports concluídos e ingestões/validações
pausadas; nenhum `queued/running` foi observado. Jobs pausados continuam
protegidos e não foram retomados/cancelados.

O escopo selecionado para descarte seletivo, após plano e guardas, é **277
arquivos / 617.530.880 bytes lógicos (589 MiB)** dentro de:

- `var/qa-es-source-update-candidate-20261031/data`;
- `var/qa-toei-eval-root-20261101/data`.

Somente arquivos de `raw`, `extracted` e shards `*.jsonl.gz` com cópia de mesmo
path relativo em `data/`, tamanho e SHA-256 idênticos entram no plano.
Manifestos, metadados, recibos, arquivos únicos ou divergentes e diretórios
inteiros ficam retidos. O plano contém **cada path**, tamanho, SHA, identidade
do arquivo e cópia canônica. Guardas de processos, `lsof`, mounts, Docker,
ausência de jobs ativos do writer canônico e hashes antes/depois são
obrigatórias; falha impede a remoção.

Plano/execução/recibo/reconstrução:
`var/jobs/storage-review-20261103/`. O script
`verified_duplicates.py` é restrito a esta execução e exige SHA do plano;
não é um coletor geral de lixo nem deve ser executado novamente após fechado.
O resultado físico consta de `cleanup-receipt.json`: 277 arquivos removidos,
617.530.880 bytes lógicos e delta imediato de **17.104.896 bytes (16,3 MiB)**.
Não confundir bytes lógicos com o delta observado no filesystem.

Também foi removido **somente** o cache BuildKit
`vwr5lm3aszm9vemk7cs99jtob`, builder `desktop-linux`, 2,729 GB nominais.
O plano histórico o vincula à imagem diagnóstica `c8c962…`, cuja aposentadoria
tem recibo; a imagem continua ausente. A nova guarda confirmou cache privado,
imutável, recuperável, sem filhos, nenhuma build ativa e identidade estável.
O pai e todos os outros caches permaneceram. Imagens, containers, estados e
volumes ficaram idênticos antes/depois. O comando foi filtrado por ID, conforme
a [documentação oficial do Docker](https://docs.docker.com/reference/cli/docker/buildx/prune/#provide-filter-values---filter).
Plano e recibo: `buildkit-exact-plan.json` e `buildkit-cleanup-receipt.json`
no mesmo diretório da execução. O script `retire_cache.py` está encerrado;
não reaplicar seu plano nem ampliar o filtro.

Medição final em **03/11, 11:08 BRT**: **40,31 GiB livres**. Entre o instante
imediatamente anterior à primeira remoção e esse snapshot, o delta observado
foi **+2,56 GiB** (40.537.899.008 → 43.286.560.768 bytes livres). Na janela
da auditoria inteira, foi **+1,37 GiB** (41.810.411.520 → 43.286.560.768).
Há descarte assíncrono do Docker e consumo concorrente no filesystem; não
atribuir causalmente cada byte à limpeza nem somar os dois deltas.
Build cache passou de 63 registros / 36,23 GB para 62 / 33,5 GB nominais.
Não há prova de que os ~21 GiB das duas maiores árvores seriam recuperáveis.

O [recibo final](evidence/storage-review-completion-20261103.json) registra
essas janelas, novas consultas HTTP, a ausência dos 277 paths descartados,
o SHA correto das respectivas cópias canônicas e os 15 hashes de preservação
inalterados. Nenhum recurso único, backup ou job SP foi removido.

Após o descarte, os dois snapshots selecionados são **parciais**, não ambientes
prontos para retomada. Para restaurar apenas um path, consultar
`duplicate-plan.json`, verificar que a cópia `canonical` continua com o SHA
registrado e copiar somente aquele arquivo; revalidar seu hash. Isso não é
backup integral nem prova de restauração do ambiente.

As antigas instruções de retomar `var/qa-ingestion-data-20261031` em
`docs/continuation-checkpoint.md` e o override legado
`var/qa-ingestion-override.yaml` não devem guiar a próxima run: o QA associado
foi aposentado e a referência operacional atual é o QA SP identificado por
fingerprint. As duas árvores grandes foram preservadas; esta observação não
afirma que tenham sido limpas.

## Plano recomendado para a long run

**Divisão adotada após a revisão com o usuário:** itens 1 e 2 formam uma
[Run 1 exclusiva de fechamento SP, preparada para Terra](run-sp-checkpoint-terra-20261103.md).
Os itens seguintes ficam para a [Run 2 com Luna](long-run-gpt-6-luna-20261103.md),
condicionada ao checkpoint SP concluído. Os prompts não iniciam execuções.
A mudança de default/publicação é uma etapa separada e não faz parte do
fechamento do checkpoint. As runs não devem ocorrer simultaneamente.

1. **Checkpoint operacional SP.** Ler este documento, índice de hashes,
   política e evidências; correlacionar runtime efetivo, pin ECA, base ca41,
   RAW, overlay e rollback. Preservar default/latest. Verificar o estado atual
   do executor e registrar/reconciliar falhas antes de alocar recursos.
2. **Replay de preparados.** Revisar o harness existente para reconhecer
   candidato já publicado/histórico com evidência válida, ou terminar com
   diagnóstico explícito sem mutação. Cobrir semanticamente `prepared`,
   `published` atual, `published` histórico após rollback, evidência divergente
   e rejeição de acesso público a preparados. Manter permissões, hashes,
   binding, isolamento e CAS; nunca alterar visibilidade por SQL para passar.
3. **Triagem de cinco fontes com pouco disco.** TO-EI, RR 38/2025, DF volumes
   2/3 e SC Inglês AI: já há recibos/caches. Revalidar bindings contra a base
   pinada, emitindo somente relatórios pequenos. O gate pode ler o bundle
   imutável; não exige nova extração/composição/importação. Não instalar um
   overlay nacional indiscriminadamente.
4. **Hierarquia e aplicabilidade.** As provas DF2/DF3/SC-LI excluíram 74/137/24
   divergências de `parent_id`; resolvê-las com gate separado antes de alegar
   prontidão. APP-01 exige evidência oficial por fonte/data de corte. RR é ato
   normativo, não prova de cobertura de uma UF inteira. Separar blockers reais
   de fonte, software, binding e aplicabilidade.
5. **Um lote de deltas reais.** Escolher apenas fontes cuja triagem tenha
   denominador/evidência suficientes; priorizar fechar as cinco acima.
   Acumular deltas locais validados. Compor no máximo uma vez no encerramento
   da rodada, somente se necessário, com prova de preservação fora do alvo,
   capacidade e QA compatível. MS, com piso provisório 737 e denominador
   aberto, não é a primeira frente desta rodada contida.
6. **Entrega/encerramento.** Índice de provas, alterações de software,
   deltas incorporados ou bloqueados, base/sucessor, recursos exatos, bytes,
   decisão de retenção e limpeza própria após sucesso. Não repetir API/MCP/
   browser/reimport só para renovar timestamps; repetir quando mudança afetar
   a propriedade comprovada.

Limites adicionais recomendados para esta rodada: **até 5 GiB de crescimento
persistente novo**, reserva operacional de **20 GiB livres**, uma tarefa
pesada por vez e no máximo um worker de extração. Os 15 GiB do preflight de
build continuam obrigatórios; para QA nacional, orçamento calculado real +
reserva prevalece sobre qualquer número fixo (40 GiB não é garantia).
O teto de 5 GiB é uma restrição da rodada proposta, não um limite já imposto
automaticamente pelo código. Registrar e medir o teto, incluindo Docker.
Não contornar recusa de capacidade ou executor.

Começar com trabalho documental/de código sem recursos nacionais. Se uma
integração completa não couber nesses limites, entregar deltas e evidência
verificáveis com checkpoint, sem declarar que o marco nacional passou.
Inspecionar os dois QAs existentes: um é a integração SP, o outro é passivo a
classificar. Não criar um terceiro nem aposentar o anterior implicitamente.

Prompt pronto em [long-run-gpt-6-luna-20261103.md](long-run-gpt-6-luna-20261103.md).
Selecione `gpt-6-luna` na execução; o texto não troca o modelo sozinho.
A recomendação de tarefas pequenas, critérios objetivos e checkpoints é uma
decisão operacional deste projeto, alinhada ao foco do modelo em tarefas
delimitadas. A [documentação oficial do GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)
confirma o ID e suporte a raciocínio/ferramentas; não é necessário adicionar
uma integração API ou chave para usar este prompt no Codex.
