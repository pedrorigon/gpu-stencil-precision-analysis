# HotSpot3D — dossiê de contexto (fase de entendimento)

Este dossiê registra o fluxo implementado para HotSpot3D antes de qualquer julgamento de divergência, correção ou desempenho. Ele é uma leitura estática do código e dos testes; nenhum workload GPU foi executado nesta tarefa e nenhum arquivo de projeto foi alterado. As conclusões de contexto distinguem armazenamento (`S`), cálculo (`C`) e acumulação (`A`) porque o próprio programa os registra separadamente.

## Escopo e mapa de fontes

* Modelo e geração determinística de entradas: `src/hotspot3d/hotspot3d_model.hpp:L15-L98`.
* Tipos e conversões CUDA para caminhos absolutos/mistos: `src/hotspot3d/hotspot3d_precision.cuh:L13-L50`.
* Kernel absoluto nativo, kernel misto S/C/A, delta e Ozaki: `src/hotspot3d/hotspot3d_kernel.cuh:L21-L224`.
* Codecs de formato e forma de incremento: `src/hotspot3d/hotspot3d_codec.cuh:L37-L236`.
* Esquema Ozaki: `src/hotspot3d/hotspot3d_ozaki.cuh:L30-L179`.
* Dispatch, preparação de entrada, escalas/faixas, troca de buffers, metadados: `src/hotspot3d/hotspot3d_main.cu:L96-L138`, `L434-L600`, `L672-L839`, `L1007-L1066`.
* Referência CPU absoluta/mista: `src/hotspot3d/hotspot3d_cpu.cpp:L9-L90`.
* Formatos host e codecs de FP8: `src/hotspot3d/hotspot3d_formats.hpp:L16-L106`, `src/common/minifloat.hpp:L18-L150`.
* FP de poucos bits e sorteio determinístico: `src/common/lowbit_float.hpp:L41-L123`.
* Catálogo textual das 42 estratégias: `docs/07-catalogo-estrategias-metricas.md:L6-L57`.

Regra observada no catálogo: `d` denota forma de incremento, `s` armazenamento reduzido, `sr` arredondamento estocástico, `q` ponto fixo; FP64 é referência computacional e FP8 não é aritmética FP8 quando o cálculo é FP32 (`docs/07-catalogo-estrategias-metricas.md:L8-L10`).

## Inventário completo das 42 estratégias e dos caminhos S/C/A

### Caminho absoluto nativo/misto (10 estratégias)

| id | S | C | A | kernel selecionado | observação estrutural |
|---|---|---|---|---|---|
| `fp64` | F64 | F64 | F64 | `hotspot_opt1_kernel<double>` | referência nativa |
| `fp32` | F32 | F32 | F32 | `hotspot_opt1_kernel<float>` | controle Rodinia |
| `fp16s` | F16 | F32 | F32 | `hotspot_mixed_kernel<F16,F32,F32>` | só armazenamento reduzido |
| `bf16s` | BF16 | F32 | F32 | `hotspot_mixed_kernel<BF16,F32,F32>` | só armazenamento reduzido |
| `fp16` | F16 | F16 | F16 | `hotspot_mixed_kernel<F16,F16,F16>` | cálculo e acumulação FP16 |
| `fp16a32` | F16 | F16 | F32 | `hotspot_mixed_kernel<F16,F16,F32>` | cálculo FP16, acumulação FP32 |
| `bf16` | BF16 | BF16 | BF16 | `hotspot_mixed_kernel<BF16,BF16,BF16>` | cálculo e acumulação BF16 |
| `bf16a32` | BF16 | BF16 | F32 | `hotspot_mixed_kernel<BF16,BF16,F32>` | cálculo BF16, acumulação FP32 |
| `fp8e4m3s` | E4M3 | F32 | F32 | `hotspot_mixed_kernel<E4M3,F32,F32>` | FP8 só armazenamento, escala/offset |
| `fp8e5m2s` | E5M2 | F32 | F32 | `hotspot_mixed_kernel<E5M2,F32,F32>` | FP8 só armazenamento, escala/offset |

A tabela acima é a transcrição dos registros `STRATEGIES` e do dispatch em `hotspot3d_main.cu:L107-L117` e `L1015-L1025`. O booleano `UNIFORM` só é verdadeiro para S=C=A nativo (`L437-L442`); assim FP16/BF16/FP8 usam o caminho misto.

### Forma de incremento (31 estratégias)

Todos os modos abaixo usam `hotspot_delta_kernel<Cod>` (`hotspot3d_main.cu:L118-L135`, `L1034-L1065`), com `C=FP32` na soma do incremento e estado/potência no tipo `Cod::U`. O catálogo confirma S/C/A como `fp32/fp32/fp32` para `fp32d[sr]`, `fp16/fp32/fp32` para FP16, BF16 e FP8 `d[sr]`, `fp{7,6,5,4}/fp32/fp32` para low-bit e `q*/fp32/fp32` para q (`docs/07-catalogo-estrategias-metricas.md:L26-L56`).

* `fp32d`, `fp32dsr` → `F32DeltaCodec<false/true>`.
* `fp16d`, `fp16dsr` → `HwFpCodec<LayoutF16,false/true>`.
* `bf16d`, `bf16dsr` → `HwFpCodec<LayoutBF16,false/true>`.
* `fp8e4m3d`, `fp8e4m3dsr` → `HwFpCodec<LayoutE4M3,false/true>`.
* `fp8e5m2d`, `fp8e5m2dsr` → `HwFpCodec<LayoutE5M2,false/true>`.
* `fp7e3m3d[sr]` → `SoftFpCodec<3,3,SR>`.
* `fp6e2m3d[sr]` → `SoftFpCodec<2,3,SR>`.
* `fp6e3m2d[sr]` → `SoftFpCodec<3,2,SR>`.
* `fp5e2m2d[sr]` → `SoftFpCodec<2,2,SR>`.
* `fp5e3m1d[sr]` → `SoftFpCodec<3,1,SR>`.
* `fp4e2m1d[sr]` → `SoftFpCodec<2,1,SR>`.
* `q32d` → `FixedCodec<32,false>`.
* `q16d`, `q16dsr` → `FixedCodec<16,false/true>`.
* `q12dsr` → `FixedCodec<12,true>`.
* `q8d`, `q8dsr` → `FixedCodec<8,false/true>`.
* `q6dsr`, `q5dsr`, `q4dsr` → `FixedCodec<6/5/4,true>`.

O caminho usa faixas em unidades do armazenamento para converter a temperatura e a potência antes da primeira cópia (`hotspot3d_main.cu:L590-L611`); os coeficientes `src_a/src_b/amb` convertem a fonte e o ambiente para as mesmas unidades (`L596-L600`).

Para consulta direta, a expansão S/C/A dos 42 ids é:

| id | S | C | A | forma/kernel |
|---|---|---|---|---|
| `fp64` | F64 | F64 | F64 | absoluto / opt1 |
| `fp32` | F32 | F32 | F32 | absoluto / opt1 |
| `fp16s` | F16 | F32 | F32 | absoluto / misto |
| `bf16s` | BF16 | F32 | F32 | absoluto / misto |
| `fp16` | F16 | F16 | F16 | absoluto / misto |
| `fp16a32` | F16 | F16 | F32 | absoluto / misto |
| `bf16` | BF16 | BF16 | BF16 | absoluto / misto |
| `bf16a32` | BF16 | BF16 | F32 | absoluto / misto |
| `fp8e4m3s` | E4M3 | F32 | F32 | absoluto / misto + escala |
| `fp8e5m2s` | E5M2 | F32 | F32 | absoluto / misto + escala |
| `fp32d`, `fp32dsr` | F32 | F32 | F32 | delta / F32Delta |
| `fp16d`, `fp16dsr` | F16 | F32 | F32 | delta / HwFp |
| `bf16d`, `bf16dsr` | BF16 | F32 | F32 | delta / HwFp |
| `fp8e4m3d`, `fp8e4m3dsr` | E4M3 | F32 | F32 | delta / HwFp |
| `fp8e5m2d`, `fp8e5m2dsr` | E5M2 | F32 | F32 | delta / HwFp |
| `fp7e3m3d`, `fp7e3m3dsr` | FP7 E3M3 | F32 | F32 | delta / SoftFp |
| `fp6e2m3d`, `fp6e2m3dsr` | FP6 E2M3 | F32 | F32 | delta / SoftFp |
| `fp6e3m2d`, `fp6e3m2dsr` | FP6 E3M2 | F32 | F32 | delta / SoftFp |
| `fp5e2m2d`, `fp5e2m2dsr` | FP5 E2M2 | F32 | F32 | delta / SoftFp |
| `fp5e3m1d`, `fp5e3m1dsr` | FP5 E3M1 | F32 | F32 | delta / SoftFp |
| `fp4e2m1d`, `fp4e2m1dsr` | FP4 E2M1 | F32 | F32 | delta / SoftFp |
| `q32d` | Q32 | F32 | F32 | delta / Fixed |
| `q16d`, `q16dsr` | Q16 | F32 | F32 | delta / Fixed |
| `q12dsr` | Q12 | F32 | F32 | delta / Fixed |
| `q8d`, `q8dsr` | Q8 | F32 | F32 | delta / Fixed |
| `q6dsr` | Q6 | F32 | F32 | delta / Fixed |
| `q5dsr` | Q5 | F32 | F32 | delta / Fixed |
| `q4dsr` | Q4 | F32 | F32 | delta / Fixed |
| `oz64` | raw FP64 bits | FP32 slices | int64 | absoluto / Ozaki |

As células agrupadas na tabela representam dois ids quando aparecem com e sem `sr`; a contagem é 10 absolutas + 31 delta/q + `oz64` = 42 (`src/hotspot3d/hotspot3d_main.cu:L107-L138`).

### FP64 emulado (1 estratégia)

`oz64` aparece como `storage="fp64"`, `precision_compute="fp32-ozaki"`, `precision_accumulation="int64"`, `fp64_kind="emulated"` e kernel `hotspot_ozaki_kernel` no registro (`hotspot3d_main.cu:L827-L840`). O dispatch seleciona `run<Fmt::F32,Fmt::F32,Fmt::F32,OzakiCodec>` (`L1066`) e o tipo de array é `uint64_t` por `OzakiCodec::U` (`hotspot3d_ozaki.cuh:L162-L179`), contendo bits de FP64.

## Equação e invariantes do modelo

`compute_params<T>` calcula `dx,dy,dz,Cap,Rx,Ry,Rz`, `dt`, pesos de seis vizinhos e `cc=1-(2ce+2cn+3ct)` na ordem do modelo Rodinia (`hotspot3d_model.hpp:L24-L62`). `dt_scale` só multiplica `dt` quando diferente de 1 (`L35-L55`). O kernel absoluto avalia, por célula,

```text
T' = cc*T + cw*W + ce*E + cs*S + cn*N + cb*B + ct*Above + sdc*P + ct*80.
```

Os termos aparecem na mesma ordem no kernel (`hotspot3d_kernel.cuh:L38-L64`) e na referência CPU (`hotspot3d_cpu.cpp:L26-L33`). A forma de incremento documenta a mesma discretização como diferenças para o centro mais `sdc·P` e `ct·(amb−T)` (`hotspot3d_codec.cuh:L1-L12`) e implementa a ordem `cw,ce,cs,cn,cb,ct,fonte,constante,ambiente` em `delta_update` (`L195-L210`).

O programa aceita a execução apenas quando `nz≥2`, `nx,ny≥1`, `steps≥0`, volume `<2^40`; para os kernels nativos FP32/FP64 exige volume `<2^31` (`hotspot3d_main.cu:L235-L253`). A estabilidade operacional é definida por `P.cc>=0`; com `--allow-unstable` a pré-condição pode ser forçada (`L456-L464`). A afirmação de que pesos não negativos e mapa monótono seguem de `cc>=0` está no comentário e na seleção da faixa (`L456-L464`, `L590-L600`); não há uma segunda verificação explícita de cada peso.

Os contornos horizontais são de fluxo nulo por autocópia (`W/E/N/S`) nos quatro kernels (`hotspot3d_kernel.cuh:L33-L36`, `L95-L99`, `L150-L153`, `L193-L196`). O kernel absoluto/misto percorre o eixo z com três registradores e reutiliza a camada nas faces (`L38-L65`, `L113-L137`); delta/Ozaki usam índices `b/t` equivalentes apenas na referência CPU (`hotspot3d_codec.cuh:L223-L236`, `hotspot3d_ozaki.cuh:L147-L159`).

O grid é arredondado para cima e cada kernel elimina `i>=nx` ou `j>=ny` (`hotspot3d_main.cu:L622-L623`; `hotspot3d_kernel.cuh:L26-L29`, `L77-L80`, `L144-L147`, `L187-L190`). Depois de cada lançamento os ponteiros são trocados; o estado final copiado é `tIn_d`, não `tOut_d` (`hotspot3d_main.cu:L712-L732`).

## Separação armazenamento/cálculo/acumulação

`run<S,C,A,Cod>` define `DS`/`HB` pelo codec ou pelo formato de armazenamento e escolhe `PT` (double se codec ou C=F64, float nos demais) para os coeficientes (`hotspot3d_main.cu:L431-L447`). No caminho misto, o host arredonda cada parâmetro para C (`rnd(C,...)`, `L470-L475`) e o dispositivo:

* carrega S→C, aplicando `ScaleCodec` para FP8 (`hotspot3d_kernel.cuh:L81-L84`);
* calcula cada produto em C e converte o termo para A (`L85-L89`);
* soma na variável A e converte A→S ao armazenar, novamente aplicando escala para FP8 (`L100-L111`).

As conversões nativas são `__half2float`, `__bfloat162float`, construtores FP8 e `__float2half_rn`/`__float2bfloat16_rn`; FP8 usa construtor com comentário de saturação ao maior finito (`hotspot3d_precision.cuh:L25-L47`). A semântica host equivalente é `encode/decode` em `hotspot3d_formats.hpp:L41-L94`, incluindo FP8 `RN_sat((x-offset)*scale)`.

No caminho absoluto nativo, o tipo `T` é simultaneamente armazenamento, cálculo e acumulação (`hotspot3d_kernel.cuh:L4-L7`, `L21-L24`), com `fp64/fp32` selecionados por `UNIFORM` (`hotspot3d_main.cu:L439-L442`, `L1015-L1025`). No delta, os produtos e somas do incremento são explicitamente FP32, mesmo para codecs FP16/BF16/low-bit/q (`hotspot3d_codec.cuh:L195-L210`); a quantização ocorre na etapa `K::step`.

## Faixas, escalas e conversões

### FP8 absoluto

Para `SCALED`, os limites de temperatura/potência são obtidos da entrada real ou dos intervalos conhecidos do gerador sintético (`hotspot3d_main.cu:L559-L582`). `make_scale_codec` escolhe offset no centro e escala potência de 2 baseada em `headroom·fmt_max/dev` (`src/common/minifloat.hpp:L127-L147`); a conversão aplica `(x-offset)*scale`, e a leitura faz `stored*inv_scale+offset` (`src/hotspot3d_formats.hpp:L51-L61`, `L84-L94`). O estado final registra escalas, offsets e contagem de saturações (`hotspot3d_main.cu:L840-L856`, `L977-L989`).

### Delta low-bit/q

Para codecs de incremento, a faixa de temperatura estende o intervalo inicial com os dois equilíbrios `ambient + sdc·P/ct` (`hotspot3d_main.cu:L590-L600`) e acrescenta `slack=1e-9·(hi-lo)`. `fp_range` centraliza o intervalo e calcula `lsb` como potência de 2, limitando `fmt_max` a 16384 para evitar somas FP32 fora da faixa (`hotspot3d_codec.cuh:L49-L58`). Ponto fixo usa `offset=lo`, `lsb=(hi-lo)/kMax` (`L141-L145`); `FixedCodec` representa valor como inteiro sem sinal, calcula diferença por subtração modular convertida a `int32`, soma o delta e satura em `[0,kMax]` (`L120-L158`).

`delta_update` usa `K::value(m)` como centro, diferenças codificadas dos seis vizinhos, fonte e ambiente (`hotspot3d_codec.cuh:L197-L210`). O armazenamento inicial é codificado na faixa com RN ou SR; para cada campo SR recebe uma sequência de bits diferente (`hotspot3d_main.cu:L603-L615`).

### Arredondamento e sorteio

`MiniFloat::encode` implementa RN-even e, quando solicitado, saturação ao maior finito (`src/common/minifloat.hpp:L84-L109`). O codec low-bit genérico implementa RN-even ou escolha estocástica entre vizinhos, com saturação do código (`src/common/lowbit_float.hpp:L85-L109`). `rounding_bits(cell,step_key)` é um hash determinístico de célula e passo (`L41-L56`), portanto o sorteio não depende da ordem das threads.

O kernel delta deriva `step_key=mix32(step+1)` e `r=rounding_bits(c,key)` (`hotspot3d_kernel.cuh:L155-L158`); a referência CPU usa a mesma chave e função (`hotspot3d_codec.cuh:L221-L231`). O F32-SR calcula o erro de `vm+delta` via decomposição de TwoSum, estima a fração da ULP e escolhe o vizinho de acordo com o sinal (`hotspot3d_codec.cuh:L160-L193`).

## Caminho Ozaki

`ozaki_fixed` converte bits de FP64 positivos em unidades fixas com LSB `2^-53` (e deslocamento opcional para potência), ignorando subnormais (`hotspot3d_ozaki.cuh:L41-L48`). `ozaki_slices` extrai seis fatias de 10 bits (`L50-L59`); `ozaki_to_bits` converte a soma inteira de volta a FP64 com RN-even (`L61-L82`).

`ozaki_update` fatia sete temperaturas e a potência, faz para cada par de fatias permitido (`a+b<=6`) um produto escalar de oito termos em FP32, converte a soma inteira e acumula com peso de potência de dois; os pares descartados são inferiores à resolução declarada (`L84-L111`). `ozaki_coeffs` fatia sete pesos, reescala `sdc` por potências de dois até ficar abaixo de 0,5 e guarda `ct*amb` em unidades `2^-53` (`L113-L139`).

O estado no kernel é `uint64_t` contendo bits de FP64; `hotspot_ozaki_kernel` mantém o percurso, contornos e rotação do eixo z sem instruções FP64 explícitas na fonte (`hotspot3d_kernel.cuh:L184-L224`). A referência CPU chama a mesma `ozaki_update` (`hotspot3d_ozaki.cuh:L141-L160`), enquanto `tests/numerical/minifloat_check.cu:L119-L157` compara casos aleatórios contra uma soma inteira em `__int128` e verifica fatias inteiras.

## Sorteio, entrada e metadados

Entradas sintéticas são `T=320+20·U` e `P=U`, com `U` derivado de `splitmix64(seed,field,index)` (`hotspot3d_model.hpp:L65-L95`). O tipo-fonte é double para codecs/F64 e float nos demais (`hotspot3d_main.cu:L444-L446`); a entrada é codificada em S ou em unidades de faixa antes da cópia H2D (`L537-L615`).

O resultado JSON registra precisão S/C/A, forma (`absolute`/`delta`), arredondamento, tipo de kernel, escalas, tipo de coeficiente, volume, passos, bytes e estatísticas de saída (`hotspot3d_main.cu:L827-L839`, `L858-L913`, `L960-L989`). Isso permite reconstruir a política efetiva sem inferir apenas pelo nome da estratégia.

## Validação já codificada nos testes

* **Referência algebraicamente independente (parcial):** `test_hotspot3d_analytic.py` calcula a recorrência de campo uniforme e o balanço global usando `Fraction`/`math.fsum` a partir dos coeficientes registrados (`tests/correctness/test_hotspot3d_analytic.py:L1-L16`, `L29-L63`, `L64-L92`). Cobre somente FP32/FP64 absolutos, não os 42 codecs.
* **Oracle CPU que espelha o kernel:** `--cpu-check` executa `cpu_reference`, `cpu_reference_mixed`, `cpu_reference_delta` ou `cpu_reference_ozaki` selecionados pelo mesmo dispatch (`src/hotspot3d/hotspot3d_main.cu:L785-L809`). `test_hotspot3d_cpu_bitwise.py` exige igualdade bit a bit no build sem FMA e limite de ULP no build com FMA (`tests/correctness/test_hotspot3d_cpu_bitwise.py:L1-L14`, `L21-L45`).
* **Cobertura dos 32 codecs estendidos:** `test_hotspot3d_extended.py` enumera 31 ids `d/dsr` mais `oz64`, verifica CPU/GPU, determinismo, aquecimento, memória/estado finito, erros contra FP64, SR, Ozaki sem instrução FP64 em PTX e faixa q (`tests/correctness/test_hotspot3d_extended.py:L21-L89`). A comparação CPU/GPU usa o mesmo codec compartilhado; as verificações contra FP64 e PTX são eixos separados.
* **Conversões e Ozaki em nível de biblioteca:** `minifloat_check.cu` compara tabela host com `fp_encode/fp_decode`, conversões CUDA e padrões completos; SR verifica média sem viés, e Ozaki usa soma em `__int128` (`tests/numerical/minifloat_check.cu:L73-L117`, `L119-L157`, `L218-L301`).
* **Sanitização estrutural:** `test_hotspot3d_sanitizer.py` cobre memcheck/initcheck em subset de modos, grids não divisíveis e `nz=2` (`tests/correctness/test_hotspot3d_sanitizer.py:L18-L26`). `test_hotspot3d_modes.py` cobre determinismo, checkpoints, metadados e bytes (`tests/correctness/test_hotspot3d_modes.py:L17-L90`).

## Adequação estrutural para Tensor Cores (fatos de contexto)

Não há `wmma`, `mma.sync`, `ldmatrix`, memória compartilhada ou API Tensor Core em `src/hotspot3d`/`src/common` (busca estática; nenhum resultado de código-fonte contém esses tokens). Os quatro kernels são percursos escalares por célula; cada atualização tem sete vizinhos, uma fonte e um termo ambiente, com ramos de contorno e rotação z (`hotspot3d_kernel.cuh:L21-L65`, `L67-L137`, `L139-L182`, `L184-L224`).

Consequentemente, um caminho Tensor Core teria de introduzir uma transformação de dados/operador que não existe neste código: agrupar várias células e passos em tiles densos, prover halos e tratar fronteiras; os coeficientes `ce,cw,...` são escalares globais por execução (`hotspot3d_model.hpp:L24-L62`), mas a potência `P[c]` é variável por célula e entra como termo adicional (`hotspot3d_kernel.cuh:L41-L42`, `L108-L109`). A presença de pesos constantes é favorável a uma matriz fixa, enquanto a fonte variável e as fronteiras não são representadas por um GEMM denso neste caminho. Isso é apenas uma restrição estrutural; benefício de desempenho e mapeamento WMMA permanecem [PENDENTE].

Ozaki organiza cada atualização como muitos produtos parciais de 8 termos por par de fatias (`hotspot3d_ozaki.cuh:L97-L108`), mas nenhum lote entre células é formado e não há chamada Tensor Core. A própria documentação registra que o esquema atual não é produto de matrizes densas (`src/hotspot3d/hotspot3d_ozaki.cuh:L1-L13`; `docs/06-decisoes-e-pendencias.md:L828-L830`).

## Assunções e perguntas abertas (para a fase de investigação)

1. **[PENDENTE] Semântica exata de FMA no caminho misto/delta:** os testes no build `-fmad=false` estabelecem a referência sem contração, mas o efeito de FMA no kernel misto e no `delta_update` de produção não é provado por uma inspeção PTX aqui (`tests/correctness/test_hotspot3d_cpu_bitwise.py:L1-L14`, `L33-L45`).
2. **[PENDENTE] Coerência de escala fora do intervalo inicial:** `make_scale_codec` usa limites da entrada e `storage_headroom`; a evolução posterior e a contagem de saturação só são observadas em `result.json` (`src/common/minifloat.hpp:L135-L147`, `src/hotspot3d/hotspot3d_main.cu:L849-L856`, `L977-L989`).
3. **[PENDENTE] Exatidão do limite de faixa q/low-bit para todos os `dt_scale`, fontes e malhas:** o programa deriva uma faixa usando `cc>=0` e `ct`, mas não verifica analiticamente cada caminho após arredondamento (`hotspot3d_main.cu:L590-L600`).
4. **[PENDENTE] Compatibilidade bit a bit host/device de formatos low-bit:** `minifloat_check` valida `fp_encode` contra tabela para quatro layouts, mas os codecs E3M3/E2M3/E3M2/E3M1/E2M2/E2M1 não têm conversor CUDA nativo e só são testados por CPU/GPU compartilharem `lowbit_float.hpp` (`tests/numerical/minifloat_check.cu:L73-L99`, `tests/correctness/test_hotspot3d_extended.py:L21-L46`).
5. **[PENDENTE] Independência do oracle:** as comparações GPU/CPU de `d/dsr`, q e Ozaki chamam as mesmas funções de codec; a validação algebraicamente independente cobre apenas FP32/FP64 absolutos e propriedades Ozaki específicas (`src/hotspot3d/hotspot3d_main.cu:L785-L809`, `tests/correctness/test_hotspot3d_analytic.py:L35-L92`, `tests/numerical/minifloat_check.cu:L119-L157`).
6. **[PENDENTE] Sinal/domínio de Ozaki:** `ozaki_fixed` e `ozaki_split_weight` operam em valores positivos (`hotspot3d_ozaki.cuh:L41-L59`, `L113-L119`); as entradas/modelo atuais geram temperatura e potência não negativas (`hotspot3d_model.hpp:L91-L95`). Não há caso de coeficiente/estado negativo documentado nesta etapa.
7. **[PENDENTE] Mapeamento Tensor Core:** não existe kernel tensorial, layout de halo, escolha de tile, caminho de precisão ou medição correspondente no repositório; qualquer avaliação deve ser um desenho separado, preservando estes kernels convencionais (`rg` sem ocorrências em `src/hotspot3d`, `hotspot3d_kernel.cuh:L21-L224`).

## Índice dos registros de função

* [`record-kernel-absolute.md`](record-kernel-absolute.md)
* [`record-kernel-mixed.md`](record-kernel-mixed.md)
* [`record-kernel-delta.md`](record-kernel-delta.md)
* [`record-kernel-ozaki.md`](record-kernel-ozaki.md)
* [`record-codecs-ranges.md`](record-codecs-ranges.md)
* [`record-precision-conversions.md`](record-precision-conversions.md)
* [`record-dispatch-inputs.md`](record-dispatch-inputs.md)
* [`record-tests-oracles.md`](record-tests-oracles.md)

