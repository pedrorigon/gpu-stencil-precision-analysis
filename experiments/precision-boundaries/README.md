# X1 · Fronteiras de adequação

Experimento puramente numérico (operação `fields`, sem tempo nem trava) que testa a H4 e a H3 do Paper 1 com os
formatos lógicos (E, M) do A1 e do C2. O desenho segue a DEC-094 e a grade em volta das transições da triagem V20
([caderno](../../validations/precision-exmy-triage/index.qmd)). O pré-registro está em
[`lab-notebook/precision-boundaries/preregistration.qmd`](../../lab-notebook/precision-boundaries/preregistration.qmd).

- `experiment.json`: fatores (cargas âncora e retidas, 43 estratégias do Fletcher e 29 do HotSpot3D), desenho por CSV,
  operação `fields` com estados finais e amostras publicados só pelo SHA-256.
- `design/generate.R`: gera `design/design.csv` a partir do `experiment.json` e da semente. O bloco 1 tem cada célula
  uma vez (linhas RN, controles e a primeira semente das linhas SR); os blocos 2 a 5 repetem só as linhas SR, cada um
  com a sua semente pareada; o bloco 2 repete também uma linha RN por aplicação na carga retida, para conferir o
  determinismo. São 306 linhas.
- `analysis-plan.json`: o plano registrado da análise (`analysis/numerical/boundaries.R`): faixas, janelas de M,
  exclusões, cargas confirmatórias e descritivas.

Para regenerar o desenho e conferir que ele não mudou:

```bash
cd experiments/precision-boundaries && Rscript design/generate.R design && git diff --exit-code design/design.csv
```

A finalização roda a análise de evidências (`evidence.R`, tabela `grade_em`) e, como o experimento é científico e tem
o plano de fronteiras, a análise da H4 e da H3 (`boundaries.R`):

```bash
python analysis/finalize.py experiments/precision-boundaries --run experiments-raw-output/precision-boundaries/NO/EXECUCAO
```
