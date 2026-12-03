# Auditoria de enunciados BNCC no catálogo estadual

Em 3 de dezembro de 2026, os 54 JSONs de Ensino Fundamental e Ensino Médio das 27 UFs foram comparados com os vocabulários nacionais versionados. A auditoria encontrou 76 registros com sequências parecidas com códigos no corpo do texto. A revisão documental corrigiu 41 enunciados em 11 UFs e recuperou 26 ocorrências vinculadas ao código impresso, à fonte e à página física.

| Medida | EF antes | EF revisado | EM antes | EM revisado |
| --- | ---: | ---: | ---: | ---: |
| Ocorrências estaduais | 49.349 | 49.375 | 8.497 | 8.497 |
| Código presente no vocabulário nacional | 28.498 | 28.513 | 5.481 | 5.481 |
| Diferença literal em relação ao código nacional | 8.148 | 8.131 | 1.275 | 1.272 |
| Diferença após desconsiderar acentos, caixa, espaços e pontuação | 5.158 | 5.141 | 775 | 772 |
| Texto normalizado idêntico ao de outro código nacional | 102 | 104 | 45 | 45 |
| Sequência parecida com código no corpo do enunciado | 70 | 41 | 6 | 1 |

O comando abaixo emite totais por etapa e UF, IDs, localizadores e ocorrências do padrão EF/EM, incluindo sufixos locais e caracteres confundidos pelo OCR. A opção `--sem-revisoes` reproduz os números anteriores a esta curadoria. O resultado é triagem textual. Uma diferença pode vir de redação local, de numeração adotada pela UF, de edição documental ou de extração. A curadoria aplica alterações específicas conferidas nos PDFs.

```sh
python3 scripts/auditar-enunciados-bncc.py
python3 scripts/auditar-enunciados-bncc.py --sem-revisoes
```

- No Amazonas, a ocorrência `am-ef-000002` juntava duas habilidades do quadro de Ciências do 3º ano, na página física 575. A cadeia OCR `EFOTCIO3` corresponde ao código impresso `EF01CI03`. A revisão conserva o ID da primeira habilidade e recupera a ocorrência da segunda nessa página. A ocorrência anterior de `EF01CI03` na página 564 continua registrada. A leitura da página 578 também confirmou que `am-ef-000296` continha a redação de `EF04CI10` sob o código `EF04CI09`. As duas células agora têm enunciados próprios. [Referencial Curricular Amazonense dos Anos Iniciais](https://drive.google.com/uc?export=download&id=1Pqm76I20NFjpJAJSDHK9P3HhhpfG7XHP)
- Em Minas Gerais, as duas adaptações `EF06MA01A` e `EF06MA01B` têm enunciados diferentes na página física 447. As redações completas também constam nas ocorrências `mg-ef-000738` e `mg-ef-000739` de `ca-ebef7af757e97c7be441`. [Identificação e hash da fonte estadual](../../data/catalogo/estados/fontes.json)
- Na Paraíba, a leitura das 108 entradas de Matemática nas páginas 310 a 320 confirmou que o código aparece após o enunciado da própria habilidade. Das 68 coincidências com o texto de outro código nacional, as redações seguem a numeração impressa no currículo. A revisão corrigiu seis perdas de notação na transcrição, como `ax2` para `ax²` em `EF08MA09`. [Proposta Curricular da Paraíba para Educação Infantil e Ensino Fundamental](https://basenacionalcomum.mec.gov.br/images/implementacao/curriculos_estados/documento_curricular_pb.pdf)
- No Paraná e em Santa Catarina, as redações estaduais de `EM13LP25` e `EM13LP38` correspondem, respectivamente, às redações nacionais de `EM13LP26` e `EM13LP39`. A correspondência foi conferida nas páginas físicas 245 e 162 das fontes estaduais e 516 e 523 da BNCC de 2018. As redações estaduais foram preservadas. [Catálogo e hashes das fontes estaduais](../../data/catalogo/estados/fontes.json)
- A leitura dos 42 trechos ainda sinalizados identificou remissões a outras habilidades. No Ensino Médio da Paraíba, `pb-em-000358` preserva referências explícitas a `EM13MAT302` e `EM13MAT402` em uma orientação pedagógica da página 269. A habilidade identificada como `EM13MAT502` está na tabela da página 266. A classificação do bloco da página 269 como orientação e a revisão de casos análogos continuam pendentes. [Catálogo e hash da fonte da Paraíba](../../data/catalogo/estados/fontes.json)

O arquivo de revisão fixa os hashes das fontes e de cada entrada revisada. As ocorrências existentes conservam o ID, o código e a página original. O carregador aplica a revisão durante a consolidação, após as atualizações por fonte. Ele interrompe a composição se a entrada mudar, a edição da fonte divergir ou uma nova ocorrência já estiver catalogada naquela página. Foram preservados os PDFs, os JSONs originais e as edições históricas. [Arquivo de revisão](../../data/catalogo/estados/revisoes-texto.json)
