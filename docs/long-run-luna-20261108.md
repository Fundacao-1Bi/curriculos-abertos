# Long run Luna: de três UFs progressivas à quarta

Abra uma **nova** sessão no checkout existente e selecione **GPT-6 Luna**. Cole o [prompt pronto](prompts/luna-se-4-de-27.txt). A sessão anterior ficou pausada; as evidências são retomáveis sem reativá-la. A meta desta rodada é fechar Sergipe. A meta do produto continua sendo as 27 UFs com núcleo validado e jornadas operacionais verificadas.

| Referência | Resultado comprovado | Como usar |
| --- | --- | --- |
| [Candidato progressivo de entrada](evidence/progressive-resume-20261108.json) | ca-072b72d738a73f0c9603 com overlay de nove fontes; 3/27 UFs (CE 18/18, PA 20/20, SP 20/20) e 73/494 recortes. SE 5/18, RS 5/19, TO 5/17; as outras 21 UFs sem recorte aprovado | Base privada para este lote; pin de manifesto, overlay e relatório inseparáveis. |
| [Base comum de 05/11](../data/bundles/continuation.json) | ca-ded979edfd000badc9ec; integral SP 1/27, 23/23, na data do checkpoint | Referência histórica, regressão e linhagem. Não transportar o selo para o sucessor sem revalidação. |
| [Ponteiro de distribuição no filesystem](../data/bundles/latest.json) | ca-7d302a9c674a97b83278 no fechamento | Não foi modificado. A identidade servida por um runtime deve ser observada separadamente. |

No fim da rodada anterior, todos os 421 recortes pendentes no [relatório](../var/jobs/progressive-overlay-gate-20261107-r1/progressive-gate-report.json) careciam de censo e amostra ancorada aceitos; 67 não tinham item. A última gravação de SE no sábado foi uma proposta de amostras, não mais um aceite. A pausa posterior veio após 28h sem outra ferramenta registrada. O último gate nacional retornou falha, como esperado a 3/27.

## Entrar ou retomar

1. Leia [AGENTS.md](../AGENTS.md), a [política de storage](storage-policy.md), a [política de entrega](delivery-policy.md), o [contrato do censo](progressive-census-contract.md) e o [mapa de fontes e provas](long-run-luna-source-handoff-20261108.md). Mantenha os 404 contextos de ES e preserve o trabalho fora do Git.
2. Na raiz, confira a integridade dos arquivos da candidata e da seleção de trabalho:
   ```sh
   python3 scripts/verify-progressive-resume.py
   shasum -a 256 -c --quiet docs/evidence/long-run-luna-20261108/source-handoff.sha256
   ```
   O primeiro comando verifica arquivos e ligações; não reexecuta o gate. Os dois são de leitura. Falta de um arquivo ou hash divergente impede usar a respectiva prova. Consulte a [cópia de preservação](long-run-luna-preservation-20261108.md) antes de refazer trabalho. Não sobrescreva um arquivo divergente.
3. Confira sessões/integradores e o inventário operacional do projeto. Reserve no mínimo 20 GiB além do pico previsto. Não inicie a rodada se outra integração estiver ativa; registros antigos ou processos de runtime por si só não demonstram isso. Sem candidato/banco/export nacional na admissão. Registre o ID abaixo **uma vez** na nova sessão:
   ```sh
   RUN_ID="luna-se-$(date -u +%Y%m%dT%H%M%SZ)"
   python3 scripts/ops-long-run.py init "$RUN_ID" --owner luna-integrador
   ```
   Copie o ID retornado para o primeiro checkpoint. Em novo shell, defina `RUN_ID` com o **mesmo valor literal**. Nunca use outro `init` para remover um alerta ou encobrir uma rodada interrompida. O registro do monitor não substitui o plano/retention e os preflights exigidos para uma operação pesada.
4. Antes de derivar o sucessor, registre no job as entradas, os hashes do código e das fontes, o orçamento, os recursos a criar e a prova esperada. Para cada alteração confira a versão dos dados e a preimage no candidato. Aplique a mesma unidade de censo a todos os revisores: **uma aprendizagem completa na fonte**; contexto só vira aprendizagem quando o original comprovar.

## Converter a evidência em aceite

Sergipe precisa de dois pacotes, um por fonte curricular, para fechar os nove recortes do EF e quatro do EM. Os cinco recortes de EI já passaram. Comece por Humanas ou Natureza no EM para testar o caminho completo: linha/célula do PDF → registro com texto, código e posição → censo independente → amostra determinística do candidato e recibo. Trate Linguagens e Matemática do EM conforme o censo ainda pendente. Para o EF, reutilize os censos e auditorias por componente do mapa, registre somente divergências e consulte a página original nos pontos de risco. Não silencie um texto cortado na fonte para fechar a UF.

Um integrador mantém a fila e decide o que pode ser aplicado; até dois revisores retornam, cada um, prova ou bloqueio concreto com preimage, caminho e hash. Registre um pacote por fonte e rode verificações locais de schema, IDs, relações, amostras e preservação. Evite compor um candidato nacional por amostra ou componente. Ao compor, use uma única operação pesada, manifesto e overlay compatíveis com o sucessor, provas de preservação, orçamento e o relatório em destino novo. Não altere o pin de entrada quando a árvore de trabalho avançar. Confira o hash dos arquivos **do sucessor** quando o histórico já não representar o working tree.

O gate dos dados deve usar `--profile progressive --bundle ... --inventory-overlay ... --inventory-overlay-sha256 ... --as-of AAAA-MM-DD --output CAMINHO_NOVO`. A CLI Python usa integral por padrão; omitir o overlay altera a avaliação. Para replay histórico, use a data e os arquivos abaixo. Para o sucessor, use a data real e reconcilie diferenças, sem fixar uma data antiga para aprovar a rodada.

## Progresso visível, inclusive de outro terminal

Durante o trabalho ativo, publique heartbeat antes de 15 min; registre o arquivo de evidência assim que existir. O integrador faz isso antes de cada cessão de turno/compactação, mantendo **próximo passo e impedimento** na nota. Use caminhos relativos ao repo. Exemplo (substitua o caminho e os textos pelos reais):

```sh
python3 scripts/ops-long-run.py heartbeat "$RUN_ID" --note "Revisão em curso: fonte, páginas e próximo produto"
python3 scripts/ops-long-run.py checkpoint "$RUN_ID" --evidence CAMINHO_RELATIVO_DO_RECIBO --note "Delta comprovado; próximo passo e impedimento"
python3 scripts/ops-long-run.py status "$RUN_ID"
```

Para registrar um ganho de recortes no painel, use `checkpoint` com o arquivo do gate em `--evidence` e o manifesto correspondente em `--manifest`; um recibo documental sozinho não altera os contadores. O comando `status` funciona sem a conversa aberta. Em um segundo Terminal, na raiz do projeto, use o ID literal para observar a cada minuto:

```sh
python3 scripts/ops-long-run.py watch "$RUN_ID"
```

O observador consulta o registro e sai com código 2 se detectar atraso; Ctrl+C encerra apenas o observador. Não há daemon instalado nem alerta externo automático. Heartbeat atrasado ou 60 minutos sem arquivo de evidência novo pedem revisão. Diferencie ferramenta ativa com saída esperada (PID, destino, prazo) de uma sessão aberta sem trabalho. Registre o último arquivo, a evidência do bloqueio e uma ação de recuperação; siga com trabalho independente útil quando existir. Sem saída viável após revisão, encerre o lote como parcial/bloqueado sem matar trabalho alheio. Não crie recibos vazios para zerar o relógio.

## Fechar sem mover a meta

Para entrega, a mesma avaliação deve demonstrar **CE, PA, SP e SE**, incluindo todos os 73 recortes aceitos de entrada. Com escopos inalterados e SE completa, o mínimo aritmético é **86/494**; o total isolado não prova quais recortes passaram. Mudança legítima de denominador exige reconciliação explícita. Entregue provas de preservação fora do alvo e o vínculo do candidato/overlay/relatório. Sinalize lacunas integrais, normativas e operacionais. O gate nacional ainda pode retornar código 1: examine o JSON completo; erro de leitura, crash ou relatório ausente não é prova de marco parcial.

```sh
python3 scripts/ops-long-run.py close "$RUN_ID" --outcome delivered --manifest MANIFESTO_DO_SUCESSOR --preservation RECIBO_DE_PRESERVACAO --evidence GATE_PROGRESSIVO_DO_SUCESSOR --note "SE validada; prova de preservação e próximo checkpoint: ..."
```

Se parcial, use `--outcome blocked` ou `interrupted` com evidência e próximo passo em vez de declarar sucesso. Registre o resultado e a decisão de retenção de cada recurso. Não promover default, publicar, implantar, trocar banco ou abrir outra UF nesta rodada. Um próximo lote exige nova linha de partida.

## Replay de referência (opcional)

O verificador leve basta para a admissão normal. Se for necessário distinguir uma diferença de ambiente de uma diferença documental, em job registrado use o interpretador local `.venv/bin/python`, o manifesto e overlay do pin, o SHA do overlay e `--as-of 2026-11-07`. Use saída inédita sob `var/jobs/<run-id>/`. Execute em série com outras operações pesadas. Os hashes e a prova de replay desta preparação estão no [recibo de preservação](long-run-luna-preservation-20261108.md).
