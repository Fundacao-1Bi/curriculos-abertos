> **Entrada atual da beta progressiva:** para continuar a partir de SP + PA + CE (3/27), use a [retomada Luna de 08/11](long-run-luna-20261108.md). Este documento conserva o papel histórico e as provas do artefato que descreve.

# Base comum de continuação — 05/11/2026

Esta é a referência de continuação documental e de código para as próximas runs.
Consuma primeiro [data/bundles/continuation.json](../data/bundles/continuation.json),
que fixa manifesto, hashes, overlay, código e provas. Esta designação não promove
latest nem instala a candidata no banco ou como default do portal.

## Identidade e resultado

- Candidata privada: **ca-ded979edfd000badc9ec**.
- Manifesto: [data/bundles/common-base-20261105/snapshot.manifest.json](../data/bundles/common-base-20261105/snapshot.manifest.json).
- SHA-256: **03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55**.
- 303 fontes, **211.284 registros** e **57.423 relações**.
- Base ECA preservada; ca41 é ancestral explícito, não uma base concorrente.

| Avaliação sobre esta mesma candidata | Resultado |
| --- | --- |
| SP, aceite integral reexecutado com código e APP-01 de 05/11 | **1/27 UFs; 23/23 escopos SP; 9.071 registros** |
| Preservação do checkpoint SP/ECA | 9.071 payloads, relações, cobertura e amostras intactos; cinco bindings SourceWhole aprovados |
| Perfil progressivo atual | **0/27 UFs; 0/481 recortes** |
| Aceite nacional do produto | Não concluído; dados e jornadas das 27 UFs continuam separados |

O 0/27 progressivo não deve ser descrito como perda de SP ou zero UFs já
consolidadas. É o resultado do contrato progressivo ainda pendente. O relatório
progressivo não certifica o integral; o integral acima foi executado separadamente.
APP-01 é datado: uma nova data exige revisão compatível, sem apagar este aceite
nem converter uma pendência de atualização em perda de conteúdo.

## Avanços incorporados

- TO-EI: recibo real de 459 itens, com 88 textos corrigidos; relações existentes
  mantidas. TO ainda não conta como outra UF pronta.
- RO: Matrizes 2025/2026, Eletivas pp.56/67, RCEM p.475 e Educação Digital
  pp.109/120. Saldo de 46 registros; contextos originais e IDs RCEM preservados.
- ES: seis fontes EM com 3.953 adições e 457 vínculos hierárquicos revisados.
  Os 404 contextos ECA continuam byte a byte; nenhum registro ES foi removido.
- Metadados: 22 fontes com alterações explícitas, incluindo aplicabilidade SP,
  dependências, diagnósticos críticos e classificação complementar revisada.
- Sete recibos já existentes de RO, ES, RR, DF e SC foram vinculados aos mesmos
  registros da candidata, sem reextrair ou criar outro corpus.
- Código e manifests da árvore de trabalho ficam pinados no arquivo
  [var/jobs/common-base-consolidation-20261105T1911Z/common-base-code.tar.gz](../var/jobs/common-base-consolidation-20261105T1911Z/common-base-code.tar.gz) e no seu índice.
  HEAD sozinho não reproduz esta árvore com trabalho local.

Foram preservadas 136 amostras antigas válidas e adicionadas 159 nas fontes
alteradas. Oito invalidações têm payload, motivo e preimage nos ledgers. Duas
relações agrupadas tiveram apenas membros falsos retirados; os membros válidos,
IDs e históricos permanecem. Nenhuma relação inteira foi removida.

## Provas e pendências

- [Gate integral atual](evidence/common-base-20261105/integral-release-check.json).
- [Gate progressivo atual](evidence/common-base-20261105/progressive-release-check.json).
- [Preservação SP](evidence/common-base-20261105/sp-preservation.json).
- [Recibos paralelos compatíveis](evidence/common-base-20261105/unchanged-source-receipt-bindings.json).
- [Inventário das 30 frentes](evidence/common-base-20261105/parallel-advances.json).
- [Disposição e propostas restantes](evidence/common-base-20261105/advances-disposition.json).
- [Suplemento PR, rodadas 57–60](evidence/common-base-20261105/parallel-advances-supplement.json).
- [Auditoria independente do plano](evidence/common-base-20261105/consolidation-plan-independent-review.json).
- [Plano imutável](../var/jobs/common-base-consolidation-20261105T1911Z/composition-plan.json).
- [Prova de preservação fora dos alvos](../data/bundles/common-base-20261105/preservation-report.json).

Os 19 ajustes tipográficos SP continuam como propostas pinadas, sem RAW novo
aprovado para esta base. Há drafts e lacunas em outras UFs; o inventário não
converte ensaios, OCR executado ou revisões parciais em completude. LP/ES conserva
OCR pendente. Os recibos históricos compatíveis não certificam automaticamente
runtime atual, hierarquia, vigência ou prontidão de suas UFs.

## Retomada obrigatória

1. Conferir identidade e hashes em continuation.json; usar esse manifesto e
   código, preservando as bases anteriores e o material fora do Git.
2. Para reproduzir o integral, passar explicitamente o manifesto acima,
   o overlay var/jobs/common-base-sp-refresh-20261105-r1/reconciliation e a data 2026-11-05.
   Não avaliar ca41 ou latest e atribuir o resultado à base comum.
3. Para novos deltas, fixar a nova base nos recibos e conferir preimages,
   amostras, fontes, hierarquia e provas. Os pins ECA/ca41 das propostas antigas
   não mudam automaticamente porque os dados foram preservados.
4. Conservar os 404 contextos ES em atualizações futuras até provar a preservação
   de todo o conteúdo substituído. Eles são contexto, não aprendizagens extras.
5. Manter uma operação pesada por vez e cumprir storage-policy antes de criar
   recursos. Nenhum diretório, cache, bundle, QA, backup ou volume foi descartado.

57 shards ancestrais foram reutilizados e 23 novos gravados (37.466.782 bytes
comprimidos). A candidata depende dos arquivos ancestrais referenciados por
manifesto: uma cópia apenas do diretório novo não é um backup completo.
Não há nova prova de instalação vazia, runtime, API, browser, deploy ou revisão
pedagógica humana nesta consolidação.
