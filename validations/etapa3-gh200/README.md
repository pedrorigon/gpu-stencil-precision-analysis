# Etapa 3. Fatorial e fidelidade do Fletcher na GH200 (segunda arquitetura)

**[VALIDADO · fatorial em 09 e 10/12/2026 · fidelidade em 11/12/2026 · análise descritiva · interpretação pendente]** O
fatorial de tempo do Fletcher do E3 rodou nas quatro GH200 do cluster `hydra` (Grid'5000, Lyon), fora do ReproHPC, para
comparar a arquitetura com as RTX 4090 do E3 (objetivo 4 da Etapa 1). Um segundo job mediu a fidelidade das estratégias
cujo estado final muda entre as arquiteturas. Classe `automation_validation_only` (DEC-080 e DEC-102): as
medidas são diagnósticas, não confirmam hipóteses e não entram na análise do E3. O sítio não autorizou trava de clock nem
de potência na GH200; clock, potência e temperatura ficam registrados em cada execução.

## Execução

- **Job:** OAR `2085441`, nós `hydra-1` a `hydra-4` (NVIDIA GH200 480GB, driver 570.124.06, limite de 900 W), de 15h02
  de 09/12 a 02h41 de 10/12 (Brasília), com código 0.
- **Scripts (revisão `e28a99c`):**
  - [`frontend.sh`](../_tools/etapa3-gh200/frontend.sh) implanta o `ubuntugh2404-big` com o Kadeploy e provisiona
    Podman e CDI;
  - [`node.sh`](../_tools/etapa3-gh200/node.sh) compila para SM 9.0 na imagem ARM64 fixada, roda os testes novos e a
    parte do fatorial do nó.
- **Driver:** [`etapa3_dev_driver.py`](../_tools/etapa3_dev_driver.py) `--factorial`.
  - Blocos completos das 272 configurações do Fletcher no E3 (34 estratégias × 8 cargas), cada bloco numa permutação
    própria (semente mestra 20261209).
  - Protocolo de tempo do E3: CUDA Graph, aquecimento de 500 ms, região de pelo menos 2 s, tempo de kernels por simulação.
  - Não começa um bloco que não termine antes do prazo do job.
- **Coleta:** 16 dos 20 blocos, 4 por nó, de 2,82 a 2,83 h cada; o 5º não cabia antes do prazo das 04h20. São 4.352 de
  4.352 linhas válidas, todas na primeira tentativa.
- **Brutos:** `raw-output/etapa3-dev/gh200/run-2085441` (39 MB), conferidos pelos manifestos e idênticos à cópia em
  `~/e3gh` no frontend de Lyon. Estão no Git LFS desde 11/12 (DEC-104) como `run-2085441.tar.zst` (3,5 MB,
  `c6d478f2…`, commit `8bbdd7c`), com a divergência do `frontend.log` declarada. A saída do lote do OAR fica fora do
  pacote: o `.stdout` está vazio, e o `.stderr` só tem o aviso de que falta o `.bashrc`.
- **Restaurar os brutos:** [Restaurar e conferir](../../docs/campanhas.md#restaurar-e-conferir), com a conferência
  pelos manifestos.

## Verificações antes de comparar

| Verificação | Resultado |
|---|---|
| Blocos completos | 16 × 272 na GH200 e 10 × 272 nas RTX 4090, uma linha por configuração |
| Ordem e sementes | as da permutação do driver em todos os blocos |
| Mesmo problema e protocolo | 21 campos iguais nas 272 configurações: tamanho, passos, borda, formatos, grafo, aquecimento, região, bloco 32×8 e contração de FMA |
| Mesmo código | `git diff 5025528 e28a99c -- applications/` vazio; nvcc 12.9.86 nas duas |
| Estimador | reproduz as 528 razões do Fletcher da edição final do E3 (maior diferença em log de 4,6 × 10⁻¹⁰) e as 528 classes do bootstrap |
| Integridade | manifestos dos nós conferidos; o do job difere só no `frontend.log`, que recebia a linha final depois do hash (corrigido em `a787a93`) |
| Testes na GPU | 2 de 2 em cada nó |

Os binários de SM 9.0 e de SM 8.9 usam números diferentes de registradores em 9 estratégias (72 das 272
configurações). O código-fonte é o mesmo.

## Condições de medida

| | RTX 4090 (E3) | GH200 |
|---|---|---|
| Nós e blocos | `tupi4` e `tupi6`, 5 blocos cada | `hydra-1` a `hydra-4`, 4 blocos cada |
| Clock | orçamento de potência (DEC-081): trava calibrada de 2.625 MHz (`tupi4`) e 2.670 MHz (`tupi6`); memória a 10.251 MHz | sem trava: SM a 1.980 MHz, o máximo, e memória a 2.619 MHz em todas as linhas |
| Limite de potência | 450 W (`tupi4`) e 500 W (`tupi6`) | 900 W |
| Eventos de clock | limite de potência por software em 150 linhas (132 no `tupi4`), admitido pelo regime | nenhum |
| Temperatura | 42 a 71 °C | 40 a 67 °C |
| Potência | mediana de 253 W; pico de 460 e 499 W | mediana de 286 a 306 W por nó; pico de 500 a 521 W |
| Dispersão entre blocos do mesmo nó (mediana do DP do log-tempo) | 0,021% | 0,061% |
| Diferença entre nós (mediana da amplitude das médias) | 1,5% | 0,25% |

## Método

- **Medida:** tempo de kernels por simulação (`kernel_time_per_sim_s`), a medida primária do E3.
- **Estimador, igual nas duas arquiteturas:**
  - razão entre estratégias dentro do mesmo bloco e média geométrica entre os blocos;
  - IC percentil de bootstrap de blocos, com 10.000 réplicas (semente 20261210), reamostrando os blocos dentro de cada
    nó.
- **Classes:** SESOI de 5%, como no E3 (`classify_ratio`). A estratégia é mais rápida ou mais lenta com o IC de 95% inteiro
  além de 1 ∓ 0,05, e equivalente com o IC de 90% inteiro dentro de ±0,05.
- **Tempo absoluto:** razão das médias geométricas, GH200 / RTX 4090, por configuração, com bootstrap independente nas
  duas arquiteturas.
- **Código e entradas:** [`etapa3_gh200_compare.R`](../_tools/etapa3_gh200_compare.R), no commit `349e4ff`; os hashes das
  entradas estão em [`inputs.json`](../results/etapa3-gh200/inputs.json). A entrada das RTX 4090 é a edição final
  `6cf61841…` do E3, versionada em `experiments-results/precision-strategies-e3/` e reproduzível a partir dos brutos no
  Git LFS pelo `analysis/finalize.py`.

## Resultados

Tabelas e figuras em [`results/etapa3-gh200/`](../results/etapa3-gh200/).

### Tempo absoluto

![GH200 / RTX 4090 por estratégia e carga](../results/etapa3-gh200/fig1_tempo_absoluto.png)

| Grupo | Estratégias | GH200 / RTX 4090 |
|---|---|---|
| FP64 nativo | `fp64` | 0,19 a 0,26 |
| Tensor Cores e FP64 por INT8 em MMA ou DP4A | `tctf32`, `tc16h`, `tc16`, `dp4afp64`, `tcbf16`, `tc32control`, `bfp16tc16`, `tci8fp64` | 0,73 a 0,84 em todas as cargas |
| Formatos de 16 bits em CUDA Cores | `bf16`, `bf16nd`, `fp16nd`, `bf16t32`, `fp16ndsr`, `fp16t32`, `fp16ndk` | 1,25 a 1,32 em 120³; 0,88 a 0,97 em 536³ |
| FP32 escalar | `fp32`, `fp32diff`, `fp32nd` | 1,34 a 1,35 em 120³; 1,02 em 536³ |
| Emulações, ponto fixo, palavra dupla, aritmética dos Tensor Cores em CUDA Cores, expansões e `tci8crt` | as outras 15 | 1,10 a 1,56 em todas as cargas |

- **Onde a GH200 ganha:** o FP64 nativo roda 4 a 5 vezes mais rápido, e as estratégias de Tensor Core, 16 a 27% mais
  rápido.
- **Onde depende da carga:** nas estratégias escalares de 16 e 32 bits, a desvantagem da GH200 cai com a carga.
  - Em 120³, ela fica de 25 a 35% mais lenta.
  - Em 536³, os formatos de 16 bits ficam de 3 a 12% mais rápidos, e o FP32 escalar só 2% mais lento (mais lento em
    todas as cargas).
- **Onde perde em todas as cargas:** nas estratégias limitadas pelo cálculo em CUDA Cores. As razões ficam perto da
  razão dos clocks (2.625 a 2.670 MHz contra 1.980 MHz, ou seja, 1,33 a 1,35). A leitura causal fica para a sua
  revisão.

### Razões dentro de cada arquitetura

![Alternativas ao FP64 contra o FP64 nativo](../results/etapa3-gh200/fig2_alternativas_fp64.png)

- **Contra o FP32:**
  - A ordem das estratégias se mantém: τ_b de Kendall de 0,87 a 0,92 com as 34 estratégias, e de 0,93 a 0,96 sem o
    FP64.
  - As classes coincidem em 258 das 264 configurações. As 6 que mudam estão em 120³ e 184³: `fp16t32`, `bf16t32` e
    `fp16ndk` passam de equivalentes nas RTX 4090 (0,95 a 0,98) a mais rápidas na GH200 (0,88 a 0,95).
- **Contra o FP64:**
  - Na GH200, o FP64 nativo é cerca de 2 vezes mais lento que o FP32 (FP32/FP64 de 0,45 a 0,57); nas RTX 4090, é 9 a
    13 vezes mais lento (0,078 a 0,106).
  - Com isso, 121 das 264 configurações passam de mais rápidas que o FP64 nas RTX 4090 a mais lentas na GH200.
  - Na GH200, só o FP32 escalar e os formatos de 16 bits em CUDA Cores são mais rápidos que o FP64 em todas as cargas.
    Seis estratégias de Tensor Core o são em uma ou duas cargas, e as demais em nenhuma.

![Razões contra o FP32 nas duas arquiteturas](../results/etapa3-gh200/fig3_razoes_fp32.png)

### Pares das hipóteses do E3, só descritivos

| Par | RTX 4090 | GH200 | Leitura na GH200 |
|---|---|---|---|
| `tc16`/`tcs16` (H2) | 0,48 a 0,51 | 0,29 | mesma direção, ganho maior dos Tensor Cores |
| `tcbf16`/`tcsbf16` (H2) | 0,47 a 0,51 | 0,28 a 0,29 | idem |
| `dw32`/`fp64` (H3, Fletcher) | 0,48 a 0,88 | 3,2 a 5,0 | direção invertida: a palavra dupla perde para o FP64 nativo |

### Estado final entre arquiteturas

Os 4 blocos de cada hydra usaram as 4 primeiras sementes dos 5 blocos do E3, o que dá 1.088 grupos de mesma
estratégia, carga e semente.

- **Iguais bit a bit:** 24 das 34 estratégias, em todos os seus grupos. Entre elas estão o FP64, o FP32, a palavra dupla,
  as emulações, o ponto fixo, o SR e as reconstruções de FP64 por INT8.
- **Diferentes em todos os grupos:** 10 estratégias. São as 9 que usam MMA de ponto flutuante (`tc16`, `tc16h`, `tcbf16`,
  `tctf32`, `bfp16tc16`, `tcbf16x3`, `tcbf16x6`, `tcbf16x9`, `tctf32x3`) e o `bf16`.
- **Consequência:** o fatorial roda sem gravar o estado final, então a fidelidade dessas 10 foi medida num job à parte
  ([Fidelidade na GH200](#fidelidade-na-gh200)).

## Fidelidade na GH200

Mede se a diferença de estado final muda o erro contra o FP64. Entram as 10 estratégias com estado diferente e o
`fp32`, igual bit a bit nas duas arquiteturas, como controle. Nas outras 24, o estado final e a referência já são iguais
bit a bit nas duas arquiteturas, e a fidelidade não foi medida de novo.

- **Job:** OAR `2085855`, nó `hydra-4`, de 03h05 a 04h01 de 11/12 (Brasília), com código 0, na revisão `5229986` (modo
  `fidelity` do `frontend.sh` e do `node.sh`).
- **Driver:** [`etapa3_dev_driver.py`](../_tools/etapa3_dev_driver.py) `--fidelity --apps fletcher --only` com as 11
  estratégias, o mesmo passo da fidelidade do E3 nas RTX 4090:
  - referência FP64 da mesma GPU em cada carga;
  - candidatas em modo de validação, com o estado final de p e q gravado;
  - `stencil_compare` em p e em q.
- **Escopo:** 11 estratégias × 8 cargas, Fletcher TTI até t = 0,5 s, na semente do bloco 1, a mesma da fidelidade do
  E3. No fatorial, o estado dessas 11 não muda com a semente (só o do `fp16ndsr` muda).
- **Coleta:** as 88 tarefas e as 8 referências com código 0, sem valores não finitos; 2 de 2 testes na GPU.
- **Brutos:** `raw-output/etapa3-dev/gh200/run-2085855` (19 MB), conferidos pelos manifestos e idênticos à cópia em
  Lyon. Estão no Git LFS desde 11/12 como `run-2085855.tar.zst` (2,4 MB, `7b80d4f3…`, commit `990e1bf`). Os da
  fidelidade do E3 nas RTX 4090, que a comparação lê, também estão, como `etapa3-dev/<nó>/fid-*.tar.zst` (`tupi4`,
  `tupi5` e `tupi6`).
- **Análise:** [`etapa3_gh200_fidelity.R`](../_tools/etapa3_gh200_fidelity.R), no commit `0574b4c`; os hashes das
  entradas estão em [`inputs_fidelidade.json`](../results/etapa3-gh200/inputs_fidelidade.json).

### Verificações da fidelidade

| Verificação | Resultado |
|---|---|
| Execução completa | as 88 tarefas do plano, todas com código 0 |
| Mesma referência | o FP64 tem um só checksum por carga nas 32 execuções (1 na GH200 e 3 nas RTX 4090 por carga) |
| Controle | o `fp32` repete o estado e as 12 métricas de p e q das RTX 4090 em todas as cargas |
| Mesmo estado do fatorial | as 88 configurações têm o checksum do fatorial de tempo da GH200 na mesma semente |
| Pares | as 88 têm par na fidelidade do E3 |

### Erro contra o FP64

![L2 relativo de p nas duas arquiteturas](../results/etapa3-gh200/fig4_fidelidade_l2.png)

| Estratégia | L2 relativo de p nas RTX 4090 | GH200 / RTX 4090, L2 de p | GH200 / RTX 4090, L2 de q | Cargas que atendem a DEC-046, nas duas |
|---|---|---|---|---|
| `fp32` (controle) | 3,2 a 3,9 × 10⁻⁵ | 1 | 1 | 8 |
| `tcbf16x6` | 5,8 a 6,4 × 10⁻⁶ | 1,12 a 1,17 | 1,09 a 1,15 | 8 |
| `tcbf16x9` | 5,8 a 6,4 × 10⁻⁶ | 1,11 a 1,18 | 1,06 a 1,16 | 8 |
| `tctf32x3` | 3,9 a 4,3 × 10⁻⁵ | 0,96 | 0,96 a 0,97 | 8 |
| `tctf32` | 1,4 a 3,3 × 10⁻³ | 1,00 | 1,00 | 8 |
| `tcbf16x3` | 1,8 a 2,0 × 10⁻³ | 1,00 | 1,00 | 8 |
| `bfp16tc16` | 8,0 × 10⁻³ a 2,3 × 10⁻² | 0,98 a 1,01 | 0,99 a 1,02 | 8 |
| `tc16` | 8,1 × 10⁻³ a 2,3 × 10⁻² | 0,99 | 1,01 a 1,02 | 3 |
| `tc16h` | 8,0 × 10⁻³ a 2,3 × 10⁻² | 0,99 a 1,00 | 0,99 | 3 |
| `tcbf16` | 6,6 × 10⁻² a 0,24 | 0,99 a 1,04 | 0,99 a 1,00 | 0 |
| `bf16` | 8,9 × 10⁻² a 0,25 | 1,03 a 1,05 | 1,02 a 1,05 | 0 |

- **Em 8 das 10:** o L2 relativo fica a até 5% do das RTX 4090, em p e em q (razões de 0,96 a 1,05).
- **`tcbf16x6` e `tcbf16x9`:** o L2 de p fica 11 a 18% maior na GH200 (6 a 16% em q), de 6,8 a 7,1 × 10⁻⁶. Continua
  abaixo do L2 do `fp32` em todas as cargas.
- **DEC-046:** o resultado se repete nas 88 configurações. O `tc16` e o `tc16h` atendem nas 3 menores cargas; nas outras
  5, a razão por plano vale 1 nas duas arquiteturas, como nas RTX 4090.

## Limitações

- **Classe da validação:** é diagnóstico (DEC-080), sem pré-registro, e não serve de evidência no artigo.
- **Regimes de clock diferentes:** as RTX 4090 rodam com trava sob orçamento de potência, e a GH200 roda livre, no máximo
  de 1.980 MHz. A razão absoluta mistura arquitetura e ponto de operação.
- **Forma de bloco:** é a original do E3 (32×8) nas duas GPUs, sem ajuste para a GH200.
- **Plataformas diferentes além da GPU:**
  - Grace ARM64 e Ubuntu 24.04 contra i9-14900KF e Debian 12;
  - drivers 570 e 590;
  - binários de SM 9.0 e de SM 8.9.
- **Nós como fixos:** o bootstrap reamostra os blocos dentro de cada nó. Os IC não incluem a variação entre nós, de 1,5%
  nas RTX 4090 e 0,25% na GH200, e não generalizam para outras placas do mesmo modelo.
- **Fidelidade:** uma execução por configuração, numa semente e num nó. No fatorial, o estado dessas estratégias não
  muda com a semente nem entre as 4 GH200.

## Pendências

- A interpretação, que espera a sua revisão.
- A causa das diferenças de estado nas 9 estratégias com MMA de ponto flutuante e no `bf16`, e do L2 maior do
  `tcbf16x6` e do `tcbf16x9` na GH200, não foi investigada.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `verificacoes.csv`, `comparabilidade.csv`, `compilacao.csv`, `registradores.csv` | verificações, campos comparados, compilador e registradores |
| `condicoes_medida.csv`, `precisao_por_arquitetura.csv` | clock, memória, temperatura, potência, eventos e dispersão por nó |
| `tempo_absoluto.csv`, `tempo_absoluto_por_estrategia.csv` | GH200 / RTX 4090 por configuração e o resumo por estratégia |
| `razoes.csv`, `comparacao_razoes.csv`, `concordancia.csv`, `transicoes_de_classe.csv` | razões contra o FP32 e o FP64, classes e concordância |
| `pares_h2_h3.csv` | pares das hipóteses do E3 nas duas arquiteturas |
| `checksums_entre_arquiteturas.csv` | estado final igual ou diferente, por estratégia |
| `reproducao_edicao_e3.csv` | razões das RTX 4090 contra as da edição do E3 |
| `inputs.json`, `outputs.sha256` | entradas com hashes, commit do script e hashes das saídas |
| `fidelidade_verificacoes.csv`, `fidelidade_referencias.csv` | verificações da fidelidade e checksum da referência FP64 por carga |
| `fidelidade_entre_arquiteturas.csv`, `fidelidade_por_estrategia.csv` | L2 relativo, razão por plano e DEC-046 em p e q nas duas arquiteturas, por configuração e por estratégia |
| `inputs_fidelidade.json`, `outputs_fidelidade.sha256` | entradas, commit e hashes das saídas da fidelidade |
