# Revisão de acessibilidade do Currículos Abertos

Em 9 de dezembro de 2026, a barreira mais evidente no portal publicado estava na comparação de currículos. A 320 pixels de largura, a área de leitura tinha 282 pixels para duas colunas que ocupavam 576. Era preciso deslocar o conteúdo lateralmente para encontrar o Distrito Federal. Na versão revisada, cada estado começa pelo próprio título e as colunas se sucedem na vertical em telas estreitas. A matriz, que exige duas dimensões, também oferece os dados em lista. [Critério 1.4.10 da WCAG 2.2](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html)

## Linguagem dos links e das instruções

Na página de São Paulo, a edição publicada exibia **“Ver 3 fontes”**. “Ver” é uma palavra de uso cotidiano. A WCAG pede que o propósito do link possa ser entendido pelo nome ou pelo contexto associado e que as instruções possam ser seguidas por pessoas que não percebem uma pista visual. Para este destino, adotamos **“Consultar 3 fontes (São Paulo)”**. O nome continua fazendo sentido quando um leitor de tela reúne os links da página em uma lista. O catálogo ajusta a quantidade, usa o singular para uma fonte e informa quando a edição ainda não tem fontes. [Propósito do link](https://www.w3.org/WAI/WCAG22/Understanding/link-purpose-in-context.html) · [Características sensoriais](https://www.w3.org/WAI/WCAG22/Understanding/sensory-characteristics.html)

| Situação | Redação ou comportamento adotado |
| --- | --- |
| Consultar o resultado de uma busca | “Consultar gráficos da busca” identifica o conteúdo e o recorte. |
| Alterar a apresentação dos resultados | “Agrupar por referência da BNCC” e “Listar cada registro” explicam como a lista muda. |
| Abrir a fonte de uma aprendizagem | Quando há página conhecida, o link informa o número. “Nova aba” antecipa a mudança de contexto. |
| Preencher uma sugestão | As instruções de tamanho e formato ficam visíveis durante a digitação. O campo indica o erro e o que fazer para corrigi-lo. |
| Escolher um arquivo ou uma edição | O nome identifica o formato ou a edição. O botão de exportação avisa quando o arquivo está pronto para salvar. |

## Barreiras priorizadas e correções locais

| Prioridade | Onde e quem é afetado | Correção e verificação |
| --- | --- | --- |
| Alta | Comparação a 320 px e leitura com ampliação | Currículos empilhados. A tabela da BNCC mantém rolagem interna por teclado e uma alternativa com estados e vínculos por extenso. |
| Alta | Curadoria por teclado | A inspeção de um registro leva o foco ao conteúdo aberto. Fechá-lo devolve o foco ao controle de origem. A entrada, a saída e a paginação também têm destinos de foco identificados. |
| Alta | Formulários, cópia e downloads | Erros ligados aos campos, texto preservado em caso de falha, progresso anunciado e foco encaminhado ao link de download se a pessoa continuar no botão. O recurso de cópia manual permite selecionar o texto inteiro com o teclado. |
| Média | Filtros e foco com baixa visão | Nos filtros medidos, a relação de contraste entre a borda do campo e o fundo passou de 2,54 para 4,00. O indicador de foco permanece perceptível em modo de cores forçadas. [Contraste de componentes](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html) |
| Média | Gráficos, matriz, referências e navegação por títulos | Os valores podem ser lidos como texto. A matriz identifica aprendizagem, estado e vínculo. Os dois textos comparados identificam os limites de cada alteração na leitura assistiva. Tabelas e índice da referência da API identificam a operação, os cabeçalhos e o destino do foco. |
| Média | Busca, links repetidos e orientação no portal | Campos de busca ganharam rótulos persistentes. Links repetidos distinguem estado, fonte ou edição. A página inexistente passou a declarar título próprio para a aba. |

## Cobertura e evidência

**Portal publicado.** Foram examinadas as 16 famílias de página da aplicação e o estado de página inexistente. A edição ativa na página de São Paulo era `ca-2c6f150778708bcfbc05`. A revisão contemplou navegação global, página inicial, estados, currículos, aprendizagens, panorama, busca, comparação, análises, fontes, edições, downloads, contribuição, Ensino Médio, documentação, referência OpenAPI e entrada administrativa.

No Chromium, o axe-core 4.14.0 executou as regras disponíveis para WCAG 2.2 A/AA a 320 e 1280 px. As 17 páginas em duas larguras e mais quatro estados de interação nas duas larguras totalizaram **42 verificações**, sem violações automáticas. Os estados extras foram busca sem resultados com filtros abertos, comparação preenchida com filtros abertos, lista da matriz expandida e detalhes de fonte abertos. Três ocorrências de contraste que a ferramenta deixou para revisão foram conferidas individualmente, com relações de 5,84 a 11,57. Tab e Enter levaram o foco ao conteúdo principal na página inicial e na contribuição.

**Versão corrigida.** A revisão partiu de `75cece0`. As verificações locais usaram o código e os estilos da aplicação. As páginas renderizadas em memória usaram consultas de leitura à API pública e dados de exemplo para o agrupamento da busca e as versões por estado. Nos fluxos interativos, as respostas de sessão, contribuição, inspeção e exportação foram simuladas.

- Em 15 condições de página, o Chromium verificou as duas larguras e uma terceira configuração a 320 px com fonte raiz a 200%, seções abertas e espaçamento ampliado. As **45 verificações** terminaram sem violações automáticas e sem rolagem horizontal da página inteira.
- Nos componentes de catálogo, gráficos e comparação, exercícios adicionais percorreram os links das 27 UFs em ambas as direções, abriram a matriz, rolaram a tabela por seta e conferiram o foco no erro e no resultado da comparação de textos. O índice OpenAPI levou o foco ao título da operação.
- Chromium e WebKit verificaram envio de sugestão, falha e nova tentativa, cópia manual, exportação, login e curadoria expandida. Nessas amostras, a página coube em 320 px e o axe não registrou violações. Os ensaios também confirmaram que o foco continua com a pessoa se ela sair do botão durante a preparação de um arquivo.

A checagem de tipos, o ESLint dos arquivos alterados e 29 testes unitários ou de renderização passaram. O teste de navegador do projeto agora verifica que o atalho inicial transfere o foco para o conteúdo e que as três colunas da comparação cabem na tela de 320 px.

## Limites e aceite pendente

As correções estão na branch local `codex/acessibilidade-portal`. O build completo e os percursos integrados com banco da versão corrigida ficaram pendentes. O disco disponível estava abaixo da reserva de 15 GiB exigida pelo projeto. A cobertura automatizada inclui interação por teclado e nomes acessíveis. O aceite com pessoas que usam leitor de tela deve verificar em particular se é fácil localizar uma fonte, entender um vínculo na matriz e corrigir uma sugestão inválida. A área administrativa autenticada foi exercitada com sessão simulada. Os PDFs dos órgãos de origem precisam de avaliação documental própria para atestar sua ordem de leitura, marcação e alternativas de imagem.
