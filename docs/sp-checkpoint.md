> **Continuação unificada em 05/11/2026:** use [a base comum](common-base-consolidation-20261105.md) e [o ponteiro pinado](../data/bundles/continuation.json). As identidades e contagens abaixo são históricas; a nova base preserva ECA/ca41 e confirma SP em 1/27 no gate integral atual. Esta atualização orienta próximas runs e não interrompe execuções alheias.

# Checkpoint operacional SP — Run 1, 3 novembro 2026

**Estado: CONCLUÍDO para o checkpoint operacional SP (`checkpoint_complete=true`).**
A continuação de 03/11 reconciliou a falha, verificou a sequência de eventos
e testou o replay sem mutação. Esse aceite não promove ECA, não substitui
revisão pedagógica humana e não é uma nova prova prepared → published. Os
registros anteriores permanecem como histórico. A decisão de servir ECA por
padrão é separada e não foi tomada aqui.

## Identidade e continuação

Para planejamento da próxima rodada, fica designado **ECA**
`ca-update-eca79f490623fc39addc954989d5e83f`, manifesto
`data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json`,
SHA-256 `b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952`,
como base de continuação documental, sujeita às guardas de capacidade e
compatibilidade antes de trabalho posterior. Não é promoção. Preservar
a base anterior ca41, SHA `23e96c1871d109c424a1f279ad30ad465bce82a6bcf0d9e1ae85d3e77ffff850`,
o RAW ca632, SHA `fbdc9c37556e0ce5946db2dd8d8550ad28b9b27a650d94c3cbd2a1e3c4166a41`,
e o overlay `var/jobs/qa-sp-overlay-normalized-20261101t1752z/reconciliation/manifest.json`,
SHA `a937d0e13c587bd5fe18edbe1535e2332f2d0c028e69c7f1ec8b39f6bca5827c`.
Os cinco recibos ativos SP diferem do overlay: não substituí-los.

O closeout `var/jobs/qa-sp-acceptance-34fbb57d-57d0-4667-b60b-430680f3da70/ca-632-private-composition-closeout-v6.json`,
SHA `616f301dbe1884e28862fd2602899e8e9aee468b49e32cf1845d6be5b8e4710e`,
vincula base, RAW, cinco alvos, overlay e ECA. Sua prova histórica registra
298 fontes, 55.621 relações e 542 coberturas fora do alvo preservadas por
comparação de payloads e igualdade JSONB; dois recortes SP vazios legados foram
removidos com prova própria. Os deltas herdados de ca41 são a composição dos
dez alvos AC/ES/PI/SP, correção visual de dois itens AM, RJ Humanas e correções
MS de título e páginas 15, 24, 38, 39 e 41; cadeia e recibos estão em
[consolidação](experiment-consolidation-20261101.md). Não inferir cadeia por
`parent_publication`.

O checker corrente SHA `df6866e707ab4319d52279fb5840e5739231f5fab9315fc8d2982e8ddeb5122a`
está somente em `var/jobs/qa-sp-acceptance-9bfb4a76-46a4-4dac-afb8-678f66cc9b14/ingestion-revalidation/ca-update-eca79f490623fc39addc954989d5e83f-current-b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952.json`.
O checker anterior `var/ingestion-revalidation/ca-update-eca79f490623fc39addc954989d5e83f.json`
tem SHA `363c4f1302bbe89df210e7ddc055e73aeb5fef2e2d1dba856c981e4e1155cab2`.

## Estado observado e provas

Em 03/11, `:3000/api/ready` indicou ca77; `:3111/api/ready` indicou ca41;
`data/bundles/latest.json` indica ca7d. No QA, ECA por pin retorna SP pronta,
5 fontes, 9.071 registros e 1/27 UFs prontas; ca41 sem pin não declara SP
pronta. Saúde não comprova fingerprint do runtime. As 23/23 abrangências,
publicação, API, MCP, browser e reimportação são provas históricas do artefato
e runtime indicados no [índice anterior](evidence/project-review-20261103.json),
não do código novo. A prova de publicação é
`docs/evidence/sp-prepared-candidate-qa-sp-acceptance-9bfb4a76-46a4-4dac-afb8-678f66cc9b14.json`,
SHA `b08eeb5bad9dde937f3230ebc8c8ea9bce834046249df2cdfdbe63f9c9e37664`;
contém evento de publicação ECA a partir de ca41. A prova de leitura somente de `qa-sp-history-b35951ba` confirmou no mesmo
snapshot do QA o evento 2 ca41 → ECA e o evento 3 ECA → ca41, com ca41 atual e
ECA publicada. A evidência compacta está em
[evidence/sp-publication-history-b35951ba.json](evidence/sp-publication-history-b35951ba.json),
SHA `43917702d733c5a4c441961735978a2337668b1bc56e0342bb7166351b3b91be`.
O mecanismo administrativo da mudança não foi provado: não se encontrou nessa
consulta um evento de auditoria `rollback_default` correspondente.

Não houve revisão pedagógica humana; ACE-01 não requer revisão humana de cada
registro. Não se afirma expansão integral de matrizes EPT específicas ou edição
2027. O aceite nacional continua fechado.

## Reconciliação, código e retomada

`qa-sp-acceptance-ab37faf5-0fd8-402b-b355-43d31a2eead3` foi reconciliado pelo
executor com retenção; o failed original permanece histórico. O harness
`var/qa-prepared-sp-candidate-runner.ts`, SHA
`24c240cec49a01574022e3ec40453f898c65649e83405a052c93baa877c37e8c`,
exigia prepared antes de cópias ou mutações. Não afrouxamos a API. O
`scripts/qa-sp-replay.ts` verifica pins e eventos e reconhece ECA histórica
sem mutar. Sua entrada explícita de prepared primeiro rejeita ECA se já
pública; caso contrário delega ao harness original, que deve confirmar prepared,
base, fingerprint, executor e CAS. A ausência na lista pública não prova por si
só estado prepared. Um teste real confirmou a recusa antes da invocação quando
ECA já está pública; fixtures pequenas cobrem o despacho, published atual e
histórico e inconsistências. As recusas HTTP de hash/path e a transição original
são provas históricas de 9bfb, não um ensaio novo da API ou da transição.

A árvore atual difere do fingerprint do runtime histórico no QA. Portanto o
harness original **não está liberado para execução nesta árvore/runtime**; se
um futuro cenário prepared for autorizado, primeiro estabelecer e comprovar
compatibilidade sem afrouxar suas guardas, cumprir política e capacidade e
respeitar o limite de publicações. A prova histórica de leitura não é prova do
código novo rodando naquele runtime. Não alterar visibility por SQL.

```sh
node --import tsx scripts/qa-sp-replay.ts
node --import tsx --test tests/qa-sp-replay.test.ts
curl --fail --silent 'http://localhost:3111/api/v1/ufs?publication=ca-update-eca79f490623fc39addc954989d5e83f'
curl --fail --silent http://localhost:3111/api/ready
```

O código é dependente do working tree, não reproduzível por HEAD sozinho:
HEAD `dcc76129617cc75417ca16f114b1514098e8d8fe`, diff rastreado inicial SHA
`4182b408ed6b39173e462b000a4ab88a989e152f8b319fb4b3cafd07b3a23fa5`,
36 arquivos rastreados modificados e diversos arquivos não rastreados prévios.
O fingerprint da árvore calculado após código novo é
`005ff65a34088806b3c7e6b36b05f3e5700fe3d352457d49efbc7a6f2a2cdabf`;
o [índice de 673 entradas e hashes](evidence/sp-code-inputs-continuation-20261103-v2.json)
identifica os inputs da árvore, mas não é backup dos arquivos. A prova
histórica usou outra árvore/imagem; não atribuir a ela o código atual.

## Preservação e recursos

Preservar bundles completos ECA, ca41 e RAW com shards/sidecars; originais SP,
caches e sidecars, overlay, closeout, ambos checkers, provas compactas do índice,
runner e registros da falha, histórico/rollback e mounts atuais. Não copiar o
corpus nem aplicar novamente os planos encerrados de `storage-review-20261103`.
A run criou apenas arquivos pequenos, sem banco, volume, build ou publicação;
registros e recursos preexistentes permanecem retidos. A continuação usou um
QA existente em transação somente de leitura, pelo executor, sem criar banco,
volume ou publicação. O [recibo final](evidence/sp-checkpoint-continuation-20261103.json)
e o [recibo anterior incompleto](evidence/sp-checkpoint-sp-checkpoint-20261103-run1.json)
detalham medições, testes e retenção. Não houve limpeza.
