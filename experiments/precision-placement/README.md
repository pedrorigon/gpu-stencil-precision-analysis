# X2 · Viés, estagnação e colocação do arredondamento

Experimento puramente numérico (operação `fields`, sem tempo nem trava) que testa a H1 e a H2 do Paper 1 nas posições
de incremento e de escrita, com os formatos lógicos (E, M), o arredondamento estocástico (SR) e o leapfrog incremental
do C1. O desenho segue a DEC-097 e a triagem V21 ([caderno](../../validations/precision-x2-triage/index.qmd)). O
pré-registro está em [`lab-notebook/precision-placement/preregistration.qmd`](../../lab-notebook/precision-placement/preregistration.qmd).

- `experiment.json`: fatores (as cargas retidas do X1, 28 estratégias do Fletcher e 20 do HotSpot3D), desenho por CSV,
  operação `fields` com estados finais e amostras publicados só pelo SHA-256.
- `design/generate.R`: gera `design/design.csv` a partir do `experiment.json` e da semente 20261209. O bloco 1 tem cada
  célula uma vez (linhas RN, controles e a primeira semente das linhas SR); os blocos 2 a 10 repetem só as linhas SR, cada
  um com a sua semente pareada; o bloco 2 repete também uma linha RN por aplicação, para conferir o determinismo. São 230
  linhas.
- `analysis-plan.json`: o plano registrado (`stencil-placement-plan/1`) de `analysis/numerical/placement.R`: posições,
  controles, os critérios da H1 e da H2, as cargas confirmatórias e o dimensionamento descritivo.

Para regenerar o desenho e conferir que ele não mudou:

```bash
cd experiments/precision-placement && Rscript design/generate.R design && git diff --exit-code design/design.csv
```

A finalização roda a análise de evidências (`evidence.R`, tabela `grade_em`) e, pelo plano registrado, a análise das
posições e das hipóteses (`placement.R`):

```bash
python analysis/finalize.py experiments/precision-placement --run experiments-raw-output/precision-placement/NO/EXECUCAO
```
