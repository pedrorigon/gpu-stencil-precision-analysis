#pragma once

// Floating-point types of the device-side solver. Every kernel and device buffer
// takes its types from the active policy, so a precision experiment is a new
// policy struct plus a change to the `Precision` alias.
//
//   Field   - wave field (pc,qc)/(pp,qp) in global memory
//   Tile    - the XY plane staged in shared memory. Tile = Field keeps the tile
//             small and converts each neighbour as it is read; Tile = Compute
//             converts each element once, when the tile is filled.
//   Compute - stencil and right-hand-side arithmetic, including the Z register window
//   Model   - per-point model coefficients (ch1d*, v2*)
//
// Fp32 is the control: it reproduces fletcher-baseline kernel_type 11 bit for bit.
//
// [ADAPTAÇÃO, DEC-004] Políticas adicionais, escolhidas na compilação por -DFLETCHER_PRECISION=<nome>
// (um binário por política; o CMake do projeto constrói todas). FP16 não aparece em Compute nem em Model:
// v2px = vpz^2 (1 + 2 eps) ~ 1,3e7 excede o maior finito do FP16 (65504), e usá-lo exigiria reescrever a física
// em variáveis adimensionais. FP8 não é aplicado ao campo de onda: ele parte de zero e varia muitas ordens de
// grandeza no domínio, o que exigiria escala dinâmica a cada passo (mudança de algoritmo).
#if defined(__CUDACC__)
  #include <cuda_bf16.h>
  #include <cuda_fp16.h>
#elif defined(__HIPCC__)
  #include <hip/hip_bf16.h>
  #include <hip/hip_fp16.h>
#endif

struct Fp32 {
    using Field   = float;
    using Tile    = float;
    using Compute = float;
    using Model   = float;
    static constexpr const char* id = "fp32";
    static constexpr const char* names[4] = {"fp32", "fp32", "fp32", "fp32"};  // field, tile, compute, model
};

struct Fp64 {
    using Field   = double;
    using Tile    = double;
    using Compute = double;
    using Model   = double;
    static constexpr const char* id = "fp64";
    static constexpr const char* names[4] = {"fp64", "fp64", "fp64", "fp64"};
};

#if defined(__CUDACC__)
// Armazenamento do campo em 16 bits; o plano em memória compartilhada, o cálculo e o modelo em FP32.
struct Fp16s {
    using Field   = __half;
    using Tile    = float;
    using Compute = float;
    using Model   = float;
    static constexpr const char* id = "fp16s";
    static constexpr const char* names[4] = {"fp16", "fp32", "fp32", "fp32"};
};

struct Bf16s {
    using Field   = __nv_bfloat16;
    using Tile    = float;
    using Compute = float;
    using Model   = float;
    static constexpr const char* id = "bf16s";
    static constexpr const char* names[4] = {"bf16", "fp32", "fp32", "fp32"};
};

// BF16 em armazenamento, plano, cálculo e modelo (faixa dinâmica do FP32, 8 bits de significando).
struct Bf16 {
    using Field   = __nv_bfloat16;
    using Tile    = __nv_bfloat16;
    using Compute = __nv_bfloat16;
    using Model   = __nv_bfloat16;
    static constexpr const char* id = "bf16";
    static constexpr const char* names[4] = {"bf16", "bf16", "bf16", "bf16"};
};
#endif

#ifndef FLETCHER_PRECISION
#define FLETCHER_PRECISION Fp32
#endif
using Precision = FLETCHER_PRECISION;
