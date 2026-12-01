# Preservação privada da continuação SP — 03/11/2026

A publicação de continuação `ca-update-eca79f490623fc39addc954989d5e83f` foi preservada em um pacote seletivo privado na conta AWS `094358712376`, região `us-east-1`, no bucket `curriculos-abertos-continuation-backup-094358712376-us-east-1`, prefixo `sp/20261103/`. O bucket tem bloqueio público, proprietário obrigatório, SSE-S3, versionamento, política que recusa HTTP e retenção do bucket em exclusão/substituição da stack CloudFormation `curriculos-abertos-continuation-backup`. Versionamento não é imutabilidade nem replicação independente. O template está em `infra/sp-continuation-backup.yaml`.

O objeto `snapshot.tar` tem 4.152.371.200 bytes e versão `Uy9BnCz8hWrQZPtZrtaRUAdqh24WKy2u`. O `manifest.json` lista os 7.618 arquivos, caminhos, modos, tamanhos e SHA-256; seu SHA-256 é `c832e44e4e376cb712a5af43e12e70328e8d3cd8743f43c49356c346ae83a4cc`. Ambos estão no prefixo indicado. Nunca tratar o ETag multipart como SHA-256.

Foi baixado o objeto e restaurado em diretório isolado local. Todos os 7.618 arquivos e 4.138.617.471 bytes de conteúdo foram comparados ao manifesto por SHA-256. Conferências adicionais no diretório restaurado passaram para os 75 shards e esquema ECA, cinco recibos do overlay e os 673 arquivos do fingerprint `005ff65a34088806b3c7e6b36b05f3e5700fe3d352457d49efbc7a6f2a2cdabf`. `restore-verification.json` e `sp-restored-anchors.json` estão no mesmo prefixo e foram baixados novamente com comparação de bytes. Registros locais: `var/jobs/sp-durable-backup-20261103/`.

O pacote inclui ECA, ca41, ca632, ca7d e ca-e30b, código e alterações locais selecionadas, documentos, fontes e caches SP, manifests, schema, overlay, recibos, checkers e parte da linhagem. O manifesto é a relação exata. Exclui `.env`/credenciais, PostgreSQL, imagens e volumes, backups locais anteriores, dados brutos e caches de outras UFs salvo inputs do fingerprint, bundles não selecionados, jobs não selecionados, `tmp` e preimages externas. Não é backup completo da instalação ou das demais UFs; não foi executado banco nem aplicação a partir da restauração. Não substitui as verificações e guardas do projeto antes da próxima run.

## Recuperação

1. Autenticar na conta correta, confirmar acesso privado e reservar capacidade conforme `docs/storage-policy.md`. Não sobrescrever o workspace existente.
2. Baixar a versão do manifesto e a versão do objeto para uma área isolada, conferindo o SHA-256 do manifesto acima; listar e validar todos os caminhos antes de extrair. Conferir cada arquivo extraído, quantidade, tamanho, modo e SHA-256 contra o manifesto.
3. Conferir o manifesto ECA e seus 75 shards, esquema, overlay e recibos, além dos 673 inputs do fingerprint. Comparar com `sp-restored-anchors.json`. Reconciliar runtime, dependências de outras UFs e política de storage antes de compor ou executar QA.
4. O diretório local restaurado é material de prova retido; sua remoção requer plano e guardas atuais conforme a política. O backup S3 não altera `latest`, defaults ou publicações.

A branch Git permanece no commit `dcc7612`; o trabalho local não está todo commitado no GitHub. O pacote privado guarda uma seleção do working tree e o diff, mas não substitui um commit Git nem inclui todos os arquivos não rastreados do workspace.
