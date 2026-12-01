# Restaurar o catálogo nacional do checkpoint de 1º de dezembro de 2026

O Git contém o código, os índices das fontes e a identificação da edição. Os arquivos estaduais, os artefatos da edição e as evidências documentais têm cópia privada prevista no repositório Restic da Fundação. Para recuperar os dados, use uma identidade AWS autorizada a ler esse repositório e a descriptografar o parâmetro SecureString no Systems Manager. Consulte a [política de armazenamento](storage-policy.md) e confira o espaço livre no destino.

Com AWS CLI e Restic instalados, configure o perfil AWS autorizado na sessão. O Restic pode obter a senha diretamente da AWS a cada comando.

```sh
export AWS_DEFAULT_REGION=us-east-1
export RESTIC_REPOSITORY='s3:s3.us-east-1.amazonaws.com/curriculos-abertos-continuation-backup-094358712376-us-east-1/nacional/20261201/restic/'
export RESTIC_PASSWORD_COMMAND='aws ssm get-parameter --region us-east-1 --name /curriculos-abertos/backup/nacional-20261201/restic-password --with-decryption --query Parameter.Value --output text'
restic --no-lock snapshots
```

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
