# Implementação de precisão — hotspot3d

Campanha: `precision-v2-hotspot-validation-20261109`. Fase: `validate`.
Os erros comparam os estados gravados com a referência computacional FP64 da mesma campanha.

| Estratégia | Malha | Réplica | Graph | Campo | L2 relativo | Erro máximo | Critério |
|---|---:|---:|---|---|---:|---:|---|
| tc16 | 64 | 1 | False | temperature | 0.0890453 | 7.24963 | falha |
| i16q12sr | 64 | 1 | False | temperature | 0.000165937 | 0.079176 | falha |
| tci8crt | 64 | 1 | False | temperature | 1.09932e-14 | 2.10321e-12 | atende |
| fp16c | 64 | 1 | False | temperature | 0.0890986 | 7.26265 | falha |
| dp4afp64 | 64 | 1 | False | temperature | 1.09932e-14 | 2.10321e-12 | atende |
| i16q12 | 64 | 1 | False | temperature | 0.0218126 | 1.77741 | falha |
| tcbf16x9 | 64 | 1 | False | temperature | 2.06266e-07 | 4.71314e-05 | atende |
| fp8e4m3s | 64 | 1 | False | temperature | 3.09118 | 257.761 | falha |
| fp32t2 | 64 | 1 | False | temperature | 9.36226e-06 | 0.00146933 | falha |
| tcbf16 | 64 | 1 | False | temperature | 0.717058 | 58.3636 | falha |
| emue4m3 | 64 | 1 | False | temperature | 3.09118 | 257.761 | falha |
| bf16c | 64 | 1 | False | temperature | 0.717587 | 58.5399 | falha |
| fp32t4 | 64 | 1 | False | temperature | 9.36226e-06 | 0.00146933 | falha |
| bf16 | 64 | 1 | False | temperature | 2.96656 | 239.761 | falha |
| fp8e5m2s | 64 | 1 | False | temperature | 3.09178 | 257.761 | falha |
| emufp6 | 64 | 1 | False | temperature | 3.09178 | 257.761 | falha |
| fp32 | 64 | 1 | False | temperature | 9.36226e-06 | 0.00146933 | falha |
| oz64 | 64 | 1 | False | temperature | 1.67638e-14 | 2.60059e-12 | atende |
| fp16res | 64 | 1 | False | temperature | 0.000360037 | 0.0729224 | falha |
| emue5m2 | 64 | 1 | False | temperature | 3.09178 | 257.761 | falha |
| fp32dt2 | 64 | 1 | False | temperature | 8.19597e-08 | 2.33252e-05 | atende |
| tci8fp64 | 64 | 1 | False | temperature | 1.09932e-14 | 2.10321e-12 | atende |
| i32q24 | 64 | 1 | False | temperature | 3.79532e-06 | 0.00136146 | falha |
| emufp4 | 64 | 1 | False | temperature | 3.15191 | 257.761 | falha |
| fp32d | 64 | 1 | False | temperature | 8.19597e-08 | 2.33252e-05 | atende |
| fp32dt4 | 64 | 1 | False | temperature | 8.19597e-08 | 2.33252e-05 | atende |

Critério: HotSpot3D ≤ 0,001 K; Fletcher erro máximo / máximo absoluto FP64 ≤ 0,1, avaliado separadamente em p e q.
Tempos de validação com diagnóstico e amostras não são usados para desempenho.
Pilotos locais não substituem a campanha com controles de hardware e replicações da proposta.
