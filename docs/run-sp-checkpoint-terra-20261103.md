# Run 1 — fechamento do checkpoint SP — Terra

Run dedicada, anterior à long run das outras fontes. Configure **GPT-6.1 Terra**
na execução e copie o bloco abaixo. Esta preparação não executa a run nem
altera publicação/default. A escolha de Terra acompanha a proposta do usuário;
o aceite depende de provas, testes e revisão da mudança.

## O que falta e quando termina

SP já tem prova técnica de conteúdo e jornadas reais: cinco fontes, 9.071
registros e 23/23 escopos no candidato ECA. O fechamento operacional ainda
precisa dos quatro resultados abaixo:

| Pendência | Resultado exigido |
| --- | --- |
| Referência única de continuação | Checkpoint com ECA/base ca41/RAW/overlay/checkers, hashes, código, runtime, histórico de publicação/rollback e mapa de preservação. Documentos de entrada apontam para ele sem apagar a história |
| Execução falha pendente | Revisão e reconciliação pelo executor do run `ab37faf5`; motivo, uso atual, recursos retidos e evento de revisão explícitos |
| Reexecução do verificador | Publicação histórica já publicada é reconhecida e verificada sem tentar publicar novamente; candidato preparado continua sujeito ao fluxo original e às guardas |
| Entrega reproduzível | Código necessário identificado, testes relevantes, comando/estado de retomada conferidos, checklist de aceite e recibo final de recursos/storage |

Mudar o default do QA ou do principal não é condição de conclusão desta run.
Decidir servir ECA por padrão é uma etapa de publicação separada. Tampouco
falta reextrair SP ou abrir outro corpus para provar os mesmos 23 escopos.

```text
Trabalhe em /Users/otacilio.maia/Desktop/AprendiZAP/Curriculo-Aprendizap.
Execute somente a RUN 1: fechar o checkpoint operacional e reproduzível de SP.
Não avance TO/RR/DF/SC nem outra UF nesta run. Não altere latest/defaults e
não inicie outra composição, extração ou exportação nacional.

LEITURA E PROVAS DE ENTRADA
Leia AGENTS.md, docs/storage-policy.md, docs/project-review-20261103.md e
docs/evidence/project-review-20261103.json. Leia a consolidação/retomada
anterior citada nesses documentos para preservar a linhagem. Inspecione o
diff atual: havia 36 arquivos rastreados modificados, com implementação
posterior ao HEAD dcc7612. Não resete, faça checkout ou misture tudo num commit.

Pins de referência (reconferir hashes no filesystem):
- ECA: ca-update-eca79f490623fc39addc954989d5e83f;
  manifesto data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json;
  SHA b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952.
- Base ca-41c0553542d47d558786;
  SHA 23e96c1871d109c424a1f279ad30ad465bce82a6bcf0d9e1ae85d3e77ffff850.
- RAW ca-6322847fcb22f153fcd1;
  SHA fbdc9c37556e0ce5946db2dd8d8550ad28b9b27a650d94c3cbd2a1e3c4166a41.
- Overlay normalizado em var/jobs/qa-sp-overlay-normalized-20261101t1752z/;
  manifesto a937d0e13c587bd5fe18edbe1535e2332f2d0c028e69c7f1ec8b39f6bca5827c.
  Os cinco recibos SP ativos diferem deste overlay: não os substitua.
- Provas e paths completos de publicação/API/MCP/browser/reimport estão no
  índice project-review-20261103.json. O checker corrente df6866... está
  somente na cópia do job 9bfb4a76 indicada nesse índice; preserve-a.

ESTADO A DISTINGUIR
SP no ECA: cinco fontes, 9.071 registros, 23/23 escopos; nacional 1/27.
Consulta pública por pin no QA :3111 funciona; default QA é ca41 e não
declara SP pronta. Principal :3000 usa ca77; latest filesystem usa ca7d.
Confirme por GETs e metadados atuais, sem presumir que saúde prova fingerprint.
Não houve revisão pedagógica humana e isso precisa permanecer declarado;
ACE-01 não exige revisão humana de cada registro. Não invente um bloqueio.
Não alegue expansão integral de EPT/matrizes específicas nem edição 2027.

PASSO 1 — REGISTRO E RECONCILIAÇÃO
Antes de qualquer recurso de QA, cumpra a política: inventário novo, dono,
hashes código/inputs/base, recursos exatos próprios/preexistentes, orçamento
de pico e revisão em var/jobs/SEU_RUN/retention.json. Não registre segredos.
Use node --import tsx scripts/qa-executor.ts list.
Revise qa-sp-acceptance-ab37faf5-0fd8-402b-b355-43d31a2eead3 e reconcilie
com scripts/qa-executor.ts reconcile ID 'Motivo concreto e revisão'.
Não apague lock por idade, não cancele jobs pausados e não contorne recusa.
Preserve o relatório failed original como histórico; reconciliação não é
transformá-lo retroativamente em sucesso.

PASSO 2 — CORRIGIR O REPLAY NO LUGAR CERTO
Leia src/admin/candidates.ts, a rota administrativa, qa-prepared-boundary,
os registros/commands do teste de preparados e o relatório failed ab37faf5.
Localize o código do verificador efetivamente executado. Se estava efêmero
ou não está preservado, registre a lacuna e mantenha uma entrada pequena e
reproduzível no repositório, reutilizando os mecanismos existentes.

O erro observado é uma pré-condição do teste: ele espera prepared e encontra
published após uma publicação/rollback já comprovada. A API também exige
prepared no caminho de preparados; isso pode ser uma guarda correta.
Não há evidência, só por esse erro, de que seja necessário afrouxar a API.
Prefira corrigir classificação/verificação da reexecução no harness:
- prepared: continua sujeito à validação e publicação original autorizada;
- published atual: confira evidências/hash/default e não repita publicação;
- published histórico após rollback: confira evidências/hash/histórico,
  registre que o default é outro e não republique nem mova o default;
- evidência, hash, base, overlay ou estado incompatível: erro explícito.
Classifique o resultado como verificação histórica/read-only quando for o
caso. Não apresente esse replay como nova prova da transição prepared->published.
Não mude visibility por SQL nem crie outra cópia de ECA para repetir o teste.

Mantenha fechadas permissões, paridade, integridade, hash/path, isolamento,
CAS e a invisibilidade pública de candidatos privados/prepared. Se descobrir
um defeito real no produto, faça correção mínima fundamentada e registre por
que o ajuste no harness sozinho não bastava. Não generalize o fluxo para
todas as UFs nesta run.

PASSO 3 — VALIDAÇÃO FOCADA
Cubra comportamento observável de prepared, published atual, published após
rollback, inconsistência de evidência e rejeição das mutações indevidas.
Use fixtures pequenas; testes com banco passam pelo executor e orçamento.
Rode npm run typecheck e npm run lint. Distinga falha anterior de regressão.
Reaproveite provas anteriores somente para o código/artefato a que se aplicam.
Uma mudança apenas no verificador não justifica refazer extração/composição.
Caso a aplicação mude, avalie o impacto e execute a prova afetada no runtime
compatível, após preflight/capacidade. Não atribua ao novo código uma prova
de imagem antiga e não execute bateria nacional apenas para renovar a data.
Se um teste necessário não puder rodar, registre o bloqueio e não declare
esse requisito validado; prossiga apenas no trabalho independente.

PASSO 4 — CHECKPOINT ÚNICO E HANDOFF
Produza docs/sp-checkpoint.md como entrada humana e um relatório JSON NOVO
por execução em docs/evidence/sp-checkpoint-SEU_RUN.json. Mantenha relatórios
originais imutáveis e apenas referências pequenas aos artefatos existentes.
O JSON deve incluir checkpoint_complete, motivo, run_id, código/fingerprint,
base e sucessor explicitamente designados, lista de deltas herdados, pins,
paths/hashes, overlay/checkers, estado default/histórico, provas atuais versus
históricas, testes, pendências, orçamento/df e mapa de retenção.
Confirme a preservação fora de SP por evidência ligada à identidade correta;
não deduza linhagem de recência, contagem ou parent_publication sozinho.

Atualize os documentos de entrada de consolidação/continuação com um aviso
claro que remete ao checkpoint, mantendo as entradas antigas como história.
Identifique quais arquivos de código e provas compactas constituem a versão
revisável; preserve as mudanças preexistentes e não inclua corpus ou todos
os untracked indiscriminadamente. Se o estado ainda depender do working tree,
registre exatamente essa dependência e os hashes; não prometa reprodução a
partir de HEAD sozinho.

Forneça comando(s) reais de consulta/verificação e o estado QA correto,
sem credenciais e sem alocação automática. Enumere o que deve permanecer:
ECA/base/RAW completos, originais SP/caches/sidecars, overlay, closeout,
checkers, provas compactas, rollback e mounts atuais. Não faça cópia completa
de tudo para criar o checkpoint.

CONCLUSÃO E ENTREGA PARA LUNA
checkpoint_complete=true somente quando a identidade/linhagem estiverem
verificadas, a falha reconciliada (ou comprovadamente já reconciliada), o replay
definido/corrigido e testado, as provas vinculadas e o handoff reproduzível
existir, com recursos próprios encerrados/retidos explicitamente.
Designe a base de continuação para a Run 2 com hash e overlay; isso é uma
decisão de integração documental e não promoção de latest/default.
Se faltar prova necessária, checkpoint_complete=false com causa exata;
não peça à Luna para resolver implicitamente essa pendência.

STORAGE E LIMITES
Uma operação pesada por vez, inclusive entre sessões. Até dois subagentes
podem ler/revisar frentes distintas; somente você aloca recursos pesados.
Reserva operacional 20 GiB e até 5 GiB de crescimento persistente novo total
host/Docker. São limites da run a medir; não quotas já impostas no filesystem.
Inventário: python3 scripts/ops-resource-inventory.py --details --minimum-free-gib 15 --output CAMINHO_NOVO.json.
Antes de build, também node --import tsx scripts/ops-preflight.ts --disk-only;
não reduza a guarda. Pico estimado real+reserva prevalece sobre número fixo.
Já há QA SP no limite de três publicações e um QA antigo a classificar.
Não crie outro ambiente/quarta publicação para contornar limite; não apague
publicação, banco, volume ou backup para fazê-lo caber.
Ao final use somente cleanup próprio registrado e comprovado; preserve
diagnóstico de falha com dono, tamanho e revisão. Limpeza antiga exige plano
exato e guardas novas; falha de lsof/mount/Docker impede remoção.
Não reinicie Docker para liberar os diretórios retidos na auditoria, não use
prune global, git clean, VACUUM FULL ou remoção de Docker.raw.
Leia a retenção de var/jobs/storage-review-20261103: planos encerrados não
devem ser reaplicados. Nenhum recurso de outro projeto pode ser removido.

Pare novas alocações se capacidade/fingerprint/concurrency falhar. Não repita
comando com mesma causa duas vezes sem nova evidência. Continue o que puder
ser concluído independentemente e entregue checkpoint honesto ao encerrar.
Esta run não inclui outras UFs, promoção principal nem tarefa pedagógica humana.
```
