# Prontidão do X2 (critérios G1–G7)

Pela DEC-080, um experimento científico só começa quando atende aos critérios G1–G7 do
[plano](../../docs/11-plano-execucao-pesquisa.md). Este registro reúne a evidência de cada critério para o X2, antes do
registro do protocolo. Checagem de 07/12/2026, na definição em rascunho.

| Critério | Estado | Evidência |
|---|---|---|
| G1. Implementação | atendido | Contratos registrados em `docs/precision-implementation.md`: os formatos lógicos (A1 e C2), o leapfrog incremental do C1 (`exmyi`, `fp64i`) e o histograma de perdas contra \|δ\|/gap. Testes na GPU-alvo: CTest 35/35 (`843586`, com a equivalência do `fp64i` ao `fp64` a 6,4 × 10⁻¹⁶) e 36/36 (`843595`, com o histograma); no preparo da V21, 36/36 nas três sessões, na revisão registrada. SASS das instâncias existentes inalterado. O preparo de cada sessão do X2 repete o CTest e não mede se algum teste falhar |
| G2. Competitividade | não se aplica | Experimento puramente numérico, sem tempo: o estimando é o erro, não o desempenho |
| G3. Ambiente | atendido | Puramente numérico: dispensa a trava. Determinismo verificado na V21 (duas repetições RN idênticas) e no X1; o X2 repete uma linha RN por aplicação. Os mesmos binários: o preparo compila a revisão congelada na imagem fixada |
| G4. Referências | atendido | Referência FP64 da mesma linha, pela operação `fields`, reprodutível por hash (X1, V20, V21). O C1 em FP64 conferido contra o `fp64` na carga âncora da V21 (2,8 × 10⁻¹⁵) e repetido como controle no X2. A discretização não entra no estimando |
| G5. Desenho | atendido | Pré-registro com hipóteses, regimes, faixas e regras de decisão; desenho por CSV com 10 sementes de SR (DEC-097), dimensionado pela V21. Não há estimando de tempo. Análise em R (`evidence.R` e `placement.R`) e figuras verificadas com dados sintéticos de resposta conhecida (`tests/analysis/test_placement.py`) |
| G6. Custódia | atendido | Fetch e atestação em duas cópias verificados na V21 (recibos `ef81628e…`). Estados finais e amostras publicados só pelo SHA-256, com métricas, perdas e evolução calculadas no nó |
| G7. Aprovação | atendido | O desenho foi aprovado na DEC-097. O registro e a submissão (230 linhas, cerca de 4 a 6 h de GPU no `tupi`; o ReproHPC estima 5,4 h, com 189 dos 230 ensaios sem medição anterior) foram aprovados pelo responsável em 07/12/2026, em resposta à pergunta explícita, com o regime de estagnação da H1 como está no pré-registro |

## Antes da submissão

1. Registro e submissão aprovados pelo responsável em 07/12/2026 (G7).
2. Registro: protocolo `registered`, data e revisão no pré-registro, tag local `x2-registrado`.
3. Base do pacote (`40b7f87`) no PCAD e em Lille.
