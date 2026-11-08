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
  #include <type_traits>
  #include "lowbit_field.hpp"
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

// Formatos de 4 a 8 bits e ponto fixo com escala estática (lowbit_field.hpp); sufixo z: com escala; sr: estocástico.
#define FLETCHER_LOWBIT(NAME, ID, STORAGE, SR, ...)                                  \
    struct NAME : ExtendedPolicy<fletcher_field::ScaledField<__VA_ARGS__>, float, SR> { \
        static constexpr const char* id = ID;                                        \
        static constexpr const char* names[4] = {STORAGE, "fp32", "fp32", "fp32"};   \
    };
using FF_E4M3 = fletcher_field::NativeFp8<__nv_fp8_e4m3, stencil::LayoutE4M3>;
using FF_E5M2 = fletcher_field::NativeFp8<__nv_fp8_e5m2, stencil::LayoutE5M2>;
FLETCHER_LOWBIT(Fp8e4m3z, "fp8e4m3z", "fp8-e4m3", false, FF_E4M3)
FLETCHER_LOWBIT(Fp8e4m3zsr, "fp8e4m3zsr", "fp8-e4m3", true, FF_E4M3)
FLETCHER_LOWBIT(Fp8e5m2z, "fp8e5m2z", "fp8-e5m2", false, FF_E5M2)
FLETCHER_LOWBIT(Fp8e5m2zsr, "fp8e5m2zsr", "fp8-e5m2", true, FF_E5M2)
FLETCHER_LOWBIT(Fp7e3m3z, "fp7e3m3z", "fp7-e3m3", false, fletcher_field::SoftFp<3, 3>)
FLETCHER_LOWBIT(Fp7e3m3zsr, "fp7e3m3zsr", "fp7-e3m3", true, fletcher_field::SoftFp<3, 3>)
FLETCHER_LOWBIT(Fp6e2m3z, "fp6e2m3z", "fp6-e2m3", false, fletcher_field::SoftFp<2, 3>)
FLETCHER_LOWBIT(Fp6e2m3zsr, "fp6e2m3zsr", "fp6-e2m3", true, fletcher_field::SoftFp<2, 3>)
FLETCHER_LOWBIT(Fp6e3m2z, "fp6e3m2z", "fp6-e3m2", false, fletcher_field::SoftFp<3, 2>)
FLETCHER_LOWBIT(Fp6e3m2zsr, "fp6e3m2zsr", "fp6-e3m2", true, fletcher_field::SoftFp<3, 2>)
FLETCHER_LOWBIT(Fp5e2m2z, "fp5e2m2z", "fp5-e2m2", false, fletcher_field::SoftFp<2, 2>)
FLETCHER_LOWBIT(Fp5e2m2zsr, "fp5e2m2zsr", "fp5-e2m2", true, fletcher_field::SoftFp<2, 2>)
FLETCHER_LOWBIT(Fp5e3m1z, "fp5e3m1z", "fp5-e3m1", false, fletcher_field::SoftFp<3, 1>)
FLETCHER_LOWBIT(Fp5e3m1zsr, "fp5e3m1zsr", "fp5-e3m1", true, fletcher_field::SoftFp<3, 1>)
FLETCHER_LOWBIT(Fp4e2m1z, "fp4e2m1z", "fp4-e2m1", false, fletcher_field::SoftFp<2, 1>)
FLETCHER_LOWBIT(Fp4e2m1zsr, "fp4e2m1zsr", "fp4-e2m1", true, fletcher_field::SoftFp<2, 1>)
FLETCHER_LOWBIT(Q32, "q32", "q32", false, fletcher_field::Fixed<32>)
FLETCHER_LOWBIT(Q16, "q16", "q16", false, fletcher_field::Fixed<16>)
FLETCHER_LOWBIT(Q16sr, "q16sr", "q16", true, fletcher_field::Fixed<16>)
FLETCHER_LOWBIT(Q12sr, "q12sr", "q12", true, fletcher_field::Fixed<12>)
FLETCHER_LOWBIT(Q8, "q8", "q8", false, fletcher_field::Fixed<8>)
FLETCHER_LOWBIT(Q8sr, "q8sr", "q8", true, fletcher_field::Fixed<8>)
FLETCHER_LOWBIT(Q6sr, "q6sr", "q6", true, fletcher_field::Fixed<6>)
FLETCHER_LOWBIT(Q5sr, "q5sr", "q5", true, fletcher_field::Fixed<5>)
FLETCHER_LOWBIT(Q4sr, "q4sr", "q4", true, fletcher_field::Fixed<4>)
#undef FLETCHER_LOWBIT

// FP64 emulado por pares de FP32, sem instrução FP64 no kernel (estado em 8 bytes, como o FP64 nativo).
struct Dw32 {
    using Field   = fletcher_field::DW32;
    using Tile    = fletcher_field::DW32;
    using Compute = fletcher_field::DW32;
    using Model   = float;
    static constexpr const char* id = "dw32";
    static constexpr const char* names[4] = {"dw32", "dw32", "dw32", "fp32"};
    static constexpr bool stochastic = false;
};
#endif

#ifndef FLETCHER_PRECISION
#define FLETCHER_PRECISION Fp32
#endif
using Precision = FLETCHER_PRECISION;
