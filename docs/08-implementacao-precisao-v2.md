# 08 — Implementação computacional das estratégias de precisão

Esta implementação foi autorizada pelo usuário em 09/11/2026, depois da investigação DEC-032. A DEC-034 registra o fechamento e as evidências. Os dados antigos permanecem associados aos binários e contratos que os produziram. Resultados com `numerical_contract.version = 2` não substituem retroativamente as medições da Etapa 2.

## Contrato e critérios de aceitação

**[OFICIAL / ETAPA 1]** O objetivo continua sendo medir o compromisso entre desempenho, recursos e fidelidade numérica em Fletcher e HotSpot3D. FP64 é referência computacional. Os critérios e a metodologia permanecem em `docs/01` a `docs/05`.

**[IMPLEMENTADO]** Cada resultado descreve armazenamento, operandos, produto, acumulação, modelo, preparação do modelo, arredondamento, backend, kernel e arquitetura mínima no objeto `config.numerical_contract`. Uma representação de poucos bits calculada em FP32 continua identificada como redução apenas de armazenamento. Emulação lógica sobre FP32 e produtos em Tensor Cores são identificados separadamente. Reconstrução nativa em FP64 não é chamada de emulação integral de FP64.

Os critérios de acurácia que a análise da coorte DEC-047 aplica (`analysis/factorial/plan.json`, DEC-046) são: erro absoluto máximo ≤ 0,001 K no HotSpot3D; no Fletcher, erro absoluto máximo relativo ao máximo corrente do plano, só no domínio físico (sem halo e camada absorvente), ≤ 0,1, com `p` e `q` avaliados separadamente. **[PENDENTE]** O critério confirmatório do `precision-tradeoff` ainda não foi escolhido: o `docs/11` e a DEC-050 propõem o critério de convergência κ ≤ 0,1, que não é calculável nas cargas atuais; a escolha entra no pré-registro (P0.4). L2, RMSE, cosseno, valores não finitos e evolução temporal são evidências adicionais. Executar sem falha não implica atender ao critério.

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

## Diagnóstico, execução e análise

Current campaigns use the [ReproHPC execution contract](reprohpc-integration.md). The commands below reproduce the prototype study from a detached worktree at `c216ebc`.

`--diagnostics` exige `--mode validate`. Conta escritas, não finitos e valores fora da faixa **antes da conversão do estado**, valores não nulos arredondados para zero, e incrementos arredondados de volta ao estado atual. Não conta overflow de cada operação intermediária ou da injeção da fonte; essa limitação consta no JSON. Estado final, não finitos e comparação FP64 continuam obrigatórios. Oz64 registra diagnóstico indisponível em vez de inventar contadores.

Fletcher aceita `--save-q`, gravando estado final e amostras `states_q/`. Ambas as aplicações aceitam `--state-every` e `--state-stride` somente em validação. Os GIFs são gerados posteriormente com referência, candidato e diferença na mesma figura, escalas compartilhadas e não finitos em magenta.

```sh
# Build isolado; não substitui os binários de campanhas históricas.
nix develop .#node --command cmake -S . -B build/precision-v2-sm86 -DCMAKE_CUDA_ARCHITECTURES=86
nix develop .#node --command cmake --build build/precision-v2-sm86 -j4

# Validação: referência FP64, estado p/q, contadores e evolução.
nix develop .#node --command python3 applications/shared/stencil/run_precision_v2.py \
  --build-dir build/precision-v2-sm86 --application fletcher \
  --precisions bf16legacy,bf16,fp16nd,fp16ndsr,tc16,tcbf16x9,tci8fp64,tci8crt \
  --sizes 64 --steps 500 --phase validate --every 10 --stride 2 \
  --output data/raw/precision-v2-fletcher-validation

# Medição separada, blocos completos aleatorizados; sementes SR independentes.
nix develop .#node --command python3 applications/shared/stencil/run_precision_v2.py \
  --build-dir build/precision-v2-sm86 --application hotspot3d \
  --precisions fp32,fp32t2,fp32t4,fp32d,fp32dt2,fp32dt4,tc16,tcbf16x9 \
  --sizes 64,128 --steps 500 --phase benchmark --replicates 20 --graphs both \
  --output data/raw/precision-v2-hotspot-benchmark

# Ambiente Python com numpy/matplotlib/Pillow; somente leitura dos dados brutos.
python3 analysis/precision_v2.py data/raw/precision-v2-fletcher-validation \
  --output results/precision-v2/fletcher --gifs
```

O coletor preserva desenho, ordem, comandos, sementes, stdout/stderr, falhas, hashes de fontes/binários/estados, ambiente e dados brutos. Não modifica clocks, serviços, repositórios remotos ou controles do PCAD. Campanha de publicação exige os controles previstos na proposta e na plataforma. `ALL_PRECISIONS` permite escolher novos IDs no runner geral; o catálogo histórico `PRECISIONS` permanece estável para não mudar desenhos antigos silenciosamente.

As campanhas de desempenho executam cópias congeladas em `binaries/` e guardam os fontes em `sources.tar.gz`. A análise conserva a distinção entre região de kernels, total instrumentado, preparação do problema (`model_build_s`/`input_prep_s`) e duração completa do processo. O total instrumentado segue a convenção existente do projeto e não inclui toda a preparação no host; não deve ser anunciado como custo completo da aplicação. Conversões, montagem tensorial e reconstrução executadas dentro dos novos kernels entram na região GPU. A duração do processo também inclui contexto, aquecimento, instrumentação e exportação dos estados, que devem ser explicitados ao interpretá-la.

### Evidências locais de 09/11/2026

O [relatório de implementação](../results/precision-v2-20261109/relatorio-implementacao.md) reúne tabelas completas de erro, comparações animadas, contratos por estratégia, tempos e limitações. Os dados ficam em `data/raw/precision-v2-*-20261109`; os derivados, em `results/precision-v2-20261109`. São 1.440 execuções de desempenho em blocos completos aleatorizados, com 20 réplicas por combinação, além das coletas de validação e de 20 sementes por variante SR. Nenhuma linha foi excluída por ser lenta ou imprecisa.

**[VALIDADO localmente]** O BF16 corrigido elimina a explosão do Fletcher 248³, mas continua fora da tolerância; FP16 adimensionalizado e Tensor FP16 atendem em `p/q`. No Fletcher 128³, FP16 adimensionalizado teve razão de medianas GPU de 1,243× contra FP32 (1,086× em preparação + total), sem graph e atendendo ao erro em ambos os campos. Tensor FP16 foi mais lento que FP32. No HotSpot 128³, FP32 delta atende a 0,001 K e é mais rápido que FP64; as fusões temporais desta implementação foram mais lentas que seu controle. Não há conclusão de aceleração universal por Tensor Cores, fusão ou baixa precisão.

Os 600 pares de estados armazenados com e sem graph são idênticos; hashes e binários das verificações adicionais de `p/q` coincidem com os benchmarks correspondentes. Em 20 execuções curtas FP32 do Fletcher 32³, a NVML não amostrou a região: concorrência desconhecida, explicitamente registrada. Os fontes das quatro primeiras coletas foram arquivados posteriormente e conferidos contra todos os 127 hashes originais de cada coleta; as campanhas seguintes já congelam fontes e executáveis antes de rodar.

O [pacote publicado](../results/precision-v2-20261109/README.md) contém métricas, figuras, GIFs, contratos, logs e proveniência, conferidos por `PUBLISHED.sha256`. Estados `.bin`, executáveis e campanhas brutas permanecem no ambiente de coleta. Os manifestos completos locais não são o manifesto desse subconjunto publicado; seus hashes permanecem registrados. Recalcular os erros dos campos completos exige os dados brutos preservados ou uma nova coleta.

## Estratégias que exigem outra etapa ou hardware

- FP8 MMA é compilável para SM89 e recusado em SM86. Teste de compilação/ISA e execução real são evidências diferentes.
- FP4/FP6 nativos com microscaling e modos específicos Blackwell não são simulados como se fossem hardware disponível. Há emulação lógica, mas backend nativo depende de GPU/toolchain compatíveis e nova validação.
- MMA esparso 2:4 não aceita diretamente as linhas Toeplitz densas desses operadores. Decompor em duas matrizes esparsas pode preservar os coeficientes, mas exige packing e MMAs adicionais. Não há ganho presumido nem descarte de coeficientes.
- FFT exige respeitar meio, absorvedor, fonte e contornos. Uma convolução periódica substituiria o problema; não é uma otimização intercambiável do Fletcher atual.
- `cp.async`, sobreposição de tiles, ajustes de ocupação e outros formatos devem ser avaliados contra o custo completo observado. Não se acrescenta código sem uma hipótese de custo e um teste de corretude.

## Fontes primárias e alcance da evidência

Os algoritmos são motivados pela pesquisa documentada na DEC-032, incluindo [ConvStencil](https://www.microsoft.com/en-us/research/wp-content/uploads/2024/04/ppopp24_ConvStencil.pdf), [decomposição BF16](https://arxiv.org/abs/1904.06376), [recuperação de acurácia FP32 em Tensor Cores](https://arxiv.org/html/2203.03341v3), [DGEMM em unidades inteiras](https://arxiv.org/html/2306.11975v4), [Ozaki II](https://arxiv.org/html/2504.08009) e a [ISA PTX da NVIDIA](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html). Essas fontes sustentam mecanismos e hipóteses, não ganhos medidos deste projeto. Logs e campanhas locais sustentam as afirmações experimentais no relatório de implementação.
