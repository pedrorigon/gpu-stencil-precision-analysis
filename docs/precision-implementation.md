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
| Formatos (E, M) na execução (A1, C2) | `exmy`, `exmynd` (Fletcher), `exmyd` (HotSpot3D) | Cálculo e acumulação FP32. O estado é arredondado ao formato em cada escrita (no Fletcher, também na inserção da fonte, com RN). Os coeficientes do Fletcher são arredondados no host (RN). O incremento do HotSpot3D pode ser arredondado antes da soma, com sorteio próprio | Contêiner FP32 (32 bits físicos por valor); 2 ≤ E ≤ 8, 1 ≤ M ≤ 23, RN ou SR, codificação satfinite. Sem opções, `exmy` é o `fp32`, `exmynd` é o `fp32nd`, e `exmyd` é o FP32 na forma centrada |
| Leapfrog incremental (C1) | `exmyi`, `fp64i` (Fletcher) | Estado p^n e incremento de meio passo u^n = p^n − p^{n−1} em buffers próprios: u^{n+1} = u^n + dt² L(p^n), p^{n+1} = p^n + u^{n+1}, igual ao leapfrog em aritmética exata. A fonte entra em p e em u. No `exmyi`, p e u têm formatos (E, M) e arredondamentos (RN ou SR) próprios, com sorteios independentes; a soma usa o u já arredondado | Três campos (p^n, p^{n+1} e u), contra dois do original. Sem opções, `exmyi` é o leapfrog incremental em FP32; `fp64i` é a mesma forma em FP64, para conferir a equivalência com o `fp64` |

**[EM DESENVOLVIMENTO · A1 e C2]** Os formatos (E, M) vêm da linha de comando, sem um binário por formato: `--state-format`, `--state-rounding` e `--model-format` no Fletcher; `--state-format`, `--state-rounding`, `--increment-format` e `--increment-rounding` no HotSpot3D. Os nomes são `eXmY` (expoente todo em 1 reservado, como FP16, BF16 e FP32), `eXmY-fn` (só a magnitude toda em 1 reservada, como o E4M3 do OCP) e `eXmY-finite` (todos os códigos finitos, como FP6 e FP4 do OCP). O codec em execução (`fp_encode_rt` e `fp_decode_rt`, em `lowbit_float.hpp`) segue as regras dos templates `fp_encode` e `fp_decode`. O teste do host (`runtime_format_check`) exige igualdade bit a bit com os templates em 17 layouts e confere formatos novos com um oráculo independente de níveis em double. O teste `runtime_format_cuda_check` compara o codec com as conversões de host do CUDA em todos os floats (FP16 e BF16) e por amostragem (FP8). O teste na GPU (`test_logical_formats`) exige igualdade com as estratégias já compiladas: no Fletcher, E5M10 e E8M7 no estado reproduzem `fp16s`, `fp16ssr`, `bf16s` e `bf16ssr`; no HotSpot3D, os formatos da família d reproduzem `fp16d`, `bf16d`, `fp8e4m3d`, `fp8e5m2d` e os finitos de 4 a 7 bits, em RN e SR. O modelo em E8M7 não reproduz o `fp32mbf16` bit a bit, embora os coeficientes enviados sejam os mesmos: o kernel do `fp32mbf16` lê o modelo em BF16, e com a contração de FMA ligada o compilador pareia de outro jeito 6 das 525 operações de ponto flutuante do lado direito (`a*b + c*d` vira `fma(c, d, a*b)` num kernel e `fma(a, b, c*d)` no outro). O teste exige que essa diferença fique abaixo de 1% do efeito do próprio modelo em BF16. A potência do HotSpot3D usa o formato do estado, como na família d. O kernel escalar do Fletcher ganhou uma instância lógica; o SASS das instâncias existentes não mudou (`fp32`, `fp16s`, `fp16ssr`, `bf16s`, `fp32mbf16`, `fp32nd`). As entradas do catálogo da triagem V20 vêm de `applications/integration/logical_formats.py` (DEC-093).

**[VALIDADO · C1, desenvolvimento]** O kernel `kernel_propagate_incremental` copia o bloqueio 2,5D do `kernel_propagate`, que fica intocado: o SASS dos binários existentes do Fletcher e do HotSpot3D não mudou (conferido com o `nvdisasm` 12.9 em `fp32`, `exmy`, `exmynd`, `fp64`, `fp16ssr` e nos dois builds do HotSpot3D), e os kernels do `exmyi` não têm instrução FP64. `--increment-format` e `--increment-rounding` só valem no `exmyi`; os diagnósticos contam as escritas do incremento em `increment_p` e `increment_q`, com o u anterior como valor corrente (um incremento de u arredondado de volta conta como atualização perdida). O teste `test_incremental_leapfrog` confere o `fp64i` contra o `fp64` no fim e a cada 20 passos, a identidade com E8M23, o determinismo do SR, os diagnósticos, as recusas e o compute-sanitizer. No CTest `843586` (`244b119`, `tupi2`, 35 de 35 testes), o `fp64i` ficou a 6,4 × 10⁻¹⁶ (`p`) e 8,5 × 10⁻¹⁶ (`q`) do `fp64` em L2 relativo no fim, e entre 2,6 × 10⁻¹⁶ e 7,8 × 10⁻¹⁶ nos passos 20 a 80, com a borda e a camada absorvente incluídas. Em FP32, o `exmyi` erra 2,24 × 10⁻⁶ (`p`) e 1,76 × 10⁻⁶ (`q`) contra o `fp64`, como o `fp32` original (2,32 × 10⁻⁶ e 1,72 × 10⁻⁶).

**[EM DESENVOLVIMENTO · diagnóstico da H1 do X2]** Com `--diagnostics`, cada escrita num formato lógico escolhido na execução (`exmy`, `exmynd` e `exmyi` no Fletcher, `exmyd` no HotSpot3D) entra num histograma de log₂(|δ|/gap), com δ = valor antes da escrita − valor corrente e gap = distância do valor corrente ao vizinho representável no sentido de δ (`fp_directional_gap_rt`, conferida contra os níveis em double em oito formatos). Cada faixa (abaixo de 2⁻¹², uma por oitava até 2⁴ e acima) conta tentativas e perdas; o campo traz ainda a previsão RN (|δ|/gap < 1/2), a esperança SR (soma de 1 − |δ|/gap abaixo de 1) e os passos saturados no maior finito. O histograma fica dentro de cada campo de `numerical_diagnostics` (`update_gap`), e o `probe_tables` o exporta em `update_gap.csv`. Só os kernels lógicos mudam; os demais têm o mesmo SASS. Com RN, a perda abaixo de 1/2 é uma propriedade do arredondamento, e o teste `test_update_gap` a usa como verificação do instrumento: o que a H1 testa é a associação entre essas perdas e o erro e o viés do campo.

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

## Auditoria de tensorização do Paper 1

### Operadores e controles

| Operador | Estrutura e fronteira | O que uma transformação precisa preservar |
|---|---|---|
| Fletcher TTI | Dois campos acoplados `p/q` em dois níveis de tempo. Três segundas derivadas de raio quatro e ordem formal oito, mais três produtos de primeiras derivadas centradas. Por campo, o suporte tem 25 posições axiais e até 192 adicionais nos planos cruzados. Seis multiplicadores de derivadas e quatro coeficientes do modelo variam por ponto. A injeção de fonte tem kernel próprio. A camada absorvente modifica o modelo de velocidade e faz parte da carga. | Cada derivada direcional de coeficientes constantes admite fatoração exata. Aplicar depois o modelo por ponto e preservar os termos cruzados, a fonte e a fronteira. Uma convolução global com um único filtro perderia a dependência espacial do modelo. Fusão no tempo precisa também do segundo nível de estado e das fontes em cada subpasso. [Kernel escalar](../applications/fletcher/kernels/kernel_propagate.hpp) · [Camada de absorção](../applications/fletcher/include/boundary.hpp) |
| HotSpot3D | Um campo térmico, três segundas diferenças de raio um e sete posições espaciais, relaxação para a temperatura ambiente e fonte de potência por ponto. Um passo é afim em aritmética real. O clamp discreto de Neumann reaplica-se a cada subpasso. | Para a mesma condição de contorno, a composição em `t` passos é `A^t T + Σ A^j b`. O termo `b` inclui a potência e o ambiente. Uma FFT de um filtro transladado para toda a malha exigiria empregar extensão e fronteiras consistentes. Uma fusão que arredonda uma vez altera a cadência de quantização das políticas que gravam a cada passo. [Kernel de incremento e fusão](../applications/hotspot3d/hotspot3d_kernel.cuh) |

No Fletcher, o escalar clássico usa varredura 2,5D, plano XY em memória compartilhada, janela Z em registradores e cache para os termos XZ/YZ. A família tensorial agrupa linhas em MMAs densas, acomoda as derivadas cruzadas na memória compartilhada e normaliza por linha com potências de dois. A versão 5 restringe as varreduras largas X/Y de 256/256 para 192/128 linhas por campo. A versão 6 troca a divisão pelo momento por um quociente equivalente na faixa verificada. A versão 8 compacta o temporário de derivadas e declara 47.872 bytes de memória compartilhada por bloco de 512 threads. A versão 9 posterga as leituras do modelo e a 10 vetoriza as leituras FP16 do ladrilho. O limite estático de shared memory admite dois blocos na Ada de 100 KiB por SM sob as premissas do código. Registradores e ocupação alcançada exigem medições. A armação escalar com a mesma organização, `tc32control`, e os controles de equivalência e tolerância de cada implementação permanecem necessários para atribuir efeitos. [CUDA 2,5D](../applications/fletcher/kernels/kernel_propagate.hpp) · [Disposição dos ladrilhos e versões](../applications/fletcher/kernels/kernel_propagate_tensor_v2.hpp)

No HotSpot3D, um bloco completo produz 512 saídas. Cada eixo emite quatro `m16n8k16` e calcula três produtos não nulos por saída. São 4.608 produtos do stencil direcional por tile para 24.576 posições de multiplicação-acumulação emitidas, fração útil de 18,75%. Para FP8 com `k32` o denominador dobra. O cálculo exclui epílogo, conversão, escala, soma entre direções e preenchimento adicional dos tiles parciais. A política `tcbf16x9` na aplicação térmica usa três MMAs por warp e eixo porque os outros produtos têm peso zero. Ampere SM80 é elegível para FP16/BF16 e os caminhos INT8 do projeto. O caminho FP8 nativo exige SM89 ou posterior. O contrato grava o caminho executado por política e a versão do binário. [Kernel e MMA](../applications/hotspot3d/hotspot3d_tensor.cuh) · [ISA PTX da NVIDIA](https://docs.nvidia.com/cuda/parallel-thread-execution/#warp-level-matrix-instructions-mma)

### Trabalhos e aplicabilidade

| Trabalho e artefato auditado | Mecanismo e custo | Aplicação no Paper 1 |
|---|---|---|
| ConvStencil, PPoPP 2024, Best Paper. Artefato MIT `4a80f14`, `src/3d/gpu_star.cu` e `gpu_box.cu`. [Artigo](https://doi.org/10.1145/3627535.3638476) · [Artefato](https://github.com/HPHEX/ConvStencil/tree/4a80f143a36070e27e3b90c2f5a01e7f06ecf4ed) | Stencil2row mapeia vizinhanças sobrepostas em linhas sem materializar toda a duplicação de im2col. Dual Tessellation organiza tile e fragmento para instruções e reutilização. Há preenchimento zero e custos de rearranjo e memória compartilhada dependentes da forma. O artefato inclui star 3D e box 3D homogêneos. | Referência de mapeamento para as derivadas do Fletcher ou a estrela térmica homogênea. Para comparar aplicação completa, manter epílogo, potência, contorno, níveis temporais, precisão e preparação. |
| LoRAStencil, SC 2024. Artefato MIT `1cdb7e2`, `src/3d/gpu_star.cu` e `gpu_box.cu`. [Artigo](https://doi.org/10.1109/SC41406.2024.00059) · [Artefato](https://github.com/HPHEX/LoRAStencil/tree/1cdb7e25e09d48c0e0911513bff9165a6f8b8ef8) | Residual Dimension Gathering explora reúso nas dimensões fora da redução da MMA. Pyramidal Matrix Adaptation escreve pesos de baixo rank como fatores, e Butterfly Vector Swapping reorganiza o acesso aos operandos. Decompor aumenta ganhos só quando compensa montagem, armazenamento temporário e produtos adicionais. | Os termos direcionais já têm suporte separável. Investigar organização das linhas cruzadas com decomposição exata e `tc32control`. Aproximação de baixo rank do operador TTI completo acrescentaria erro e exige outro contrato. |
| FlashFFTStencil, PPoPP 2025. Artefato GPL-3.0 `881a57d`, interface `src/3D/Star7P/full_fft`. [Artigo](https://doi.org/10.1145/3710848.3710897) · [Artefato](https://github.com/HPHEX/FlashFFTStencil/tree/881a57debb53ce79c1504c08dea740d577d5dbd0) | Funde passos por composição do filtro e aplica FFT, produto no espectro e inversa. Usa overlap-save, diagonalização dos acessos a shared memory e empacotamento dos valores complexos. A transformação direta, a inversa e bordas descartadas precisam amortizar seu custo. | Candidata para blocos homogêneos grandes e profundidade temporal suficiente. O caso térmico completo exige incorporar o termo afim e os contornos. O ponto de partida comparável é `fp32t2/t4` e `fp32dt2/dt4` com atualizações explícitas. Fletcher TTI heterogêneo permanece fora dessa substituição direta. |
| SparStencil, SC 2025. Versão publicada distinta do arXiv v1. O Zenodo expõe metadados públicos e restringe os arquivos do artefato. [Publicação](https://doi.org/10.1145/3712285.3759820) · [Artefato declarado](https://doi.org/10.5281/zenodo.15279052) | Adaptive Layout Morphing alinha esparsidade em degraus. O particionamento e preenchimento convertem matrizes para 2:4, com codificação de metadados e geração de kernels. O ganho depende da quantidade de zeros que sobra e do custo para formar operandos compatíveis com a ISA. | A estrela térmica tem três coeficientes por saída direcional e serve para um teste controlado de permutação e 2:4. A aplicação Fletcher exige medir o caso de 8/9 coeficientes por direção, componentes e somas cruzadas. |
| SPIDER, PPoPP 2026, arXiv v3 de 15/12/2025. Artefato `8cb9a83`. Os fontes consultados não trazem uma licença de redistribuição na raiz. [Publicação](https://doi.org/10.1145/3774934.3786414) · [Artefato](https://github.com/KevinWu2017/SPIDER/tree/8cb9a838a22c5aeaaaa0a2f541d6b8271414eb4c) | Strided Swapping permuta entradas para separar grupos adjacentes não nulos. O artefato contém `mma.sp::ordered_metadata`, variantes densas com a mesma interface e código de packing e fragmentos em `src/2d_half_sparse`. A ablação do artigo permite distinguir a instrução das outras otimizações. | Comparar máscara 2:4, zeros remanescentes, custo de permutar e metadata para o operador real. O Star 3D do HORSE serve como controle de mecanismo. Confronto de desempenho da aplicação exige mesma acumulação e mesma referência. |
| PrismStencil, preprint arXiv v1 de 13/10/2026. [Preprint](https://arxiv.org/abs/2610.18382) | Gather–scatter particiona os eixos entre as dimensões M/N/K para elevar a densidade de cada MMA. Cross-product reuse reaproveita operandos entre fragmentos vizinhos. O trabalho relata FP64 e TF32 na A100 e contabiliza custo de gather/scatter. | Útil para decomposição de planos cruzados no Fletcher e para separar eficiência matricial de eficiência das cargas no HotSpot. A variante com halo por faces investiga apenas a seleção de dados. O mapeamento matricial continua idêntico entre as duas políticas térmicas testadas aqui. |
| HORSE, SC 2026, arXiv v1 de 28/02/2026. Artefato `5bbc995`, sem licença de redistribuição na raiz consultada. [Proceedings](https://sc26.supercomputing.org/proceedings/papers/paper_pages/pap425.html) · [Preprint](https://arxiv.org/abs/2603.00477) · [Artefato](https://github.com/KevinWu2017/HORSE/tree/5bbc995125482a587a0bd58a2cc5462a76bd7590) | Mede largura de banda e intensidade operacional com casos EBISU, ConvStencil e SPIDER e ablações 2D e 3D. O código `src/spider_3d` carrega lajes 3D e usa MMA esparsa. Usa o trabalho útil para interpretar os quatro regimes CUDA/TC de limitação por memória ou compute. | Aplicar o modelo a cada regime e ao operador realmente executado. O mesmo hardware pode cruzar a fronteira ao mudar tamanho, representação ou profundidade de fusão. |
| OzakiStencil, Boulasikis et al., manuscrito submetido em 08/09/2026, incluído na tese de Lund. A implementação publicada no manuscrito é 2D. [Manuscrito completo](https://lucris.lub.lu.se/ws/portalfiles/portal/265116889/thesis-electronic.pdf#page=125) | DSO fatoriza pesos racionais pequenos por escala comum. Acumulação posicional em diagonais INT32 mantém o estado em fatias INT8 de radix 128 entre passos. Guarda de erro, rotação de fatias e normalização controlam overflow, escala e cancelamento. A rotação pode perder sete bits por posição. Separar tempo de conversão do verificado na reconstrução. | Os pesos térmicos `−2,1,1` cabem em uma fatia e os vetores diferenciais do Fletcher em duas. Os caminhos atuais reconstruem FP64 antes do epílogo de cada passo. O acoplamento TTI e as fontes e escalas espaciais impedem mover uma única escala global para o fim do passo. Preservar a hipótese para uma intervenção separada de representação. |

Para os escalares temporais, EBISU motiva testar o custo de halos frente à redução de bytes mesmo quando a ocupação cai. FitFloat acrescenta a hipótese de que ExMy por array muda o regime de movimentação e a taxação de decodificação. A comparação de armazenamento exige o mesmo caminho de cálculo e inclui a diferença entre precisão lógica do valor, tamanho físico, alinhamento de palavras e bytes movimentados. Nenhum código desses artefatos foi incorporado à variante `tc16faces`. [EBISU](https://arxiv.org/abs/2305.07390) · [FitFloat](https://sc26.supercomputing.org/proceedings/papers/paper_pages/pap545.html) · [Catálogo vigente](10-catalogo-de-estrategias.md)

**[PROPOSTA]** Para a estrela térmica, cada coluna da matriz direcional tem três posições consecutivas em K. Agrupar K por paridade e depois em grupos de quatro deixa no máximo dois pesos não nulos por grupo. Transpor o produto permite colocar a matriz de pesos no operando esparso A. Em FP16, `m16n8k32` esparso tem tantas posições efetivas de produto quanto `m16n8k16` denso, 2.048. A troca isolada só favorece o throughput útil se o novo mapeamento preencher mais saídas por emissão ou reduzir movimentação. Uma ablação precisa contabilizar linhas reaproveitadas, metadados, conversões e o efeito sobre a trajetória antes de medir uma aceleração. A prova de paridade vale para o raio um. Aplicar a mesma regra ao comprimento nove do Fletcher exige rever o particionamento. [ISA MMA esparsa](https://docs.nvidia.com/cuda/parallel-thread-execution/#sparse-matrix-storage)

### Modelo e ablação em GPU

HORSE (§3–4) usa a fração de trabalho útil `S` e a inflação por fusão `α=K(t)/(tK)`. Com um estado de `D` bytes, uma leitura e uma escrita ideais, a intensidade escalar por bloco temporal é `tK/D`. Para o tensor é `tαK/(SD)` em operações emitidas. O teto de throughput útil tensorial é o mínimo da banda vezes a intensidade útil e de `(S/α)P_TC`. No caso limitado por computação em ambos os caminhos, `(S/α)P_TC > P_CU` é condição de vantagem dentro das premissas. Os modelos também admitem empate de banda quando ambos movimentam os mesmos bytes. [HORSE, §§3–4](https://arxiv.org/pdf/2603.00477)

Para o HotSpot, a contagem ideal sem reutilização entre passos inclui temperatura lida, temperatura escrita e potência. Para o Fletcher, são dois componentes no tempo corrente, dois no anterior e duas escritas, além dos dez arrays do modelo nas variantes que os leem explicitamente. A taxa efetiva de DRAM depende da residência em cache. Relatar separadamente bytes teóricos, bytes observados por nível por ponto-passo, linhas de halo, MMAs emitidas, trabalho útil e custo do epílogo. Uma extensão testável usa `max(B_DRAM/b_DRAM, B_L2/b_L2, N_MMA/p_MMA, F_CUDA/p_CUDA)` como limite inferior otimista do tempo por ponto-passo, com `B` em bytes, `b` em bytes/s e os tetos `p` medidos na condição do desenho. Incluir conversões, packing, redução e reconstrução como trabalho do caminho correspondente e medir dependências e barreiras em ablações. Quando a aplicação tiver lançamentos sequenciais, somar limites das fases sequenciais. As medições abaixo são um teste diagnóstico das premissas de tráfego e preenchimento. [Roofline hierárquico](https://escholarship.org/uc/item/6vm033sj)

Para a RTX 4090, o teto de catálogo para MMA densa FP16 com acumulação FP32 é
165,2 TFLOP/s. A fração de 18,75% do HotSpot reduz esse termo a 31,0 TFLOP/s de
operações direcionais úteis. O teto FP32 de catálogo é 82,6 TFLOP/s. Na A100, aplicar
a mesma fração ao teto denso FP16 de 312 TFLOP/s dá 58,5 TFLOP/s, ante 19,5 TFLOP/s
de FP32 escalar. São termos separados do modelo para a mesma unidade de trabalho.
O epílogo, a quantização e o tráfego por ponto-passo ainda precisam entrar na comparação.
Para o problema inteiro, a A100 de 40 GB também oferece 40 MB anunciados de L2 e
1.555 GB/s de HBM2, e a RTX 4090 expôs 72 MiB de L2 no PCAD. Por exemplo, os
48 MiB dos três buffers de 16 bits no maior caso de E6a cabem pela capacidade nominal
da RTX. Essa estimativa ultrapassa a capacidade nominal de L2 da A100. Isso produz uma
hipótese arquitetural que exige contadores em ambos os alvos. A L40S de Grace tem
864 GB/s de GDDR6 de catálogo. O inventário em campo deve fixar L2, driver e clocks
antes de projetar seus pontos de transição. [NVIDIA Ada, apêndice A](https://images.nvidia.com/aem-dam/Solutions/geforce/ada/nvidia-ada-gpu-architecture.pdf) · [NVIDIA Ampere](https://www.nvidia.com/content/dam/en-zz/Solutions/Data-Center/nvidia-ampere-architecture-whitepaper.pdf) · [NVIDIA L40S](https://www.nvidia.com/pt-br/data-center/l40s/)

**[VALIDADO]** `tc16faces` conserva a representação, as MMAs das três direções, as operações do epílogo e o clamp de `tc16`. As coordenadas transversais de cada leitura de uma linha pertencem ao interior do ladrilho. Carregar só o interior e as seis faces reduz de 1.000 para 896 os elementos decodificados por bloco completo. Em `tupi2/841694.16`, a saída coincidiu bit a bit em três malhas, duas delas com tiles parciais. A matriz de modos do HotSpot3D passou 50/50 verificações. Binários CUDA 12.9.86, Release, SM80/SM89, projeto `d66032a`. [Kernel](../applications/hotspot3d/hotspot3d_tensor.cuh) · [Teste em GPU](../tests/correctness/test_hotspot3d_modes.py)

O PTX registra `mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32` e os dois cubins contêm `HMMA`. Em SM80/89, o SASS de cada variante contém três posições HMMA e quatro barreiras estáticas. A contagem estática de instruções `LDG` sobe de 9 para 12 no caminho por faces. As contagens estáticas não representam transações nem a frequência dinâmica de execução. Ambos os cubins usam 6.048 bytes estáticos de shared memory e zero bytes de pilha. Os dois kernels usam 39 registradores/thread em SM80 e 40 em SM89. Os registros são da compilação e o replay na RTX 4090 confirmou 40 em ambos os casos.

**[VALIDADO, diagnóstico]** Os 12 pares no mesmo job alternaram ordem, com a mesma entrada, flags, 24 passos e região de pelo menos 0,5 s por execução para este contraste. A mediana da razão de tempos do kernel `tc16faces/tc16` foi **1,015** em `128×128×16` e **1,061** em `1024×1024×16`. Nos três lançamentos perfilados por célula, o tráfego de L2 passou de **16,15 a 17,19** e de **19,66 a 20,92 bytes/ponto-passo** pelas medianas. O tráfego de DRAM nos casos pequenos foi zero na janela amostrada. No caso grande, as medianas por lançamento totalizaram aproximadamente 5,9 bytes/ponto-passo em ambos os caminhos. Ambos usaram 40 registradores/thread. O controle `fp32mixed` ficou em 14,75 bytes de L2/ponto-passo no caso grande e 0% de ciclos ativos no pipe tensorial. Esse controle muda a precisão dos operandos e o armazenamento junto com a organização. O contraste pareado sustenta conservar `tc16` como padrão e investigar coalescência, instruções de endereço e agrupamento por setor em E8. Os blocos pertencem à mesma alocação, e o perfil descreve lançamentos de replay. [Caderno E6a](../validations/precision-e6a-profile/index.qmd) · [Rastreabilidade de campo](06-decisoes-e-pendencias.md)

Os 72 MiB de L2 observados na RTX 4090 cobrem os 1,5 MiB dos três buffers FP16 da carga pequena. A carga grande aloca 96 MiB. Nas amostras da ablação com utilização ≥80%, a memória permaneceu a 10.251 MHz em ambas as variantes. O evento NVIDIA `software power cap` apareceu em 18 de 78 amostras por variante na carga grande. Os gráficos mediram medianas de 2.655 e 2.700 MHz, respectivamente. A trajetória temporal de clocks ficou registrada para interpretar o diagnóstico e planejar repetições com os controles do artigo. [Registros e controles PCAD](reprohpc-integration.md#controles-nas-alocações-pcad)

### Baselines e orçamento de ajuste

| Contraste | Implementações e evidência a exigir |
|---|---|
| Reproduzir o ponto de partida | Binários originais Rodinia e Fletcher e respectivas flags. Guardar versão, domínio, formato e diferença de contrato. [Build CUDA](cuda-build.md) |
| Ajustar CUDA nativo | HotSpot FP32/FP64 com a mesma grade de configurações de bloco e orçamento dentro de cada GPU. Medir separado região de kernel, preparação, cópias e inicialização. Incluir as variantes temporais FP32 nos casos em que a cadência é preservada. Para Fletcher, partir do baseline escalar 2,5D e registrar uso das janelas Z, shared memory e reúso XZ/YZ. |
| Atribuir o efeito à representação | Calcular e acumular em FP32 com `fp32mixed`, `fp16s`, `bf16s`, `fp8e4m3s`. Os dois buffers de temperatura e o de potência usam o tipo de armazenamento de cada caminho. As escalas fazem parte da representação E4M3. Contabilizar bits físicos e bytes transferidos. Para medir apenas a contribuição da temperatura ou da potência, manter a outra representação fixa em controle próprio. |
| Atribuir o efeito à unidade ou à organização | Usar a ablação `tc16/tc16faces` para organização sob a mesma política FP16. Comparar o `tc32control` e as variantes TC para investigar layouts comuns, com correção de pesos, ordem e tolerância registradas. O contraste de unidade preservando o trabalho inteiro usa DP4A e MMA INT8 quando ambos computam a mesma expansão. |
| Atribuir custo à reconstrução ou à cadência | Separar quantização, epílogo e reconstrução nas expansões INT8, CRT, Ozaki e palavra dupla contra FP64 nativo. Na fusão temporal, registrar contagem de pontos intermediários, fronteiras por passo, arredondamento, armazenamento e sensibilidade à ordem. |

Um artefato publicado pode servir como controle de mecanismo quando a carga é um operador homogêneo com a mesma condição de contorno, dados, precisão efetiva e unidades. A estrela isolada dos artefatos auditados remove partes da atualização térmica e do TTI. O confronto de kernels completos depende de preservar essas partes, conferir a adequação e fixar orçamento de ajuste antes das comparações de artigo. [R2/R4 e E8](11-plano-execucao-pesquisa.md)

**[VALIDADO, diagnóstico]** No passo `841694.26`, o HotSpot3D escalar executou a
mesma grade de seis tamanhos de bloco em FP32 e FP64, com ordem embaralhada em
três blocos técnicos. Os 72 ensaios completaram a região medida de pelo menos
0,2 s. As outras 24 execuções verificaram igualdade bit a bit por precisão em
duas malhas, incluindo contornos de uma malha parcial. Em `128×128×16`,
`128×1` reduziu o tempo em relação a `64×4` em 2,1% no FP32 e 34,9% no FP64
pelas medianas das razões pareadas. Em `768×768×16`, a melhor configuração
FP32 foi `64×4`; o melhor resultado FP64, com `64×2`, diferiu em 0,4% do
original. São observações de uma alocação.

As duas configurações distribuem 16.384 threads em 128 ou 64 CTAs na carga
pequena. A RTX 4090 observada tem 128 SMs. Nos pares FP64 da carga pequena,
as 51 amostras com utilização de pelo menos 80% registraram 2.835 MHz de SM,
10.251 MHz de memória e máscara de eventos zero. Isso motiva testar, em outra carga
residente, se a distribuição inicial do FP64 entre SMs explica o efeito.
No caso grande, ambas as grades excedem a contagem de SMs em várias ondas.
O candidato a baseline ajustado por regime é `128×1` no FP64 de malhas
pequenas. Para validar a seleção, repetir o contraste sob trajetórias e clocks
verificados em condição retida. O SHA-256 do manifesto da execução técnica é
`b170bf08b981d0bcb9eec4ae20eefa459d04d971b32becdb9be6f4be72c9cc0a`.
O roteiro que rodou está versionado, com os mesmos bytes, em
[`hotspot-block-shape-triage.sh`](../validations/_tools/hotspot-block-shape-triage.sh), e a análise
em [`hotspot-block-shape.R`](../validations/_tools/hotspot-block-shape.R). A tabela de razões e as
figuras estão em `.reprohpc/validations/paper1-tupi2-841694/analysis-baseline-launch/`.

**[VALIDADO, diagnóstico]** No passo `841694.57`, o Nsight Compute mediu `hotspot_opt1_kernel` nas seis formas
da triagem, sob a trava pareada de 10.251/2.490 MHz, com o binário que a triagem rodou. O kernel usa 38
registradores por thread no FP32 e 40 no FP64, com ocupação teórica de 100%. Na malha `128×128×16`, as
formas de 256 threads lançam 64 CTAs e ocupam só metade dos 128 SMs, com razão de 0,49 entre os ciclos
ativos médio e máximo. As formas de 128 threads lançam 128 CTAs e ficam entre 0,90 e 0,94. No FP64,
o lançamento cai de 11,0 µs (`32×8`) para 7,3 µs (`128×1`), em linha com os −34,9% da triagem. No FP32,
todas as formas ficam perto de 4 µs, limitadas por latência. Na malha `768×768×16`, todas as formas são
limitadas pela DRAM, com 95% de ocupação alcançada, e os tempos coincidem. A distribuição do trabalho FP64
entre os SMs explica o ganho na malha pequena, como no Fletcher. O roteiro é
[`hotspot-block-shape-profile.sh`](../validations/_tools/hotspot-block-shape-profile.sh), e o manifesto da
saída tem SHA-256 `0b15cfd9578b1c892832b8368f2632229c65c0db6affaf9c94bc599b1098bc60`.

**[VALIDADO, diagnóstico]** No passo `841694.44`, o Fletcher escalar executou seis formas
de bloco em FP32 e FP64, em cubos físicos de 40 e 184 pontos, sob trava gráfica de
2.400 MHz. O estado do primeiro cabe em L2, e o do segundo excede. As 24 execuções de validação confirmaram os mesmos bits de `p` e `q` entre as
formas, em cada malha e precisão. Os 72 ensaios cronometrados, em três blocos embaralhados,
tiveram todas as amostras com carga a 2.400 MHz, memória a 10.251 MHz sem trava e máscara de
eventos zero. A tabela dá a razão mediana do tempo do kernel em relação a `32×8`.

| Malha | Precisão | `16×16` | `64×4` | `16×8` | `32×4` | `64×2` |
|---|---|---|---|---|---|---|
| 40³ | FP32 | 1,023 | 1,088 | 0,755 | 0,922 | 1,147 |
| 40³ | FP64 | 0,999 | 1,009 | 0,512 | 0,524 | 0,544 |
| 184³ | FP32 | 1,078 | 1,066 | 0,949 | 0,931 | 1,262 |
| 184³ | FP64 | 1,001 | 1,006 | 0,872 | 0,746 | 0,998 |

Os extremos de cada célula ficaram a menos de 0,4% da mediana. No cubo de 40 pontos, `32×8`
lança 30 CTAs numa GPU de 128 SMs. As três formas de 128 threads lançam de 50 a 80 CTAs e
reduzem o tempo do FP64 em cerca de metade, efeito parecido com o do HotSpot3D na malha
pequena. No cubo de 184 pontos, `32×4` reduz o tempo do FP64 em 25%. As causas candidatas são
a distribuição de CTAs entre SMs, a ocupação limitada por registradores no FP64 e a largura
útil em X. O harness da V09 pode medi-las com contadores. Os candidatos a baseline ajustado
são `16×8` nas duas precisões do cubo pequeno e `32×4` nas duas do cubo grande. Como o ajuste
muda o denominador de qualquer ganho das precisões reduzidas, a seleção precisa ser confirmada
sob clocks verificados em condição retida antes dos experimentos X. São observações de uma
alocação. O SHA-256 do manifesto da execução técnica é
`a779d69d68fd497cb337c6d6a4048e3b2d5e132952874d754ecc5c1d87dffa05`. O roteiro está em
[`fletcher-block-shape-triage.sh`](../validations/_tools/fletcher-block-shape-triage.sh) e a
análise em [`fletcher-block-shape.R`](../validations/_tools/fletcher-block-shape.R).
[Kernel escalar](../applications/fletcher/kernels/kernel_propagate.hpp)

**[VALIDADO, diagnóstico]** No passo `841694.55`, o Nsight Compute 2025.2.1 mediu três lançamentos
de `kernel_propagate` por configuração, sob a trava pareada de 10.251/2.490 MHz. As formas usaram 126
registradores por thread no FP32 e 127 no FP64. Por isso, a ocupação teórica foi a mesma, 33,3%, em todas
as formas, e a hipótese de ocupação limitada por registradores fica descartada. No cubo de 40 pontos, as
formas de 256 threads lançam 25 a 30 CTAs para 128 SMs, e as de 128 threads lançam 50 a 80. O mesmo
trabalho FP64 se espalha por cerca do dobro de SMs, e o lançamento cai de 2.198 µs (`32×8`) para
1.126 µs (`16×8`). A distribuição de CTAs explica o efeito no cubo pequeno. No cubo de 184 pontos, a
razão entre os ciclos ativos médio e máximo dos SMs sobe de 0,74 em `32×8` para 0,98 em `32×4`, com
9,6 ms contra 12,9 ms por lançamento. Com o mesmo número de CTAs, `16×8` fica em 0,84, o que é
compatível com o efeito das peças parciais em X. No FP32 de 184³, todas as formas trazem cerca de 669 MB
de DRAM por lançamento, e `64×2` triplica os bytes de L2, de 1,5 para 4,6 GB, por causa do halo em Y. Os
contadores reproduzem a ordem das razões de tempo da triagem. O roteiro é
[`fletcher-block-shape-profile.sh`](../validations/_tools/fletcher-block-shape-profile.sh), e o manifesto da
saída tem SHA-256 `c7d1bd97bd88176638826da15447e19cd87accd3450c68743da75a143237288a`.

**[VALIDADO, diagnóstico]** No passo `841694.59`, os candidatos das triagens foram cronometrados nas cargas
âncora dos X, que nenhuma triagem usou, sob a trava pareada e em três blocos embaralhados. Todas as
amostras com carga das 108 execuções mantiveram os dois clocks, sem eventos. Uma execução do HotSpot3D
1024² em FP64 não teve amostra acima de 80% de utilização e ficou sem essa conferência. A tabela dá a
razão mediana em relação à forma original (`32×8` no Fletcher e `64×4` no HotSpot3D).

| Carga | FP32 | FP64 |
|---|---|---|
| Fletcher 376³ | `32×4` 1,011; `64×4` 1,007; `16×8` 1,226; `16×16` 1,196; `64×2` 1,313 | `16×8` 0,912; `32×4` 0,912; `64×2` 0,913; `16×16` 0,958; `64×4` 0,992 |
| HotSpot3D 512²×8 | `32×4` 0,994; `128×2` 1,040; `128×1` 1,199; demais até 1,016 | `128×2` 1,000; `32×8` 1,001; `128×1` 1,017; `32×4` 1,026 |
| HotSpot3D 1024²×8 | todas entre 1,002 e 1,010 | todas entre 0,994 e 1,001 |

O `128×1` do HotSpot3D melhora só a malha pequena da triagem. Nas âncoras, nenhuma forma ganha mais de 1%
da original, e o FP32 de 512² piora 20% com `128×1`. No Fletcher, as formas de 128 threads mantêm um
ganho de cerca de 9% no FP64 de 376³, depois dos 25% de `32×4` em 184³. No FP32 de 376³, a forma
original é a mais rápida. A escolha dos baselines continua em aberto, mas os dados por carga estão
completos. O roteiro é [`block-shape-anchor-check.sh`](../validations/_tools/block-shape-anchor-check.sh),
e o manifesto da saída tem SHA-256 `649e995cac2d5018b9571abe80f3190e046ba225912c2184f91a38f163a27a66`.

**[PROPOSTA · E8]** Testar se a perda de coalescência explica o aumento de bytes em L2
na versão por faces. O contraste principal fixa operandos, acumulação, ordem das
MMAs, passos, seeds e tamanho dos tiles. Compara o cubo de referência, as faces e
uma intervenção que agrupe as cargas contíguas em X por warp. O bit a bit no domínio
valida o papel de controle. Em novas geometrias que representem residência em L2 e
streaming, medir setores globais por solicitação, bytes por nível, instruções de
endereço, warps ativos e ciclos no pipe tensorial. Manter pontos-passo úteis como
denominador. Se agrupar as cargas reduzir setores e bytes sem diminuir tempo,
investigar dependências e conversão antes de atribuir o desfecho a coalescência.
A confirmação do efeito usa alocações independentes elegíveis e dimensionamento
adequado à razão de tempos dessa ablação. [Hipóteses Q3 e E8](11-plano-execucao-pesquisa.md)

## Estratégias da Etapa 3

**[VALIDADO no `tupi1` · 07 e 08/12/2026]** O escopo da Etapa 3 exclui as estratégias que só armazenam em precisão reduzida e calculam em FP32. Ficam as que calculam em precisão reduzida, as mistas, as que emulam uma precisão maior com operações menores e as de Tensor Cores. As estratégias novas são:

| Estratégia | Aplicação | IDs | O que fica em precisão reduzida | Fonte |
|---|---|---|---|---|
| FP32 centrado na forma de incremento | HotSpot3D | `fp32dc` | estado FP32 como desvio do centro da faixa invariante; reproduz o `exmyd` em E8M23 | — |
| Estêncil em 16 bits com soma temporal FP32 e SR | HotSpot3D | `fp16wsr`, `bf16wsr` | estêncil em 16 bits, soma em FP32, escrita com SR | como o `fp16ndsr` do Fletcher |
| Tendência em 16 bits com estado FP32 | ambas | `fp16t32`, `bf16t32` | estado convertido a 16 bits para a tendência; soma do leapfrog ou do incremento em FP32 | Klöwer et al. (2022) |
| FP16 com integração temporal compensada | Fletcher | `fp16ndk` | estado em dois FP16 (alto + resto); estêncil em FP16 sobre a parte alta; soma em FP32 | Klöwer, Düben e Palmer (2020) |
| Palavra dupla FP32 | HotSpot3D | `dw32` | par de FP32 com transformações sem erro; coeficientes em FP64 no host | Joldes, Muller e Popescu (2017) |
| Aritmética (E, M) corretamente arredondada | ambas | `emue6m9`, `emue8m10`, `emue8m13`, `emue8m16`, `emue8m19` | toda operação arredondada ao formato; `emue5m10` e `emue8m7` são controles do emulador | rpe (Dawson e Düben, 2017), chop (Higham e Pranesh, 2019), CPFloat (Fasi e Mikaitis, 2023) |
| SR em toda operação | HotSpot3D | `emufp16sr`, `emubf16sr` | cada operação arredondada a 16 bits com sorteio | Croci e Giles (2022) |
| Posit(16,1) | ambas | `emup16` | toda operação arredondada a posit de 16 bits | Gustafson e Yonemoto (2017); Klöwer, Düben e Palmer (2019) |
| TF32 nos Tensor Cores | ambas | `tctf32` | operandos com 10 bits de mantissa (`cvt.rna`), MMA m16n8k8, acumulação FP32 | NVIDIA A100 (2020) |
| 3×TF32 | ambas | `tctf32x3` | partes alta e baixa em TF32, três produtos (dois no HotSpot3D, com pesos exatos) | Ootomo e Yokota (2022); CUTLASS |
| BF16×3 e BF16×6 | Fletcher | `tcbf16x3`, `tcbf16x6` | 3 ou 6 dos 9 produtos entre as componentes BF16 | Henry, Tang e Heinecke (2019) |
| FP16 nos Tensor Cores com acumulação FP16 | ambas | `tc16h` | MMA `.f16.f16.f16.f16`, saída convertida a FP32 no epílogo | — |
| Aritmética do Tensor Core em CUDA Cores | Fletcher | `tcs16`, `tcsbf16` | operandos em 16 bits, produto exato e soma FP32 por FMA, na organização do `tc16` | controle de unidade |

**Aritméticas emuladas exatas.** `RoundedFloat`, `StochasticFloat` e `Posit16` ([`rounded_arith.hpp`](../applications/common/rounded_arith.hpp)) calculam cada operação em FP32 com arredondamento ímpar e só então arredondam ao formato. O erro exato vem de TwoSum, de uma FMA no produto e do resto do quociente. Com pelo menos dois bits a mais que o formato de destino, o resultado é o arredondamento correto do valor exato (Boldo e Melquiond, IEEE TC 2008). Isso vale para M ≤ 21 e para o posit de 16 bits. O arredondamento ao formato é feito por máscara de bits, com os mesmos bits de `fp_decode(fp_encode(x))` (abaixo). O contêiner na memória tem o tamanho do formato: 16 bits até 16 bits e 32 acima. `EmulatedFloat`, das estratégias de 4 a 8 bits existentes, fica intocado. O SR em toda operação leva uma chave com o valor; cada leitura recebe a chave da célula, do passo e da posição no estêncil, e o resultado é o mesmo no host e na GPU.

**Valor nos registradores, código na memória (08/12).** Nos formatos de 16 bits (E5M10, E8M7, E6M9 e posit16), cada
operação decodificava os dois operandos e recodificava o resultado. Agora o valor fica no float exato nos registradores
(`RoundedFloat`, `Posit16Value`), e o código de 16 bits só na memória (`PackedFloat`, `Posit16`). A leitura desempacota,
e a escrita empacota sem arredondar. O arredondamento ao formato também deixou de passar pelo código:

- nos formatos IEEE com E < 8, é a máscara de bits na faixa normal e, nos subnormais do formato, a soma com
  2^(Emin − M + 23) em FP32, cujo passo é o do subnormal;
- no posit, é a mantissa arredondada na posição que o regime deixa, com as fronteiras da sequência de bits nos regimes
  de 15 bits (2²⁷ e 2⁻²⁷).

No Fletcher, o campo e os coeficientes continuam com 16 bits na memória global, e o ladrilho em memória compartilhada
passa a guardar o float exato. Resultado:

- **Equivalência:** os caminhos novos dão os mesmos bits do caminho anterior em todos os 2³² floats, nos sete
  formatos e no posit (ao mais próximo, SR com um sorteio por float, empacotamento e posit).
  - A varredura completa levou 51 s com 20 threads (`rounded_arith_check --exhaustive`, local).
  - O CTest roda uma amostra estruturada de 1,15 milhão de floats: todo expoente e sinal, as fronteiras de cada
    posição de corte e mantissas sorteadas.
- **Na GPU (`e3c`, `tupi1`):** as amostras do campo das estratégias tocadas ficaram iguais bit a bit às da versão
  anterior, nas duas aplicações. O tempo de kernels caiu:
  - E6M9: 1,94× no Fletcher 248³ e 2,33× no HotSpot3D 512×512×8;
  - Posit16: 1,82× e 1,87×;
  - controles E5M10 e E8M7: de 1,9× a 2,6×.

  Os formatos E8M10 a E8M19 já tinham o valor em float e não mudaram
  ([validação](../validations/etapa3-strategies/README.md#aceleração-do-posit16-e-dos-formatos-de-16-bits-e3c)).

**Validação no host** ([`rounded_arith_check.cu`](../tests/numerical/rounded_arith_check.cu), 07/12, local). Os sete formatos de E5M10 a E8M19 e as operações foram verificados:
- o caminho rápido iguala os templates, ao mais próximo e no SR;
- soma, subtração e produto saem corretamente arredondados contra o valor exato em FP64, em 200 mil pares por formato, sem divergência.

No Posit16:
- a decodificação é estritamente crescente nos 32.767 padrões positivos;
- `encode(decode(p))` devolve p;
- o arredondamento iguala o do padrão de posits em 300 mil valores (fronteira no posit de 17 bits entre os vizinhos, empate no padrão par);
- soma e produto saem corretamente arredondados.

Na palavra dupla, o erro relativo máximo foi 7,9 × 10⁻¹⁵ na soma e 1,1 × 10⁻¹⁴ no produto, dentro de 3·2⁻⁴⁸ e 5·2⁻⁴⁸.

**Código de máquina** (compilação local, SM 8.9). Contagem de MMAs por binário:

| Binário | MMAs |
|---|---|
| `tctf32` | 16 `HMMA.1688.F32.TF32` (duas por varredura) |
| `tctf32x3` | 48 |
| `tcbf16x3` | 24 `HMMA.16816.F32.BF16` |
| `tcbf16x6` | 48 |
| `tcbf16x9` | 72, inalterado |
| `tc16h` | 8 `HMMA.16816.F16` |

**Fica de fora a escala por bloco nos Tensor Cores do HotSpot3D.** Ali os operandos da MMA já são normalizados por linha (âncora e potência de 2) antes do produto. O que restaria seria a escala do estado guardado, que é redução só de armazenamento.

## Próximos testes

As estratégias da varredura são candidatas ao desenho. A seleção e o critério de adequação estão no [plano científico](11-plano-execucao-pesquisa.md). O [catálogo](10-catalogo-de-estrategias.md) contém a identidade e as versões. O [contrato de artefatos](stencil-artifact-schema.md) descreve a evidência de execução.
