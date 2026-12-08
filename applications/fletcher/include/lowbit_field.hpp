#pragma once

// [ADAPTAÇÃO, DEC-028] Tipos do campo de onda para as políticas estendidas: formatos de 4 a 8 bits e ponto fixo com
// escala estática, e FP64 emulado por pares de FP32. Todos entram no solver pelas mesmas conversões (static_cast) dos
// tipos do CUDA, sem mudar o kernel.
//
// Escala: o campo oscila em torno de zero, sem a região invariante do HotSpot3D; o limite vem da amplitude medida na
// referência FP64: p chega a 1,38 e q a 3,72 no ponto da fonte, e a fonte ainda soma ao valor gravado. kFieldAmplitude tem
// folga (com 4,0 o q32 saturava: L2 relativo de 0,044 contra 1,1e-5 com 16); conferida em test_fletcher_extended. A fonte
// não depende do tamanho da malha.
#include <cstdint>

#include <cuda_fp8.h>

#include "accessor.hpp"
#include "lowbit_float.hpp"

#include <type_traits>

namespace fletcher_field {

inline constexpr double kFieldAmplitude = 8.0;

// Maior potência de 2 que leva a amplitude para dentro do maior finito do formato.
constexpr double scale_for(double fmt_max)
{
    double s = 1.0;
    while (kFieldAmplitude * s * 2.0 <= fmt_max) s *= 2.0;
    while (kFieldAmplitude * s > fmt_max) s *= 0.5;
    return s;
}

// Formato (E, M) em software, em um byte.
template <int E, int M>
struct SoftFp {
    using L = stencil::FpLayout<E, M, stencil::FpSpecials::None>;
    using U = std::uint8_t;
    static constexpr float kScale = static_cast<float>(scale_for(L::max_finite()));
    static constexpr float kInvScale = static_cast<float>(1.0 / scale_for(L::max_finite()));
    FORCE_INLINE static float value(U u) { return stencil::fp_decode<L>(u); }
    FORCE_INLINE static U rn(float y) { return static_cast<U>(stencil::fp_encode<L, false>(y, 0)); }
    FORCE_INLINE static U sr(float y, std::uint32_t r) { return static_cast<U>(stencil::fp_encode<L, true>(y, r)); }
};

// FP8 com a conversão nativa do tipo do CUDA (hardware quando existe).
template <class Fp8, class Layout>
struct NativeFp8 {
    using L = Layout;
    using U = std::uint8_t;
    static constexpr float kScale = static_cast<float>(scale_for(L::max_finite()));
    static constexpr float kInvScale = static_cast<float>(1.0 / scale_for(L::max_finite()));
    FORCE_INLINE static float value(U u) { Fp8 x; x.__x = u; return static_cast<float>(x); }
    FORCE_INLINE static U rn(float y) { return Fp8(y).__x; }
    FORCE_INLINE static U sr(float y, std::uint32_t r) { return static_cast<U>(stencil::fp_encode<L, true>(y, r)); }
};

// Ponto fixo com sinal de B bits (resolução uniforme em [-amplitude, amplitude]).
template <int B>
struct Fixed {
    using U = std::conditional_t<(B <= 8), std::int8_t, std::conditional_t<(B <= 16), std::int16_t, std::int32_t>>;
    static constexpr long long kMax = (1ll << (B - 1)) - 1;
    static constexpr float kScale = static_cast<float>(static_cast<double>(kMax) / kFieldAmplitude);
    static constexpr float kInvScale = static_cast<float>(kFieldAmplitude / static_cast<double>(kMax));
    FORCE_INLINE static float value(U u) { return static_cast<float>(u); }
    FORCE_INLINE static U clamp(long long v) { return static_cast<U>(v > kMax ? kMax : (v < -kMax ? -kMax : v)); }
    FORCE_INLINE static U rn(float y) { return clamp(static_cast<long long>(rintf(y))); }
    FORCE_INLINE static U sr(float y, std::uint32_t r)
    {
        const float fl = floorf(y);
        const std::uint32_t frac = static_cast<std::uint32_t>((y - fl) * 4294967296.0f);
        return clamp(static_cast<long long>(fl) + (frac > r ? 1 : 0));
    }
};

// Valor do campo no formato do codec: as conversões aplicam a escala.
template <class Codec>
struct ScaledField {
    typename Codec::U bits;
    __host__ __device__ ScaledField() = default;
    FORCE_INLINE explicit ScaledField(float x) : bits(Codec::rn(x * Codec::kScale)) {}
    FORCE_INLINE explicit operator float() const { return Codec::value(bits) * Codec::kInvScale; }
    FORCE_INLINE static ScaledField stochastic(float x, std::uint32_t r)
    {
        ScaledField f;
        f.bits = Codec::sr(x * Codec::kScale, r);
        return f;
    }
};

// FP64 emulado: par de FP32 sem sobreposição, com aritmética de Joldes, Muller e Popescu (ACM TOMS, 2017), sem nenhuma
// instrução FP64 no kernel. Soma com erro relativo de até ~3 x 2^-48 e produto com FMA de até ~5 x 2^-48.
// Só vale sem contração: o binário do dw32 é compilado com -fmad=false (CMakeLists.txt). Com a contração padrão, o produto
// por uma constante literal perde o termo exato do TwoProd (medido no dispositivo: erro de 5,7e-8 contra 7e-15; DEC-028).
struct DW32 {
    float hi, lo;
    __host__ __device__ DW32() = default;
    FORCE_INLINE constexpr DW32(float h, float l) : hi(h), lo(l) {}
    FORCE_INLINE explicit constexpr DW32(int v) : hi(static_cast<float>(v)), lo(0.0f) {}
    FORCE_INLINE explicit constexpr DW32(float v) : hi(v), lo(0.0f) {}
    // Constantes (coeficientes do estêncil): dobradas na compilação, sem FP64 no dispositivo.
    FORCE_INLINE explicit constexpr DW32(double v) : hi(static_cast<float>(v)), lo(static_cast<float>(v - static_cast<double>(static_cast<float>(v)))) {}
    FORCE_INLINE explicit operator float() const { return hi + lo; }
    __host__ explicit operator double() const { return static_cast<double>(hi) + static_cast<double>(lo); }
    FORCE_INLINE DW32& operator+=(const DW32 v);
};

FORCE_INLINE void fast_two_sum(float a, float b, float& s, float& e) { s = a + b; e = b - (s - a); }
FORCE_INLINE void two_sum(float a, float b, float& s, float& e)
{
    s = a + b;
    const float bb = s - a;
    e = (a - (s - bb)) + (b - bb);
}

FORCE_INLINE DW32 operator+(const DW32 x, const DW32 y)
{
    float sh, sl, th, tl, c, vh, vl, w, zh, zl;
    two_sum(x.hi, y.hi, sh, sl);
    two_sum(x.lo, y.lo, th, tl);
    c = sl + th;
    fast_two_sum(sh, c, vh, vl);
    w = tl + vl;
    fast_two_sum(vh, w, zh, zl);
    return DW32(zh, zl);
}
FORCE_INLINE DW32 operator-(const DW32 x) { return DW32(-x.hi, -x.lo); }
FORCE_INLINE DW32 operator-(const DW32 x, const DW32 y) { return x + (-y); }
FORCE_INLINE DW32 operator*(const DW32 x, const DW32 y)
{
    const float ch = x.hi * y.hi;
    const float cl1 = fmaf(x.hi, y.hi, -ch);
    const float tl0 = x.lo * y.lo;
    const float tl1 = fmaf(x.hi, y.lo, tl0);
    const float cl2 = fmaf(x.lo, y.hi, tl1);
    const float cl3 = cl1 + cl2;
    float zh, zl;
    fast_two_sum(ch, cl3, zh, zl);
    return DW32(zh, zl);
}
FORCE_INLINE DW32& DW32::operator+=(const DW32 v) { *this = *this + v; return *this; }
// Só no host: constantes da malha (dxxinv etc.), calculadas antes do lançamento.
inline __host__ DW32 operator/(const DW32 x, const DW32 y) { return DW32(static_cast<double>(x) / static_cast<double>(y)); }

// [Etapa 3] Estado em dois FP16 para a integração temporal compensada (Klöwer, Düben e Palmer, 2020): o valor é
// alto + resto, o estêncil e o lado direito leem só a parte alta (conversão para __half), e a soma do leapfrog usa
// alto + resto em FP32 e grava o resultado de novo nas duas partes. O resto carrega o erro de arredondamento da parte
// alta, como o termo de compensação de Kahan. 32 bits por valor, como o FP32.
struct HalfPair {
    __half hi, lo;
    __host__ __device__ HalfPair() = default;
    FORCE_INLINE explicit HalfPair(float v) : hi(__float2half_rn(v)), lo(__float2half_rn(v - __half2float(hi))) {}
    FORCE_INLINE explicit HalfPair(int v) : HalfPair(static_cast<float>(v)) {}
    FORCE_INLINE explicit operator float() const { return __half2float(hi) + __half2float(lo); }
    FORCE_INLINE explicit operator __half() const { return hi; }
    __host__ explicit operator double() const { return static_cast<double>(static_cast<float>(*this)); }
};
// Estados que a soma temporal larga lê inteiros (FP32 ou o par), sem passar pelo tipo de cálculo.
template<class T> struct is_wide_state : std::false_type {};
template<> struct is_wide_state<float> : std::true_type {};
template<> struct is_wide_state<HalfPair> : std::true_type {};

}  // namespace fletcher_field
