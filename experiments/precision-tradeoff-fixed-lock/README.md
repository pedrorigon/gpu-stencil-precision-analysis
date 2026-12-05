# X6 sob trava fixa (análise secundária)

**[REGISTRADO em 05/12/2026 · DEC-081, DEC-091]** Análise secundária pré-registrada do [X6](../precision-tradeoff/README.md). Repete as 18 células, as formas de bloco ajustadas de cada GPU e as regiões de 30 s, com a trava fixa calibrada uma vez por experimento (regime `fixed_clock`, memória travada) no lugar do orçamento de potência. Cada nó tem 3 alocações de 2 blocos, com semente de ordem 20261205. O desenho sai do mesmo gerador do X6.

A análise é descritiva: as razões de tempo sob a trava fixa, pelo mesmo modelo, e o contraste entre regimes por célula. O plano está em `analysis-plan.json` e no [pré-registro](../../lab-notebook/precision-tradeoff/preregistration.qmd). A coleta só começa depois que o código do contraste estiver verificado com dados artificiais.
