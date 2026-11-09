# Implementação de precisão — fletcher

Campanha: `precision-v2-fletcher-validation-20261109`. Fase: `validate`.
Os erros comparam os estados gravados com a referência computacional FP64 da mesma campanha.

| Estratégia | Malha | Réplica | Graph | Campo | L2 relativo | Erro máximo | Critério |
|---|---:|---:|---|---|---:|---:|---|
| emue4m3 | 64 | 1 | False | p | 14.6153 | 2.01321 | falha |
| emue4m3 | 64 | 1 | False | q | 21.3842 | 4.00612 | falha |
| tcbf16 | 64 | 1 | False | p | 0.557075 | 0.134444 | falha |
| tcbf16 | 64 | 1 | False | q | 0.626411 | 0.217419 | falha |
| tc32control | 64 | 1 | False | p | 5.05198e-06 | 2.9e-07 | atende |
| tc32control | 64 | 1 | False | q | 5.44299e-06 | 5.20689e-07 | atende |
| tci8fp64 | 64 | 1 | False | p | 2.6236e-14 | 9.02056e-16 | atende |
| tci8fp64 | 64 | 1 | False | q | 2.02049e-14 | 1.55258e-15 | atende |
| i32q24 | 64 | 1 | False | p | 0.00114202 | 0.00035268 | atende |
| i32q24 | 64 | 1 | False | q | 0.00111411 | 0.000461911 | atende |
| emufp6 | 64 | 1 | False | p | 19.0411 | 1.98836 | falha |
| emufp6 | 64 | 1 | False | q | 15.1935 | 1.99003 | falha |
| dp4afp64 | 64 | 1 | False | p | 2.6236e-14 | 9.02056e-16 | atende |
| dp4afp64 | 64 | 1 | False | q | 2.02049e-14 | 1.55258e-15 | atende |
| tci8crt | 64 | 1 | False | p | 2.6236e-14 | 9.02056e-16 | atende |
| tci8crt | 64 | 1 | False | q | 2.02049e-14 | 1.55258e-15 | atende |
| emufp4 | 64 | 1 | False | p | 1.10949 | 1.97997 | falha |
| emufp4 | 64 | 1 | False | q | 1.07114 | 1.98346 | falha |
| fp16nd | 64 | 1 | False | p | 0.0273178 | 0.00190359 | atende |
| fp16nd | 64 | 1 | False | q | 0.0358159 | 0.00401468 | atende |
| bfp16tc16 | 64 | 1 | False | p | 0.0239381 | 0.00188796 | atende |
| bfp16tc16 | 64 | 1 | False | q | 0.0315072 | 0.00403893 | atende |
| i16q12sr | 64 | 1 | False | p | 1.52959 | 0.119091 | falha |
| i16q12sr | 64 | 1 | False | q | 1.90916 | 0.193879 | falha |
| bf16legacy | 64 | 1 | False | p | 181950 | 3264.02 | falha |
| bf16legacy | 64 | 1 | False | q | 119954 | 2768.02 | falha |
| fp32nd | 64 | 1 | False | p | 3.17063e-06 | 2.08497e-07 | atende |
| fp32nd | 64 | 1 | False | q | 4.17563e-06 | 4.19245e-07 | atende |
| bfp8tc16 | 64 | 1 | False | p | 20.004 | 1.99744 | falha |
| bfp8tc16 | 64 | 1 | False | q | 35.3281 | 2.02331 | falha |
| tc16 | 64 | 1 | False | p | 0.0238077 | 0.00186126 | atende |
| tc16 | 64 | 1 | False | q | 0.0315657 | 0.0042703 | atende |
| fp16ndsr | 64 | 1 | False | p | 0.0331123 | 0.0031083 | atende |
| fp16ndsr | 64 | 1 | False | q | 0.0439766 | 0.00470227 | atende |
| emue5m2 | 64 | 1 | False | p | 61.5654 | 7.98034 | falha |
| emue5m2 | 64 | 1 | False | q | 81.9379 | 20.0099 | falha |
| tcbf16x9 | 64 | 1 | False | p | 4.63007e-06 | 2.60692e-07 | atende |
| tcbf16x9 | 64 | 1 | False | q | 5.26444e-06 | 4.22008e-07 | atende |
| bf16 | 64 | 1 | False | p | 0.660995 | 0.182882 | falha |
| bf16 | 64 | 1 | False | q | 0.706981 | 0.32631 | falha |
| i16q12 | 64 | 1 | False | p | 1.79452 | 0.0634179 | falha |
| i16q12 | 64 | 1 | False | q | 1.74998 | 0.123313 | falha |

Critério: HotSpot3D ≤ 0,001 K; Fletcher erro máximo / máximo absoluto FP64 ≤ 0,1, avaliado separadamente em p e q.
Tempos de validação com diagnóstico e amostras não são usados para desempenho.
Pilotos locais não substituem a campanha com controles de hardware e replicações da proposta.
