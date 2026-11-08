// Estratégias estendidas do HotSpot3D (DEC-028): armazenamento em formatos de 4 a 32 bits, cálculo em FP32 na forma de
// incremento (delta) e arredondamento ao mais próximo ou estocástico. Mesma discretização do original: com
//   cc = 1 - (2 ce + 2 cn + 3 ct) e cw = ce, cs = cn, cb = ct,
// a soma do kernel original é algebricamente igual a
//   T' = T + ce (TE - T) + cw (TW - T) + cn (TN - T) + cs (TS - T) + ct (TA - T) + cb (TB - T) + ct (amb - T) + sdc P.
// A forma de incremento só muda a ordem das operações em ponto flutuante: as diferenças entre vizinhos são pequenas e,
// em ponto fixo, exatas, e o incremento não é arredondado junto com o valor absoluto da temperatura.
//
// Valor armazenado v (float nas unidades do formato) e temperatura: T = offset + v * lsb, com o intervalo
// [lo, hi] conhecido antes da execução: com cc >= 0 a atualização é combinação convexa, então
//   min(T0, amb + sdc Pmin / ct) <= T <= max(T0, amb + sdc Pmax / ct)
// em todos os passos (make_range no programa principal). Nenhuma estimativa vem da solução.
//
// Interface de um codec K: U (tipo do array), kStochastic, value(u), diff(a, m, vm), step(m, vm, delta, r); no host,
// make_range(lo, hi), to_units(valor em unidades, r), from_units(u), saturated(u) e storage_name().
#pragma once

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <type_traits>
#include <utility>

#include <cuda_bf16.h>
#include <cuda_fp16.h>
#include <cuda_fp8.h>

#include "lowbit_float.hpp"

namespace hotspot3d {

using stencil::FpSpecials;

#define HS3D_HD __host__ __device__ __forceinline__

// Coeficientes do incremento, em FP32 e nas unidades do armazenamento. Fonte: src_a * P_armazenado + src_b.
struct DeltaCoeffs {
    float ce, cw, cn, cs, ct, cb;
    float src_a, src_b;
    float amb;
};

// T = offset + v * lsb.
struct CodecRange {
    double offset = 0.0, lsb = 1.0;
};

// Maior potência de 2 que leva o intervalo centrado para dentro do formato. O teto de 2^14 evita estouro nas somas em
// FP32 quando o formato alcança a faixa do próprio FP32 (BF16); a escala não muda a precisão relativa, só o deslocamento.
inline CodecRange fp_range(double lo, double hi, double fmt_max) {
    CodecRange c;
    c.offset = 0.5 * (lo + hi);
    const double dev = 0.5 * (hi - lo);
    const double top = fmt_max < 16384.0 ? fmt_max : 16384.0;
    if (dev > 0) c.lsb = std::ldexp(1.0, -static_cast<int>(std::floor(std::log2(top / dev))));
    return c;
}

// Ponto flutuante de poucos bits, em software (sem conversão de hardware em nenhuma das GPUs do estudo).
// O contêiner é o menor inteiro que guarda os bits: FP4 a FP7 ocupam 1 byte (ver DEC-028).
template <int E, int M, bool SR>
struct SoftFpCodec {
    using L = stencil::FpLayout<E, M, FpSpecials::None>;
    using U = std::uint8_t;
    static constexpr bool kStochastic = SR, kOzaki = false;
    static constexpr int kBits = L::kBits;
    HS3D_HD static float value(U u) { return stencil::fp_decode<L>(u); }
    HS3D_HD static float diff(U a, U, float vm) { return value(a) - vm; }
    HS3D_HD static U step(U, float vm, float delta, std::uint32_t r) {
        return static_cast<U>(stencil::fp_encode<L, SR>(vm + delta, r));
    }
    static CodecRange make_range(double lo, double hi) { return fp_range(lo, hi, L::max_finite()); }
    static U to_units(double v, std::uint32_t r) { return static_cast<U>(stencil::fp_encode<L, SR>(static_cast<float>(v), r)); }
    static double from_units(U u) { return value(u); }
    static bool saturated(U u) { return (u & L::kMagMask) == L::kMaxCode; }
};

// FP16, BF16 e FP8: leitura pela conversão nativa do tipo do CUDA (hardware quando existe); escrita ao mais próximo
// também por ela, e estocástica em software (o hardware não oferece esse arredondamento).
template <class L> struct HwFp;
template <> struct HwFp<stencil::LayoutF16> {
    using U = std::uint16_t;
    HS3D_HD static float value(U u) { return __half2float(__ushort_as_half(u)); }
    HS3D_HD static U rn(float y) { return __half_as_ushort(__float2half_rn(y)); }
};
template <> struct HwFp<stencil::LayoutBF16> {
    using U = std::uint16_t;
    HS3D_HD static float value(U u) { return __bfloat162float(__ushort_as_bfloat16(u)); }
    HS3D_HD static U rn(float y) { return __bfloat16_as_ushort(__float2bfloat16_rn(y)); }
};
template <> struct HwFp<stencil::LayoutE4M3> {
    using U = std::uint8_t;
    HS3D_HD static float value(U u) { __nv_fp8_e4m3 x; x.__x = u; return static_cast<float>(x); }
    HS3D_HD static U rn(float y) { return __nv_fp8_e4m3(y).__x; }
};
template <> struct HwFp<stencil::LayoutE5M2> {
    using U = std::uint8_t;
    HS3D_HD static float value(U u) { __nv_fp8_e5m2 x; x.__x = u; return static_cast<float>(x); }
    HS3D_HD static U rn(float y) { return __nv_fp8_e5m2(y).__x; }
};

template <class L, bool SR>
struct HwFpCodec {
    using U = typename HwFp<L>::U;
    static constexpr bool kStochastic = SR, kOzaki = false;
    static constexpr int kBits = L::kBits;
    HS3D_HD static float value(U u) { return HwFp<L>::value(u); }
    HS3D_HD static float diff(U a, U, float vm) { return value(a) - vm; }
    HS3D_HD static U step(U, float vm, float delta, std::uint32_t r) {
        if constexpr (SR) return static_cast<U>(stencil::fp_encode<L, true>(vm + delta, r));
        else return HwFp<L>::rn(vm + delta);
    }
    static CodecRange make_range(double lo, double hi) { return fp_range(lo, hi, L::max_finite()); }
    static U to_units(double v, std::uint32_t r) { return static_cast<U>(stencil::fp_encode<L, SR>(static_cast<float>(v), r)); }
    static double from_units(U u) { return value(u); }
    static bool saturated(U u) { return (u & L::kMagMask) == L::kMaxCode; }
};

// Ponto fixo sem sinal de B bits: resolução uniforme no intervalo, com diferenças e soma exatas em inteiros.
template <int B, bool SR>
struct FixedCodec {
    using U = std::conditional_t<(B <= 8), std::uint8_t, std::conditional_t<(B <= 16), std::uint16_t, std::uint32_t>>;
    static constexpr bool kStochastic = SR, kOzaki = false;
    static constexpr int kBits = B;
    static constexpr std::uint32_t kMax = B == 32 ? 0xFFFFFFFFu : (1u << (B % 32)) - 1u;
    HS3D_HD static float value(U u) { return static_cast<float>(u); }
    HS3D_HD static float diff(U a, U m, float) {
        return static_cast<float>(static_cast<std::int32_t>(static_cast<std::uint32_t>(a) - static_cast<std::uint32_t>(m)));
    }
    HS3D_HD static U step(U m, float, float delta, std::uint32_t r) {
        const float fl = floorf(delta);
        const float frac = delta - fl;
        long long v = static_cast<long long>(m) + static_cast<long long>(fl);
        if constexpr (SR) v += static_cast<std::uint32_t>(frac * 4294967296.0f) > r ? 1 : 0;
        else v += (frac > 0.5f || (frac == 0.5f && (v & 1))) ? 1 : 0;
        if (v < 0) v = 0;
        if (v > static_cast<long long>(kMax)) v = kMax;
        return static_cast<U>(v);
    }
    static CodecRange make_range(double lo, double hi) {
        CodecRange c;
        c.offset = lo;
        c.lsb = hi > lo ? (hi - lo) / static_cast<double>(kMax) : 1.0;
        return c;
    }
    static U to_units(double v, std::uint32_t r) {
        double fl = std::floor(v);
        const double frac = v - fl;
        if constexpr (SR) fl += frac * 4294967296.0 > static_cast<double>(r) ? 1.0 : 0.0;
        else fl += (frac > 0.5 || (frac == 0.5 && std::fmod(fl, 2.0) != 0.0)) ? 1.0 : 0.0;
        if (fl < 0.0) fl = 0.0;
        if (fl > static_cast<double>(kMax)) fl = static_cast<double>(kMax);
        return static_cast<U>(fl);
    }
    static double from_units(U u) { return static_cast<double>(u); }
    static bool saturated(U u) { return static_cast<std::uint32_t>(u) == kMax; }
};

// FP32 na forma de incremento, com a temperatura absoluta (sem deslocamento). Estocástico: a soma T + delta sai de
// TwoSum (Knuth) e o erro exato decide entre o resultado arredondado e o vizinho do lado do erro.
template <bool SR>
struct F32DeltaCodec {
    using U = float;
    static constexpr bool kStochastic = SR, kOzaki = false;
    static constexpr int kBits = 32;
    HS3D_HD static float value(U u) { return u; }
    HS3D_HD static float diff(U a, U, float vm) { return a - vm; }
    HS3D_HD static U step(U, float vm, float delta, std::uint32_t r) {
        const float s = vm + delta;
        if constexpr (SR) {
            const float bb = s - vm;
            const float err = (vm - (s - bb)) + (delta - bb);
            if (err == 0.0f) return s;
            const std::uint32_t bits = stencil::float_to_bits(s);
            // Razão |erro| / ULP(s): ULP(s) = 2^(expoente - 23), logo o inverso é uma potência de 2 exata.
            const int e = static_cast<int>((bits >> 23) & 0xFFu);
            const float inv_ulp = stencil::bits_to_float(static_cast<std::uint32_t>(127 + 23 + 127 - e) << 23);
            const float p = fabsf(err) * inv_ulp;
            if (static_cast<std::uint32_t>(p * 4294967296.0f) > r) {
                const bool up = (err > 0.0f) == (s > 0.0f);  // afasta de zero se o erro tiver o sinal de s
                return stencil::bits_to_float(up ? bits + 1u : bits - 1u);
            }
            return s;
        } else {
            return s;
        }
    }
    static CodecRange make_range(double, double) { return CodecRange{}; }
    static U to_units(double v, std::uint32_t) { return static_cast<float>(v); }
    static double from_units(U u) { return static_cast<double>(u); }
    static bool saturated(U) { return false; }
};

// Uma atualização, igual no kernel e na referência CPU (mesma ordem dos termos do original).
template <class K>
HS3D_HD typename K::U delta_update(typename K::U m, typename K::U w, typename K::U e, typename K::U s, typename K::U n,
                                   typename K::U below, typename K::U above, typename K::U pw, const DeltaCoeffs& d,
                                   std::uint32_t r) {
    const float vm = K::value(m);
    float acc = d.cw * K::diff(w, m, vm);
    acc = acc + d.ce * K::diff(e, m, vm);
    acc = acc + d.cs * K::diff(s, m, vm);
    acc = acc + d.cn * K::diff(n, m, vm);
    acc = acc + d.cb * K::diff(below, m, vm);
    acc = acc + d.ct * K::diff(above, m, vm);
    acc = acc + d.src_a * K::value(pw);
    acc = acc + d.src_b;
    acc = acc + d.ct * (d.amb - vm);
    return K::step(m, vm, acc, r);
}

// Referência CPU das estratégias estendidas: mesmo laço do kernel, com as mesmas funções e o mesmo sorteio.
template <class K>
void cpu_reference_delta(const typename K::U* power, typename K::U* state, typename K::U* scratch, int nx, int ny, int nz,
                         int steps, const DeltaCoeffs& d) {
    using U = typename K::U;
    const long long plane = static_cast<long long>(nx) * ny;
    U* in = state;
    U* out = scratch;
    for (int s = 0; s < steps; ++s) {
        const std::uint32_t key = K::kStochastic ? stencil::mix32(static_cast<std::uint32_t>(s) + 1u) : 0u;
        for (int z = 0; z < nz; ++z)
            for (int y = 0; y < ny; ++y)
                for (int x = 0; x < nx; ++x) {
                    const long long c = x + static_cast<long long>(y) * nx + z * plane;
                    const long long w = (x == 0) ? c : c - 1, e = (x == nx - 1) ? c : c + 1;
                    const long long n = (y == 0) ? c : c - nx, so = (y == ny - 1) ? c : c + nx;
                    const long long b = (z == 0) ? c : c - plane, t = (z == nz - 1) ? c : c + plane;
                    const std::uint32_t r = K::kStochastic ? stencil::rounding_bits(c, key) : 0u;
                    out[c] = delta_update<K>(in[c], in[w], in[e], in[so], in[n], in[b], in[t], power[c], d, r);
                }
        std::swap(in, out);
    }
    if (in != state) std::memcpy(state, in, sizeof(U) * static_cast<std::size_t>(plane) * nz);
}

}  // namespace hotspot3d
