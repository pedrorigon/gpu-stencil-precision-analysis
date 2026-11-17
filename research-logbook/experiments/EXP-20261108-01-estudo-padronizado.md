# EXP-20261108-01 — Estudo padronizado e propagação

**Início** 08/11/2026 · **Estado** coletado, resultados preliminares · **Registro retrospectivo**

## Antes da execução

### 1. Contexto e motivação

As regressões haviam estabelecido os baselines. O próximo passo era medir o compromisso
de tempo, memória e erro com aquecimento e controles de hardware no PCAD, e observar os
campos ao longo da simulação nas extensões de precisão.

### 2. Perguntas, hipóteses e expectativas

O desenho aprovado em DEC-009/021 testava se a redução de bytes se refletia no tempo
de kernels e se o erro respeitava o critério então adotado. O material de DEC-028/029
acrescentou tamanhos, formatos e gráficos para localizar limites. Essas são as fontes
das expectativas anteriores à coleta.

### 3. Metodologia experimental

Usar `experiments/design/precision_study.R` com o desenho de 600 execuções na RTX 4090
da tupi5, commit `4d9d26d`, vinte réplicas por célula. Conferir warmup, afinidade,
integridade, interferência e referência FP64. Nas coletas separadas de propagação,
amostrar o campo e comparar cada instante com FP64 na mesma carga.

## Depois da execução

### 4. Análise reproduzível

A campanha principal está identificada por `precision_study_tupi5_20261108T151205Z` no
acervo `data/raw/`. O pipeline original usa `analysis/precision_tradeoff.Rmd`.
As extensões têm fontes e resultados publicados com `PUBLISHED.sha256`, com a plataforma
indicada em cada artefato. [Acervo da implementação de precisão](../../results/precision-v2-20261109/README.md)

### 5. Resultados e interpretação

[VALIDADO, escopo da sessão] As 600 linhas terminaram na primeira tentativa, SM a
2.760 MHz e 12 de 12 verificações de integridade. A dispersão mediana do tempo de
kernels foi 0,04%. Três células térmicas curtas tiveram dispersão maior, incluindo
dois grupos de tempo nas variantes FP8. A diferença entre conjunto residente no L2
e carga de DRAM motivou contrastes posteriores. Os resultados foram preliminares
para a Etapa 2, com a revisão humana registrada no ledger.
[Registro da DEC-021](../../docs/06-decisoes-e-pendencias.md)

### 6. Conclusões e próximos passos

O desenho e a instrumentação eram suficientes para uma validação ampliada. As duas
modalidades de tempo, os efeitos de faixa dinâmica e a necessidade de distinguir
FP8 em armazenamento de MMA motivaram o desenho v2 e a validação de 12/11.
[Validação em dois nós](EXP-20261112-01-validacao-estrategias.qmd)
