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
