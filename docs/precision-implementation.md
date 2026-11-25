# Implementação das estratégias de precisão

Esta implementação foi autorizada pelo usuário em 09/11/2026, depois da investigação DEC-032. A DEC-034 registra o fechamento e as evidências. Os dados antigos permanecem associados aos binários e contratos que os produziram. Resultados com `numerical_contract.version = 2` não substituem retroativamente as medições da Etapa 2.

## Contrato e critérios de aceitação

**[OFICIAL / ETAPA 1]** O objetivo continua sendo medir o compromisso entre desempenho, recursos e fidelidade numérica em Fletcher e HotSpot3D. FP64 é referência computacional. Os critérios e a metodologia permanecem em `docs/01` a `docs/05`.

**[IMPLEMENTADO]** Cada resultado descreve armazenamento, operandos, produto, acumulação, modelo, preparação do modelo, arredondamento, backend, kernel e arquitetura mínima no objeto `config.numerical_contract`. Uma representação de poucos bits calculada em FP32 continua identificada como redução apenas de armazenamento. Emulação lógica sobre FP32 e produtos em Tensor Cores são identificados separadamente. Reconstrução nativa em FP64 não é chamada de emulação integral de FP64.

O pré-registro adota a DEC-046. HotSpot3D usa erro absoluto máximo ≤ 0,001 K. Fletcher usa erro relativo ao máximo corrente do plano ≤ 0,1 no domínio físico, nos campos `p` e `q`. κ, L2, RMSE, cosseno, não finitos e evolução temporal complementam a avaliação. [Plano de análise](09-plano-de-analise.md)

## Correções das estratégias existentes

| Problema investigado | Implementação | Verificação independente |
|---|---|---|
| SR descartava probabilidades pequenas quando o deslocamento excedia 31 bits | A probabilidade é representada na grade de 32 bits; entradas subnormais FP32 também são tratadas | Oráculo de níveis em `precision_contract_check.cpp` e casos na GPU em `minifloat_check.cu` |
| Q32d subtraía códigos uint32 em int32 | A diferença é formada em int64 e então convertida para o cálculo FP32 declarado | Extremos de sinal e faixa no teste GPU |
| HotSpot FP8 absoluto usava somente a faixa inicial | Escala calculada pela região invariante da atualização monótona | Estado FP64, faixa prevista e contadores antes da conversão; não promete eliminar estagnação por ULP |
| Oz64 aceitava entradas fora de seu domínio | Recusa temperaturas negativas ou ≥ 1024, potência escalada fora da faixa e pesos negativos | Casos de rejeição e regressão CPU/GPU |
| Fletcher BF16 não anulava constantes | `bf16` usa a segunda derivada por diferenças relativas ao centro | `bf16legacy` preserva o operador anterior; `bf16diff` é um identificador explícito da variante corrigida |
| Sementes dos dados e do SR não eram separadas | `--rounding-seed` independente da entrada; Fletcher também registra `--boundary-seed` | Determinismo, sementes distintas e aquecimento sem alteração do estado |

O operador corrigido é `Σ Kj[(u+j − u0) + (u−j − u0)]`. Em aritmética real, equivale ao stencil anterior; em BF16, elimina a soma residual positiva dos coeficientes. Não transforma BF16 em uma solução automaticamente aceitável. A mudança de trajetória é intencional e versionada.

Os formatos grosseiros continuam disponíveis como experimentos. Pinning, apagamento de ondas, saturação e ruído não são “corrigidos” por substituição silenciosa por FP32. A investigação da campanha histórica completa está em `report/investigacao-precisao-2026-11-09/relatorio.md`.

## Caminhos convencionais novos

| Família | IDs | Computação efetiva | Armazenamento / limites |
|---|---|---|---|
| Controle por diferenças | `fp32diff`, `fp64diff`, `bf16diff` | Operador consistente na precisão declarada | Nativo; permite ablação da ordem de operações |
| Adimensionalização | `fp32nd`, `fp16nd`, `bf16nd` | Modelo `v²(dt/href)²`; derivadas multiplicadas por `href²`; stencil/RHS na precisão declarada | Evita overflow dimensional de `v²` em FP16 e underflow de `1/h²`; `href = min(dx,dy,dz)` |
| SIMD | `fp16nd`, `bf16nd` | Operações independentes de `p/q` com `half2`/`bfloat162`; acoplamento escalar | Dois valores de 16 bits por célula; não usa Tensor Cores |
| SR temporal misto | `fp16ndsr` | Stencil e RHS FP16; soma temporal FP32; escrita FP16 com SR | Ampliação restrita e explícita. Sem ela, SR depois de um resultado já FP16 seria identidade |
| Ponto fixo inteiro | `i16q12`, `i32q24`, `i16q12sr` | Somas/subtrações inteiras; produtos int64; RN-even e saturação explícita para Q24 | Campo Q12 em 16 bits ou Q24 em 32; cálculo Q24 em 32 bits. Q12 ∈ [−8,8), Q24 ∈ [−128,128) |
| Emulação lógica | `emue4m3`, `emue5m2`, `emufp6`, `emufp4` | Cada operador decodifica, calcula e arredonda ao formato lógico | Contêiner de um byte; instruções físicas FP32. Sem promessa de aceleração |
| Resíduo temporal HotSpot | `fp16res` | Stencil FP16; reconstrução temporal FP32 com resíduo em FP16 | Duas componentes FP16. Evita perder sistematicamente incrementos na soma temporal, sem aumentar a precisão do stencil |

As variantes HotSpot `fp16c` e `bf16c` usam estado centrado e aritmética escalar nativa de 16 bits. Diferem das variantes `fp16d/bf16d`, cujo cálculo é FP32. O ponto fixo computacional também difere de `q16d/q32d`: estas continuam sendo codecs de armazenamento com atualização FP32.

## Kernels Tensor Core

### Fletcher

`kernel_propagate_tensor` usa um tile espacial 8×8×8 com halo 4. Um produto bandado `m16n8k16` calcula 16 linhas independentes e oito posições de saída por warp. As segundas derivadas e as primeiras derivadas que compõem `xy/xz/yz` são calculadas em memória compartilhada. O modelo TTI por ponto, o acoplamento, a fonte e o avanço leapfrog são preservados. Não existe matriz im2col global nem conjunto de seis volumes intermediários na DRAM.

Para limitar quantização e inconsistência, os operandos são centrados por linha e normalizados por potências de dois. A soma dos pesos arredondados e o momento principal são corrigidos explicitamente. Essa variante numérica é comparada a `tc32control`, que usa a mesma organização e aritmética FP32. O kernel escalar anterior continua sendo usado pelas políticas convencionais.

`tc16` e `tcbf16` usam MMA FP16/BF16 com acumulação FP32. `tce4m3/tce5m2` usam MMA FP8 e exigem SM89 ou superior. Os operandos de poucas precisões não tornam a parte temporal e o modelo automaticamente de baixa precisão: o contrato registra o epílogo FP32.

### HotSpot3D

`hotspot_tensor_kernel` usa tile 8×8×8 com halo 1 e três produtos bandados, um por direção. A atualização permanece na forma de incremento, com fonte de calor e ambiente no epílogo FP32. Os contornos de Neumann são tratados pelo clamp das coordenadas globais, inclusive em tiles parciais.

### Precisão superior por operações menores

`tcbf16x9` decompõe cada operando FP32 em três componentes BF16 e executa nove MMAs. A soma das contribuições usa compensação FP32. É uma implementação em software sobre MMA BF16, distinta do modo BF16x9 específico de bibliotecas/hardware Blackwell. Não garante equivalência IEEE FP32 em todo domínio, sobretudo com cancelamento e extremos de expoente; o erro do stencil completo precisa ser medido.

No HotSpot, os pesos direcionais −2, 0 e 1 são exatamente representáveis em BF16. A especialização elimina os seis produtos de componentes que são identicamente zero e executa somente três MMAs por direção, mantendo a ordem das contribuições não nulas. O identificador indica a família de decomposição; o contrato registra explicitamente as três MMAs efetivas. No Fletcher, os pesos gerais continuam exigindo nove produtos.

`tci8fp64` decompõe o significando binário em oito fatias balanceadas de radix 128. Os coeficientes racionais do Fletcher são representados exatamente em duas componentes INT8: segunda derivada `[-14350,8064,−1008,128,−9]/5040` e primeira derivada `[672,−168,32,−3]/840`, com simetrias e sinais apropriados. Os produtos parciais são INT8×INT8→INT32, acumulados exatamente em inteiros de 128 bits. A preparação usa os bits do significando; a reconstrução final e o epílogo TTI são FP64 nativos.

`tci8crt` calcula resíduos balanceados por primos menores que 128, executa MMA INT8 e reconstrói o inteiro com Garner/CRT em 128 bits. São usados 11 primos no Fletcher e nove no HotSpot, com produto suficiente para a soma limitada dos coeficientes. A quantização normalizada é Q56. Os valores negativos são reconstruídos pelo representante centrado. `dp4afp64` usa a mesma decomposição com DP4A em CUDA Cores e serve como comparação arquitetural.

**Limite explícito:** esses três caminhos de alta precisão são híbridos. Preservam o estado FP64 e deslocam os produtos do stencil para unidades inteiras; não removem todas as operações FP64. Oz64 e DW32 permanecem como emulações convencionais anteriores, com seus domínios próprios. Ganho de GEMM publicado não constitui evidência de ganho desses stencils.

## Escalas por bloco e fluxo temporal

No Fletcher, `bfp16tc16`, `bfp8tc16` e `bfp8tce4m3` guardam o estado em FP16 ou FP8 e duas escalas FP32 por bloco 8³, uma para `p` e outra para `q`. Existem escalas separadas para os dois níveis temporais. A injeção da fonte reescala seu bloco, o kernel escreve a nova escala e os exports decodificam o campo. Não há estado FP32 persistente escondido. Metadados de escala entram na contagem de memória. `bfp8tc16` permite avaliar armazenamento FP8 com produtos Tensor FP16 em SM80+, separadamente do caminho com produtos FP8 nativos de SM89+.

No HotSpot, `fp32t2/fp32t4` e `fp32dt2/fp32dt4` fundem dois ou quatro passos em um tile. Cada subpasso conserva a aritmética FP32 do controle absoluto ou delta correspondente. O halo encolhe a cada subpasso; os contornos globais são reaplicados, e checkpoints interrompem o lote exatamente no passo solicitado. Os últimos passos incompletos são tratados explicitamente. A contagem de atualizações físicas exclui os halos redundantes, que continuam sendo custo real do kernel.

`--cuda-graph` captura a sequência exata de lançamentos de ambas as aplicações, incluindo a fonte do Fletcher e as sementes do SR. A construção/instanciação é medida separadamente e incluída em `time_total_s`; `time_total_excluding_graph_setup_s` permite avaliar o custo posterior à preparação. Checkpoints dentro da captura são recusados. O benchmark convencional do Fletcher enfileira fonte e propagação no mesmo stream e sincroniza no evento final; o modo de validação conserva as sincronizações necessárias.

## Próximos testes

As estratégias da varredura são candidatas ao desenho. A seleção e o critério de adequação estão no [plano científico](11-plano-execucao-pesquisa.md). O [catálogo](10-catalogo-de-estrategias.md) contém a identidade e as versões. O [contrato de artefatos](stencil-artifact-schema.md) descreve a evidência de execução.
