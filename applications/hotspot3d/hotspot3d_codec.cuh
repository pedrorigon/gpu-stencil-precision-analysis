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
#include "fixed_point.hpp"
#include "emulated_float.hpp"
#include "rounded_arith.hpp"
#include "double_word.hpp"
#include "numeric_diagnostics.cuh"
#include "hotspot3d_increment.hpp"
#include <cfloat>

namespace hotspot3d {

using stencil::FpSpecials;

#define HS3D_HD __host__ __device__ __forceinline__

// Coeficientes do incremento, em FP32 e nas unidades do armazenamento. Fonte: src_a * P_armazenado + src_b.
struct DeltaCoeffs {
    float ce, cw, cn, cs, ct, cb;
    float src_a, src_b;
    float amb;
};
template<class C> struct TypedDeltaCoeffs {C ce,cw,cn,cs,ct,cb,src_a,src_b,amb;};
template<class K,class=void> struct ArithmeticInfo {using C=float;using Coeffs=DeltaCoeffs;static constexpr bool active=false;};
template<class K> struct ArithmeticInfo<K,std::void_t<typename K::Compute>> {
    using C=typename K::Compute;using Coeffs=TypedDeltaCoeffs<C>;static constexpr bool active=true;
};
template<class K> using DeltaParams=typename ArithmeticInfo<K>::Coeffs;
template<class K,class=void>struct HasTemporalResidual:std::false_type{};
template<class K>struct HasTemporalResidual<K,std::void_t<decltype(K::kTemporalResidual)>>:std::true_type{};
// [Etapa 3] Soma temporal em FP32 (WideTemporalCodec), leituras com chave do sorteio (SrOpCodec) e coeficientes
// calculados no host em FP64 (DwCodec).
template<class K,class=void>struct HasWideTemporal:std::false_type{};
template<class K>struct HasWideTemporal<K,std::void_t<decltype(K::kWideTemporal)>>:std::true_type{};
template<class K,class=void>struct HasKeyedLoad:std::false_type{};
template<class K>struct HasKeyedLoad<K,std::void_t<decltype(K::kKeyedLoad)>>:std::true_type{};
template<class K,class=void>struct HasDoubleCoeffs:std::false_type{};
template<class K>struct HasDoubleCoeffs<K,std::void_t<decltype(K::kDoubleCoeffs)>>:std::true_type{};
template<class K,class=void>struct CodecBounds{static constexpr float lo=-FLT_MAX,hi=FLT_MAX;};
template<class K>struct CodecBounds<K,std::void_t<decltype(K::max_units())>> {
    static constexpr float lo=K::min_units(),hi=K::max_units();
};
template<class K> DeltaParams<K> typed_coeffs(const DeltaCoeffs& d) {
    using C=typename ArithmeticInfo<K>::C;
    return {C(d.ce),C(d.cw),C(d.cn),C(d.cs),C(d.ct),C(d.cb),C(d.src_a),C(d.src_b),C(d.amb)};
}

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
// Centered state and true scalar arithmetic. Conversion to FP32 is confined to
// input/output and the optional stochastic final conversion, never accumulation.
template<class F,class C,bool SR=false> struct ComputeCodec {
    using U=F;using Compute=C;
    static constexpr bool kStochastic=SR,kOzaki=false;
    static constexpr int kBits=sizeof(F)*8;
    static const char* compute_name(){
        if constexpr(std::is_same<C,__half>::value)return "fp16";
        else if constexpr(std::is_same<C,__nv_bfloat16>::value)return "bf16";
        else if constexpr(stencil::is_fixed<C>::value)return "i32q24";
        else if constexpr(stencil::is_rounded_arith<C>::value)return C::contract_name();  // [Etapa 3]
        else return "logical_minifloat_emulated_on_fp32";
    }
    static constexpr float max_units(){
        if constexpr(stencil::is_fixed<F>::value)return F::max_value;
        else if constexpr(std::is_same<F,__half>::value)return 65504;
        else if constexpr(std::is_same<F,__nv_bfloat16>::value)return 0x1.fep127f;
        else if constexpr(std::is_same<F,float>::value)return FLT_MAX;  // [Etapa 3] estado FP32 do WideTemporalCodec
        else return F::max_value;
    }
    static constexpr float min_units(){if constexpr(stencil::is_fixed<F>::value)return F::min_value;else return -max_units();}
    HS3D_HD static C load(U u){return C(u);}
    HS3D_HD static float value(U u){return float(u);}
    HS3D_HD static U finish(C v,std::uint32_t r) {
        if constexpr(SR && stencil::is_fixed<F>::value)return F::stochastic_from(v,r);
        else if constexpr(SR && std::is_same<F,__half>::value)
            return __ushort_as_half(stencil::fp_encode<stencil::LayoutF16,true>(float(v),r));
        else if constexpr(SR && std::is_same<F,__nv_bfloat16>::value)
            return __ushort_as_bfloat16(stencil::fp_encode<stencil::LayoutBF16,true>(float(v),r));
        else return F(v);
    }
    static CodecRange make_range(double lo,double hi){return fp_range(lo,hi,4.0);}
    static U to_units(double v,std::uint32_t r){if constexpr(std::is_same<C,double>::value)return finish(C(v),r);else return finish(C(float(v)),r);}
    static double from_units(U u){return double(u);}
    static bool saturated(U u) {
        if constexpr(stencil::is_fixed<F>::value)return u.raw==std::numeric_limits<decltype(u.raw)>::min()||u.raw==std::numeric_limits<decltype(u.raw)>::max();
        else return !std::isfinite(double(u));
    }
};
struct Residual16 {__half hi,lo;};
// Native FP16 spatial arithmetic with a deferred half-precision residual.
// FP32 is used explicitly for the compensated temporal reconstruction, not the stencil.
struct Fp16ResidualCodec {
    using U=Residual16;using Compute=__half;
    static constexpr bool kOzaki=false,kStochastic=false,kTemporalResidual=true;
    static constexpr int kBits=32;
    static constexpr float max_units(){return 65504;}static constexpr float min_units(){return -65504;}
    HS3D_HD static __half load(U x){return x.hi;}
    HS3D_HD static float value(U x){return float(x.hi)+float(x.lo);}
    HS3D_HD static U finish_delta(U current,__half delta) {
        const float update=float(delta)+float(current.lo),old=float(current.hi);
        const __half hi=__float2half_rn(old+update);
        return {hi,__float2half_rn((old-float(hi))+update)};
    }
    static const char* compute_name(){return "fp16_stencil_fp32_temporal_compensation";}
    static CodecRange make_range(double lo,double hi){return fp_range(lo,hi,4.0);}
    static U to_units(double v,std::uint32_t){const __half hi=__float2half_rn(float(v));return {hi,__float2half_rn(float(v)-float(hi))};}
    static double from_units(U u){return double(float(u.hi))+double(float(u.lo));}
    static bool saturated(U u){return !std::isfinite(value(u));}
};

// [Etapa 3] Estêncil em 16 bits (C) e soma temporal T + ΔT em FP32. Com F = float, o estado é FP32 e só a tendência é
// calculada em 16 bits, com o estado convertido a C para ela: a mistura dos modelos de tempo e clima, com tendências em
// 16 bits e variáveis prognósticas em 32 (Klöwer et al., 2022). Com F = C, o estado é de 16 bits e a escrita sorteia
// sobre a soma em FP32, como o fp16ndsr do Fletcher; sem a soma larga, o SR depois de um resultado já em 16 bits seria a
// identidade. Estado centrado na faixa invariante, como nos demais codecs de cálculo.
template<class F,class C,bool SR> struct WideTemporalCodec:ComputeCodec<F,C,SR> {
    using Base=ComputeCodec<F,C,SR>;using U=F;using Compute=C;
    static constexpr bool kWideTemporal=true;
    HS3D_HD static U finish_wide(float raw,std::uint32_t r) {
        if constexpr(std::is_same<F,float>::value)return raw;
        else if constexpr(SR&&std::is_same<F,__half>::value)
            return __ushort_as_half(stencil::fp_encode<stencil::LayoutF16,true>(raw,r));
        else if constexpr(SR&&std::is_same<F,__nv_bfloat16>::value)
            return __ushort_as_bfloat16(stencil::fp_encode<stencil::LayoutBF16,true>(raw,r));
        else return F(raw);
    }
    static U to_units(double v,std::uint32_t r) {
        if constexpr(std::is_same<F,float>::value)return static_cast<float>(v);
        else return Base::to_units(v,r);
    }
    static const char* compute_name() {
        if constexpr(std::is_same<F,float>::value)
            return std::is_same<C,__half>::value?"fp16_tendency; fp32_state_and_temporal_sum":"bf16_tendency; fp32_state_and_temporal_sum";
        else return std::is_same<C,__half>::value?"fp16_stencil; fp32_temporal_sum; sr_store":"bf16_stencil; fp32_temporal_sum; sr_store";
    }
};
// [Etapa 3] Palavra dupla FP32 (double_word.hpp) na forma de incremento centrada. Os coeficientes vêm do host em FP64,
// divididos em hi + lo (kDoubleCoeffs); com coeficientes FP32, o erro ficaria no nível do FP32.
struct DwCodec {
    using U=stencil::DWord;using Compute=stencil::DWord;
    static constexpr bool kStochastic=false,kOzaki=false,kDoubleCoeffs=true;
    static constexpr int kBits=64;
    static constexpr float max_units(){return FLT_MAX;}static constexpr float min_units(){return -FLT_MAX;}
    HS3D_HD static Compute load(U u){return u;}
    HS3D_HD static float value(U u){return float(u);}
    HS3D_HD static U finish(Compute v,std::uint32_t){return v;}
    static const char* compute_name(){return "dw32_fp32_pairs";}
    static CodecRange make_range(double lo,double hi){return fp_range(lo,hi,4.0);}
    static U to_units(double v,std::uint32_t){return stencil::DWord(v);}
    static double from_units(U u){return static_cast<double>(u);}
    static bool saturated(U u){return !std::isfinite(static_cast<double>(u));}
};
// [Etapa 3] Arredondamento estocástico em toda operação (rounded_arith.hpp; Croci e Giles, 2022). O estado fica no
// formato, num contêiner de 16 bits, e cada operação do estêncil e da soma temporal sorteia o arredondamento. Cada leitura
// recebe uma chave da célula, do passo e da posição no estêncil (load_keyed): host e GPU dão os mesmos bits.
template<class L> struct SrOpCodec {
    using U=stencil::PackedFloat<L>;using Compute=stencil::StochasticFloat<L>;
    static constexpr bool kStochastic=true,kOzaki=false,kKeyedLoad=true;
    static constexpr int kBits=static_cast<int>(sizeof(U))*8;
    static constexpr float max_units(){return U::max_value;}static constexpr float min_units(){return -U::max_value;}
    HS3D_HD static Compute load_keyed(U u,std::uint32_t key){return Compute(u.value(),key);}
    HS3D_HD static Compute load(U u){return Compute(u.value(),0u);}
    HS3D_HD static float value(U u){return u.value();}
    HS3D_HD static U finish(Compute v,std::uint32_t){return U::of_value(v.v);}  // v já está no formato: exato
    static const char* compute_name(){return Compute::contract_name();}
    static CodecRange make_range(double lo,double hi){return fp_range(lo,hi,4.0);}
    static U to_units(double v,std::uint32_t r){return U::rounded(stencil::ra::round_sr<L>(static_cast<float>(v),r));}
    static double from_units(U u){return static_cast<double>(u.value());}
    static bool saturated(U u){return !std::isfinite(static_cast<double>(u.value()));}
};

// Ponto flutuante de poucos bits, em software (sem conversão de hardware em nenhuma das GPUs do estudo).
// O contêiner é o menor inteiro que guarda os bits: FP4 a FP7 ocupam 1 byte (ver DEC-028).
template <int E, int M, bool SR>
struct SoftFpCodec {
    using L = stencil::FpLayout<E, M, FpSpecials::None>;
    using U = std::uint8_t;
    static constexpr bool kStochastic = SR, kOzaki = false;
    static constexpr int kBits = L::kBits;
    static constexpr float max_units(){return L::max_finite();}static constexpr float min_units(){return -max_units();}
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
    static constexpr float max_units(){return L::max_finite();}static constexpr float min_units(){return -max_units();}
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

// [A1] Formatos (E, M) escolhidos na execução (lowbit_float.hpp; --state-format, --state-rounding, --increment-format e
// --increment-rounding): estado e potência guardados em FP32 com os valores do formato do estado, na forma de incremento
// e com a faixa centrada dos demais codecs de ponto flutuante (fp_range); o incremento, se ativo, arredonda ao seu
// formato antes da soma, com sorteio próprio. Com E5M10, E8M7, E4M3 FN, E5M2 e os formatos finitos de 4 a 7 bits,
// reproduz fp16d, bf16d, fp8e4m3d, fp8e5m2d e fp4–fp7 (d e dsr). Os formatos ficam em memória constante no dispositivo e
// numa cópia no host (codificação da entrada e referência CPU); o programa principal define os dois antes da execução.
struct RuntimeFormats {
    stencil::FpFormat state{}, increment{};
    bool increment_active = false;
};
#if defined(__CUDACC__)
static __constant__ RuntimeFormats hs3d_runtime_formats_device;
#endif
inline RuntimeFormats hs3d_runtime_formats_host{};

HS3D_HD const RuntimeFormats& runtime_formats() {
#if defined(__CUDA_ARCH__)
    return hs3d_runtime_formats_device;
#else
    return hs3d_runtime_formats_host;
#endif
}

struct RtFpCodec {
    using U = float;
    // O sorteio é sempre calculado; um formato ao mais próximo o ignora.
    static constexpr bool kStochastic = true, kOzaki = false, kRuntime = true;
    static constexpr int kBits = 32;  // contêiner físico
    HS3D_HD static float value(U u) { return u; }
    HS3D_HD static float diff(U a, U, float vm) { return a - vm; }
    HS3D_HD static float increment(float delta, std::uint32_t r) {
        const RuntimeFormats& f = runtime_formats();
        return f.increment_active ? stencil::fp_round_rt(delta, stencil::mix32(r ^ 0x68E31DA4u), f.increment) : delta;
    }
    HS3D_HD static U step(U, float vm, float delta, std::uint32_t r) {
        return stencil::fp_round_rt(vm + delta, r, runtime_formats().state);
    }
    HS3D_HD static float max_units_rt() { return stencil::fp_format_max_finite(runtime_formats().state); }
    static CodecRange make_range(double lo, double hi) {
        return fp_range(lo, hi, stencil::fp_format_max_finite(hs3d_runtime_formats_host.state));
    }
    static U to_units(double v, std::uint32_t r) {
        return stencil::fp_round_rt(static_cast<float>(v), r, hs3d_runtime_formats_host.state);
    }
    static double from_units(U u) { return u; }
    static bool saturated(U u) { return std::fabs(u) == stencil::fp_format_max_finite(hs3d_runtime_formats_host.state); }
};
template<class K, class = void> struct IsRuntimeCodec : std::false_type {};
template<class K> struct IsRuntimeCodec<K, std::void_t<decltype(K::kRuntime)>> : std::bool_constant<K::kRuntime> {};

template<class K> struct IncrementLayout { using type = void; };
template<bool SR> struct IncrementLayout<HwFpCodec<stencil::LayoutF16, SR>> { using type = stencil::LayoutF16; };
template<bool SR> struct IncrementLayout<HwFpCodec<stencil::LayoutBF16, SR>> { using type = stencil::LayoutBF16; };

// Ponto fixo sem sinal de B bits: resolução uniforme no intervalo, com diferenças e soma exatas em inteiros.
template <int B, bool SR>
struct FixedCodec {
    using U = std::conditional_t<(B <= 8), std::uint8_t, std::conditional_t<(B <= 16), std::uint16_t, std::uint32_t>>;
    static constexpr bool kStochastic = SR, kOzaki = false;
    static constexpr int kBits = B;
    static constexpr std::uint32_t kMax = B == 32 ? 0xFFFFFFFFu : (1u << (B % 32)) - 1u;
    static constexpr float max_units(){return float(kMax);}static constexpr float min_units(){return 0;}
    HS3D_HD static float value(U u) { return static_cast<float>(u); }
    HS3D_HD static float diff(U a, U m, float) {
        if constexpr (B == 32)
            return static_cast<float>(static_cast<std::int64_t>(a) - static_cast<std::int64_t>(m));
        else
            return static_cast<float>(static_cast<std::int32_t>(a) - static_cast<std::int32_t>(m));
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

// [Etapa 3] FP32 centrado na forma de incremento: o F32DeltaCodec com o estado guardado como desvio do centro da faixa
// invariante (fp_range com o teto do exmyd em E8M23), e não como temperatura absoluta: o passo do FP32 passa a ser o do
// maior desvio em relação ao centro, e não o da temperatura absoluta. Reproduz o exmyd sem opções (E8M23 ao mais
// próximo) bit a bit.
template<bool SR> struct F32CenteredDeltaCodec:F32DeltaCodec<SR> {
    static CodecRange make_range(double lo,double hi){return fp_range(lo,hi,FLT_MAX);}
};

// Uma atualização, igual no kernel e na referência CPU (mesma ordem dos termos do original).
template <class K, bool ObserveIncrement = false>
HS3D_HD typename K::U delta_update(typename K::U m, typename K::U w, typename K::U e, typename K::U s, typename K::U n,
                                   typename K::U below, typename K::U above, typename K::U pw, const DeltaParams<K>& d,
                                   std::uint32_t r,stencil::NumericDiagnostics* diagnostics=nullptr,
                                   IncrementSample* sample=nullptr) {
    if constexpr(ArithmeticInfo<K>::active && HasKeyedLoad<K>::value) {
        // [Etapa 3] SR em toda operação: cada leitura com a sua chave (célula e passo via r, posição no estêncil via slot).
        using C=typename ArithmeticInfo<K>::C;
        const auto ld=[&](typename K::U u,std::uint32_t slot){return K::load_keyed(u,stencil::mix32(r^(0x9E3779B9u*slot)));};
        const C vm=ld(m,1u);
        C acc=d.cw*(ld(w,2u)-vm);
        acc=acc+d.ce*(ld(e,3u)-vm);acc=acc+d.cs*(ld(s,4u)-vm);acc=acc+d.cn*(ld(n,5u)-vm);
        acc=acc+d.cb*(ld(below,6u)-vm);acc=acc+d.ct*(ld(above,7u)-vm);
        acc=acc+d.src_a*ld(pw,8u);acc=acc+d.src_b;acc=acc+d.ct*(d.amb-vm);
        const C raw=vm+acc;
        const auto stored=K::finish(raw,r);
#if defined(__CUDA_ARCH__)
        if(diagnostics)stencil::observe_store(&diagnostics->field[0],float(raw),K::value(stored),float(vm),CodecBounds<K>::lo,CodecBounds<K>::hi);
#endif
        return stored;
    } else if constexpr(ArithmeticInfo<K>::active && HasWideTemporal<K>::value) {
        // [Etapa 3] Estêncil em C e soma temporal em FP32 sobre o estado lido (FP32, ou o valor exato de 16 bits).
        using C=typename ArithmeticInfo<K>::C;
        const C vm=K::load(m);
        C acc=d.cw*(K::load(w)-vm);
        acc=acc+d.ce*(K::load(e)-vm);acc=acc+d.cs*(K::load(s)-vm);acc=acc+d.cn*(K::load(n)-vm);
        acc=acc+d.cb*(K::load(below)-vm);acc=acc+d.ct*(K::load(above)-vm);
        acc=acc+d.src_a*K::load(pw);acc=acc+d.src_b;acc=acc+d.ct*(d.amb-vm);
        const float wide=K::value(m)+static_cast<float>(acc);
        const auto stored=K::finish_wide(wide,r);
#if defined(__CUDA_ARCH__)
        if(diagnostics)stencil::observe_store(&diagnostics->field[0],wide,K::value(stored),K::value(m),CodecBounds<K>::lo,CodecBounds<K>::hi);
#endif
        return stored;
    } else if constexpr(ArithmeticInfo<K>::active) {
        using C=typename ArithmeticInfo<K>::C;
        const C vm=K::load(m);
        C acc=d.cw*(K::load(w)-vm);
        acc=acc+d.ce*(K::load(e)-vm);acc=acc+d.cs*(K::load(s)-vm);acc=acc+d.cn*(K::load(n)-vm);
        acc=acc+d.cb*(K::load(below)-vm);acc=acc+d.ct*(K::load(above)-vm);
        acc=acc+d.src_a*K::load(pw);acc=acc+d.src_b;acc=acc+d.ct*(d.amb-vm);
        const C raw=vm+acc;
        const auto stored=[&](){if constexpr(HasTemporalResidual<K>::value)return K::finish_delta(m,acc);else return K::finish(raw,r);}();
#if defined(__CUDA_ARCH__)
        if(diagnostics)stencil::observe_store(&diagnostics->field[0],float(raw),K::value(stored),float(vm),CodecBounds<K>::lo,CodecBounds<K>::hi);
#endif
        return stored;
    } else {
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
    if constexpr (IsRuntimeCodec<K>::value) {
        const float raw_increment = acc;
        acc = K::increment(acc, r);
#if defined(__CUDA_ARCH__)
        // Conversão do próprio incremento (field[1]): incremento não nulo que vira 0 e incremento fora da faixa do
        // formato. Só quando um formato arredonda o incremento; o estado continua em field[0].
        if (diagnostics && runtime_formats().increment_active) {
            const float hi = stencil::fp_format_max_finite(runtime_formats().increment);
            stencil::observe_store(&diagnostics->field[1], raw_increment, acc, 0.0f, -hi, hi);
            stencil::observe_gap(&diagnostics->gap[1], raw_increment, acc, 0.0f, runtime_formats().increment);
        }
#else
        (void)raw_increment;
#endif
    }
    const auto stored=K::step(m,vm,acc,r);
#if defined(__CUDA_ARCH__)
    if constexpr (IsRuntimeCodec<K>::value) {
        if(diagnostics){
            const float hi=K::max_units_rt();stencil::observe_store(&diagnostics->field[0],vm+acc,K::value(stored),vm,-hi,hi);
            // [X2, H1] perda contra |δ|/gap na escrita do estado, nas unidades do formato
            stencil::observe_gap(&diagnostics->gap[0],vm+acc,K::value(stored),vm,runtime_formats().state);
        }
    } else {
    if(diagnostics)stencil::observe_store(&diagnostics->field[0],vm+acc,K::value(stored),vm,CodecBounds<K>::lo,CodecBounds<K>::hi);
    }
    if constexpr (ObserveIncrement) {
        using Layout = typename IncrementLayout<K>::type;
        if (sample) {
            const double max_state = stencil::fp_decode<Layout>(Layout::kMaxCode);
            const float raw = vm + acc;
            const auto rn = HwFp<Layout>::rn(raw);
            const auto sr = stencil::fp_encode<Layout, true>(raw, r);
            const double exact_update = double(vm) + double(acc);
            *sample = {vm, acc, raw, K::value(stored), stencil::fp_decode<Layout>(rn), stencil::fp_decode<Layout>(sr),
                       acc != 0 ? directional_gap<Layout>(m, acc > 0) : 0,
                       isfinite(exact_update) && fabs(exact_update) <= max_state};
        }
    }
#endif
    return stored;
    }
}

// Referência CPU das estratégias estendidas: mesmo laço do kernel, com as mesmas funções e o mesmo sorteio.
template <class K>
void cpu_reference_delta(const typename K::U* power, typename K::U* state, typename K::U* scratch, int nx, int ny, int nz,
                         int steps, const DeltaParams<K>& d, std::uint64_t rounding_seed=0) {
    using U = typename K::U;
    const long long plane = static_cast<long long>(nx) * ny;
    U* in = state;
    U* out = scratch;
    for (int s = 0; s < steps; ++s) {
        const std::uint32_t key = K::kStochastic ? stencil::rounding_step_key(s,rounding_seed) : 0u;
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
