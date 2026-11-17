# EXP-20261113-01 — Conferência do critério e do domínio

**Início** 13/11/2026 · **Estado** [VALIDADO] conferência DEC-046 · **Registro retrospectivo**

## Antes da execução

### 1. Contexto e motivação

Na validação anterior, o critério acumulado por plano retornava 1 para algumas
estratégias com baixos erros globais. A conferência testou a exclusão da camada
externa da comparação e a recusa explícita de perda de coeficientes do meio.

### 2. Perguntas, hipóteses e expectativas

O desenho `acceptance` previa quatro execuções comparáveis, com `interior_border=20`,
checksum igual ao da DEC-045 e critério por plano agora restrito ao domínio físico.
`emufp4` e `emufp6` deveriam terminar com código 6, `domain_unsupported`, ao perder
coeficientes não nulos. A hipótese e o critério de aceitação estão registrados na DEC-046.

### 3. Metodologia experimental

Job `837807`, tupi4 (RTX 4090), commit `b4c0439`. Uma réplica dos seis tratamentos
na carga `fl-tti-c248-a16-t0.5`, todos designados para acurácia. Verificar a guarda
de domínio, os descritores de `p` e `q`, a igualdade determinística e a razão por
plano contra o limite 0,1.
[Desenho de conferência](../../experiments/design/precision_factorial_acceptance.csv)

## Depois da execução

### 4. Análise reproduzível

O acervo `results/processed/b4c0439-acceptance-consolidation-20261114T031401Z/` contém
`runs_all.csv` (SHA-256 `3f44cdb3717c3fa3395f30bdb73ef503079d01dcd506f9a7fe75b28413860607`),
descritores, tentativas, sentinelas, hashes e os registros de comparação. Reproduzir
a tabela com `precision`, `status`, `exit_code`, `final_checksum` e as métricas
`acc_*` e `acc_q_*`, na revisão da coleta.

### 5. Resultados e interpretação

[VALIDADO] O job terminou com código 0. A cópia verificada contém seis tentativas,
quatro simulações e duas recusas esperadas. Conferiram 424 arquivos do manifesto.
No interior, foram comparados 248³ pontos por campo. Os checksums das quatro
simulações coincidiram com a DEC-045.

| Estratégia | Razão por plano no interior de p | Razão por plano no interior de q | Resultado |
|---|---:|---:|---|
| `fp64` | 0 | 0 | Dentro do limite |
| `fp32` | 6,887e-5 | 6,565e-5 | Dentro do limite |
| `q32` | 5,669e-4 | 1,276e-3 | Dentro do limite |
| `fp16nd` | 6,519e-2 | 6,697e-2 | Dentro do limite |
| `emufp4`, `emufp6` | — | — | Recusa de domínio, código 6 |

Duas ocorrências operacionais ficaram registradas. A sentinela térmica faltou no
conjunto congelado para o Fletcher, e `STATUS.txt` contou as duas recusas como
desvios de clock. As correções estão em `ac83f22`, `d441b84` e `66e354a`.
[DEC-046](../../docs/06-decisoes-e-pendencias.md)

### 6. Conclusões e próximos passos

As expectativas sobre a guarda de domínio e a comparação no interior se sustentaram
nessa carga. A adequação pelo erro de discretização constitui a DEC-050 e exige
referências próprias. A coleta seguinte usa `d285fc3`, que inclui as correções
operacionais. [Fatorial completo](EXP-20261116-01-fatorial-d285fc3.md)
