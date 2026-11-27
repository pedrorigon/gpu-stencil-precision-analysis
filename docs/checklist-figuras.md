# Checklist das figuras da análise fatorial

Aplicação da checklist gráfica do padrão metodológico (§16.5) às figuras F1 a F7 do plano (`experiments/precision-tradeoff/analysis-plan.json`, `analysis/factorial/R/figures.R`) e ao diagnóstico de resíduos. "Sim" vem da leitura do código; os itens que dependem do texto ou do julgamento ficam **a verificar** na redação de cada relatório. Revisar esta tabela sempre que uma figura mudar.

| Item da §16.5 | F1 razões | F2 distribuições | F3 Pareto | F4 evolução do erro | F5 interação | F6 concordância | F7 contrastes | Resíduos |
|---|---|---|---|---|---|---|---|---|
| Responde a uma pergunta explícita | sim, Q1 | sim, robustez de Q1 | sim, Q4 | sim, P9-H2a | sim, P9-H3 | sim, P9-H4 | sim, Q6 | sim, pressupostos do modelo |
| Representação adequada à variável | sim: razão em escala log, eixo deitado | sim: desvio relativo à mediana | sim: custo × erro em log | sim: erro × passo em log-log | a verificar: linha entre poucas cargas | sim: posição × posição | sim, como F1 | sim |
| Eixos, unidades, títulos e legendas | sim: rótulo do eixo cita a referência e o IC | sim (%) | sim | sim | sim | sim | sim | sim |
| Escalas e origens honestas e comparáveis | sim: log com 1 como referência | a verificar | a verificar: erro zero no piso do eixo, declarado no código | sim | a verificar | sim | sim | sim |
| Variabilidade ou incerteza quando pertinente | sim: IC de 95% do modelo | sim: todas as tentativas válidas | **não**: pontos sem IC | sim para SR: faixa mínimo–máximo entre sementes | **não**: sem IC | τ no rótulo, sem IC | sim: IC de 95% | — |
| O que as barras indicam | IC de 95% do modelo misto, declarado no eixo | — | — | faixa mínimo–máximo, declarada na legenda | — | — | IC de 95%, declarado no eixo | — |
| Séries distinguíveis sem excesso | a verificar com o número final de estratégias | a verificar | a verificar | sim: tipo de linha por arredondamento | a verificar | sim | o código limita a 60 pares | sim |
| Sem interpolações injustificadas | sim | sim | a verificar: a fronteira liga pontos dominantes | sim: amostras no tempo | **a verificar**: linhas ligam cargas discretas | sim | sim | sim |
| O texto interpreta e expõe limitações | a verificar | a verificar | a verificar | a verificar | a verificar | a verificar | a verificar | a verificar |
| Reproduzível dos dados pelo código | sim: `run_analysis.R`, com o SHA-256 das entradas em `inputs.json` e das saídas em `outputs.sha256` | sim | sim | sim | sim | sim | sim | sim |

**Pontos a decidir antes do relatório:** F3 e F5 não mostram incerteza. Acrescentar os IC de 95% de `t1_razoes_tempo` às duas, ou declarar no texto que a incerteza está em F1. Em F5, trocar as linhas entre cargas por pontos ou justificar a ligação, já que há só duas cargas por aplicação no `precision-tradeoff`.

## Produtos preparados para o Paper 1

| Caderno | O que a figura permite verificar | Produto vetorial e PNG de 300 dpi |
|---|---|---|
| R5 | Meia-largura projetada por número de alocações e blocos, com meta de 0,5%, mesma escala por aplicação e marcadores nos tamanhos inteiros | `piloto-meia-largura` |
| E1a | RMSE das amostras no tempo físico, com painéis de política e campo. A figura conserva lacunas de amostras inválidas e a tabela conserva os dados | `trajetorias-fletcher`, `trajetorias-hotspot3d` |
| E2a/E2b | Ordem observada por campo e tipo de refinamento. A tabela conserva ordens indeterminadas e respectivos motivos | `ordem` |
| E4a | Frações observadas para RN e SR abaixo, no e acima do limiar. As trajetórias são as unidades observadas | `incrementos` |
| E6a | Bytes por ponto-passo em DRAM e L2 por lançamento e condição de replay. Ausências permanecem na tabela | `trafego` |

As figuras usam posição em escalas compartilhadas, rótulos com unidade, paleta de alto contraste e formas distintas. As linhas nas trajetórias indicam a sequência de amostras. A figura do piloto liga tamanhos de desenho avaliados pelo mesmo modelo. A revisão visual com fixtures verificou continuidade das linhas, contraste, acentos, unidades e disposição dos painéis. [Cleveland e McGill](https://doi.org/10.1080/01621459.1984.10478080) · [Tufte](https://www.edwardtufte.com/book/the-visual-display-of-quantitative-information/) · [Wilke](https://clauswilke.com/dataviz/) · [Rougier](https://github.com/rougier/scientific-visualization-book) · [Ten Simple Rules](https://doi.org/10.1371/journal.pcbi.1003833) · [ggplot2](https://ggplot2-book.org/)
