// Formatos de ponto flutuante de poucos bits em software, no host e no dispositivo (DEC-028): decodificação e
// codificação de um float para um formato (E, M) qualquer, com arredondamento ao mais próximo (empate para par) ou
// estocástico. Arredondamento estocástico: o resultado é o vizinho inferior ou superior do formato, com probabilidade
// proporcional à distância, de modo que o erro tem média zero e um incremento menor que meio ULP não se perde sempre
// (Croci, Fasi, Higham, Mary e Mikaitis, Royal Society Open Science, 2022). O sorteio vem de um hash determinístico de (índice, passo): a execução
// continua reproduzível bit a bit e não depende da ordem das threads.
// Sem dependência além do C++17; em CUDA, as funções valem no host e no dispositivo.
#pragma once

#include <cstdint>
#include <cstring>

#if defined(__CUDACC__)
  #define LOWBIT_HD __host__ __device__ __forceinline__
#else
  #define LOWBIT_HD inline
#endif

namespace stencil {

// Incrementar quando uma correção altera a trajetória numérica. Dados da versão 1 permanecem históricos.
inline constexpr int kNumericContractVersion = 2;

LOWBIT_HD std::uint32_t float_to_bits(float x) {
#if defined(__CUDA_ARCH__)
    return __float_as_uint(x);
#else
    std::uint32_t u;
    std::memcpy(&u, &x, sizeof u);
    return u;
#endif
}

LOWBIT_HD float bits_to_float(std::uint32_t u) {
#if defined(__CUDA_ARCH__)
    return __uint_as_float(u);
#else
    float x;
    std::memcpy(&x, &u, sizeof x);
    return x;
#endif
}

// Finalizador do MurmurHash3: bijeção de 32 bits com boa difusão.
LOWBIT_HD std::uint32_t mix32(std::uint32_t h) {
    h ^= h >> 16;
    h *= 0x85EBCA6Bu;
    h ^= h >> 13;
    h *= 0xC2B2AE35u;
    h ^= h >> 16;
    return h;
}

// Bits uniformes para o sorteio do arredondamento de uma célula num passo.
LOWBIT_HD std::uint32_t rounding_bits(long long cell, std::uint32_t step_key) {
    const std::uint32_t lo = static_cast<std::uint32_t>(cell);
    const std::uint32_t hi = static_cast<std::uint32_t>(static_cast<unsigned long long>(cell) >> 32);
    return mix32(lo * 0x9E3779B1u + hi * 0x85EBCA77u + step_key);
}

// Semente de arredondamento independente da entrada. Zero preserva a sequência histórica fora das correções do codec.
LOWBIT_HD std::uint32_t rounding_step_key(std::uint32_t step, std::uint64_t seed=0) {
    const std::uint32_t salt=seed?mix32(std::uint32_t(seed))^mix32(std::uint32_t(seed>>32)^0x85ebca6bu):0u;
    return mix32((step+1u)^salt);
}

// Códigos reservados: nenhum (todos finitos, como FP4 e FP6 do OCP), só o NaN em S.1..1.1..1 (E4M3 "fn") ou o
// expoente todo em 1 para infinito e NaN (IEEE: FP16, BF16, E5M2).
enum class FpSpecials { None, Fn, Ieee };

template <int E, int M, FpSpecials SP>
struct FpLayout {
    static constexpr FpSpecials kSpecials = SP;
    static constexpr int kE = E, kM = M, kBits = 1 + E + M;
    static constexpr int kBias = (1 << (E - 1)) - 1;
    static constexpr int kEmin = 1 - kBias;  // menor expoente normal
    static constexpr std::uint32_t kMagMask = (1u << (E + M)) - 1u;
    static constexpr std::uint32_t kMaxCode = SP == FpSpecials::None ? kMagMask
                                            : SP == FpSpecials::Fn   ? kMagMask - 1u
                                                                     : (((1u << E) - 1u) << M) - 1u;
    // Maior valor finito do formato.
    static constexpr double max_finite() {
        const std::uint32_t e = kMaxCode >> M, m = kMaxCode & ((1u << M) - 1u);
        double v = 1.0 + static_cast<double>(m) / static_cast<double>(1u << M);
        for (int k = static_cast<int>(e) - kBias; k > 0; --k) v *= 2.0;
        return v;
    }
};

using LayoutF16 = FpLayout<5, 10, FpSpecials::Ieee>;
using LayoutBF16 = FpLayout<8, 7, FpSpecials::Ieee>;
using LayoutE4M3 = FpLayout<4, 3, FpSpecials::Fn>;
using LayoutE5M2 = FpLayout<5, 2, FpSpecials::Ieee>;

// float -> código do formato L, com saturação no maior finito. STOCHASTIC: `r` traz os bits uniformes do sorteio.
template <class L, bool STOCHASTIC>
LOWBIT_HD std::uint32_t fp_encode(float y, std::uint32_t r) {
    const std::uint32_t b = float_to_bits(y);
    const std::uint32_t sign = (b >> 31) << (L::kE + L::kM);
    const std::uint32_t mag = b & 0x7FFFFFFFu;
    if (mag == 0) return sign;
    // Este codec é satfinite, inclusive para entradas não finitas. Diagnósticos contam essas entradas antes daqui.
    if (mag >= 0x7F800000u) return sign | L::kMaxCode;
    const bool float_subnormal = mag < 0x00800000u;
    const int ey = float_subnormal ? -126 : static_cast<int>(mag >> 23) - 127;
    const int extra = L::kEmin - ey;  // > 0: subnormal do formato
    const int shift = (23 - L::kM) + (extra > 0 ? extra : 0);
    const std::uint32_t m24 = (mag & 0x7FFFFFu) | (float_subnormal ? 0u : 0x800000u);
    if (shift >= 32) {
        if constexpr (STOCHASTIC) {
            // Probabilidade m24 / 2^shift, discretizada para o sorteio de 32 bits (erro < 2^-32).
            // Antes, toda esta região era zerada, mesmo para probabilidades como 1/1024.
            const std::uint32_t threshold = shift < 56 ? m24 >> (shift - 32) : 0u;
            return sign | (r < threshold ? 1u : 0u);
        }
        return sign;  // m24 < 2^24: RN é zero neste regime.
    }
    std::uint32_t i = m24 >> shift;
    const std::uint32_t rem = m24 & ((1u << shift) - 1u);
    if constexpr (STOCHASTIC) {
        i += rem > (r >> (32 - shift)) ? 1u : 0u;
    } else {
        const std::uint32_t half = 1u << (shift - 1);
        i += (rem > half || (rem == half && (i & 1u))) ? 1u : 0u;
    }
    // Normal: o vai-um da mantissa incrementa o expoente naturalmente; subnormal: i já é o código.
    std::uint32_t code = extra > 0 || float_subnormal ? i : (static_cast<std::uint32_t>(ey + L::kBias) << L::kM) + (i - (1u << L::kM));
    if (code > L::kMaxCode) code = L::kMaxCode;
    return sign | code;
}

// Código do formato L -> float, incluindo subnormais BF16 e códigos especiais IEEE/FN.
template <class L>
LOWBIT_HD float fp_decode(std::uint32_t u) {
    const std::uint32_t mag = u & L::kMagMask;
    const std::uint32_t e = mag >> L::kM, m = mag & ((1u << L::kM) - 1u);
    const std::uint32_t sign = ((u >> (L::kE + L::kM)) & 1u) << 31;
    if constexpr (L::kSpecials == FpSpecials::Ieee) {
        if (e == (1u << L::kE) - 1u)
            return bits_to_float(sign | 0x7F800000u | (m << (23 - L::kM)));
    } else if constexpr (L::kSpecials == FpSpecials::Fn) {
        if (mag == L::kMagMask) return bits_to_float(sign | 0x7FC00000u);
    }
    if (e == 0) {
        if constexpr (L::kEmin - L::kM < -126)
            return bits_to_float(sign | (m << (L::kEmin - L::kM + 149)));
        const float unit = bits_to_float(static_cast<std::uint32_t>(L::kEmin - L::kM + 127) << 23);
        return bits_to_float(float_to_bits(static_cast<float>(static_cast<int>(m)) * unit) | sign);
    }
    return bits_to_float(sign | (static_cast<std::uint32_t>(static_cast<int>(e) - L::kBias + 127) << 23) |
                         (m << (23 - L::kM)));
}

// Formato (E, M) escolhido na execução, para as varreduras E/M do A1 e do C2 (docs/11): as mesmas regras de fp_encode e
// fp_decode, com E, M, códigos especiais e arredondamento como valores, de modo que um binário cubra a grade inteira.
// Todo valor do formato é um float exato: 2 ≤ E ≤ 8, 1 ≤ M ≤ 23 e, com E = 8, o expoente todo em 1 reservado (IEEE),
// como no próprio FP32. Com M = 23 e E = 8, o formato é o FP32 e o arredondamento é a identidade nos finitos. A
// codificação é satfinite, como nos templates: estouro e entradas não finitas vão para o maior finito.
struct FpFormat {
    int e = 8, m = 23;
    FpSpecials specials = FpSpecials::Ieee;
    bool stochastic = false;
};

LOWBIT_HD bool fp_format_valid(const FpFormat& f) {
    return f.e >= 2 && f.e <= 8 && f.m >= 1 && f.m <= 23 && (f.e < 8 || f.specials == FpSpecials::Ieee);
}

LOWBIT_HD int fp_format_bias(const FpFormat& f) { return (1 << (f.e - 1)) - 1; }

LOWBIT_HD std::uint32_t fp_format_mag_mask(const FpFormat& f) { return (1u << (f.e + f.m)) - 1u; }

LOWBIT_HD std::uint32_t fp_format_max_code(const FpFormat& f) {
    const std::uint32_t mag = fp_format_mag_mask(f);
    return f.specials == FpSpecials::None ? mag : f.specials == FpSpecials::Fn ? mag - 1u : (((1u << f.e) - 1u) << f.m) - 1u;
}

// float -> código do formato f. Com f.stochastic, `r` traz os bits uniformes do sorteio; sem, é ignorado.
LOWBIT_HD std::uint32_t fp_encode_rt(float y, std::uint32_t r, const FpFormat& f) {
    const std::uint32_t b = float_to_bits(y);
    const std::uint32_t sign = (b >> 31) << (f.e + f.m);
    const std::uint32_t mag = b & 0x7FFFFFFFu;
    const std::uint32_t max_code = fp_format_max_code(f);
    if (mag == 0) return sign;
    if (mag >= 0x7F800000u) return sign | max_code;
    const bool float_subnormal = mag < 0x00800000u;
    const int bias = fp_format_bias(f);
    const int ey = float_subnormal ? -126 : static_cast<int>(mag >> 23) - 127;
    const int extra = (1 - bias) - ey;  // > 0: subnormal do formato
    const int shift = (23 - f.m) + (extra > 0 ? extra : 0);
    const std::uint32_t m24 = (mag & 0x7FFFFFu) | (float_subnormal ? 0u : 0x800000u);
    if (shift >= 32) {
        if (f.stochastic) {
            const std::uint32_t threshold = shift < 56 ? m24 >> (shift - 32) : 0u;
            return sign | (r < threshold ? 1u : 0u);
        }
        return sign;
    }
    std::uint32_t i = m24 >> shift;
    if (shift > 0) {  // shift = 0 só com M = 23 fora dos subnormais do formato: o valor já é exato
        const std::uint32_t rem = m24 & ((1u << shift) - 1u);
        if (f.stochastic) {
            i += rem > (r >> (32 - shift)) ? 1u : 0u;
        } else {
            const std::uint32_t half = 1u << (shift - 1);
            i += (rem > half || (rem == half && (i & 1u))) ? 1u : 0u;
        }
    }
    std::uint32_t code = extra > 0 || float_subnormal ? i
                                                      : (static_cast<std::uint32_t>(ey + bias) << f.m) + (i - (1u << f.m));
    if (code > max_code) code = max_code;
    return sign | code;
}

// Código do formato f -> float, incluindo subnormais e os códigos especiais IEEE e FN.
LOWBIT_HD float fp_decode_rt(std::uint32_t u, const FpFormat& f) {
    const std::uint32_t mag = u & fp_format_mag_mask(f);
    const std::uint32_t e = mag >> f.m, m = mag & ((1u << f.m) - 1u);
    const std::uint32_t sign = ((u >> (f.e + f.m)) & 1u) << 31;
    if (f.specials == FpSpecials::Ieee) {
        if (e == (1u << f.e) - 1u) return bits_to_float(sign | 0x7F800000u | (m << (23 - f.m)));
    } else if (f.specials == FpSpecials::Fn) {
        if (mag == fp_format_mag_mask(f)) return bits_to_float(sign | 0x7FC00000u);
    }
    const int bias = fp_format_bias(f), emin = 1 - bias;
    if (e == 0) {
        if (emin - f.m < -126) return bits_to_float(sign | (m << (emin - f.m + 149)));
        const float unit = bits_to_float(static_cast<std::uint32_t>(emin - f.m + 127) << 23);
        return bits_to_float(float_to_bits(static_cast<float>(static_cast<int>(m)) * unit) | sign);
    }
    return bits_to_float(sign | (static_cast<std::uint32_t>(static_cast<int>(e) - bias + 127) << 23) | (m << (23 - f.m)));
}

// Valor de y no formato f: o float que o código representa.
LOWBIT_HD float fp_round_rt(float y, std::uint32_t r, const FpFormat& f) { return fp_decode_rt(fp_encode_rt(y, r, f), f); }

LOWBIT_HD float fp_format_max_finite(const FpFormat& f) { return fp_decode_rt(fp_format_max_code(f), f); }

// [X2, H1] Distância de x, um valor do formato f, ao vizinho representável no sentido de `upward` (para +inf ou para
// -inf), como directional_gap do HotSpot3D: do zero, o menor subnormal; 0 quando o vizinho passaria do maior finito (a
// codificação satfinite não sai do lugar) e nos códigos não finitos. A diferença entre vizinhos do formato é exata em
// float. Um x fora do formato é antes arredondado a ele, ao mais próximo.
LOWBIT_HD float fp_directional_gap_rt(float x, bool upward, const FpFormat& f) {
    FpFormat nearest = f;
    nearest.stochastic = false;
    const std::uint32_t code = fp_encode_rt(x, 0u, nearest);
    const std::uint32_t mag = code & fp_format_mag_mask(f);
    const std::uint32_t max_code = fp_format_max_code(f);
    if (mag > max_code) return 0.0f;
    if (mag == 0) return fp_decode_rt(1u, f);
    const bool negative = ((code >> (f.e + f.m)) & 1u) != 0;
    const bool away = upward != negative;  // a magnitude cresce
    if (away && mag == max_code) return 0.0f;
    const float a = fp_decode_rt(mag, f), b = fp_decode_rt(away ? mag + 1u : mag - 1u, f);
    return away ? b - a : a - b;
}

}  // namespace stencil
