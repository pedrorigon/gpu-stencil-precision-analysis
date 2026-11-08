// Formatos de ponto flutuante de poucos bits em software, no host e no dispositivo (DEC-028): decodificação e
// codificação de um float para um formato (E, M) qualquer, com arredondamento ao mais próximo (empate para par) ou
// estocástico. Arredondamento estocástico: o resultado é o vizinho inferior ou superior do formato, com probabilidade
// proporcional à distância, de modo que o erro tem média zero e um incremento menor que meio ULP não se perde sempre
// (Croci e Giles, IMA J. Numer. Anal., 2022). O sorteio vem de um hash determinístico de (índice, passo): a execução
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

// Códigos reservados: nenhum (todos finitos, como FP4 e FP6 do OCP), só o NaN em S.1..1.1..1 (E4M3 "fn") ou o
// expoente todo em 1 para infinito e NaN (IEEE: FP16, BF16, E5M2).
enum class FpSpecials { None, Fn, Ieee };

template <int E, int M, FpSpecials SP>
struct FpLayout {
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
    if (mag < 0x00800000u) return sign;  // zero (subnormais do FP32 estão muito abaixo dos formatos usados)
    const int ey = static_cast<int>(mag >> 23) - 127;
    const int extra = L::kEmin - ey;  // > 0: subnormal do formato
    const int shift = (23 - L::kM) + (extra > 0 ? extra : 0);
    if (shift > 31) return sign;
    const std::uint32_t m24 = (mag & 0x7FFFFFu) | 0x800000u;
    std::uint32_t i = m24 >> shift;
    const std::uint32_t rem = m24 & ((1u << shift) - 1u);
    if constexpr (STOCHASTIC) {
        i += rem > (r >> (32 - shift)) ? 1u : 0u;
    } else {
        const std::uint32_t half = 1u << (shift - 1);
        i += (rem > half || (rem == half && (i & 1u))) ? 1u : 0u;
    }
    // Normal: o vai-um da mantissa incrementa o expoente naturalmente; subnormal: i já é o código.
    std::uint32_t code = extra > 0 ? i : (static_cast<std::uint32_t>(ey + L::kBias) << L::kM) + (i - (1u << L::kM));
    if (code > L::kMaxCode) code = L::kMaxCode;
    return sign | code;
}

// Código do formato L -> float (exato). Só para formatos cuja menor unidade é normal em FP32 (todos, menos BF16).
template <class L>
LOWBIT_HD float fp_decode(std::uint32_t u) {
    const std::uint32_t mag = u & L::kMagMask;
    const std::uint32_t e = mag >> L::kM, m = mag & ((1u << L::kM) - 1u);
    const std::uint32_t sign = ((u >> (L::kE + L::kM)) & 1u) << 31;
    if (e == 0) {
        const float unit = bits_to_float(static_cast<std::uint32_t>(L::kEmin - L::kM + 127) << 23);
        return bits_to_float(float_to_bits(static_cast<float>(static_cast<int>(m)) * unit) | sign);
    }
    return bits_to_float(sign | (static_cast<std::uint32_t>(static_cast<int>(e) - L::kBias + 127) << 23) |
                         (m << (23 - L::kM)));
}

}  // namespace stencil
