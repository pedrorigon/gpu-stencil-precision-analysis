# Prontidão do X1 (critérios G1–G7)

Pela DEC-080, um experimento científico só começa quando atende aos critérios G1–G7 do
[plano](../../docs/11-plano-execucao-pesquisa.md). Este registro reúne a evidência de cada critério para o X1, antes do
registro do protocolo. Checagem de 06/12/2026, na definição em rascunho (`5fca6e0` e seguintes).

| Critério | Estado | Evidência |
|---|---|---|
| G1. Implementação | atendido, exceto o CTest do incremento | Contrato numérico dos formatos lógicos (A1 e C2) registrado em `docs/precision-implementation.md`, com domínio de validade (2 ≤ E ≤ 8, 1 ≤ M ≤ 23, satfinite, recusa da DEC-046 nos coeficientes). Testes na GPU-alvo: o CTest passou nos 34 testes no diagnóstico `843461` e no preparo da V20 (`f0876ca0…`), incluindo a igualdade bit a bit com as estratégias compiladas; SASS das instâncias existentes inalterado. A contagem dos incrementos zerados (`6f34b7a`) compila para o sm_89, mas o teste novo de `test_logical_formats` ainda não rodou na GPU. O preparo de cada sessão do X1 repete o CTest e não mede se algum teste falhar. |
| G2. Competitividade | não se aplica | Experimento puramente numérico, sem tempo: o estimando é o erro, não o desempenho. |
| G3. Ambiente | atendido | Puramente numérico: dispensa a trava. Determinismo verificado na V20 entre dois nós (`tupi2` na V07 e `tupi6` na V20: mesma referência FP64 e mesmos erros para os formatos que reproduzem estratégias compiladas) e conferido no X1 por duas linhas RN repetidas. Os mesmos binários: o preparo de cada sessão compila a revisão congelada na imagem fixada. |
| G4. Referências | atendido | Referência FP64 da mesma linha, pela operação `fields`, reprodutível por hash (V07 e V20). Tolerâncias congeladas na DEC-046. A discretização não entra no estimando: o X1 compara formatos contra a referência FP64 do mesmo esquema. |
| G5. Desenho | atendido | Pré-registro com hipóteses, janelas, exclusões e regras de decisão; desenho por CSV com 5 sementes de SR (DEC-094). Não há estimando de tempo. A análise em R (`evidence.R` e `boundaries.R`) e as figuras foram verificadas com dados sintéticos de resposta conhecida (`tests/analysis/test_boundaries.py`, `72f1ea0`), e a definição passa na validação do ReproHPC (306 ensaios, plano `313ac62f…`). |
| G6. Custódia | atendido | Fetch e atestação em duas cópias verificados na V20 (recibos `177a329e…`). Estados finais e amostras publicados só pelo SHA-256, com métricas e evolução calculadas no nó (Emendas 1 e 2 da V20). |
| G7. Aprovação | atendido, se o CTest passar | O desenho foi aprovado na DEC-094. O registro e a submissão (cerca de 3 a 4 h de GPU no `tupi` pelo ritmo da V20; o ReproHPC estima 10,2 h com o padrão de 120 s por ensaio, sem medição anterior) foram aprovados pelo responsável em 06/12/2026, em resposta à pergunta explícita, com a condição de o CTest na GPU passar. |

## Antes da submissão

1. Rodar o `test_logical_formats` na GPU com a contagem dos incrementos zerados (diagnóstico de CTest num nó Tupi livre).
2. Levar a base do pacote (`5fca6e0`) ao PCAD, como já feito em Lille.
3. Registrar: protocolo `registered`, data e revisão no pré-registro, tag local.
