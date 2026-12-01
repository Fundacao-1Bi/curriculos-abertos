# Diretrizes operacionais para agentes

## Catálogo em uso desde 30/11/2026

A entrega atual usa os 54 JSONs estaduais de EF e EM em `data/catalogo/estados`, os registros de EI em `data/catalogo/infantil` e as tabelas nacionais em `data/catalogo/br`. Use `make data-ingest` para consolidar os dados e `make data-import` para ativar a edição no banco da instalação. A carga aceita lacunas de documentação e associações sujeitas a correção. Preserve os valores de origem e registre os limites da edição. Consulte [o fluxo de atualização](docs/data-pipeline.md).

Os marcos de 05 a 17/11 abaixo descrevem as rodadas documentais anteriores. Os perfis `progressive`, `progressive-em` e `integral`, seus checkpoints, OCR e recibos continuam disponíveis para auditorias opcionais. O fluxo de entrega atual começa nos dados estruturados.

Antes de criar candidatos ou executar testes com banco, build, extração,
composição, exportação, reimportação ou restauração, leia
[docs/storage-policy.md](docs/storage-policy.md). A política define orçamento,
exclusividade, registro antecipado e encerramento dos recursos. Os fluxos de QA
TypeScript listados na política agora entram obrigatoriamente em
`scripts/qa-executor.ts`, com lock entre sessões, orçamento, registro e
reconciliação explícita de interrupções. Não contorne uma recusa chamando o
worker, Docker ou SQL diretamente. Builds, extrações Python e operações manuais
fora desses fluxos ainda exigem as verificações explícitas abaixo.

## Marco histórico — beta nacional de ensino médio, 16/11/2026

O usuário autorizou implementar uma base cumulativa única e um aceite separado
para a Formação Geral Básica do EM nas 27 UFs. Consulte
[docs/em-delivery.md](docs/em-delivery.md) e a revisão de
[docs/delivery-policy.md](docs/delivery-policy.md). `progressive-em` não altera
`progressive`, `integral`, `ready` nem os recibos históricos. Preserve todas
as etapas e os pins existentes. Ausência de inventário FGB revisado é pendência,
não licença para reduzir o denominador. Esta implementação de código não
promove default, banco ou produção e não representa aceite nacional dos dados.

### Aceleração autorizada em 17/11/2026

No MVP `progressive-em`, série, semestre, ordem de célula e geometria do PDF
não são requisitos de aceite. Conservar a etapa/área do recorte e a origem
estadual rastreável por fonte, hash, página no PDF, seção quando disponível e
código quando impresso. Amostras PDF, censos e reutilização canônica exigem
página nesta implementação; seção isolada não a substitui.
Registrar posições locais não determinadas como desconhecidas; preservar as
existentes e não inventar associações. Os contratos `progressive`, `integral`,
`ready`, SourceWhole e os recibos históricos mantêm suas exigências.

Para habilidades nacionais, reutilizar texto do catálogo BNCC versionado por
pertencimento exato do código, com origem nacional e ocorrência estadual
registradas separadamente. Confirmar que a ocorrência é uma habilidade, pois
uma menção em contexto não comprova reprodução do enunciado. Preservar códigos
locais, sufixos, redações divergentes e contextos; concentrar OCR/leitura
integral nas exceções. Não exigir retranscrição nacional por UF.

Preparar PDFs de revisão e OCR de EM a partir da fonte declarada no manifesto
pinado, com `pipeline/source_pdf_workspace.py`. Abrir e editar somente a cópia
de trabalho; a versão protegida é a referência da prova. Uma divergência de
PDF na partição FGB v2 deixa pendente a fonte afetada e conserva as demais
provas válidas. Conferir a edição em cópias de trabalho quando houver aviso.

Novas rodadas não têm teto artificial de dois revisores. Distribuir frentes
independentes nos slots reais disponíveis e segundo a capacidade, com pacote
de fontes/hashes, escopo e produto definido. Manter um integrador e uma única
operação pesada. Quando o modelo solicitado for Luna, usar `gpt-6-luna`;
para overrides de modelo/esforço usar `fork_turns: "none"` e contexto delimitado.

Mudanças de código ou documentos invalidam os hashes da entrada de 16/11 para
retomada automática. Preparar um novo checkpoint reconciliado, com linhagem
e provas compatíveis, sem regravar o histórico. Implementar estas regras não
concede novos aceites de dados nem autoriza publicação, banco ou default.

A rodada fixa CE+PA+SP+SE abaixo foi encerrada parcialmente no ledger
`var/jobs/luna-se-20261109T185210Z-r4/retention.json`; conserve seus deltas e
provas. O novo marco não exige terminar EF de SE para avaliar EM. Não retome
automaticamente aquela rodada nem altere seus pins como parte da mudança de perfil.

## Entrada histórica da long run progressiva — 08/11/2026

Esta seção conserva o contrato da rodada encerrada, incluindo seu limite de
dois revisores; não é a entrada das novas rodadas FGB EM. O roteiro histórico é
[long-run-luna-20261108.md](docs/long-run-luna-20261108.md), com
[pin progressivo](docs/evidence/progressive-resume-20261108.json).
A candidata privada é **ca-072b72d738a73f0c9603**, com inventário complementar
pinado: **CE, PA e SP, 3/27 UFs; 73/494 recortes**. O ponteiro
`data/bundles/continuation.json` de 05/11 continua sendo a base comum e a
referência do integral de SP; `latest.json` tem um terceiro papel. Não partir
de um deles para refazer o trabalho já incorporado na candidata progressiva.

- O lote desta rodada tem saída fixa: **CE + PA + SP + SE**, preservando os
  73 recortes de entrada. Releia o registro do lote ao retomar ou compactar
  contexto. Nunca some “mais uma” ao resultado intermediário. Depois de fechar
  SE, encerre e entregue o checkpoint. Outras UFs ficam para outra rodada.
- Confira os hashes com `python3 scripts/verify-progressive-resume.py` antes de
  editar dados e consulte o [mapa das provas SE](docs/long-run-luna-source-handoff-20261108.md).
  Divergência em input histórico exige reconciliação; não repine o histórico
  para fazer os hashes passarem. Proposta, correção aplicada, amostra vinculada
  e recorte aprovado são estados distintos.
- Um integrador escreve o candidato e coordena a única operação pesada.
  Limite desta rodada: até dois revisores ativos em paralelo, cada qual com
  fonte, páginas, produto e critério de aceite definidos. Reutilize a prova já
  produzida. Não abra outra frente para repetir uma leitura ou aguardar agente.
- Registre atividade e **última evidência útil** separadamente com
  `scripts/ops-long-run.py`. Antes de trocar de turno, indique arquivo/hash,
  bloqueio e próxima ação. Sem evidência por 60 minutos, reveja o impedimento
  antes de alocar mais agentes ou computação. O observador apenas informa;
  não cancele sessões ou jobs alheios. Reincidência sem caminho independente
  exige fechamento parcial documentado, não novas varreduras idênticas.
- Para alegar sucesso, use um único relatório progressivo do sucessor privado e
  seu overlay, confira recortes/UFs preservados e provas fora do alvo. É esperado
  que o gate **nacional** continue em falha no marco de 4/27. Não altere o
  contrato para aprovar SE, nem promova default, banco ou produção por esse marco.

## Entrega e granularidade dos perfis históricos

Leia [docs/delivery-policy.md](docs/delivery-policy.md) antes de planejar novos
lotes documentais. A primeira entrega usa `progressive-em`, com o núcleo FGB
de EM real e verificável nas 27 UFs e delimitação documental explícita. O
programa completo conserva `progressive`; o selo integral e `ready` legado
conservam seus contratos. Não condicione a beta à transcrição de brasões,
ornamentação ou atomização de cada bullet de contexto. Preserve contexto em
blocos localizados e valide códigos, textos, fontes e riscos do núcleo com
verificação determinística e amostras estratificadas ancoradas. Em
`progressive-em`, aplicar a dispensa de posição detalhada descrita acima;
os demais perfis conservam seus contratos de posicionamento.
Defina a mesma unidade de censo entre agentes antes de dividir as páginas.
Recibos SourceWhole e lacunas fora do núcleo continuam identificados, sem
converter aprovação progressiva em reconciliação integral. Esta política não
autoriza interromper runs, alterar publicações ou dispensar as guardas abaixo.

## Recursos e preservação

O projeto mantém dados curriculares, publicações, evidências, backups e ambientes de QA que podem não estar no Git ou no remoto. Trate-os como dados de trabalho, inclusive `data/raw`, `data/extracted`, `data/bundles`, `var`, volumes Docker e artefatos de falhas. Não apague um diretório de QA inteiro por ser antigo, grande, ignorado ou ter nome temporário.

Antes de um build, extração, exportação, reimportação ou restauração: execute `python3 scripts/ops-resource-inventory.py` e confira espaço disponível, processos e containers. Para build, aplique também `node --import tsx scripts/ops-preflight.ts --disk-only` (guarda padrão de 15 GiB); não reduza o limite para contorná-lo. Para QA nacional, calcule a capacidade com `scripts/qa-capacity.ts` para o cenário real e reserve espaço para os arquivos simultâneos e o banco; 40 GiB livres é um ponto de planejamento, não garantia. Não inicie tarefas pesadas com capacidade insuficiente ou sem estimativa de pico.

Para extração longa, use `scripts/data-monitor-resources.py --job-id ID` com limite de disco adequado à consolidação; ele pode suspender o batch identificado quando a guarda for atingida e exige retomada explícita e conferida dos PIDs. Registre espaço mínimo, duração, workers e versão dos inputs. Faça atualizações incrementais e não crie cópias completas por fonte quando uma atualização limitada e validada bastar. Considere os arquivos simultâneos, incluindo bases, candidatos, downloads, imagens, bancos e WAL, antes de estimar o pico.

Após cada QA, registre identidade, proprietário, entradas, saídas, hashes e status. Em sucesso, use o fluxo de limpeza específico da própria execução, como `cleanupVerifiedReimport` em `scripts/qa-own-cleanup.ts`, somente depois das provas e recibos exigidos. Em falha, preserve o material necessário ao diagnóstico e registre caminhos, tamanho e decisão de retenção; reavalie-o depois, em vez de deixá-lo acumular sem dono. Evite gerar repetidamente exports nacionais e bancos integrais para alterações pequenas. Reutilize apenas ambientes compatíveis com o fingerprint e sem comprometer isolamento, integridade ou rastreabilidade.

Antes de uma limpeza posterior, apresente uma lista exata de caminhos ou IDs, tamanhos, uso/montagens, provas de duplicação e impacto em retomada, rollback e evidência. Verifique novamente processos, `lsof`, estado Docker e montagens imediatamente antes da operação; se uma verificação falhar, não exclua. Não remova dados únicos, backups, volumes, imagens de rollback ou recursos de outro projeto sem autorização para esse escopo. Nunca use `docker system prune` global nem apague `Docker.raw`. Não inicie/reinicie Docker ou interrompa serviços apenas para limpeza sem considerar impactos e a autorização existente.

`du`, tamanhos de imagens/caches Docker e volumes podem se sobrepor ou incluir blocos compartilhados APFS; não os some como espaço recuperável. Anote `df` antes e depois e reporte o delta observado com ressalva de atividade concorrente. Se Docker estiver indisponível, a rotina informa a falha e não o inicia.

## Consolidação de experimentos

Consulte `docs/experiment-consolidation-20261101.md` antes de derivar outro candidato. A base publicada e o candidato de continuação são papéis distintos; só altere sua designação com identidade, hashes, lista de deltas incorporados e prova de preservação fora do alvo. Não deduza linhagem apenas de recência, contagem ou `parent_publication`.

Use recibos/deltas por fonte e relatórios pequenos contra bundles imutáveis para os ensaios. Acumule os deltas validados antes de uma composição nacional. Não gere outro corpus, export ou banco nacional apenas para atualizar recibos ou diagnóstico de gate. Uma rodada deve ter um responsável pela integração e no máximo uma operação pesada por vez, inclusive entre agentes/sessões.

Antes de criar recursos de QA, registre em `var/jobs/<run-id>/retention.json` o proprietário, propósito, hashes de código/inputs/base, recursos exatos, orçamento de pico e estado. Mantenha relatórios imutáveis por execução; ponteiros como `qa-clean-state.json` não substituem o registro. Na conclusão ou interrupção, acrescente resultado, sucessor ou motivo de retenção e decisão de revisão/limpeza. Não declare um ambiente reutilizado como prova de instalação vazia.

O inventário detalhado pode ser salvo com `python3 scripts/ops-resource-inventory.py --details --minimum-free-gib 15 --output <caminho-novo.json>`. Ele inclui processos, montagens e identidades Docker sem argumentos de processo ou variáveis de ambiente; falhas de leitura não são prova de ausência de uso. Para o passivo existente, consulte `docs/qa-retention-audit-20261101.md` e os planos/recibos em `docs/evidence/storage-*` e `docs/evidence/qa-retirement-*`. Planos preparados não autorizam execução, e tamanhos de duplicatas APFS não equivalem a ganho físico.


## Base comum de continuação — 05/11/2026

Antes de planejar outro lote ou avaliar prontidão, leia
[docs/common-base-consolidation-20261105.md](docs/common-base-consolidation-20261105.md)
e [data/bundles/continuation.json](data/bundles/continuation.json). Esse ponteiro
privado fixa a base comum ECA + ca41 + deltas revisados, o código com trabalho
local, o overlay e as provas. Ele não altera latest/default. As designações
anteriores de ca41/ECA nos documentos históricos estão superadas para retomada.

Reportar separadamente SP integral revalidada (1/27, 23/23 escopos, em 05/11) e
o resultado do perfil progressivo. Não chamar 0/27 progressivo de perda da
consolidação SP. Reavaliar os contratos quando dados, código ou data mudarem,
sem forçar flags. Não aplicar propostas pinadas em ECA/ca41 ao sucessor sem
portabilidade e preimages conferidos.

Preservar os 404 contextos ES mantidos na base comum até existir prova de
equivalência completa de sua substituição. A autoridade do extrator histórico
sozinha pode suprimi-los e não é prova dessa preservação. Os manifests podem
referenciar shards imutáveis ancestrais: conservar todos os arquivos apontados.
