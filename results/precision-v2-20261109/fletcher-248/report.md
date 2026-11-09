# Implementação de precisão — fletcher

Campanha: `precision-v2-fletcher-248-visual-20261109`. Fase: `validate`.
Os erros comparam os estados gravados com a referência computacional FP64 da mesma campanha.

| Estratégia | Malha | Réplica | Graph | Campo | L2 relativo | Erro máximo | Critério |
|---|---:|---:|---|---|---:|---:|---|
| tc16 | 248 | 1 | False | p | 0.00806603 | 0.000378641 | atende |
| tc16 | 248 | 1 | False | q | 0.0127503 | 0.000700958 | atende |
| fp16nd | 248 | 1 | False | p | 0.0109913 | 0.000431187 | atende |
| fp16nd | 248 | 1 | False | q | 0.0163678 | 0.000818528 | atende |
| bfp16tc16 | 248 | 1 | False | p | 0.00809414 | 0.000443977 | atende |
| bfp16tc16 | 248 | 1 | False | q | 0.0131071 | 0.000752422 | atende |
| bf16legacy | 248 | 1 | False | p | 165403 | 4224 | falha |
| bf16legacy | 248 | 1 | False | q | 133298 | 3568 | falha |
| bf16 | 248 | 1 | False | p | 0.0886762 | 0.00323482 | falha |
| bf16 | 248 | 1 | False | q | 0.128752 | 0.00626636 | falha |

Critério: HotSpot3D ≤ 0,001 K; Fletcher erro máximo / máximo absoluto FP64 ≤ 0,1, avaliado separadamente em p e q.
Tempos de validação com diagnóstico e amostras não são usados para desempenho.
Pilotos locais não substituem a campanha com controles de hardware e replicações da proposta.
