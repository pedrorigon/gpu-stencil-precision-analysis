# Implementação de precisão — fletcher

Campanha: `precision-v2-sr-ensemble-20261109`. Fase: `validate`.
Os erros comparam os estados gravados com a referência computacional FP64 da mesma campanha.

| Estratégia | Malha | Réplica | Graph | Campo | L2 relativo | Erro máximo | Critério |
|---|---:|---:|---|---|---:|---:|---|
| i16q12sr | 64 | 1 | False | p | 1.52959 | 0.119091 | falha |
| i16q12sr | 64 | 1 | False | q | 1.90916 | 0.193879 | falha |
| fp16ndsr | 64 | 1 | False | p | 0.0331123 | 0.0031083 | atende |
| fp16ndsr | 64 | 1 | False | q | 0.0439766 | 0.00470227 | atende |
| i16q12sr | 64 | 2 | False | p | 1.53095 | 0.0936928 | falha |
| i16q12sr | 64 | 2 | False | q | 1.92531 | 0.19091 | falha |
| fp16ndsr | 64 | 2 | False | p | 0.0329546 | 0.00237799 | atende |
| fp16ndsr | 64 | 2 | False | q | 0.0437442 | 0.00475263 | atende |
| fp16ndsr | 64 | 3 | False | p | 0.0329651 | 0.0019751 | atende |
| fp16ndsr | 64 | 3 | False | q | 0.0440331 | 0.00455621 | atende |
| i16q12sr | 64 | 3 | False | p | 1.54829 | 0.0902511 | falha |
| i16q12sr | 64 | 3 | False | q | 1.9146 | 0.178759 | falha |
| fp16ndsr | 64 | 4 | False | p | 0.0333895 | 0.00200999 | atende |
| fp16ndsr | 64 | 4 | False | q | 0.0443233 | 0.00441903 | atende |
| i16q12sr | 64 | 4 | False | p | 1.51323 | 0.0917623 | falha |
| i16q12sr | 64 | 4 | False | q | 1.92633 | 0.186793 | falha |
| i16q12sr | 64 | 5 | False | p | 1.51919 | 0.0923225 | falha |
| i16q12sr | 64 | 5 | False | q | 1.92356 | 0.186076 | falha |
| fp16ndsr | 64 | 5 | False | p | 0.0330771 | 0.00216103 | atende |
| fp16ndsr | 64 | 5 | False | q | 0.0432169 | 0.00447167 | atende |
| fp16ndsr | 64 | 6 | False | p | 0.0329551 | 0.0023655 | atende |
| fp16ndsr | 64 | 6 | False | q | 0.0430737 | 0.00387018 | atende |
| i16q12sr | 64 | 6 | False | p | 1.52006 | 0.0795195 | falha |
| i16q12sr | 64 | 6 | False | q | 1.93093 | 0.208969 | falha |
| fp16ndsr | 64 | 7 | False | p | 0.0329554 | 0.00208174 | atende |
| fp16ndsr | 64 | 7 | False | q | 0.0439486 | 0.00381261 | atende |
| i16q12sr | 64 | 7 | False | p | 1.56511 | 0.110249 | falha |
| i16q12sr | 64 | 7 | False | q | 1.91855 | 0.170823 | falha |
| i16q12sr | 64 | 8 | False | p | 1.51834 | 0.0775965 | falha |
| i16q12sr | 64 | 8 | False | q | 1.90769 | 0.208591 | falha |
| fp16ndsr | 64 | 8 | False | p | 0.0330092 | 0.00244228 | atende |
| fp16ndsr | 64 | 8 | False | q | 0.0435123 | 0.00431355 | atende |
| i16q12sr | 64 | 9 | False | p | 1.52672 | 0.120808 | falha |
| i16q12sr | 64 | 9 | False | q | 1.93448 | 0.180324 | falha |
| fp16ndsr | 64 | 9 | False | p | 0.0335843 | 0.00307428 | atende |
| fp16ndsr | 64 | 9 | False | q | 0.0433285 | 0.00561521 | falha |
| fp16ndsr | 64 | 10 | False | p | 0.0333056 | 0.00261017 | atende |
| fp16ndsr | 64 | 10 | False | q | 0.0436131 | 0.00469665 | atende |
| i16q12sr | 64 | 10 | False | p | 1.51649 | 0.0909339 | falha |
| i16q12sr | 64 | 10 | False | q | 1.92088 | 0.188389 | falha |
| i16q12sr | 64 | 11 | False | p | 1.53785 | 0.103522 | falha |
| i16q12sr | 64 | 11 | False | q | 1.90596 | 0.157929 | falha |
| fp16ndsr | 64 | 11 | False | p | 0.0329801 | 0.00249557 | atende |
| fp16ndsr | 64 | 11 | False | q | 0.0441447 | 0.00463195 | atende |
| i16q12sr | 64 | 12 | False | p | 1.51567 | 0.0983204 | falha |
| i16q12sr | 64 | 12 | False | q | 1.90278 | 0.173045 | falha |
| fp16ndsr | 64 | 12 | False | p | 0.0329905 | 0.00242226 | atende |
| fp16ndsr | 64 | 12 | False | q | 0.0444385 | 0.00422247 | atende |
| fp16ndsr | 64 | 13 | False | p | 0.0333536 | 0.00218688 | atende |
| fp16ndsr | 64 | 13 | False | q | 0.0441411 | 0.00628822 | falha |
| i16q12sr | 64 | 13 | False | p | 1.54817 | 0.0834698 | falha |
| i16q12sr | 64 | 13 | False | q | 1.92794 | 0.200953 | falha |
| i16q12sr | 64 | 14 | False | p | 1.53631 | 0.0859399 | falha |
| i16q12sr | 64 | 14 | False | q | 1.8865 | 0.168006 | falha |
| fp16ndsr | 64 | 14 | False | p | 0.0337503 | 0.00208779 | atende |
| fp16ndsr | 64 | 14 | False | q | 0.044307 | 0.00433246 | atende |
| fp16ndsr | 64 | 15 | False | p | 0.0335972 | 0.00200516 | atende |
| fp16ndsr | 64 | 15 | False | q | 0.0442366 | 0.00461362 | atende |
| i16q12sr | 64 | 15 | False | p | 1.54105 | 0.0952207 | falha |
| i16q12sr | 64 | 15 | False | q | 1.92932 | 0.176245 | falha |
| i16q12sr | 64 | 16 | False | p | 1.5199 | 0.0869878 | falha |
| i16q12sr | 64 | 16 | False | q | 1.92833 | 0.173292 | falha |
| fp16ndsr | 64 | 16 | False | p | 0.033266 | 0.00233303 | atende |
| fp16ndsr | 64 | 16 | False | q | 0.0446259 | 0.00618273 | falha |
| fp16ndsr | 64 | 17 | False | p | 0.0335986 | 0.00244947 | atende |
| fp16ndsr | 64 | 17 | False | q | 0.0438958 | 0.00441763 | atende |
| i16q12sr | 64 | 17 | False | p | 1.55306 | 0.0897562 | falha |
| i16q12sr | 64 | 17 | False | q | 1.9062 | 0.191412 | falha |
| fp16ndsr | 64 | 18 | False | p | 0.033779 | 0.00237098 | atende |
| fp16ndsr | 64 | 18 | False | q | 0.0441105 | 0.00424263 | atende |
| i16q12sr | 64 | 18 | False | p | 1.55323 | 0.090589 | falha |
| i16q12sr | 64 | 18 | False | q | 1.90842 | 0.184309 | falha |
| i16q12sr | 64 | 19 | False | p | 1.53052 | 0.0898494 | falha |
| i16q12sr | 64 | 19 | False | q | 1.92428 | 0.218101 | falha |
| fp16ndsr | 64 | 19 | False | p | 0.0329383 | 0.00256892 | atende |
| fp16ndsr | 64 | 19 | False | q | 0.043846 | 0.00532733 | falha |
| fp16ndsr | 64 | 20 | False | p | 0.0335649 | 0.00285806 | atende |
| fp16ndsr | 64 | 20 | False | q | 0.0439243 | 0.00488237 | falha |
| i16q12sr | 64 | 20 | False | p | 1.53163 | 0.0977506 | falha |
| i16q12sr | 64 | 20 | False | q | 1.93277 | 0.200192 | falha |

Critério: HotSpot3D ≤ 0,001 K; Fletcher erro máximo / máximo absoluto FP64 ≤ 0,1, avaliado separadamente em p e q.
Tempos de validação com diagnóstico e amostras não são usados para desempenho.
Pilotos locais não substituem a campanha com controles de hardware e replicações da proposta.
