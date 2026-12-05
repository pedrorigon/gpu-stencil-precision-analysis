# X6 sob trava fixa (análise secundária)

**[REGISTRADO em 05/12/2026 · DEC-081, DEC-091]** Análise secundária pré-registrada do [X6](../precision-tradeoff/README.md). Repete as 18 células, as formas de bloco ajustadas de cada GPU e as regiões de 30 s, com a trava fixa calibrada uma vez por experimento (regime `fixed_clock`, memória travada) no lugar do orçamento de potência. Cada nó tem 3 alocações de 2 blocos, com semente de ordem 20261205. O desenho sai do mesmo gerador do X6.

A análise é descritiva: as razões de tempo sob a trava fixa, pelo mesmo modelo, e o contraste entre regimes por célula. O plano está em `analysis-plan.json` e no [pré-registro](../../lab-notebook/precision-tradeoff/preregistration.qmd). O código do contraste foi verificado com dados artificiais em 05/12/2026 (`tests/analysis/test_regime_contrast.py`): ele recupera exatamente um efeito de regime injetado numa só estratégia. A coleta segue o X6 nos mesmos nós.

Depois de finalizar o X6 e a secundária, o contraste sai de:

```bash
Rscript analysis/factorial/regime_contrast.R --budget ANALISE_X6/factorial --fixed ANALISE_SECUNDARIA/factorial \
  --plan experiments/precision-tradeoff-fixed-lock/analysis-plan.json --output PASTA
```

`contraste_regimes.csv` traz, por nó, aplicação, carga, estratégia e referência, as duas razões, a razão entre regimes e o IC de 95% (erro-padrão combinado, t de Welch–Satterthwaite). `contraste_regimes.inputs.json` registra o SHA-256 das duas tabelas de razões e do plano.
