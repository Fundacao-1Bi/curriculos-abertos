# Hifenizações de fim de linha no Ensino Fundamental do Acre — 14/12/2026

Revisão preparada por agente automatizado (Claude). Ela não substitui conferência editorial humana.

## Escopo

Partição `bnccs-ac-ef.json`, fonte `ac-cru-ei-ef`, SHA-256 `cbcd7249582d043ad893416c3c2fc0c8cb5056aee6f0e89eceb212aed680bf33`. Na edição pública `ca-9d67b8b14a905967d647`, 291 das 847 ocorrências do EF do Acre tinham separações do tipo `Experimen- tar`. Todas são capacidades com `evidencias` e `raw_text` do PDF. Antes da revisão, conferimos que os 847 textos da entrada local eram idênticos aos da edição pública.

## Método

1. **Prova no PDF.** O carregador aceita a revisão `tipo_revisao: "quebra_de_linha"` somente quando cada `X- y` do texto aparece como `X-` seguido de quebra de linha e `y` no `raw_text` da evidência. O novo texto só pode remover o espaço, com ou sem o hífen. Qualquer outra diferença é recusada (`pipeline/simple_states.py`, `_line_break_revision`). O `excerpt` e o `raw_text` literais continuam nas evidências.
2. **Hífen ou junção.** A escolha usa o vocabulário dos 54 arquivos estaduais, da EI e das tabelas da BNCC:
   - A palavra é unida quando a forma unida está atestada no corpus e a hifenizada não, ou quando a unida é pelo menos dez vezes mais frequente.
   - O hífen é mantido em pronome enclítico (`torná-las`, `valorizando-as`) e quando só a forma hifenizada está atestada (`corpo-dança`).
   - Casos sem atestação ficam pendentes.

## Resultado

| Situação | Registros |
| --- | ---: |
| Revisados em `revisoes-texto.json` | 279 |
| Pendentes: palavra sem atestação no corpus | 10 |
| Pendentes: espaço após hífen na mesma linha do PDF (`valorizando- os`) | 2 |
| Total com separação na edição pública | 291 |

Depois da revisão, 14 registros ainda contêm `X- y`. São os 12 pendentes da tabela e 2 revisados com hifenização encadeada (`valo- rizando- as`), em que só a primeira quebra foi desfeita: `ac-ef-local-f6d1d6bfa98ccfd3fe770eec` e `ac-ef-local-c7fbede870e1f7a09cd48dff`.

Registros pendentes, com a separação não resolvida:

- `ac-ef-local-9c80b92af33b7fa41fabecf0` — `valio- sos`
- `ac-ef-local-ff971ac1430d48169182f5fa` — `rein- terpretá-las`
- `ac-ef-local-e23e9ba29be47670cce9883d` — `não- li-`
- `ac-ef-local-b355c60f31141468655c41d2` — `precarie- dade`, `agrava- dos`
- `ac-ef-local-3a705dbe91d227a17f2acdff` — `videográfi- cas`
- `ac-ef-local-a72ef2f959d784fa7b5a5870` — `di- namizam`
- `ac-ef-local-fdfc5dcb98e44cb640e86515` — `previsí- veis`
- `ac-ef-local-9af63ffa51c34c07de393c62` — `abreviada- mente`
- `ac-ef-local-ae572dfdd9479d9a42f9f244` — `empe- nhando-se`, `recu- perando`
- `ac-ef-local-adad342970ce4748d7056a8f` — `apro- xime`
- `ac-ef-local-8be383158673cb01d6bf99f9` e `ac-ef-local-6b1b5a4bc49874c5e8e22114` — espaço na própria fonte

## Verificação

Carregamos as 54 partições estaduais com `load_states`, sem gerar edição. O resultado foram 57.872 registros, sem erro, e as evidências literais permaneceram inalteradas. `tests/test_simple_states.py` cobre os casos aceito e recusados. A geração e a importação da nova edição seguem o fluxo `make data-ingest` / `make data-import`.
