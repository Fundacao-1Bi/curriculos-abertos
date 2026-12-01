# Instalar a edição nacional

O portal público oferece leitura, API, MCP e downloads. Para instalar uma réplica do catálogo a partir do artefato imutável da Fundação, use o pacote privado da revisão e o ponteiro versionado em `data/bundles/latest.json`. A edição distribuída pelo Git para experimentar o software tem instruções próprias no [README](../README.md#executar).

## Obter o pacote da revisão

Com acesso de leitura ao bucket de distribuição, defina `RELEASE_BUCKET` com o nome do bucket e `RELEASE_SHA` com o SHA completo da revisão escolhida. O bucket corresponde à saída `ReleaseBucket` da stack de produção. Execute na raiz de um clone limpo, com AWS CLI, Python 3 e tar disponíveis.

```sh
set -eu
: "${RELEASE_BUCKET:?Informe o bucket de distribuição}"
: "${RELEASE_SHA:?Informe o SHA completo da revisão implantada}"
pacote=$(mktemp -d)
prefixo="s3://${RELEASE_BUCKET}/releases/${RELEASE_SHA}"
aws s3 cp "$prefixo/release.json" "$pacote/release.json"
aws s3 cp "$prefixo/catalog.tar.gz" "$pacote/catalog.tar.gz"

python3 - "$pacote" "$RELEASE_SHA" <<'PYTHON'
import hashlib
import json
import sys
import tarfile
from pathlib import Path

package = Path(sys.argv[1])
receipt = json.loads((package / "release.json").read_bytes())
pointer = json.loads(Path("data/bundles/latest.json").read_bytes())
if (receipt["git_sha"], receipt["publication"], receipt["manifest_sha256"]) != (
    sys.argv[2], pointer["id"], pointer["sha256"]
):
    sys.exit("A revisão ou a edição difere do ponteiro neste clone.")
archive = package / "catalog.tar.gz"
if hashlib.sha256(archive.read_bytes()).hexdigest() != receipt["files"]["catalog.tar.gz"]:
    sys.exit("O checksum do pacote diverge do recibo.")
with tarfile.open(archive, "r:gz") as data:
    archived = json.load(data.extractfile("data/bundles/latest.json"))
    if archived != pointer:
        sys.exit("O ponteiro do pacote diverge do Git.")
PYTHON

tar -xzf "$pacote/catalog.tar.gz"
npm ci
make bootstrap
```

Em um banco que já contém edições, use `make data-import` depois da verificação e extração do pacote para ativar a edição selecionada. A aplicação mantém as edições anteriores consultáveis por ID. O [manual de produção](../infra/production/README.md) descreve a implantação com HTTPS e a recuperação de uma instalação com seu banco e seus arquivos.

O mesmo prefixo de release contém `inputs.tar.gz` com os insumos estaduais da edição e seu checksum no campo `files` de `release.json`. Operadores que precisem reconstruir a edição devem conferir esse checksum antes de extrair os insumos no clone e seguir o [fluxo de consolidação](data-pipeline.md). Auditorias documentais históricas podem exigir material adicional do acervo privado.
