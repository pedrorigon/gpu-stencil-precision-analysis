# Implementação de precisão — fletcher

Campanha: `precision-v2-fletcher-advanced-q-check-20261109`. Fase: `validate`.
Os erros comparam os estados gravados com a referência computacional FP64 da mesma campanha.

| Estratégia | Malha | Réplica | Graph | Campo | L2 relativo | Erro máximo | Critério |
|---|---:|---:|---|---|---:|---:|---|
| tci8crt | 32 | 1 | False | p | 2.3238e-15 | 9.99201e-16 | atende |
| tci8crt | 32 | 1 | False | q | 1.87182e-15 | 1.33227e-15 | atende |
| tci8fp64 | 32 | 1 | False | p | 2.3238e-15 | 9.99201e-16 | atende |
| tci8fp64 | 32 | 1 | False | q | 1.87182e-15 | 1.33227e-15 | atende |
| dp4afp64 | 32 | 1 | False | p | 2.3238e-15 | 9.99201e-16 | atende |
| dp4afp64 | 32 | 1 | False | q | 1.87182e-15 | 1.33227e-15 | atende |
| fp32 | 32 | 1 | False | p | 2.53102e-06 | 7.66151e-07 | atende |
| fp32 | 32 | 1 | False | q | 1.89662e-06 | 1.22751e-06 | atende |
| tcbf16x9 | 32 | 1 | False | p | 4.5489e-07 | 4.93038e-07 | atende |
| tcbf16x9 | 32 | 1 | False | q | 4.35884e-07 | 6.86424e-07 | atende |

Critério: HotSpot3D ≤ 0,001 K; Fletcher erro máximo / máximo absoluto FP64 ≤ 0,1, avaliado separadamente em p e q.
Tempos de validação com diagnóstico e amostras não são usados para desempenho.
Pilotos locais não substituem a campanha com controles de hardware e replicações da proposta.
