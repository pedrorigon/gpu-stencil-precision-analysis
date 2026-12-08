#pragma once
// Etapa 3: aritméticas emuladas em que TODA operação (soma, subtração e produto) é arredondada ao formato declarado.
//
//   RoundedFloat<L>    formato (E, M) com arredondamento ao mais próximo, empate par, satfinite (as regras de fp_encode)
//   StochasticFloat<L> o mesmo formato com arredondamento estocástico em toda operação (Croci e Giles, 2022)
//   Posit16            posit de 16 bits com es = 1 (Gustafson e Yonemoto, 2017; Klöwer, Düben e Palmer, 2019)
//
// As instruções físicas são FP32. Cada operação calcula o resultado em FP32 com arredondamento ímpar (o resultado ao mais
// próximo, trocado pelo vizinho na direção do erro exato quando há erro e o último bit é par; o erro vem de TwoSum e, no
// produto, de uma FMA) e só então arredonda ao formato. Com pelo menos dois bits a mais que o formato de destino, esse
// duplo arredondamento é o arredondamento correto do resultado exato (Boldo e Melquiond, IEEE TC 57(4), 2008): vale para
// M <= 21 e para o posit de 16 bits (no máximo 13 bits significativos). Sem o passo ímpar, o produto de dois operandos
// com mais de 12 bits já seria arredondado em FP32 antes do formato.
//
// Diferente de EmulatedFloat (emulated_float.hpp), que segue intocado com os formatos de 4 a 8 bits das estratégias
// existentes, aqui o contêiner tem o tamanho do formato: 16 bits até 16 bits e 32 bits acima, com o float exato do valor.
// Nos registradores, o valor fica sempre no float exato (RoundedFloat, Posit16Value): o código de 16 bits (PackedFloat,
// Posit16) só aparece na memória, desempacotado na leitura e empacotado, sem arredondar, na escrita. O resultado é o
// mesmo, bit a bit, de decodificar e recodificar o código a cada operação (conferido em rounded_arith_check).
#include "lowbit_float.hpp"
#include <cfloat>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <type_traits>
#if defined(__CUDACC__)
#define RA_HD __host__ __device__ __forceinline__
#define RA_HOST __host__
#else
#define RA_HD inline
#define RA_HOST
#endif

namespace stencil {
namespace ra {
// Operações FP32 sem contração: intrínsecos no dispositivo; no host, o projeto compila com -ffp-contract=off.
RA_HD float add_rn(float a, float b) {
#if defined(__CUDA_ARCH__)
    return __fadd_rn(a, b);
#else
    return a + b;
#endif
}
RA_HD float sub_rn(float a, float b) {
#if defined(__CUDA_ARCH__)
    return __fsub_rn(a, b);
#else
    return a - b;
#endif
}
RA_HD float mul_rn(float a, float b) {
#if defined(__CUDA_ARCH__)
    return __fmul_rn(a, b);
#else
    return a * b;
#endif
}
RA_HD float div_rn(float a, float b) {
#if defined(__CUDA_ARCH__)
    return __fdiv_rn(a, b);
#else
    return a / b;
#endif
}
RA_HD float fma_rn(float a, float b, float c) {
#if defined(__CUDA_ARCH__)
    return __fmaf_rn(a, b, c);
#else
    return std::fmaf(a, b, c);
#endif
}
RA_HD std::uint32_t bits(float x) {
#if defined(__CUDA_ARCH__)
    return __float_as_uint(x);
#else
    std::uint32_t u;
    std::memcpy(&u, &x, sizeof u);
    return u;
#endif
}
RA_HD float from_bits(std::uint32_t u) {
#if defined(__CUDA_ARCH__)
    return __uint_as_float(u);
#else
    float x;
    std::memcpy(&x, &u, sizeof x);
    return x;
#endif
}
// Zeros à esquerda de um inteiro de 32 bits (32 para zero).
RA_HD int clz32(std::uint32_t x) {
#if defined(__CUDA_ARCH__)
    return __clz(static_cast<int>(x));
#else
    return x ? __builtin_clz(x) : 32;
#endif
}
// Arredondamento ímpar de s, o resultado ao mais próximo de uma operação cujo erro exato é e (s + e é o valor exato).
RA_HD float to_odd(float s, float e) {
    if (e == 0.0f) return s;
    const std::uint32_t u = bits(s);
    if (s == 0.0f) return from_bits((e > 0.0f ? 0u : 0x80000000u) | 1u);  // o menor subnormal no lado do erro
    if (u & 1u) return s;
    return from_bits((e > 0.0f) == (s > 0.0f) ? u + 1u : u - 1u);  // vizinho na direção do erro
}
RA_HD float add_odd(float a, float b) {
    const float s = add_rn(a, b), bb = sub_rn(s, a);
    const float e = add_rn(sub_rn(a, sub_rn(s, bb)), sub_rn(b, bb));  // TwoSum de Knuth
    return to_odd(s, e);
}
RA_HD float sub_odd(float a, float b) { return add_odd(a, -b); }
RA_HD float mul_odd(float a, float b) {
    const float p = mul_rn(a, b);
    return to_odd(p, fma_rn(a, b, -p));  // TwoProd: erro exato do produto (fora do subnormal)
}
// Quociente: o resto exato a − q·b (uma FMA) dá o lado do valor exato em relação a q.
RA_HD float div_odd(float a, float b) {
    const float q = div_rn(a, b), r = fma_rn(-q, b, a);
    return to_odd(q, r == 0.0f ? 0.0f : ((r > 0.0f) == (b > 0.0f) ? 1.0f : -1.0f));
}
// Formatos com códigos IEEE (o expoente todo em 1 reservado) e M <= 21: os mesmos bits de fp_decode(fp_encode(x)) sem
// passar pelo código. Na faixa normal do formato, por máscara nos bits do float; abaixo dela (subnormais do formato, só
// com E < 8), pela soma com 2^(Emin − M + 23), cujo passo em FP32 é o do subnormal do formato: a soma ao mais próximo, com
// empate no último bit (o do código), é o arredondamento. Com E = 8, a máscara vale também nos subnormais do FP32.
template <class L> inline constexpr bool kFastIeee = L::kSpecials == FpSpecials::Ieee && L::kE <= 8 && L::kM <= 21;
template <class L> inline constexpr bool kFastE8 = kFastIeee<L> && L::kE == 8;
template <class L> RA_HD constexpr std::uint32_t max_magnitude() {
    return (static_cast<std::uint32_t>((1 << L::kE) - 2 - L::kBias + 127) << 23) | (((1u << L::kM) - 1u) << (23 - L::kM));
}
template <class L> RA_HD constexpr std::uint32_t min_normal_magnitude() {
    return static_cast<std::uint32_t>(127 + L::kEmin) << 23;
}
template <class L> RA_HD std::uint32_t e8_max_magnitude() { return max_magnitude<L>(); }
RA_HD float pow2(int e) { return from_bits(static_cast<std::uint32_t>(e + 127) << 23); }  // 2^e normal em FP32
// Ao mais próximo, empate par, satfinite.
template <class L> RA_HD float round_rn(float x) {
    if constexpr (kFastIeee<L>) {
        constexpr int shift = 23 - L::kM;
        constexpr std::uint32_t top = max_magnitude<L>();
        const std::uint32_t u = bits(x), sign = u & 0x80000000u, mag = u & 0x7FFFFFFFu;
        if (mag >= 0x7F800000u) return from_bits(sign | top);
        if constexpr (L::kE < 8) {
            if (mag < min_normal_magnitude<L>()) {
                const float c = pow2(L::kEmin - L::kM + 23);  // |x| < 2^Emin <= c: a soma fica no binade de c
                return from_bits(sign | bits(sub_rn(add_rn(from_bits(mag), c), c)));
            }
        }
        std::uint32_t m = mag + ((1u << (shift - 1)) - 1u) + ((mag >> shift) & 1u);
        m &= ~((1u << shift) - 1u);
        return from_bits(sign | (m > top ? top : m));
    } else {
        return fp_decode<L>(fp_encode<L, false>(x, 0));
    }
}
// Estocástico: sobe com probabilidade igual à fração descartada (as regras de fp_encode<L, true>). Nos subnormais de um
// formato com E < 8, o caminho geral.
template <class L> RA_HD float round_sr(float x, std::uint32_t r) {
    if constexpr (kFastIeee<L>) {
        constexpr int shift = 23 - L::kM;
        constexpr std::uint32_t top = max_magnitude<L>();
        const std::uint32_t u = bits(x), sign = u & 0x80000000u, mag = u & 0x7FFFFFFFu;
        if (mag >= 0x7F800000u) return from_bits(sign | top);
        if constexpr (L::kE < 8) {
            if (mag < min_normal_magnitude<L>()) return fp_decode<L>(fp_encode<L, true>(x, r));
        }
        const std::uint32_t rem = mag & ((1u << shift) - 1u);
        std::uint32_t m = mag - rem;
        if (rem > (r >> (32 - shift))) m += 1u << shift;
        return from_bits(sign | (m > top ? top : m));
    } else {
        return fp_decode<L>(fp_encode<L, true>(x, r));
    }
}
// Código de 16 bits de um valor que já está no formato (finito): o mesmo de fp_encode, sem arredondar.
template <class L> RA_HD std::uint32_t pack(float v) {
    const std::uint32_t u = bits(v), sign = (u >> 31) << (L::kE + L::kM), mag = u & 0x7FFFFFFFu;
    if constexpr (L::kE == 8) {
        return sign | (mag >> (23 - L::kM));
    } else {
        if (mag >= min_normal_magnitude<L>())
            return sign | ((mag - (static_cast<std::uint32_t>(127 - L::kBias) << 23)) >> (23 - L::kM));
        return sign | static_cast<std::uint32_t>(mul_rn(from_bits(mag), pow2(L::kM - L::kEmin)));  // i · 2^(Emin − M)
    }
}
// Posit(16,1) de um float, sem passar pelo padrão de bits: os mesmos bits de Posit16::decode(Posit16::encode(x)). Com
// expoente s do float, o regime k = piso(s/2) ocupa k + 2 bits (k >= 0) ou 1 − k (k < 0), e sobram nf = 14 − rl bits de
// fração. Com nf >= 0 (s de −26 a 25), é o arredondamento da mantissa em nf bits, com o empate no último bit do posit: o
// da fração ou, com nf = 0, o bit de expoente (s & 1). Com o regime de 15 bits (s = 26, 27, −28 e −27) não cabe o bit de
// expoente, e a fronteira na sequência de bits é a potência de 2 do meio. Zero vai para +0 e não finitos para NaR.
RA_HD float posit16_round(float x) {
    const std::uint32_t u = bits(x), mag = u & 0x7FFFFFFFu;
    if (mag == 0) return 0.0f;
    if (mag >= 0x7F800000u) return from_bits(0x7FC00000u);
    std::uint32_t r;
    if (mag >= (155u << 23)) r = 155u << 23;      // >= 2^28: maxpos
    else if (mag <= (99u << 23)) r = 99u << 23;   // <= 2^-28: minpos
    else {
        const int s = static_cast<int>(mag >> 23) - 127;  // de −28 a 27
        if (s >= -26 && s <= 25) {
            const int k = s >= 0 ? s / 2 : -((1 - s) / 2);  // piso de s/2
            const int rl = k >= 0 ? k + 2 : 1 - k;
            const int drop = 23 - (14 - rl);  // bits descartados da mantissa: de 11 a 23
            const std::uint32_t odd = drop < 23 ? (mag >> drop) & 1u : static_cast<std::uint32_t>(s & 1);
            r = (mag + ((1u << (drop - 1)) - 1u) + odd) & ~((1u << drop) - 1u);
        } else if (s >= 26) {
            r = (s == 27 && (mag & 0x7FFFFFu)) ? (155u << 23) : (153u << 23);  // fronteira 2^27, empate em 2^26
        } else {
            r = s == -27 ? (101u << 23) : (99u << 23);  // fronteira 2^-27, empate em 2^-26
        }
    }
    return from_bits((u & 0x80000000u) | r);
}
}  // namespace ra

// Nome do formato para o contrato numérico: e8m10, e6m9...
template <class L> inline const char* layout_name() {
    static char name[16] = {};
    if (!name[0]) std::snprintf(name, sizeof name, "e%dm%d", L::kE, L::kM);
    return name;
}

template <class L> struct PackedFloat;

// Valor do formato nos registradores: o float exato, arredondado ao formato a cada operação. Acima de 16 bits, também o
// contêiner na memória (32 bits); até 16 bits, a memória guarda o código (PackedFloat).
template <class L> struct RoundedFloat {
    static_assert(L::kE >= 2 && L::kE <= 8 && L::kM >= 1 && L::kM <= 21,
                  "arredondamento correto pelo passo ímpar exige M <= 21 (dois bits a menos que o FP32)");
    float v;  // valor exato do formato
    static constexpr float max_value = static_cast<float>(L::max_finite()), min_value = -max_value;
    RA_HD RoundedFloat() = default;
    RA_HD static RoundedFloat of_value(float exact) {
        RoundedFloat r;
        r.v = exact;
        return r;
    }
    // x qualquer: arredondado ao formato (ao mais próximo).
    RA_HD static RoundedFloat rounded(float x) { return of_value(ra::round_rn<L>(x)); }
    RA_HD explicit RoundedFloat(float x) : v(ra::round_rn<L>(x)) {}
    RA_HD explicit RoundedFloat(int x) : RoundedFloat(static_cast<float>(x)) {}
    RA_HD explicit RoundedFloat(PackedFloat<L> p) : v(p.value()) {}  // leitura da memória: exata
#if defined(__CUDA_ARCH__)
    __device__ explicit RoundedFloat(double x) : RoundedFloat(static_cast<float>(x)) {}
#else
    // Constantes do host: o resto da conversão double -> float decide o arredondamento ímpar, sem duplo arredondamento.
    explicit RoundedFloat(double x)
        : RoundedFloat(ra::to_odd(static_cast<float>(x), static_cast<float>(x - static_cast<double>(static_cast<float>(x))))) {}
#endif
    RA_HD float value() const { return v; }
    RA_HD explicit operator float() const { return v; }
    RA_HD explicit operator double() const { return static_cast<double>(v); }
    RA_HD RoundedFloat& operator+=(RoundedFloat b) { return *this = *this + b; }
    friend RA_HD RoundedFloat operator+(RoundedFloat a, RoundedFloat b) { return rounded(ra::add_odd(a.v, b.v)); }
    friend RA_HD RoundedFloat operator-(RoundedFloat a, RoundedFloat b) { return rounded(ra::sub_odd(a.v, b.v)); }
    friend RA_HD RoundedFloat operator*(RoundedFloat a, RoundedFloat b) { return rounded(ra::mul_odd(a.v, b.v)); }
    friend RA_HD RoundedFloat operator-(RoundedFloat a) { return of_value(-a.v); }  // exato no formato
    friend RA_HD RoundedFloat operator/(RoundedFloat a, RoundedFloat b) { return rounded(ra::div_odd(a.v, b.v)); }
    static const char* name() { return layout_name<L>(); }
    static const char* contract_name() {
        static char text[48] = {};
        if (!text[0]) std::snprintf(text, sizeof text, "%s_each_operation_rn", layout_name<L>());
        return text;
    }
};

// Contêiner de 16 bits de um formato de até 16 bits na memória (campo, ladrilho do estado, coeficientes): o código de
// fp_encode. A leitura dá o float exato (RoundedFloat) e a escrita de um RoundedFloat empacota sem arredondar.
template <class L> struct PackedFloat {
    std::uint16_t raw;
    static constexpr float max_value = static_cast<float>(L::max_finite()), min_value = -max_value;
    RA_HD PackedFloat() = default;
    RA_HD static PackedFloat of_value(float exact) {
        // No corpo, e não na classe: a resolução de sobrecarga de RoundedFloat<L>(float) instancia a classe com qualquer L.
        static_assert(L::kBits <= 16 && ra::kFastIeee<L>, "contêiner de 16 bits de um formato IEEE com M <= 21");
        PackedFloat p;
        p.raw = static_cast<std::uint16_t>(ra::pack<L>(exact));
        return p;
    }
    RA_HD static PackedFloat rounded(float x) { return of_value(ra::round_rn<L>(x)); }
    RA_HD explicit PackedFloat(float x) : raw(rounded(x).raw) {}
    RA_HD explicit PackedFloat(int x) : PackedFloat(static_cast<float>(x)) {}
    RA_HD explicit PackedFloat(RoundedFloat<L> x) : raw(of_value(x.v).raw) {}
#if defined(__CUDA_ARCH__)
    __device__ explicit PackedFloat(double x) : PackedFloat(static_cast<float>(x)) {}
#else
    explicit PackedFloat(double x) : raw(of_value(RoundedFloat<L>(x).v).raw) {}
#endif
    RA_HD float value() const { return fp_decode<L>(raw); }
    RA_HD explicit operator float() const { return value(); }
    RA_HD explicit operator double() const { return static_cast<double>(value()); }
};

// Toda operação com arredondamento estocástico. O sorteio vem de uma chave levada pelo valor: cada operação mistura as
// chaves dos operandos, e os valores lidos da memória recebem chaves da célula, do passo e da posição no estêncil
// (load_keyed). Assim o resultado é o mesmo no host e no dispositivo e não depende da ordem de execução das threads.
template <class L> struct StochasticFloat {
    float v;            // valor no formato
    std::uint32_t key;  // estado do sorteio
    static constexpr float max_value = static_cast<float>(L::max_finite()), min_value = -max_value;
    RA_HD StochasticFloat() = default;
    RA_HD StochasticFloat(float value, std::uint32_t k) : v(value), key(k) {}
    // Constantes (coeficientes): ao mais próximo, sem sorteio.
    RA_HD explicit StochasticFloat(float x) : v(ra::round_rn<L>(x)), key(0u) {}
    RA_HD explicit StochasticFloat(int x) : StochasticFloat(static_cast<float>(x)) {}
#if defined(__CUDA_ARCH__)
    __device__ explicit StochasticFloat(double x) : StochasticFloat(static_cast<float>(x)) {}
#else
    explicit StochasticFloat(double x) : StochasticFloat(RoundedFloat<L>(x).value(), 0u) {}
#endif
    RA_HD explicit operator float() const { return v; }
    RA_HD explicit operator double() const { return static_cast<double>(v); }
    RA_HD static std::uint32_t next(std::uint32_t a, std::uint32_t b, std::uint32_t op) {
        return mix32(a * 0x9E3779B1u + (b ^ op) * 0x85EBCA77u + 0x632BE5ABu);
    }
    friend RA_HD StochasticFloat operator+(StochasticFloat a, StochasticFloat b) {
        const std::uint32_t k = next(a.key, b.key, 0x1u);
        return {ra::round_sr<L>(ra::add_odd(a.v, b.v), k), k};
    }
    friend RA_HD StochasticFloat operator-(StochasticFloat a, StochasticFloat b) {
        const std::uint32_t k = next(a.key, b.key, 0x2u);
        return {ra::round_sr<L>(ra::sub_odd(a.v, b.v), k), k};
    }
    friend RA_HD StochasticFloat operator/(StochasticFloat a, StochasticFloat b) {
        const std::uint32_t k = next(a.key, b.key, 0x4u);
        return {ra::round_sr<L>(ra::div_odd(a.v, b.v), k), k};
    }
    friend RA_HD StochasticFloat operator*(StochasticFloat a, StochasticFloat b) {
        const std::uint32_t k = next(a.key, b.key, 0x3u);
        return {ra::round_sr<L>(ra::mul_odd(a.v, b.v), k), k};
    }
    RA_HD StochasticFloat& operator+=(StochasticFloat b) { return *this = *this + b; }
    static const char* name() { return layout_name<L>(); }
    static const char* contract_name() {
        static char text[48] = {};
        if (!text[0]) std::snprintf(text, sizeof text, "%s_each_operation_sr", layout_name<L>());
        return text;
    }
};

// Posit(16,1): sinal, regime, um bit de expoente e fração; o valor de p > 0 é (1 + f/2^nf) · 2^(2k + e). Negativos em
// complemento de dois; 0x8000 é NaR. Arredondamento ao mais próximo, empate par, na sequência de bits; magnitudes acima de
// maxpos = 2^28 vão para maxpos e as não nulas abaixo de minpos = 2^-28 para minpos, como no padrão de posits.
// Posit16 é o padrão de 16 bits na memória; nos registradores, o valor exato fica num float (Posit16Value).
struct Posit16Value;
struct Posit16 {
    std::uint16_t raw;
    static constexpr float max_value = 268435456.0f, min_value = -268435456.0f;
    RA_HD static float decode(std::uint16_t p) {
        if (p == 0) return 0.0f;
        if (p == 0x8000u) return ra::from_bits(0x7FC00000u);
        const bool negative = (p & 0x8000u) != 0;
        const std::uint32_t a = negative ? (0x10000u - p) & 0xFFFFu : p;
        const std::uint32_t first = (a >> 14) & 1u;
        // Comprimento do regime: os bits iguais ao primeiro, a partir do bit 14 (no máximo 15).
        const std::uint32_t same = first ? (~a & 0x7FFFu) : a;
        int run = ra::clz32(same << 17);
        if (run > 15) run = 15;
        const int k = first ? run - 1 : -run;
        int pos = 13 - run;  // depois do bit que termina o regime
        int e = 0;
        if (pos >= 0) { e = static_cast<int>((a >> pos) & 1u); --pos; }
        const int nf = pos + 1;
        const std::uint32_t f = nf > 0 ? (a & ((1u << nf) - 1u)) : 0u;
        // (1 + f/2^nf) é exato em FP32 (nf <= 12) e 2^(2k+e) também (|2k + e| <= 28).
        const float mant = ra::from_bits((127u << 23) | (f << (23 - (nf > 0 ? nf : 0))));
        const float scale = ra::from_bits(static_cast<std::uint32_t>(2 * k + e + 127) << 23);
        const float v = ra::mul_rn(mant, scale);
        return negative ? -v : v;
    }
    RA_HD static std::uint16_t encode(float x) {
        const std::uint32_t u = ra::bits(x), mag = u & 0x7FFFFFFFu;
        if (mag == 0) return 0;
        if (mag >= 0x7F800000u) return 0x8000u;  // NaN e infinito: NaR
        std::uint32_t p;
        if (mag >= (155u << 23)) p = 0x7FFFu;        // >= 2^28: maxpos
        else if (mag <= (99u << 23)) p = 0x0001u;    // <= 2^-28: minpos
        else {
            const int scale = static_cast<int>(mag >> 23) - 127;
            const int k = scale >= 0 ? scale / 2 : -((-scale + 1) / 2);  // piso de scale / 2
            const int e = scale - 2 * k;
            std::uint64_t regime;
            int rlen;
            if (k >= 0) { regime = ((1ull << (k + 1)) - 1ull) << 1; rlen = k + 2; }
            else { regime = 1ull; rlen = -k + 1; }
            const std::uint64_t bits_all = (regime << 24) | (static_cast<std::uint64_t>(e) << 23) | (mag & 0x7FFFFFu);
            const int len = rlen + 24;  // os 15 bits mais altos formam o posit, sem o sinal
            const int drop = len - 15;
            p = static_cast<std::uint32_t>(bits_all >> drop);
            const std::uint64_t rest = bits_all & ((1ull << drop) - 1ull), half = 1ull << (drop - 1);
            if (rest > half || (rest == half && (p & 1u))) ++p;
            if (p == 0) p = 1;
            if (p > 0x7FFFu) p = 0x7FFFu;
        }
        if (u & 0x80000000u) p = (0x10000u - p) & 0xFFFFu;
        return static_cast<std::uint16_t>(p);
    }
    RA_HD Posit16() = default;
    RA_HD explicit Posit16(float x) : raw(encode(x)) {}
    RA_HD explicit Posit16(int x) : Posit16(static_cast<float>(x)) {}
#if defined(__CUDA_ARCH__)
    __device__ explicit Posit16(double x) : Posit16(static_cast<float>(x)) {}
#else
    explicit Posit16(double x)
        : raw(encode(ra::to_odd(static_cast<float>(x), static_cast<float>(x - static_cast<double>(static_cast<float>(x)))))) {}
#endif
    RA_HD explicit Posit16(Posit16Value x);  // escrita de um valor já no posit: exata
    RA_HD explicit operator float() const { return decode(raw); }
    RA_HD explicit operator double() const { return static_cast<double>(decode(raw)); }
    RA_HD static Posit16 of_raw(std::uint16_t r) { Posit16 p; p.raw = r; return p; }
    static const char* name() { return "posit16es1"; }
};

// Valor do posit nos registradores: o float exato, arredondado ao posit a cada operação (ra::posit16_round).
struct Posit16Value {
    float v;
    static constexpr float max_value = Posit16::max_value, min_value = Posit16::min_value;
    RA_HD Posit16Value() = default;
    RA_HD static Posit16Value of_value(float exact) {
        Posit16Value p;
        p.v = exact;
        return p;
    }
    RA_HD static Posit16Value rounded(float x) { return of_value(ra::posit16_round(x)); }
    RA_HD explicit Posit16Value(float x) : v(ra::posit16_round(x)) {}
    RA_HD explicit Posit16Value(int x) : Posit16Value(static_cast<float>(x)) {}
    RA_HD explicit Posit16Value(Posit16 p) : v(Posit16::decode(p.raw)) {}  // leitura da memória: exata
#if defined(__CUDA_ARCH__)
    __device__ explicit Posit16Value(double x) : Posit16Value(static_cast<float>(x)) {}
#else
    explicit Posit16Value(double x)
        : Posit16Value(ra::to_odd(static_cast<float>(x), static_cast<float>(x - static_cast<double>(static_cast<float>(x))))) {}
#endif
    RA_HD float value() const { return v; }
    RA_HD explicit operator float() const { return v; }
    RA_HD explicit operator double() const { return static_cast<double>(v); }
    friend RA_HD Posit16Value operator+(Posit16Value a, Posit16Value b) { return rounded(ra::add_odd(a.v, b.v)); }
    friend RA_HD Posit16Value operator-(Posit16Value a, Posit16Value b) { return rounded(ra::sub_odd(a.v, b.v)); }
    friend RA_HD Posit16Value operator*(Posit16Value a, Posit16Value b) { return rounded(ra::mul_odd(a.v, b.v)); }
    friend RA_HD Posit16Value operator/(Posit16Value a, Posit16Value b) { return rounded(ra::div_odd(a.v, b.v)); }
    // Negação exata; 0 − v dá +0 para o zero, o único zero do posit.
    friend RA_HD Posit16Value operator-(Posit16Value a) { return of_value(ra::sub_rn(0.0f, a.v)); }
    RA_HD Posit16Value& operator+=(Posit16Value b) { return *this = *this + b; }
    static const char* name() { return "posit16es1"; }
    static const char* contract_name() { return "posit16es1_each_operation_rn"; }
};
RA_HD Posit16::Posit16(Posit16Value x) : raw(encode(x.v)) {}

template <class T> struct is_rounded_arith : std::false_type {};
template <class L> struct is_rounded_arith<RoundedFloat<L>> : std::true_type {};
template <class L> struct is_rounded_arith<StochasticFloat<L>> : std::true_type {};
template <> struct is_rounded_arith<Posit16Value> : std::true_type {};
}  // namespace stencil
