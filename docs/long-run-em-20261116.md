# Entrada da long run nacional FGB EM — 16/11/2026

Esta entrada substitui o alvo histórico CE+PA+SP+SE de todas as etapas para
novos lotes **FGB EM**. O corpus permanece cumulativo, com EI/EF e todos os
aceites históricos preservados. A run prepara consolidação documental privada;
aceite nacional, jornadas, publicação e default têm provas próprias.

## Atualização operacional autorizada em 17/11/2026

Novas rodadas aplicam a [revisão MVP EM](em-delivery.md): posição detalhada
(série, semestre, ordem de célula e geometria) não condiciona o aceite. Manter
fonte, hash, página no PDF, seção quando disponível e código quando impresso,
além da associação à aprendizagem. Amostras PDF, censos e reutilização canônica
exigem página; seção isolada não é uma rota de aceite nesta implementação.
Reutilizar texto nacional por código exato no catálogo BNCC
versionado, com origem nacional e ocorrência estadual separadas. Variantes,
redações divergentes, contextos e associações ambíguas recebem revisão dirigida.

Distribuir frentes independentes de censo, revisão, recibos e integração pelos
slots reais disponíveis e pela capacidade, sem teto artificial de dois
revisores. Cada tarefa recebe fontes/hashes, unidade comum, produto e aceite.
Um integrador coordena o candidato e a única operação pesada. Se o modelo
pedido for Luna, usar `gpt-6-luna`; overrides usam `fork_turns: "none"` com
pacote de contexto delimitado. Conferir configuração efetiva antes de atribuir
indisponibilidade ao modelo ou à conta.

O checkpoint histórico de 16/11 preserva o código e as provas daquela entrada.
As mudanças atuais de código/documentos invalidam seus hashes para retomada
automática. Criar um **novo checkpoint reconciliado**, com linhagem e hashes
atuais, sem regravar o histórico. Identificar o último sucessor e os deltas já
incorporados antes de escolher a base; não reaplicar as correções de SE. A
implementação desta revisão não concede aceite nacional ou promoção.

## Entrada e baseline históricos de 16/11

O checkpoint daquela entrada é
`docs/evidence/em-delivery-20261116/long-run-entry.json`.
Ele fixa candidato, baseline, partição, overlay, prova real da rota SE,
preservação e código. Não escolher outra base por recência. Os pins antigos
continuam históricos e não são regravados para fazer verificadores passarem.

```sh
python3 scripts/verify-em-long-run.py \
  --checkpoint docs/evidence/em-delivery-20261116/long-run-entry.json \
  --verify-artifacts
```

Uma divergência exige reconciliação explícita antes de editar dados. O
verificador não concede aprovação FGB, não executa QA e não inicia a long run.
Recalcule capacidade e confira processos/containers antes da operação pesada,
mesmo depois de ele passar. Docker indisponível não impede o fluxo documental
por arquivos descrito aqui; continua impedindo QAs que dependem de Docker.

## Recorte e linha de partida

A partição v2 exige 129 recortes nas 27 UFs, com 155 declarações de fonte e
componente. Ela adia 102 declarações comprovadamente externas à FGB, conserva
fontes mistas e sem revisão e acrescenta os doze organizadores FGB de PE.
O envelope ampliado tinha 144 recortes e 257 declarações. Não houve remoção de
dados nem conversão de propostas em aceite. Os 14 recortes EM de CE/PA/SP
continuam presentes e aprovados no baseline técnico; a revisão de fronteiras
alcança 24/27 UFs. O relatório final pinado no checkpoint prevalece sobre
estes números se houver um sucessor explicitamente revisado.

O primeiro lote da run fecha **os quatro recortes EM de SE**, reaproveitando
os deltas e leituras existentes. Não incluir os 186 deltas EF preparados em
outra rodada nem ampliar esse primeiro lote. Depois desse marco, registrar
um checkpoint e selecionar o próximo lote nacional pelo diagnóstico atual,
com fonte, páginas, produto e aceite definidos antes de delegar.

AP, BA e MA continuam no denominador e têm pendências externas precisas:

| UF | Material preservado | Próxima prova necessária |
| --- | --- | --- |
| AP | Original 414 páginas, cópia 510 páginas e homologação DOE 7405 p.43–44 | Edição final íntegra ou equivalência documental completa; não usar reparo que perde 247 páginas |
| BA | Documento 2022 e ato 249/2026 | Artefato correspondente à revisão 2026; o PDF hospedado em julho/2026 tem os mesmos bytes de 2022 |
| MA | Resolução 211/2026 e referências ao Parecer 242/2026 | Anexo curricular estadual completo do processo 2026.110220.17132-CEE/MA, inclusive EM |

Essas lacunas impedem o fechamento nacional; não impedem consolidar as outras
24 UFs. Não repetir downloads/varreduras idênticos sem nova pista. Consulte
`var/jobs/fgb-resolution-20261116-r1/checkpoint.json` e seus recibos. MT também
mantém pendência de autoridade da URL; os erros globais conhecidos constam
em `known_identity_gaps` do checkpoint. Erros críticos de EI em AL/RO são
preservados e continuam visíveis, sem atribuir aceite integral ao recorte EM.

## Execução por fonte

1. Reconciliar e verificar o novo checkpoint, preservando o histórico, e ler
   `docs/storage-policy.md`, `docs/em-delivery.md`
   e `docs/delivery-policy.md`. Inventariar com
   `python3 scripts/ops-resource-inventory.py --details --minimum-free-gib 20 --output CAMINHO_NOVO.json`.
   Registrar orçamento de pico, dono, hashes, recursos e retenção antes de
   build, extração, composição ou QA. Uma operação pesada por vez; revisores
   com frentes distintas nos slots/capacidade disponíveis; um integrador coordena
   a escrita do candidato. Separar arquivos de trabalho por tarefa.
2. Conferir o sucessor de SE e a linhagem efetiva no novo checkpoint: os onze
   patches da preparação e as correções posteriores não devem ser reaplicados.
   Reaproveitar recibos e provas compatíveis. A pendência de uma frente não
   impede trabalho independente nas outras UFs.
3. Resolver os censos e a amostragem dos quatro recortes sobre **esse mesmo
   artefato**. Preparar PDFs pelo ID no manifesto com o
   [fluxo de cópias de trabalho](em-delivery.md#pdfs-para-revisão-e-ocr-em-em).
   Usar a cópia de revisão para visualização, rotação e anotações e uma cópia
   nova para OCR. Uma amostra histórica cujo item mudou foi invalidada e arquivada;
   reproduzir o seletor determinístico antes de propor sucessora. Conferir
   texto ou referência canônica, código, fonte, hash, página no PDF (e seção
   quando disponível) e associação
   da ocorrência à aprendizagem. Posição detalhada é dispensada no MVP; conservar
   desconhecidos explicitamente. Não rebindar
   metadados para fazer a amostra passar. Censo, amostra, correção e aceite
   continuam estados distintos.
4. Para novos deltas: revisão por fonte com preimages exatas, postimages,
   relações afetadas e invalidação/revalidação explícita das provas tocadas.
   Usar os produtores revisados existentes ou preparar uma nova rota limitada
   com teste e revisão independente. QA passa pelo executor; composição por
   `scripts/compose-common-base.py` exige registro de retenção e preflight
   integral existente. Acumular deltas antes de uma composição nacional.
5. Avaliar o sucessor com `pipeline/release_check.py --profile progressive-em`,
   reutilizando o overlay pinado. Vincular uma nova revisão FGB ao novo hash
   de manifesto somente após provar identidade dos PDFs, inventário e
   preservação fora do alvo. Usar data real e saídas inéditas. Não mudar
   `latest`, `continuation`, banco, publicação ou default.
6. Conferir em um único relatório do sucessor todas as UFs/recortes exigidos,
   preservação dos 14 recortes EM e dos 73 aceites históricos de todas as
   etapas, dados fora do alvo e dependências. Manter o gate nacional em falha
   até fechar todos os requisitos das 27 UFs. O perfil integral não muda.

O caminho nacional desta rodada é a consolidação por arquivos imutáveis e
planos auditados do compositor existente. A prova SE cobre uma rota específica;
não constitui um produtor genérico habilitado para qualquer UF. Um novo lote
precisa definir seu contrato de delta e validar os produtores que efetivamente
usar. Quando uma etapa depender de QA com banco ou de uma entrada ainda
bloqueada, resolver essa dependência pelo executor e entregar o checkpoint se
não houver caminho independente; não chamar worker, Docker ou SQL diretamente.

A rota fixa de recibo SE usa `QaExecutor.createIsolatedSeReceipt`: lease,
watchdog, inputs pinados, ambiente limitado e escritor com journal durável.
Sua admissão reconhece somente a fixture histórica exata como recurso
independente; não a recupera nem altera seu ledger, container ou volume.
A fixture continua bloqueando os demais QAs. O fluxo documental desta run
não acessa Docker, SQL ou banco curricular. As evidências de admissão,
retenção e verificação real estão pinadas no checkpoint.

## Monitoramento e encerramento

Usar ID novo e a entrada reconciliada. Os comandos abaixo conservam os IDs de
16/11 como exemplo histórico; substituir `--entry` pelo novo checkpoint antes
de iniciar outra run. Não retomar automaticamente a execução pausada.

O monitor histórico `ops-long-run.py` conserva o alvo antigo. Para EM:

```sh
python3 scripts/ops-em-long-run.py init em-national-20261116-r1 \
  --entry docs/evidence/em-delivery-20261116/long-run-entry.json --owner codex-integrator
python3 scripts/ops-em-long-run.py heartbeat em-national-20261116-r1 \
  --note 'Atividade atual, impedimento e proxima acao concreta'
python3 scripts/ops-em-long-run.py checkpoint em-national-20261116-r1 \
  --evidence CAMINHO_NOVO_DA_PROVA --note 'Resultado util, fonte/recorte e proxima acao'
python3 scripts/ops-em-long-run.py status em-national-20261116-r1
```

Trocar o ID se já existir ou a data mudar. O ledger é só metadados: recursos
pesados precisam de registro/admissão próprios. Atividade não renova a data
de evidência útil. Sem prova nova por 60 minutos, revisar o impedimento; não
acrescentar agentes ou repetir varreduras sem caminho independente. O
observador não cancela sessões alheias. Se a mesma barreira persistir, fechar
parcial com artefato/hash, limite, resultado aceito e próxima ação concreta.

```sh
python3 scripts/ops-em-long-run.py close em-national-20261116-r1 \
  --outcome partial --evidence CAMINHO_NOVO_DO_CHECKPOINT \
  --note 'Resultado, dados preservados, recursos retidos e proxima acao'
```

O monitor nunca declara aceite nacional. Entregar o checkpoint verificável,
o relatório único e um prompt de retomada. Não apagar QA, originais, provas,
backups ou shards ancestrais por idade ou tamanho.

## Prompt de retomada

> Execute a long run de consolidação documental nacional da FGB EM a partir
> de `docs/long-run-em-20261116.md` e de um novo checkpoint reconciliado com
> a revisão MVP de 17/11. Preserve o checkpoint original de 16/11; confira os
> hashes atuais e a linhagem antes de editar dados. Preserve o corpus cumulativo
> e os aceites existentes. Reutilize o sucessor e as correções SE já incorporadas,
> sem reaplicação; feche as pendências e avance nas frentes independentes. Registre
> checkpoint e avance em lotes explícitos nas demais UFs pelo diagnóstico,
> mantendo AP/BA/MA como bloqueios documentais nacionais até obter as provas
> especificadas. Use `gpt-6-luna` quando Luna for o modelo solicitado, com
> `fork_turns: "none"` para overrides. Distribua tarefas pelos slots reais e
> capacidade, sem teto de dois revisores; mantenha integrador único e uma
> operação pesada. Dispense posição detalhada no MVP e reutilize texto BNCC
> canônico com origem e ocorrência estadual rastreáveis. Registre atividade,
> evidência útil e ganho aceito separadamente. Não promova default ou
> publicação. Ao encerrar ou encontrar impedimento persistente, entregue
> artefatos/hashes, recortes efetivamente aceitos, preservação e retomada.
