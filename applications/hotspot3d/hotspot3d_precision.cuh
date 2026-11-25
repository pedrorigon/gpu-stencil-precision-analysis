// Formatos do HotSpot3D no dispositivo (DEC-004): tipo CUDA de cada formato e conversões com a mesma
// semântica de hotspot3d_formats.hpp (RN; FP8 com saturação, via construtores do CUDA).
#pragma once

#include <cuda_bf16.h>
#include <cuda_fp16.h>
#include <cuda_fp8.h>

#include "hotspot3d_formats.hpp"

namespace hotspot3d {

template <Fmt F> struct DevT_;
template <> struct DevT_<Fmt::F64> { using type = double; };
template <> struct DevT_<Fmt::F32> { using type = float; };
template <> struct DevT_<Fmt::F16> { using type = __half; };
template <> struct DevT_<Fmt::BF16> { using type = __nv_bfloat16; };
template <> struct DevT_<Fmt::E4M3> { using type = __nv_fp8_e4m3; };
template <> struct DevT_<Fmt::E5M2> { using type = __nv_fp8_e5m2; };
template <Fmt F> using DevT = typename DevT_<F>::type;

static_assert(sizeof(DevT<Fmt::F16>) == sizeof(HostBits<Fmt::F16>) && sizeof(DevT<Fmt::E4M3>) == 1,
              "tipos do dispositivo e do host devem ter o mesmo tamanho");

template <Fmt F>
__host__ __device__ __forceinline__ float to_f32(DevT<F> x) {
    if constexpr (F == Fmt::F32) return x;
    else if constexpr (F == Fmt::F64) return static_cast<float>(x);
    else if constexpr (F == Fmt::F16) return __half2float(x);
    else if constexpr (F == Fmt::BF16) return __bfloat162float(x);
    else return static_cast<float>(x);  // FP8 -> float é exato
}

template <Fmt F>
__host__ __device__ __forceinline__ DevT<F> from_f32(float x) {
    if constexpr (F == Fmt::F32) return x;
    else if constexpr (F == Fmt::F64) return static_cast<double>(x);
    else if constexpr (F == Fmt::F16) return __float2half_rn(x);
    else if constexpr (F == Fmt::BF16) return __float2bfloat16_rn(x);
    else return DevT<F>(x);  // FP8: RN com saturação para o maior finito
}

// Conversão entre formatos de cálculo/acumulação (identidade quando iguais; FP16/BF16 -> FP32 é exata).
template <Fmt To, Fmt From>
__device__ __forceinline__ DevT<To> cvt(DevT<From> x) {
    if constexpr (To == From) return x;
    else return from_f32<To>(to_f32<From>(x));
}

}  // namespace hotspot3d
