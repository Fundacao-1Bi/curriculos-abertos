# Contribuir

Relate erros pela página /contribuir, informando registro e evidência; conta GitHub não é necessária. Sugestões entram em fila e não alteram a publicação corrente. Não envie dados de estudantes, contatos pessoais ou documentos privados.

Código: instale dependências com npm ci, use banco PostgreSQL isolado, rode npm run typecheck e npm test. Dados: registre fonte oficial, tipologia, edição, partes esperadas, direitos conhecidos, hash e localização. Preserve texto canônico; sugestões de associação não equivalem a relações oficiais.

Mudanças de dados geram nova publicação imutável. Nunca substitua corpus por fixtures nem marque ator automatizado como humano. Consulte docs/requirements.md para condições de aceite.

A suíte de cada pull request instala as dependências de `pipeline/requirements.txt` em `var/venv-pipeline` e executa `npm test` com PostgreSQL isolado. Para conferir também os arquivos originais das rodadas de AL, DF, PE, RO e SP, execute `QA_EVIDENCE_ROOT=/caminho/do/acervo npm run audit:historical`. Essa auditoria compara as entradas aos hashes fixados e requer acesso ao acervo documental da rodada.

No Linux, a gravação exclusiva de recibos requer um sistema de arquivos com atributos de usuário, suporte a `O_TMPFILE` e a `renameat2(RENAME_NOREPLACE)`, além de `/proc/self/fd` montado. Se faltar algum desses recursos, a operação falha para preservar os arquivos existentes.
