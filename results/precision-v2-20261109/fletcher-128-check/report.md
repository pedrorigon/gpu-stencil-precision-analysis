# Implementação de precisão — fletcher

Campanha: `precision-v2-fletcher-128-check-20261109`. Fase: `validate`.
Os erros comparam os estados gravados com a referência computacional FP64 da mesma campanha.

| Estratégia | Malha | Réplica | Graph | Campo | L2 relativo | Erro máximo | Critério |
|---|---:|---:|---|---|---:|---:|---|
| tc16 | 128 | 1 | False | p | 0.0197281 | 0.00102607 | atende |
| tc16 | 128 | 1 | False | q | 0.0206226 | 0.00182601 | atende |
| i32q24 | 128 | 1 | False | p | 0.00247947 | 0.000160466 | atende |
| i32q24 | 128 | 1 | False | q | 0.00113508 | 0.000190203 | atende |
| bfp16tc16 | 128 | 1 | False | p | 0.019543 | 0.00115577 | atende |
| bfp16tc16 | 128 | 1 | False | q | 0.020493 | 0.0017607 | atende |
| fp32 | 128 | 1 | False | p | 3.75847e-05 | 6.96885e-07 | atende |
| fp32 | 128 | 1 | False | q | 2.11892e-05 | 6.02107e-07 | atende |
| fp16nd | 128 | 1 | False | p | 0.0229023 | 0.000911265 | atende |
| fp16nd | 128 | 1 | False | q | 0.0246463 | 0.00187594 | atende |

Critério: HotSpot3D ≤ 0,001 K; Fletcher erro máximo / máximo absoluto FP64 ≤ 0,1, avaliado separadamente em p e q.
Tempos de validação com diagnóstico e amostras não são usados para desempenho.
Pilotos locais não substituem a campanha com controles de hardware e replicações da proposta.
