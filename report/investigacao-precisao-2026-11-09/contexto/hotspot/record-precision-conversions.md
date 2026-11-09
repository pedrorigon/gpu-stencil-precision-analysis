## `to_f32`, `from_f32` e `cvt` em `src/hotspot3d/hotspot3d_precision.cuh` (L25-L50)

**Purpose:** Fixar os tipos device e as conversões usadas pelo kernel misto, sem dependência da representação host.

**Inputs & Assumptions:**
- `DevT<F>` mapeia F64→`double`, F32→`float`, F16→`__half`, BF16→`__nv_bfloat16`, E4M3/E5M2→tipos FP8 CUDA (`L13-L20`).
- Os tipos device e host têm o mesmo tamanho para FP16 e FP8, verificado por `static_assert` (`L22-L23`).

**Outputs & Effects:**
- `to_f32` converte qualquer tipo para float, usando intrínsecas CUDA para half/bfloat16 e cast para FP8 (`L25-L32`).
- `from_f32` converte float para o formato destino com RN para FP16/BF16 e construtor FP8 (`L34-L41`).
- `cvt<To,From>` retorna identidade quando os tipos coincidem; em outros casos faz From→float→To (`L43-L48`).

**Block-by-Block:**

```cpp
// L26-L32
if constexpr (F == Fmt::F32) return x;
else if constexpr (F == Fmt::F64) return static_cast<float>(x);
else if constexpr (F == Fmt::F16) return __half2float(x);
else if constexpr (F == Fmt::BF16) return __bfloat162float(x);
else return static_cast<float>(x);
```
- **What:** Decodifica armazenamento/calculo para FP32.
- **Why here:** O caminho misto usa FP32 como ponte comum para formatos diferentes.
- **Assumes:** Conversão FP8→float é exata para todos os códigos finitos; comentário da implementação declara essa propriedade (`L29-L32`).
- **Establishes:** Um valor C/A pode ser materializado em float antes de outra conversão.

```cpp
// L35-L41
if constexpr (F == Fmt::F32) return x;
else if constexpr (F == Fmt::F64) return static_cast<double>(x);
else if constexpr (F == Fmt::F16) return __float2half_rn(x);
else if constexpr (F == Fmt::BF16) return __float2bfloat16_rn(x);
else return DevT<F>(x);
```
- **What:** Codifica float no formato device com RN/saturação da biblioteca CUDA.
- **Why here:** `store` e coeficientes precisam de uma política única para cada formato.
- **Assumes:** Construtores FP8 selecionados pela versão CUDA fazem RN com saturação ao maior finito, conforme comentário (`L40-L41`).
- **Establishes:** Conversões de armazenamento e coeficientes são efetuadas no tipo pedido, não em bits host.

**Cross-Function Dependencies:**
- `hotspot_mixed_kernel` chama `to_f32/from_f32/cvt` em `load`, `term` e `store` (`hotspot3d_kernel.cuh:L81-L89`, `L100-L111`).
- `run` usa `from_f32<C>` para coeficientes device (`hotspot3d_main.cu:L470-L472`).
- Host usa `rnd`, `encode`, `decode` em `hotspot3d_formats.hpp:L41-L94`; testes de conversão CUDA/host estão em `tests/numerical/minifloat_check.cu:L218-L301`.

**Open Questions:**
- [PENDENTE] Não há código explícito para controle de flush-to-zero, modo de exceção ou saturação de FP16/BF16; qualquer diferença de arquitetura/flags deve ser observada em PTX/execução (`L34-L41`).
- [PENDENTE] A semântica de FP8 em hardware depende do construtor CUDA disponível; os testes cobrem a biblioteca, mas não todos os valores com as escalas HotSpot3D (`tests/numerical/minifloat_check.cu:L218-L301`).

