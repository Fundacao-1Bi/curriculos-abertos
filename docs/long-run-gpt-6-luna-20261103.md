> **Entrada atual da beta progressiva:** para continuar a partir de SP + PA + CE (3/27), use a [retomada Luna de 08/11](long-run-luna-20261108.md). Este documento conserva o papel histórico e as provas do artefato que descreve.

> **Continuação unificada em 05/11/2026:** use [a base comum](common-base-consolidation-20261105.md) e [o ponteiro pinado](../data/bundles/continuation.json). As identidades e contagens abaixo são históricas; a nova base preserva ECA/ca41 e confirma SP em 1/27 no gate integral atual. Esta atualização orienta próximas runs e não interrompe execuções alheias.

> **Revisão de entrega 05/11/2026:** a [política de entrega progressiva](delivery-policy.md) substitui as exigências de granularidade e fechamento integral da primeira entrega no prompt histórico abaixo. Retome por deltas de aprendizagens do núcleo EI/EF/EM e recortes curriculares inventariados, com validação determinística e amostras estratificadas. Contexto pode permanecer em blocos localizados; não abra novas rodadas para transcrever brasões, decoração ou atomizar todo elemento editorial. SourceWhole continua sendo selo integral, não pré-condição da beta. Preserve pins, checkpoints, guardas de recursos e a execução em andamento; este adendo não autoriza interromper jobs, sobrescrever dados ou promover candidatos.

> **Atualização 03/11/2026 — SP:** consulte [o checkpoint operacional](sp-checkpoint.md). O checkpoint operacional foi fechado na continuação de 03/11; os registros abaixo permanecem como histórico.

# Run 2 — fontes e deltas — GPT-6 Luna

**Atualização de escopo:** executar somente depois da
[Run 1 de fechamento SP](run-sp-checkpoint-terra-20261103.md).
O fechamento do checkpoint e a correção de replay saíram desta run.

Copie o bloco abaixo em uma execução configurada para **gpt-6-luna** no
workspace existente. Não inicie esta run em paralelo com outra integração.
O modelo é selecionado na configuração da execução; este prompt não altera
o modelo e não exige criar um serviço ou integração OpenAI.

```text
Trabalhe no projeto /Users/otacilio.maia/Desktop/AprendiZAP/Curriculo-Aprendizap.
Execute uma long run de desenvolvimento incremental, com checkpoints e
storage controlado. Não se limite a recomendar um plano: implemente e valide
os passos viáveis abaixo até concluir o lote ou atingir um bloqueio objetivo.
Não inicie trabalho pesado apenas para ocupar a duração da run.

OBJETIVO
Consumir o checkpoint SP fechado pela Run 1, preservar SP como regressão e
avançar um lote limitado de reconciliação das fontes TO-EI, RR 38/2025,
DF volumes 2/3 e SC Inglês AI. Entregar deltas auditáveis e software validado,
sem crescimento descontrolado de disco.
Não alegar aceite nacional com 1/27 UFs e não promover latest/default principal.

PRÉ-CONDIÇÃO DE ENTRADA
Leia docs/sp-checkpoint.md e o relatório imutável JSON a que ele aponta.
Exija checkpoint_complete=true, base/manifest/overlay pinados e replay
resolvido. Confirme os hashes e os comandos de consulta do handoff. Se o
checkpoint não existir ou estiver incompleto, entregue o bloqueio objetivo
sem alocar recursos: não absorva a Run 1 nem corrija replay nesta run.
Os dados abaixo são o snapshot anterior à Run 1; o checkpoint concluído
define o estado de entrada efetivo e deve explicar qualquer divergência.

LEITURA OBRIGATÓRIA, NESTA ORDEM
1. AGENTS.md e docs/storage-policy.md.
2. docs/project-review-20261103.md e seu recibo/índice em
   docs/evidence/project-review-20261103.json.
3. docs/experiment-consolidation-20261101.md,
   docs/storage-consolidation-20261101.md e
   docs/qa-retention-audit-20261101.md, como história anterior ao novo adendo.
4. docs/requirements.md, especialmente ACE-01 e ACE-02; APP-01 em
   pipeline/release_check.py e nas provas source-applicability de SP;
   documentação/implementação do executor e retenção pertinente ao passo.
5. docs/sp-checkpoint.md e seu relatório imutável; depois somente os recibos,
   scripts e fontes citados no lote escolhido.
Não carregar o corpus inteiro no contexto e não reler todos os logs antigos.

ESTADO CONHECIDO, A RECONFERIR
- HEAD auditado dcc7612, branch checkpoint/2026-10-29-j11-diagnostic;
  working tree tem 36 arquivos rastreados modificados, além de muitos não
  rastreados. São trabalho existente: não resetar, limpar, sobrescrever ou
  fazer checkout. Inspecione o diff antes de implementar algo dado como pendente.
- SP verificada na publicação ca-update-eca79f490623fc39addc954989d5e83f (ECA),
  manifesto em data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json,
  SHA b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952.
  São 9.071 registros SP, cinco fontes e 23/23 escopos prontos; o bundle todo
  tem 303 fontes, 207.285 itens e 57.423 relações. Gate nacional 1/27, fechado.
- Base anterior ca-41c0553542d47d558786, manifesto SHA
  23e96c1871d109c424a1f279ad30ad465bce82a6bcf0d9e1ae85d3e77ffff850.
- RAW ca-6322847fcb22f153fcd1, manifesto SHA
  fbdc9c37556e0ce5946db2dd8d8550ad28b9b27a650d94c3cbd2a1e3c4166a41.
- latest filesystem continua ca-7d302a9c674a97b83278; principal :3000 serve
  ca-77fb8076598b567e1ba3. QA SP :3111 tem default ca41 e serve ECA por pin.
  Não confundir prontidão de publicação histórica com prontidão do default.
- Evidências de 02/11 no ECA: sp-prepared...9bfb4a76..., API ...fa2a31c9...,
  MCP ...2795bc19..., browser ...55456682..., reimport ...07efd986...;
  os paths/hashes completos estão no índice project-review-20261103.json.
- Overlay normalizado SP a937d0e13c587bd5fe18edbe1535e2332f2d0c028e69c7f1ec8b39f6bca5827c
  difere dos cinco recibos ativos em data/manifests/reconciliation. Preserve-o
  e confira o binding exato; não substitua por um overlay genérico.
- Checker corrente df6866e707ab4319d52279fb5840e5739231f5fab9315fc8d2982e8ddeb5122a
  está na cópia ingestion-revalidation do job qa-sp-acceptance-9bfb4a76-46a4-4dac-afb8-678f66cc9b14.
  O path equivalente direto em var/ingestion-revalidation está ausente.
- Antes da Run 1, a tentativa ab37faf5 falhou ao exigir visibility=prepared de um
  candidato já published após publicação/rollback. Não é prova de falha
  curricular. O handoff da Run 1 precisa registrar a solução/reconciliação;
  não recrie o candidato, force estado com SQL ou reabra esse trabalho aqui.
- Não houve revisão pedagógica humana. Relate isso; ACE-01 não exige revisão
  humana de cada registro. Não invente aprovação ou novo bloqueio.

CONTROLES DE DISCO E COORDENAÇÃO
Você é o integrador e único responsável por operações pesadas. Pode usar até
dois subagentes para leitura/revisão/testes leves de escopos distintos; eles
não podem criar candidatos, bancos, volumes, builds, extrações ou exports.
Não delegue alocação pesada a um subagente para contornar o lock/capacidade.

Antes de alocar recursos, execute inventário com arquivo NOVO:
python3 scripts/ops-resource-inventory.py --details --minimum-free-gib 15 --output var/jobs/SEU_RUN/inventory-before.json
Crie primeiro SEU_RUN e retention.json com dono, propósito, hashes de código,
inputs/base, recursos exatos próprios/preexistentes, pico, reserva e revisão.
Não registre env completo, senhas ou tokens. Confira os processos/mounts,
lsof, Docker e jobs pendentes; não inicie Docker para inspecionar.

Faça no início:
node --import tsx scripts/qa-executor.ts list
Reconcile falhas/interrupções apenas após revisar o registro e os recursos:
node --import tsx scripts/qa-executor.ts reconcile ID 'Motivo concreto de retenção e próxima revisão'
Isso não apaga, retoma nem torna compatível um ambiente. Nunca remova lock
por idade. Se a lease ou capacidade recusar, não invoque Docker/SQL/worker
diretamente para executar o mesmo QA recusado.

Limites desta rodada:
- Até 5 GiB de crescimento persistente novo, contando host E Docker sem
  duplicar métricas sobrepostas; reserva operacional de 20 GiB livres.
- Medir antes/depois de cada marco e durante operações longas. Antecipe o
  pico de arquivos simultâneos, banco, índices, WAL, build e downloads.
- Antes de build: inventário + node --import tsx scripts/ops-preflight.ts --disk-only.
  Guarda de build 15 GiB não pode ser reduzida; a reserva maior desta run
  continua válida. Orçamento calculado real + reserva prevalece.
- Para QA nacional calcular scripts/qa-capacity.ts para o cenário real;
  40 GiB livres não garante admissão. Nenhum novo QA nacional nesta triagem.
- Um QA de integração, até três publicações completas no QA. Já existem
  três no QA SP e um QA antigo remanescente a classificar. Não crie outro
  banco/publicação/volume para contornar o limite; preserve o passivo até
  decisão específica. Use artefatos imutáveis e relatórios por fonte.
- Extração só se indispensável a um delta real e estimado: uma fonte/worker
  por vez; use explicitamente:
  python3 scripts/data-monitor-resources.py --job-id ID --minimum-free-gib 20
  Aumente a guarda se a consolidação exigir. O padrão do script é 5 GiB e
  não atende à reserva desta run. Retomada exige PIDs
  conferidos, identidade e capacidade; não dar SIGCONT genericamente.

LIMPEZA É PARTE DO TRABALHO
Leia var/jobs/storage-review-20261103/retention.json e cleanup-receipt.json.
O plano duplicate-plan.json explica cada arquivo retirado e a cópia canônica
para reconstrução seletiva. qa-es-source-update-candidate-20261031/data e
qa-toei-eval-root-20261101/data são snapshots parciais; não são ambientes
completos. Não reexecute o script de limpeza encerrado.

As árvores qa-ingestion-data-20261031 e qa-toei-candidate-data-20261101 foram
RETIDAS porque lsof mostrou handles da VM mesmo sem mounts de container.
Não trate ausência de mount como ausência de uso nem reinicie Docker para
forçar liberação. O override var/qa-ingestion-override.yaml e a antiga
retomada daquele QA não são o caminho operacional atual.

Nunca apagar diretório QA inteiro por nome/idade, data/raw, arquivos únicos,
backups, revisões administrativas, evidências, jobs pausados, volumes ou
imagens de rollback. Não usar docker system prune, rm de Docker.raw,
git clean ou VACUUM FULL. Não limpar ContentiZAP nem outros projetos.

Resíduos próprios descartáveis: registre antes de criar; após sucesso guarde
as provas compactas e use cleanup específico, como cleanupVerifiedReimport,
com suas exigências completas. Em falha preserve erro, inputs, checkpoint e
material diagnóstico com tamanho, dono e evento de revisão; não repita a
tentativa criando outro nacional só para renovar relatório.
Para qualquer limpeza posterior: plano exato path/ID+tamanho+hash+cópia
preservada+impacto em rollback/retomada, guardas novas de processos/lsof/
Docker/mounts imediatamente antes, hashes antes/depois, journal e recibo.
Falha em uma guarda impede remoção. Informe delta df observado com ressalva
de concorrência/APFS; bytes lógicos não são espaço físico recuperado.

EXECUÇÃO POR MARCOS
A. Consuma o handoff da Run 1: confira checkpoint_complete e os pins/hashes,
   identidade do QA e GETs públicos. Preserve provas anteriores e registre
   a baseline de regressão SP desta run. Não feche novamente o checkpoint,
   altere replay ou repita provas completas apenas para mudar a data.

C. Triagem das fontes já trabalhadas: TO-EI, RR 38/2025, DF volumes 2/3,
   SC Inglês AI. Revise recibos atuais, censos, caches, sidecars e binding
   contra ECA/ca41 explicitamente identificados. Emita relatórios por fonte
   contra o MESMO artefato imutável, sem nova extração, export ou composição.
   Gere tabela: fonte, prova atual, erro reproduzido, delta necessário,
   aplicabilidade, hierarquia, custo estimado e critério de aceite.
   Não instale overlay nacional completo. Não reemita hashes para esconder
   erro. DF2/DF3/SC têm 74/137/24 parent_id divergentes excluídos da prova
   documental; precisam de gate próprio. TO/RR não provam UF inteira pronta.

D. Implemente os deltas reais viáveis do lote, um por vez. Prefira fechar
   bindings/hierarquia/aplicabilidade das fontes já existentes a iniciar
   outro grande denominador, como MS. Valide schema, IDs, evidência, texto,
   pais, contagens/censo independente e controles negativos adequados.
   APP-01 deve ter prova oficial atual por fonte e data de corte; não herde
   a conclusão de SP. Se precisar pesquisar fonte oficial, faça-o de modo
   limitado; não baixe corpus inteiro nem transforme falta de documento em
   prontidão. O sucesso não é reduzir contador de erros por alteração de regra.

E. Só se houver deltas aceitos e capacidade: uma composição final por rodada,
   preservação fora do alvo e identificação completa do sucessor. Antes de
   usar ECA como base, confirme os deltas herdados frente a ca41 e as provas
   da cadeia; preserve ambos. Não force integração se QA está no limite ou
   fingerprints divergem. Entregar deltas source-level com provas é resultado
   válido quando a composição não cabe, desde que não se declare integração.
   Reutilizar QA exige image ID/código/manifest/migrations/config/mounts
   compatíveis; reuso não é prova de instalação vazia. Não implante no principal.

F. Encerre recursos próprios e escreva handoff compacto com resultado por
   marco, arquivos alterados, testes realmente executados, limitações,
   fontes aceitas/bloqueadas, pins/hashes, base/sucessor, bytes novos/removidos,
   df antes/depois e cada retenção com dono/evento de revisão.
   Não faça commit indiscriminado dos muitos untracked/corpora. Se houver
   pedido posterior de PR, crie pronto para revisão, não draft.

CRITÉRIOS DE PARADA E CONTINUIDADE
Conclua o lote quando A estiver conferido e
as cinco fontes tiverem diagnóstico reproduzível e deltas viáveis tratados.
Pare novas alocações ao alcançar teto/reserva, detectar outro trabalho pesado,
perder verificabilidade de uso ou divergir fingerprint. Preserve checkpoints.
Após duas tentativas do MESMO comando com a MESMA causa sem nova evidência,
não repita: registre a causa e avance outro item independente. Não pare a
run inteira enquanto houver trabalho útil autorizado que não dependa disso.
Não enfraqueça gates, fabrique aprovação humana ou declare 27/27 por amostra.

Mantenha atualização curta a cada marco: o que foi comprovado, o que mudou,
storage e próximo passo. Seu resultado final precisa separar prova histórica,
estado atualmente servido, delta preparado e integração efetivamente validada.
```
