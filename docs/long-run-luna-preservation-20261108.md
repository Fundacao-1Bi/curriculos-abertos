# Recuperar o checkpoint privado de 08/11

Além dos [pins da candidata](evidence/progressive-resume-20261108.json) e do [índice de fontes](evidence/long-run-luna-20261108/source-handoff.sha256), a preservação usa uma cópia local separada do checkout:

```text
~/.local/share/curriculos-abertos/checkpoints/luna-progressive-20261108-r1/
  workspace/        caminhos relativos da árvore de trabalho preservada
  manifest.json     seleção exata: caminho, bytes, modo e SHA-256 de cada arquivo
  verification.json resultado da comparação da origem e cópia e das provas no destino
```

O [recibo de fechamento](evidence/long-run-luna-20261108/preservation.json) identifica a cópia, o checksum do inventário e o replay do gate histórico de 07/11; o [registro operacional privado](../var/jobs/luna-handoff-preservation-20261108-r1/retention.json) registra os limites e o inventário antes da operação. A sessão Luna futura deve iniciar um job próprio.

A cópia usa arquivos independentes (clones APFS), sem hardlinks com o checkout. Edição, exclusão ou limpeza de um caminho na árvore de trabalho não altera o arquivo da cópia. Os arquivos podem compartilhar blocos físicos no mesmo Mac: isso **não** protege contra perda do disco. O [backup privado anterior de SP](sp-durable-backup-20261103.md) tem outro escopo. Não houve transferência desta rodada para S3 ou GitHub.

Inclui os arquivos do verificador e da cadeia da beta, shards ancestrais referenciados, provas/censos e renders de SE e outras frentes, dados locais selecionados, código, manifests, documentação e scripts da árvore de trabalho. O inventário é a autoridade para qualquer caminho. Não é imagem do Mac, dump de PostgreSQL, backup do Docker, cópia de ambientes Python/node ou inventário completo de todos os jobs e candidatos históricos. Dependências instaláveis precisam ser recompostas num host novo.

**Para recuperação:** compare o SHA de `manifest.json` com o recibo. Valide a cópia diretamente com `python3 "$COPIA/workspace/scripts/verify-progressive-resume.py"` e, a partir de `"$COPIA/workspace"`, `shasum -a 256 -c --quiet docs/evidence/long-run-luna-20261108/source-handoff.sha256` (defina `COPIA` com o caminho absoluto acima). Para recuperar um arquivo, procure seu caminho exato e SHA no manifesto, copie para uma área nova, confira o hash e reconcilie com qualquer edição posterior. Não restaure sobre a árvore suja. Para outra máquina, valide também os arquivos de código, PDFs, shards e evidências usados pelo trabalho e cumpra storage-policy antes de banco, build, extração ou composição. O manifesto exclui o recibo produzido depois de selar a cópia: o fechamento fica também em `verification.json`, na raiz de preservação. A conferência desta cópia não é prova de instalação vazia ou de restauração de uma aplicação.
