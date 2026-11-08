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
// [ADAPTAÇÃO, DEC-028] Políticas estendidas: FP8 sem escala no campo (mede a limitação acima, em vez de supô-la),
// modelo em BF16 com cálculo em FP32 (o modelo ocupa a maior parte da memória) e arredondamento estocástico na escrita
// do campo (`stochastic`).
#if defined(__CUDACC__)
  #include <cuda_bf16.h>
  #include <cuda_fp16.h>
  #include <cuda_fp8.h>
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
    static constexpr bool stochastic = false;
};

struct Fp64 {
    using Field   = double;
    using Tile    = double;
    using Compute = double;
    using Model   = double;
    static constexpr const char* id = "fp64";
    static constexpr const char* names[4] = {"fp64", "fp64", "fp64", "fp64"};
    static constexpr bool stochastic = false;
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
    static constexpr bool stochastic = false;
};

struct Bf16s {
    using Field   = __nv_bfloat16;
    using Tile    = float;
    using Compute = float;
    using Model   = float;
    static constexpr const char* id = "bf16s";
    static constexpr const char* names[4] = {"bf16", "fp32", "fp32", "fp32"};
    static constexpr bool stochastic = false;
};

// BF16 em armazenamento, plano, cálculo e modelo (faixa dinâmica do FP32, 8 bits de significando).
struct Bf16 {
    using Field   = __nv_bfloat16;
    using Tile    = __nv_bfloat16;
    using Compute = __nv_bfloat16;
    using Model   = __nv_bfloat16;
    static constexpr const char* id = "bf16";
    static constexpr const char* names[4] = {"bf16", "bf16", "bf16", "bf16"};
    static constexpr bool stochastic = false;
};

// Estendidas (DEC-028): plano, cálculo e acumulação em FP32 em todas.
template <class FieldT, class ModelT, bool SR>
struct ExtendedPolicy {
    using Field   = FieldT;
    using Tile    = float;
    using Compute = float;
    using Model   = ModelT;
    static constexpr bool stochastic = SR;
};
struct Fp8e4m3s : ExtendedPolicy<__nv_fp8_e4m3, float, false> {
    static constexpr const char* id = "fp8e4m3s";
    static constexpr const char* names[4] = {"fp8-e4m3", "fp32", "fp32", "fp32"};
};
struct Fp8e5m2s : ExtendedPolicy<__nv_fp8_e5m2, float, false> {
    static constexpr const char* id = "fp8e5m2s";
    static constexpr const char* names[4] = {"fp8-e5m2", "fp32", "fp32", "fp32"};
};
struct Fp32mbf16 : ExtendedPolicy<float, __nv_bfloat16, false> {
    static constexpr const char* id = "fp32mbf16";
    static constexpr const char* names[4] = {"fp32", "fp32", "fp32", "bf16"};
};
struct Fp16smbf16 : ExtendedPolicy<__half, __nv_bfloat16, false> {
    static constexpr const char* id = "fp16smbf16";
    static constexpr const char* names[4] = {"fp16", "fp32", "fp32", "bf16"};
};
struct Bf16smbf16 : ExtendedPolicy<__nv_bfloat16, __nv_bfloat16, false> {
    static constexpr const char* id = "bf16smbf16";
    static constexpr const char* names[4] = {"bf16", "fp32", "fp32", "bf16"};
};
struct Fp16ssr : ExtendedPolicy<__half, float, true> {
    static constexpr const char* id = "fp16ssr";
    static constexpr const char* names[4] = {"fp16", "fp32", "fp32", "fp32"};
};
struct Bf16ssr : ExtendedPolicy<__nv_bfloat16, float, true> {
    static constexpr const char* id = "bf16ssr";
    static constexpr const char* names[4] = {"bf16", "fp32", "fp32", "fp32"};
};
#endif

#ifndef FLETCHER_PRECISION
#define FLETCHER_PRECISION Fp32
#endif
using Precision = FLETCHER_PRECISION;
