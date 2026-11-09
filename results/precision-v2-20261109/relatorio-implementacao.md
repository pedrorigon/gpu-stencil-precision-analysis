# Implementação e validação das estratégias de precisão — 09/11/2026

A implementação corrige as divergências demonstradas na investigação, distingue armazenamento de computação e acrescenta caminhos computacionais próprios nos dois benchmarks. Os testes e dados abaixo são da RTX 3070 local (SM86). FP8 MMA foi compilado para SM89 e identificado no PTX, mas não foi executado nesta GPU.

O controle FP32 do HotSpot conserva a igualdade bit a bit com o Rodinia; o controle FP32 do Fletcher conserva a igualdade com o original preservado. O operador BF16 corrigido elimina a explosão numérica, mas BF16 ainda não atende à tolerância em todos os casos. Uma estratégia que termina a execução não é automaticamente uma solução aceitável.

## O que foi implementado

- Correções de SR para probabilidades pequenas e subnormais, diferença Q32d em int64, faixa invariante FP8 no HotSpot, domínio explícito de Oz64 e operador BF16 consistente no Fletcher.
- Contrato numérico versão 2 com armazenamento, operandos, produto, acumulação, modelo, conversões, kernel, backend e requisito de hardware; sementes de entrada, arredondamento e absorvedor separadas.
- Computação FP16/BF16 adimensionalizada e SIMD, ponto fixo inteiro com produto largo, emulação lógica com arredondamento por operação e compensação temporal em FP16.
- Kernels Tensor Core próprios: FP16/BF16 e FP8, decomposição BF16 para aproximar FP32, produtos INT8 com fatias e CRT, além do controle DP4A. Os caminhos convencionais continuam separados.
- Escalas por bloco no estado do Fletcher, fusão de 2/4 passos no HotSpot, CUDA Graphs, exportação de q, diagnóstico antes da conversão do estado e coleta/análise reproduzíveis.

Arquitetura, princípios, limites, IDs e comandos: [documentação da implementação](../../docs/08-implementacao-precisao-v2.md). Decisão e autorização: [DEC-034](../../docs/06-decisoes-e-pendencias.md).

## Fletcher: corrigir o operador elimina a explosão

Caso completo: interior 248³, absorvedor de 16 células por face, 500 passos, dt = 0,001 s e espaçamento 12,5. Referência FP64 própria da campanha; erro avaliado no estado completo, separadamente em p e q.

| Estratégia | L2 relativo p | L2 relativo q | Erro máximo relativo p | Erro máximo relativo q | Critério em p e q |
|---|---:|---:|---:|---:|---|
| bf16legacy | 1.654e+05 | 1.333e+05 | 3.6163e+05 | 1.3249e+05 | falha |
| bf16 | 0.088676 | 0.12875 | 0.27694 | 0.23268 | falha |
| fp16nd | 0.010991 | 0.016368 | 0.036915 | 0.030393 | atende |
| tc16 | 0.008066 | 0.01275 | 0.032416 | 0.026028 | atende |
| bfp16tc16 | 0.0080941 | 0.013107 | 0.03801 | 0.027939 | atende |

O critério é erro máximo / máximo absoluto FP64 ≤ 0,1; o L2 é diagnóstico adicional. O BF16 legado tem soma dos pesos da segunda derivada positiva, +0,006195068359375. A forma por diferenças anula exatamente campos constantes. A ablação conserva fonte, modelo, armazenamento e condições do caso, expondo o efeito do operador. O ganho de estabilidade não elimina a quantização BF16 restante.

Comparações com a mesma escala de cores: referência, candidato e diferença absoluta. A diferença usa escala logarítmica; magenta indica não finitos.

**bf16legacy — campo p e erro:**

![bf16legacy, referência e erro](fletcher-248/00004_bf16legacy_248_r1_g0_p.gif)

[Comparação correspondente do campo q](fletcher-248/00004_bf16legacy_248_r1_g0_q.gif).

**bf16 — campo p e erro:**

![bf16, referência e erro](fletcher-248/00005_bf16_248_r1_g0_p.gif)

[Comparação correspondente do campo q](fletcher-248/00005_bf16_248_r1_g0_q.gif).

**fp16nd — campo p e erro:**

![fp16nd, referência e erro](fletcher-248/00002_fp16nd_248_r1_g0_p.gif)

[Comparação correspondente do campo q](fletcher-248/00002_fp16nd_248_r1_g0_q.gif).

**tc16 — campo p e erro:**

![tc16, referência e erro](fletcher-248/00001_tc16_248_r1_g0_p.gif)

[Comparação correspondente do campo q](fletcher-248/00001_tc16_248_r1_g0_q.gif).

## HotSpot3D: faixa correta e estagnação são problemas diferentes

Caso: 64³, 2.000 passos, entrada sintética de semente 1. Referência computacional FP64. O limite é erro máximo ≤ 0,001 K.

| Estratégia | Erro máximo (K) | L2 relativo | Critério |
|---|---:|---:|---|
| fp32 | 0.0014693 | 9.3623e-06 | falha |
| fp32d | 2.3325e-05 | 8.196e-08 | atende |
| fp32dt4 | 2.3325e-05 | 8.196e-08 | atende |
| fp16c | 7.2626 | 0.089099 | falha |
| fp16res | 0.072922 | 0.00036004 | falha |
| i32q24 | 0.0013615 | 3.7953e-06 | falha |
| tc16 | 7.2496 | 0.089045 | falha |
| tcbf16x9 | 4.7131e-05 | 2.0627e-07 | atende |
| tci8fp64 | 2.1032e-12 | 1.0993e-14 | atende |
| tci8crt | 2.1032e-12 | 1.0993e-14 | atende |
| fp8e4m3s | 257.76 | 3.0912 | falha |
| fp8e5m2s | 257.76 | 3.0918 | falha |
| bf16 | 239.76 | 2.9666 | falha |

A faixa invariante corrige o limite que antes excluía a temperatura final, mas o FP8 absoluto continua incapaz de acumular incrementos menores que seu espaçamento. Nesta coleta, os dois FP8 absolutos tiveram todas as 524.288.000 atualizações arredondadas de volta ao valor armazenado, sem saturação antes da conversão. Isso distingue estagnação por resolução de uma faixa mal calculada.

No BF16 absoluto, o arredondamento ocorre durante os produtos e somas. Um ensaio uniforme em 320 K e potência 0,5 confirmou o ponto fixo 320 K, com igualdade CPU/GPU: a sequência de acumuladores é 316, 316, 316, 316, 316, 318, 320, 320, 320. O contador de perda na conversão final não detecta perdas que já ocorreram nessas operações internas. [Traço independente](hotspot-bf16-uniform-trace.json) e [execução GPU](hotspot-bf16-fixedpoint-gpu/result.json).

A compensação temporal reduz a estagnação do FP16, mas o stencil continua quantizado; neste caso, o erro remanescente ainda excede a tolerância. Não foi substituído silenciosamente por um cálculo FP32.

**fp8e4m3s:**

![Temperatura e erro de fp8e4m3s](hotspot-validation/00008_fp8e4m3s_64_r1_g0_temperature.gif)

**fp16res:**

![Temperatura e erro de fp16res](hotspot-validation/00019_fp16res_64_r1_g0_temperature.gif)

## Alta precisão e Tensor Cores

Os caminhos INT8 de fatias e CRT reproduziram os estados p/q do caso 64³ de 500 passos com erro L2 da ordem de 10⁻¹⁴. Eles mantêm reconstrução e epílogo FP64 nativos: são caminhos híbridos, não implementações integrais de IEEE FP64 apenas em INT8. A preparação extrai significandos em inteiros, os produtos parciais são INT8×INT8→INT32 e a reconstrução usa inteiros largos.

A decomposição BF16 em três componentes usa nove MMAs no Fletcher. No HotSpot, os pesos −2, 0 e 1 são exatos e seis produtos de componentes são nulos: a especialização executa três MMAs. Foram verificadas 8.192 equivalências bit a bit e a igualdade do estado completo 64³/2.000 passos com o caminho genérico anterior. [Verificação do estado completo](hotspot-optimized-equivalence/equivalence.json).

Os ganhos publicados para GEMM não são transportados para esses stencils. O custo de preparação, empacotamento, leituras de halos, barreiras, reconstrução e epílogo faz parte dos caminhos avaliados. O backend é comprovado pela ISA emitida e pelos testes de matriz na GPU; desempenho exige a medição completa abaixo.

## Arredondamento estocástico

Vinte sementes independentes por variante, preservando a mesma entrada e o mesmo problema. Cada semente produziu um hash de estado diferente. Os testes separados confirmaram determinismo com a mesma semente e invariância ao aquecimento.

| Variante | Campo | L2 mínimo | L2 mediano | L2 máximo | Réplicas que atendem ao erro máximo |
|---|---|---:|---:|---:|---:|
| fp16ndsr | p | 0.032938 | 0.033189 | 0.033779 | 20/20 |
| fp16ndsr | q | 0.043074 | 0.043963 | 0.044626 | 15/20 |
| i16q12sr | p | 1.5132 | 1.5307 | 1.5651 | 0/20 |
| i16q12sr | q | 1.8865 | 1.9222 | 1.9345 | 0/20 |

SR não foi declarado superior ao arredondamento usual: há aumento de ruído e falhas de tolerância, sobretudo no Q12. As sementes são fatores explícitos, não tentativas escolhidas para exibir um resultado melhor.

## Desempenho medido

Desenhos em blocos completos por réplica, ordem aleatorizada por código, 20 réplicas por combinação. As campanhas de validação, com GIFs e contadores, não fornecem tempos de desempenho. Os ensaios abaixo são locais, sem travar clocks ou desligar o ambiente gráfico; a NVML foi registrada e a presença de outros processos foi sinalizada. São evidências deste piloto, não substituem uma campanha controlada no PCAD.

A região GPU inclui os novos trabalhos dentro dos kernels. O total instrumentado inclui alocações, transferências, execução, construção de graphs e liberação, mas segue a convenção do projeto de medir a preparação do problema à parte. A coluna preparação + total acrescenta `model_build_s`/`input_prep_s`. A duração integral do processo, também preservada, inclui contexto, aquecimento e exportação dos estados.

### Fletcher — 500 passos

| Estratégia | Interior | Graph | n | Mediana GPU (ms) | Intervalo bootstrap da mediana (ms) | Total instrumentado (ms) | Preparação + total (ms) | Concorrência detectada / desconhecida |
|---|---:|---|---:|---:|---|---:|---:|---:|
| bfp16tc16 | 64³ | False | 20 | 964.07 | 953.2–981.2 | 972.59 | 998.75 | 0 / 0 |
| bfp16tc16 | 64³ | True | 20 | 973.9 | 963–987.3 | 989.57 | 1016.9 | 0 / 0 |
| fp16nd | 64³ | False | 20 | 149.98 | 144.3–155.1 | 156.2 | 202.14 | 0 / 0 |
| fp16nd | 64³ | True | 20 | 146.12 | 143.2–148.7 | 155.91 | 196.94 | 0 / 0 |
| fp32 | 64³ | False | 20 | 158.36 | 156.6–165.3 | 167.04 | 192.55 | 0 / 0 |
| fp32 | 64³ | True | 20 | 160.44 | 155.9–163.3 | 176.18 | 200.46 | 0 / 0 |
| fp64 | 64³ | False | 20 | 1641.3 | 1624–1664 | 1654.5 | 1702.4 | 0 / 0 |
| fp64 | 64³ | True | 20 | 1641.9 | 1622–1755 | 1661.8 | 1712.2 | 0 / 0 |
| i32q24 | 64³ | False | 20 | 1033.3 | 977.1–1058 | 1042.3 | 1093.5 | 0 / 0 |
| i32q24 | 64³ | True | 20 | 989.59 | 973.8–1042 | 1001.7 | 1056 | 0 / 0 |
| tc16 | 64³ | False | 20 | 931.14 | 909.1–937.4 | 939.31 | 963.48 | 0 / 0 |
| tc16 | 64³ | True | 20 | 908.3 | 903.8–960.6 | 922.72 | 948.89 | 0 / 0 |
| bfp16tc16 | 128³ | False | 20 | 5759.4 | 5700–5816 | 5791.7 | 5926.1 | 0 / 0 |
| bfp16tc16 | 128³ | True | 20 | 5760.8 | 5682–6020 | 5798.8 | 5932.5 | 0 / 0 |
| fp16nd | 128³ | False | 20 | 547.47 | 541.2–555.1 | 572.49 | 787.61 | 0 / 0 |
| fp16nd | 128³ | True | 20 | 547.94 | 540.3–563.5 | 573.99 | 785.54 | 0 / 0 |
| fp32 | 128³ | False | 20 | 680.26 | 660.6–719.8 | 715.8 | 855.64 | 0 / 0 |
| fp32 | 128³ | True | 20 | 681.19 | 676–695 | 721.9 | 858.06 | 0 / 0 |
| fp64 | 128³ | False | 20 | 5865.9 | 5805–6003 | 5922.7 | 6192.6 | 0 / 0 |
| fp64 | 128³ | True | 20 | 6017.8 | 5810–6229 | 6080.9 | 6358.8 | 0 / 0 |
| i32q24 | 128³ | False | 20 | 3914.6 | 3873–4002 | 3949.7 | 4209.8 | 0 / 0 |
| i32q24 | 128³ | True | 20 | 3886.5 | 3866–3968 | 3928.5 | 4187.8 | 0 / 0 |
| tc16 | 128³ | False | 20 | 5371.7 | 5321–5520 | 5403.3 | 5538.7 | 0 / 0 |
| tc16 | 128³ | True | 20 | 5343.7 | 5260–5629 | 5380.1 | 5513 | 0 / 0 |

[Dados e erros de cada réplica](fletcher-benchmark/records.json), [tabela de tempos](fletcher-benchmark/timing_summary.csv). O bootstrap usa 5.000 reamostragens e semente fixa, sem exclusão automática de outliers. Não foi usado para declarar causalidade ou significância formal.

### Fletcher — custo dos caminhos de precisão superior, 100 passos

| Estratégia | Interior | Graph | n | Mediana GPU (ms) | Intervalo bootstrap da mediana (ms) | Total instrumentado (ms) | Preparação + total (ms) | Concorrência detectada / desconhecida |
|---|---:|---|---:|---:|---|---:|---:|---:|
| dp4afp64 | 32³ | True | 20 | 624.79 | 622.2–635.9 | 631.07 | 641.48 | 0 / 0 |
| fp32 | 32³ | True | 20 | 17.995 | 17.81–18.03 | 23.05 | 28.956 | 0 / 20 |
| fp64 | 32³ | True | 20 | 193.89 | 193.4–196.2 | 200.74 | 211.25 | 0 / 0 |
| tcbf16x9 | 32³ | True | 20 | 200.19 | 198.6–203.4 | 205.29 | 211.3 | 0 / 0 |
| tci8crt | 32³ | True | 20 | 3922.5 | 3907–3939 | 3928.8 | 3939.3 | 0 / 0 |
| tci8fp64 | 32³ | True | 20 | 584.54 | 582.1–595.4 | 590.69 | 601.3 | 0 / 0 |

[Dados e erros de cada réplica](fletcher-advanced-benchmark/records.json), [tabela de tempos](fletcher-advanced-benchmark/timing_summary.csv). O bootstrap usa 5.000 reamostragens e semente fixa, sem exclusão automática de outliers. Não foi usado para declarar causalidade ou significância formal.

### HotSpot3D — 2.000 passos

| Estratégia | Interior | Graph | n | Mediana GPU (ms) | Intervalo bootstrap da mediana (ms) | Total instrumentado (ms) | Preparação + total (ms) | Concorrência detectada / desconhecida |
|---|---:|---|---:|---:|---|---:|---:|---:|
| fp32 | 64³ | False | 20 | 24.058 | 23.38–24.82 | 24.753 | 27.828 | 0 / 0 |
| fp32 | 64³ | True | 20 | 23.264 | 22.36–23.97 | 32.267 | 35.591 | 0 / 0 |
| fp32d | 64³ | False | 20 | 38.445 | 37.57–39.04 | 39.102 | 42.291 | 0 / 0 |
| fp32d | 64³ | True | 20 | 37.379 | 36.6–38.46 | 47.052 | 50.139 | 0 / 0 |
| fp32dt2 | 64³ | False | 20 | 36.94 | 35.82–37.56 | 37.559 | 40.767 | 0 / 0 |
| fp32dt2 | 64³ | True | 20 | 36.37 | 35.38–36.62 | 40.949 | 44.017 | 0 / 0 |
| fp32dt4 | 64³ | False | 20 | 51.658 | 50.43–52.97 | 52.35 | 55.367 | 0 / 0 |
| fp32dt4 | 64³ | True | 20 | 51.884 | 50.1–52.8 | 54.572 | 57.803 | 0 / 0 |
| fp32t2 | 64³ | False | 20 | 35.308 | 34.69–36.34 | 36.042 | 39.169 | 0 / 0 |
| fp32t2 | 64³ | True | 20 | 34.669 | 34.28–36.68 | 39.969 | 43.451 | 0 / 0 |
| fp32t4 | 64³ | False | 20 | 49.755 | 48.83–50.42 | 50.451 | 53.659 | 0 / 0 |
| fp32t4 | 64³ | True | 20 | 47.343 | 47.16–49.41 | 49.798 | 53.144 | 0 / 0 |
| fp64 | 64³ | False | 20 | 96.875 | 95.03–99.11 | 97.93 | 102.2 | 0 / 0 |
| fp64 | 64³ | True | 20 | 96.29 | 93.94–96.81 | 105.48 | 109.75 | 0 / 0 |
| i32q24 | 64³ | False | 20 | 111.72 | 109.7–115.3 | 112.45 | 117.49 | 0 / 0 |
| i32q24 | 64³ | True | 20 | 109.26 | 108.3–112.8 | 118.46 | 123.47 | 0 / 0 |
| tc16 | 64³ | False | 20 | 36.058 | 35.58–36.23 | 36.503 | 43.736 | 0 / 0 |
| tc16 | 64³ | True | 20 | 35.39 | 34.43–36.48 | 43.898 | 51.216 | 0 / 0 |
| fp32 | 128³ | False | 20 | 144.55 | 142.3–146.7 | 147.16 | 162.72 | 0 / 0 |
| fp32 | 128³ | True | 20 | 142.91 | 139.9–145.5 | 154.71 | 169.8 | 0 / 0 |
| fp32d | 128³ | False | 20 | 179.94 | 177.2–185 | 182.49 | 197.55 | 0 / 0 |
| fp32d | 128³ | True | 20 | 175.95 | 173.8–180.5 | 187.92 | 203.33 | 0 / 0 |
| fp32dt2 | 128³ | False | 20 | 266.72 | 261.6–271.6 | 269.36 | 286.53 | 0 / 0 |
| fp32dt2 | 128³ | True | 20 | 268.67 | 262.5–271 | 274.95 | 289.83 | 0 / 0 |
| fp32dt4 | 128³ | False | 20 | 420.66 | 410.5–426.7 | 423.23 | 438.9 | 0 / 0 |
| fp32dt4 | 128³ | True | 20 | 419.35 | 407.3–431.4 | 423.53 | 438.42 | 0 / 0 |
| fp32t2 | 128³ | False | 20 | 260.01 | 255.7–266.5 | 262.91 | 277.37 | 0 / 0 |
| fp32t2 | 128³ | True | 20 | 261.89 | 254.9–264.7 | 268.31 | 283.28 | 0 / 0 |
| fp32t4 | 128³ | False | 20 | 393.35 | 385.9–400 | 396.33 | 411.54 | 0 / 0 |
| fp32t4 | 128³ | True | 20 | 398.1 | 386.1–406.9 | 403.09 | 418.03 | 0 / 0 |
| fp64 | 128³ | False | 20 | 369.49 | 366.6–375.2 | 373.99 | 402.03 | 0 / 0 |
| fp64 | 128³ | True | 20 | 375.01 | 367.2–381.8 | 388.19 | 416.33 | 0 / 0 |
| i32q24 | 128³ | False | 20 | 479.94 | 470.9–483 | 482.58 | 500.77 | 0 / 0 |
| i32q24 | 128³ | True | 20 | 477.83 | 469.1–481.5 | 488.96 | 506.8 | 0 / 0 |
| tc16 | 128³ | False | 20 | 243.91 | 238.2–246.2 | 245.5 | 260.17 | 0 / 0 |
| tc16 | 128³ | True | 20 | 239.9 | 235.9–241.8 | 250.42 | 264.7 | 0 / 0 |

[Dados e erros de cada réplica](hotspot-benchmark/records.json), [tabela de tempos](hotspot-benchmark/timing_summary.csv). O bootstrap usa 5.000 reamostragens e semente fixa, sem exclusão automática de outliers. Não foi usado para declarar causalidade ou significância formal.

### HotSpot3D — custo dos caminhos de precisão superior, 500 passos

| Estratégia | Interior | Graph | n | Mediana GPU (ms) | Intervalo bootstrap da mediana (ms) | Total instrumentado (ms) | Preparação + total (ms) | Concorrência detectada / desconhecida |
|---|---:|---|---:|---:|---|---:|---:|---:|
| dp4afp64 | 32³ | True | 20 | 24.082 | 23.83–24.93 | 26.793 | 28.214 | 0 / 0 |
| fp32d | 32³ | True | 20 | 5.1436 | 4.795–5.246 | 7.3222 | 8.6813 | 0 / 0 |
| fp64 | 32³ | True | 20 | 7.1204 | 6.692–7.178 | 9.2984 | 10.616 | 0 / 0 |
| tcbf16x9 | 32³ | True | 20 | 6.3144 | 6.153–6.508 | 8.5157 | 9.8826 | 0 / 0 |
| tci8crt | 32³ | True | 20 | 113.92 | 112.7–116.9 | 116.33 | 117.6 | 0 / 0 |
| tci8fp64 | 32³ | True | 20 | 23.442 | 23.14–24.15 | 25.729 | 27.034 | 0 / 0 |

[Dados e erros de cada réplica](hotspot-advanced-benchmark/records.json), [tabela de tempos](hotspot-advanced-benchmark/timing_summary.csv). O bootstrap usa 5.000 reamostragens e semente fixa, sem exclusão automática de outliers. Não foi usado para declarar causalidade ou significância formal.

### Interpretação das medições

As 1.440 execuções de desempenho terminaram sem falha. Não houve concorrência de computação detectada nas amostras disponíveis. Em 20 execuções curtas FP32 do Fletcher 32³, a NVML não amostrou a região medida: a concorrência foi marcada desconhecida e as linhas foram preservadas. O coletor também verificou a ausência de outro processo antes de cada execução; isso não substitui uma amostra dentro da região. Nenhuma dessas linhas foi removida das tabelas.

No Fletcher 128³ sem graph, FP16 adimensionalizado teve mediana GPU de 547.47 ms, contra 680.26 ms do FP32: razão de medianas 1.243×. Incluindo preparação e total instrumentado, a razão cai para 1.086×. Ambos atendem ao critério em p e q; FP16 tem erro maior. Tensor FP16 também atende, mas seu tempo GPU é 7.90× o do FP32. Assim, a implementação tensorial atual não é a escolha de desempenho desse caso.

No HotSpot 128³ sem graph, a forma FP32 delta atende a 0,001 K e teve 179.94 ms de GPU, contra 369.49 ms do FP64. A razão é 2.053× na GPU e 2.035× em preparação + total. FP32 absoluto é mais rápido, mas falha na tolerância; Tensor FP16 também falha. As fusões delta de dois e quatro passos preservam o estado do controle, porém custam respectivamente 1.48× e 2.34× seu tempo GPU. A implementação foi mantida como alternativa experimental, sem anunciá-la como aceleração.

No HotSpot 32³/500 passos com graph, a decomposição BF16 especializada teve 6.314 ms, contra 7.120 ms do FP64 e 5.144 ms do FP32 delta. É um compromisso observado entre erro e custo, não uma substituição universal. Os caminhos INT8/CRT recuperam alta acurácia, mas foram mais lentos que FP64 nos casos avançados dos dois benchmarks. O custo extra não pode ser ignorado ao discutir emulação de precisão.

Essas razões são descritivas deste piloto. Não houve contadores de profiler para atribuir os custos a banda, ocupação ou conflitos de bancos. As estruturas implementadas têm preparação, halos, trabalho redundante e reconstrução; localizar o gargalo de hardware continua exigindo perfilamento autorizado e hardware de destino.

![Tempo e fidelidade em 128³](tempo-fidelidade-128.png)

O gráfico seleciona a menor mediana GPU observada entre graph ligado/desligado para cada estratégia; as opções completas estão nas tabelas. A linha vertical indica somente o tempo FP64: erro zero não foi substituído por um piso artificial no eixo logarítmico. No Fletcher, a ordenada considera o pior erro de p e q. Círculos atendem e cruzes falham. As barras são intervalos bootstrap descritivos da mediana.

![Comparação de CUDA Graphs](cuda-graphs-128.png)

Foram conferidos 600 pares de estados completos com e sem graph, todos idênticos. No Fletcher o benchmark grava p; q é conferido nos testes funcionais de graph. Os ensaios adicionais 128³ e 32³ gravam p/q, e seus binários e hashes de p coincidem com todas as réplicas correspondentes de benchmark. [Evidência reproduzível](cross-campaign-evidence.json). Menor região GPU com graph não garante menor total, pois a construção tem custo.

## Cobertura numérica das variantes executadas

As tabelas seguintes preservam também falhas de acurácia. São os casos de validação 64³: 500 passos no Fletcher e 2.000 no HotSpot. SR de uma semente não substitui o ensemble anterior. Contratos completos, inclusive operandos, produtos, acumulação e backend: [CSV de auditoria](strategy_contracts.csv).

### Fletcher

| Variante | Erro máximo relativo p | Erro máximo relativo q | Critério p/q |
|---|---:|---:|---|
| bf16 | 3.4345 | 6.6876 | falha |
| bf16legacy | 61298 | 56730 | falha |
| bfp16tc16 | 0.035455 | 0.082777 | atende |
| bfp8tc16 | 37.511 | 41.467 | falha |
| dp4afp64 | 1.694e-14 | 3.182e-14 | atende |
| emue4m3 | 37.808 | 82.104 | falha |
| emue5m2 | 149.87 | 410.1 | falha |
| emufp4 | 37.183 | 40.65 | falha |
| emufp6 | 37.341 | 40.785 | falha |
| fp16nd | 0.035749 | 0.08228 | atende |
| fp16ndsr | 0.058373 | 0.096372 | atende |
| fp32nd | 3.9155e-06 | 8.5923e-06 | atende |
| i16q12 | 1.191 | 2.5273 | falha |
| i16q12sr | 2.2365 | 3.9735 | falha |
| i32q24 | 0.0066233 | 0.0094667 | atende |
| tc16 | 0.034954 | 0.087519 | atende |
| tc32control | 5.4461e-06 | 1.0671e-05 | atende |
| tcbf16 | 2.5248 | 4.4559 | falha |
| tcbf16x9 | 4.8957e-06 | 8.6489e-06 | atende |
| tci8crt | 1.694e-14 | 3.182e-14 | atende |
| tci8fp64 | 1.694e-14 | 3.182e-14 | atende |

### HotSpot3D

| Variante | Erro máximo (K) | L2 relativo | Critério |
|---|---:|---:|---|
| bf16 | 239.76 | 2.9666 | falha |
| bf16c | 58.54 | 0.71759 | falha |
| dp4afp64 | 2.1032e-12 | 1.0993e-14 | atende |
| emue4m3 | 257.76 | 3.0912 | falha |
| emue5m2 | 257.76 | 3.0918 | falha |
| emufp4 | 257.76 | 3.1519 | falha |
| emufp6 | 257.76 | 3.0918 | falha |
| fp16c | 7.2626 | 0.089099 | falha |
| fp16res | 0.072922 | 0.00036004 | falha |
| fp32 | 0.0014693 | 9.3623e-06 | falha |
| fp32d | 2.3325e-05 | 8.196e-08 | atende |
| fp32dt2 | 2.3325e-05 | 8.196e-08 | atende |
| fp32dt4 | 2.3325e-05 | 8.196e-08 | atende |
| fp32t2 | 0.0014693 | 9.3623e-06 | falha |
| fp32t4 | 0.0014693 | 9.3623e-06 | falha |
| fp8e4m3s | 257.76 | 3.0912 | falha |
| fp8e5m2s | 257.76 | 3.0918 | falha |
| i16q12 | 1.7774 | 0.021813 | falha |
| i16q12sr | 0.079176 | 0.00016594 | falha |
| i32q24 | 0.0013615 | 3.7953e-06 | falha |
| oz64 | 2.6006e-12 | 1.6764e-14 | atende |
| tc16 | 7.2496 | 0.089045 | falha |
| tcbf16 | 58.364 | 0.71706 | falha |
| tcbf16x9 | 4.7131e-05 | 2.0627e-07 | atende |
| tci8crt | 2.1032e-12 | 1.0993e-14 | atende |
| tci8fp64 | 2.1032e-12 | 1.0993e-14 | atende |

## Testes e limites de validação

- Oráculo independente de conversões: 649.208 verificações; ponto fixo: 804.810 verificações.
- MMA nativa em FP16/BF16/INT8: 384 verificações; reconstrução e quantização inteira: 5.504 verificações; especialização HotSpot: 8.192 comparações bit a bit.
- As novas estratégias passaram em 68 verificações com Compute Sanitizer (memcheck, initcheck, racecheck e synccheck), incluindo tiles parciais e contornos. A suíte também cobre os caminhos antigos.
- Regressões contra os originais, física/contornos, cópia do último buffer, determinismo, aquecimento, sementes, igualdade de graphs e emissão de instruções MMA foram executadas. A regressão do controle FP32 detectada durante o desenvolvimento foi corrigida por especialização compilada do diagnóstico; as 50 verificações correspondentes passaram.
- A execução local não valida FP8 MMA em SM89, FP4/FP6 nativos em Blackwell, portabilidade no PCAD ou speedup em RTX 4090/H100. Não há alegação de medições de contadores DRAM ou Tensor Core de um profiler nesta estação.

## Reprodutibilidade e entrega

Os dados originais e as campanhas anteriores foram preservados. Os novos desenhos, ordens, sementes, comandos, falhas, resultados, fontes, binários e hashes ficam nos diretórios `data/raw/precision-v2-*`. As campanhas de desempenho usam cópias congeladas dos executáveis; seus fontes estão em `sources.tar.gz`. Os fontes das quatro coletas iniciais foram preservados em [provenance](provenance/), reconstruídos e conferidos byte a byte contra os 127 hashes originais por campanha. Os manifestos e dados brutos dessas coletas não foram alterados.

A análise verifica o manifesto bruto antes de calcular métricas e preserva cópias dos seus próprios fontes, versões de numpy/matplotlib/Pillow, sementes de bootstrap e manifestos dos derivados. GIFs de p e q usam referência da mesma campanha e os mesmos eixos/escalas. Nenhum ganho foi inferido somente da quantidade de bits.

Documentação: [implementação](../../docs/08-implementacao-precisao-v2.md). Investigação e fontes primárias: [relatório técnico anterior](../../report/investigacao-precisao-2026-11-09/relatorio.md).

Suíte final conjunta: **23/23 testes passaram**, sem falhas. [Log completo](tests/test-final-all.log). Os logs anteriores, inclusive a regressão detectada e sua correção, foram preservados em `results/tmp/precision-implementation/`.

## Revisão anterior à integração

A revisão corrigiu os campos de produto e quantização do controle escalar `tc32control`: são operações FP32, sem MMA. Os kernels numéricos não mudaram; os registros originais das campanhas continuam preservados com os metadados que emitiram na coleta. A nova asserção verifica explicitamente esse contrato.

Uma cópia limpa dos commits, sem alterações pendentes das outras frentes, compilou todos os alvos SM86 e passou em **23/23 testes**. A verificação integrada agora contém 149 asserções. [Log da revisão](tests/merge-review-test.log), [recibo e identificação do código](tests/merge-review-summary.json).

O pacote publicado preserva os bytes dos dados e fontes arquivados; `PUBLISHED.sha256` verifica o subconjunto versionado. Estados binários, executáveis e campanhas brutas permanecem no ambiente de coleta, conforme o README da publicação.
