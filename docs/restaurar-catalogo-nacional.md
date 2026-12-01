# Restaurar o catálogo nacional do checkpoint de 1º de dezembro de 2026

O Git contém o código, os índices das fontes e a identificação da edição. Os arquivos estaduais, os artefatos da edição e as evidências documentais estão preservados no repositório Restic privado da Fundação. Para recuperar os dados, use uma identidade AWS autorizada a ler esse repositório e a descriptografar o parâmetro SecureString no Systems Manager. Consulte a [política de armazenamento](storage-policy.md) e confira o espaço livre no destino.

Com AWS CLI e Restic instalados, configure o perfil AWS autorizado na sessão. O Restic pode obter a senha diretamente da AWS a cada comando.

```sh
export AWS_DEFAULT_REGION=us-east-1
export RESTIC_REPOSITORY='s3:s3.us-east-1.amazonaws.com/curriculos-abertos-continuation-backup-094358712376-us-east-1/nacional/20261201/restic/'
export RESTIC_PASSWORD_COMMAND='aws ssm get-parameter --region us-east-1 --name /curriculos-abertos/backup/nacional-20261201/restic-password --with-decryption --query Parameter.Value --output text'
restic --no-lock snapshots
```

| Material a recuperar | Snapshot Restic de 01/12/2026 |
| --- | --- |
| Edição ativa, com os insumos estaduais, tabelas nacionais, manifesto, partes e recibos | `14dec5aa` (`catalogo-ativo`) |
| PDFs do acervo e do projeto de extração | `83dafd0e` (`fontes-pdf`) |
| Estado completo da preservação, incluindo fontes, auditorias, extrações, checkpoints e bancos | `ce558d7b` (`preservacao-nacional`) |

O snapshot de preservação usa o identificador completo `ce558d7be8ee546d42ea5d74190d654bf6d318504ed0a4b8598301b6ed1c6ad3` e reúne 139.448 arquivos (89.113.328.188 bytes lógicos). Para recuperar apenas a edição que estava em uso, o snapshot `catalogo-ativo` contém 136 arquivos e ocupa cerca de 60 MiB após a restauração. A lista de SHA-256 desses arquivos está no mesmo bucket, na chave `nacional/20261201/verificacao/catalogo-sha256.json`.

Confira as datas, os caminhos e os identificadores dos snapshots disponíveis. Selecione os que contêm os materiais necessários. Para cada snapshot, substitua `ID_DO_SNAPSHOT` pelo identificador listado acima e use um destino vazio com capacidade suficiente.

```sh
restic --no-lock ls ID_DO_SNAPSHOT
destino=$(mktemp -d)
restic --no-lock restore ID_DO_SNAPSHOT --target "$destino" --verify
```

No material restaurado, identifique a raiz do projeto e copie os arquivos necessários para os caminhos correspondentes em um clone novo deste checkpoint.

- Para o bootstrap da edição, recupere o manifesto indicado em `data/bundles/latest.json`, os arquivos que ele referencia e seus checksums. Confira o SHA-256 do manifesto com o valor `sha256` do ponteiro.
- Para reconstruir o catálogo com `make data-ingest`, recupere os JSONs de EF e EM em `data/catalogo/estados` e os de EI em `data/catalogo/infantil`. As tabelas nacionais em `data/catalogo/br` acompanham o código.
- Para retomar uma auditoria, consulte o checkpoint específico e recupere os dados, os recibos e as evidências correspondentes. Uma instalação que dependa de usuários, curadoria ou histórico operacional precisa também do backup do banco aplicável. Consulte o [manual de operações](operations.md).

## Bancos e arquivos da instalação

No snapshot `ce558d7b`, a pasta `var/jobs/durable-docker-20261201` contém o dump PostgreSQL do portal (`principal.dump`), os dumps dos dois ambientes de QA, os papéis sem senhas e os arquivos dos três volumes de armazenamento. O recibo `retention.json` nessa pasta identifica os recursos de origem. Confira cada arquivo restaurado com `shasum -a 256 -c SHA256SUMS` dentro da pasta. Para voltar a servir o portal, configure novas credenciais em um ambiente isolado e siga a restauração no [manual de operações](operations.md).

O snapshot também contém os arquivos da pasta irmã `extracao-simples-bnccs-curriculos-nacional` e a cópia de continuação de novembro em `.local/share/curriculos-abertos/checkpoints`. O espelho local da restauração de SP de 03/11 continua disponível no [backup anterior](sp-durable-backup-20261103.md). Os dois diagnósticos Docker com credenciais têm resumos saneados em `var/jobs/nacional-s3-20261201`.
