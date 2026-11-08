// Esquema de Ozaki aplicado à atualização do HotSpot3D (DEC-028): FP64 emulado, sem nenhuma instrução FP64 no kernel.
// Ozaki, Ogita, Oishi e Rump (Numer. Algorithms, 2012) dividem as entradas em fatias tais que cada produto parcial não
// tem erro de arredondamento na precisão de trabalho, e somam os produtos parciais com precisão. Aqui, a atualização é
// um produto escalar de 8 termos (cc T + cw TW + ce TE + cs TS + cn TN + cb TB + ct TA + sdc P) mais a constante
// ct * amb, e a precisão de trabalho é FP32:
//   - cada valor FP64 vira ponto fixo de 63 bits (LSB 2^-53, T < 2^10) só com operações inteiras;
//   - valores e pesos são divididos em 6 fatias de 10 bits: um produto tem até 20 bits e a soma de 8 produtos até 23,
//     portanto cada produto escalar parcial é exato em FP32 (24 bits de significando), com ou sem FMA;
//   - os produtos parciais S(a, b) entram numa soma inteira de 64 bits, com peso 2^-(10 (a + b + 1)). Os pares com
//     a + b > 6 ficam abaixo de 2^-57 e são omitidos;
//   - o resultado é arredondado uma só vez para FP64 (ao mais próximo, empate para par).
// Diferente do DGEMM de Mukunoki (2025) e do Ozaki 2.5 de Matsuoka (2026), não há Tensor Cores: a atualização não é um
// produto de matrizes densas, e o custo fica nas fatias de cada célula (ver DEC-028).
#pragma once

#include <cmath>
#include <cstdint>
#include <cstring>

#include "hotspot3d_codec.cuh"

namespace hotspot3d {

#if defined(__CUDA_ARCH__)
  #define HS3D_UNROLL _Pragma("unroll")
#else
  #define HS3D_UNROLL
#endif

inline constexpr int kOzakiSlices = 6;
inline constexpr int kOzakiMaxPair = 6;  // a + b <= 6
inline constexpr int kOzakiTerms = 8;

// Pesos em fatias: c[termo][fatia] com o valor do peso = soma c[termo][a] * 2^-(10 (a + 1)).
struct OzakiCoeffs {
    float c[kOzakiTerms][kOzakiSlices];
    std::uint64_t amb_term;    // ct * amb, em unidades de 2^-53
    int power_shift;           // a potência entra multiplicada por 2^power_shift, e sdc dividido por esse fator
};

// Bits de um FP64 positivo -> ponto fixo com LSB 2^-53, multiplicado por 2^extra.
HS3D_HD std::uint64_t ozaki_fixed(std::uint64_t bits, int extra) {
    const int e = static_cast<int>((bits >> 52) & 0x7FFu);
    if (e == 0) return 0;
    const std::uint64_t m = (bits & 0xFFFFFFFFFFFFFull) | (1ull << 52);
    const int shift = e - 1022 + extra;  // value = m * 2^(e - 1075); em unidades de 2^-53: m * 2^(e - 1022)
    return shift >= 0 ? m << shift : (shift > -64 ? m >> (-shift) : 0ull);
}

// Fatias de 10 bits do ponto fixo de 63 bits, da mais significativa à menos significativa.
HS3D_HD void ozaki_slices(std::uint64_t x, float out[kOzakiSlices]) {
    const std::uint32_t hi = static_cast<std::uint32_t>(x >> 32), lo = static_cast<std::uint32_t>(x);
    out[0] = static_cast<float>(hi >> 21);
    out[1] = static_cast<float>((hi >> 11) & 1023u);
    out[2] = static_cast<float>((hi >> 1) & 1023u);
    out[3] = static_cast<float>(((hi & 1u) << 9) | (lo >> 23));
    out[4] = static_cast<float>((lo >> 13) & 1023u);
    out[5] = static_cast<float>((lo >> 3) & 1023u);
}

// Soma inteira (LSB 2^-53) -> bits do FP64 mais próximo, empate para par; só operações inteiras.
HS3D_HD std::uint64_t ozaki_to_bits(std::uint64_t r) {
    if (r == 0) return 0;
    int msb = 63;
#if defined(__CUDA_ARCH__)
    msb = 63 - __clzll(static_cast<long long>(r));
#else
    msb = 63 - __builtin_clzll(r);
#endif
    std::uint64_t m;
    int biased = msb - 53 + 1023;
    if (msb > 52) {
        const int drop = msb - 52;
        m = r >> drop;
        const std::uint64_t rem = r & ((1ull << drop) - 1ull), half = 1ull << (drop - 1);
        if (rem > half || (rem == half && (m & 1ull))) ++m;
        if (m >> 53) { m >>= 1; ++biased; }
    } else {
        m = r << (52 - msb);
    }
    return (static_cast<std::uint64_t>(biased) << 52) | (m & 0xFFFFFFFFFFFFFull);
}

// Uma atualização, igual no kernel e na referência CPU.
HS3D_HD std::uint64_t ozaki_update(std::uint64_t cc_t, std::uint64_t w, std::uint64_t e, std::uint64_t s, std::uint64_t n,
                                   std::uint64_t below, std::uint64_t above, std::uint64_t pw, const OzakiCoeffs& d) {
    float x[kOzakiTerms][kOzakiSlices];
    ozaki_slices(ozaki_fixed(cc_t, 0), x[0]);
    ozaki_slices(ozaki_fixed(w, 0), x[1]);
    ozaki_slices(ozaki_fixed(e, 0), x[2]);
    ozaki_slices(ozaki_fixed(s, 0), x[3]);
    ozaki_slices(ozaki_fixed(n, 0), x[4]);
    ozaki_slices(ozaki_fixed(below, 0), x[5]);
    ozaki_slices(ozaki_fixed(above, 0), x[6]);
    ozaki_slices(ozaki_fixed(pw, d.power_shift), x[7]);
    std::uint64_t r = d.amb_term;
    HS3D_UNROLL
    for (int a = 0; a < kOzakiSlices; ++a) {
        HS3D_UNROLL
        for (int b = 0; b < kOzakiSlices; ++b) {
            if (a + b > kOzakiMaxPair) continue;
            float acc = 0.0f;
            HS3D_UNROLL
            for (int k = 0; k < kOzakiTerms; ++k) acc = acc + d.c[k][a] * x[k][b];
            const std::uint64_t si = static_cast<std::uint32_t>(acc);  // exato: inteiro < 2^24
            const int sh = 43 - 10 * (a + b);  // peso 2^-(10 (a + b + 1)) em unidades de 2^-53
            r += sh >= 0 ? si << sh : si >> (-sh);
        }
    }
    return ozaki_to_bits(r);
}

// Peso em [0, 1) -> fatias; arredondado ao mais próximo em 60 bits, sem aritmética FP64 no dispositivo (só no host).
inline void ozaki_split_weight(double w, float out[kOzakiSlices]) {
    std::uint64_t q = static_cast<std::uint64_t>(std::llround(std::ldexp(std::fabs(w), 59))) << 1;
    for (int a = 0; a < kOzakiSlices; ++a) {
        out[a] = static_cast<float>((q >> (50 - 10 * a)) & 1023u);
    }
}

// Pesos do kernel a partir dos parâmetros em FP64 (no host): a potência é reescalada se sdc >= 1, para o peso caber.
inline OzakiCoeffs ozaki_coeffs(double cc, double cw, double ce, double cs, double cn, double cb, double ct, double sdc,
                                double amb) {
    OzakiCoeffs d{};
    int shift = 0;
    double sdc_w = sdc;
    while (sdc_w >= 0.5) { sdc_w *= 0.5; ++shift; }
    d.power_shift = shift;
    ozaki_split_weight(cc, d.c[0]);
    ozaki_split_weight(cw, d.c[1]);
    ozaki_split_weight(ce, d.c[2]);
    ozaki_split_weight(cs, d.c[3]);
    ozaki_split_weight(cn, d.c[4]);
    ozaki_split_weight(cb, d.c[5]);
    ozaki_split_weight(ct, d.c[6]);
    ozaki_split_weight(sdc_w, d.c[7]);
    d.amb_term = static_cast<std::uint64_t>(std::llround(std::ldexp(ct * amb, 53)));
    return d;
}

// Referência CPU: mesmo laço do kernel, com as mesmas funções.
inline void cpu_reference_ozaki(const std::uint64_t* power, std::uint64_t* state, std::uint64_t* scratch, int nx, int ny,
                                int nz, int steps, const OzakiCoeffs& d) {
    const long long plane = static_cast<long long>(nx) * ny;
    std::uint64_t* in = state;
    std::uint64_t* out = scratch;
    for (int s = 0; s < steps; ++s) {
        for (int z = 0; z < nz; ++z)
            for (int y = 0; y < ny; ++y)
                for (int x = 0; x < nx; ++x) {
                    const long long c = x + static_cast<long long>(y) * nx + z * plane;
                    const long long w = (x == 0) ? c : c - 1, e = (x == nx - 1) ? c : c + 1;
                    const long long n = (y == 0) ? c : c - nx, so = (y == ny - 1) ? c : c + nx;
                    const long long b = (z == 0) ? c : c - plane, t = (z == nz - 1) ? c : c + plane;
                    out[c] = ozaki_update(in[c], in[w], in[e], in[so], in[n], in[b], in[t], power[c], d);
                }
        std::swap(in, out);
    }
    if (in != state) std::memcpy(state, in, sizeof(std::uint64_t) * static_cast<std::size_t>(plane) * nz);
}

// Marcador do programa principal: o estado é um array de bits de FP64 (8 bytes por célula).
struct OzakiCodec {
    using U = std::uint64_t;
    static constexpr bool kStochastic = false, kOzaki = true;
    static constexpr int kBits = 64;
    static CodecRange make_range(double, double) { return CodecRange{}; }
    static U to_units(double v, std::uint32_t) {
        std::uint64_t u;
        std::memcpy(&u, &v, sizeof u);
        return u;
    }
    static double from_units(U u) {
        double v;
        std::memcpy(&v, &u, sizeof v);
        return v;
    }
    static bool saturated(U) { return false; }
};

}  // namespace hotspot3d
