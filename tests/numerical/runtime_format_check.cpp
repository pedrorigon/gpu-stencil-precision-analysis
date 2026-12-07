// Codec (E, M) escolhido na execução (lowbit_float.hpp, A1 e C2 do Paper 1), no host:
//   1. bit a bit igual a fp_encode/fp_decode compilados para o mesmo layout, em RN e SR, nos layouts que o estudo já
//      usa e em layouts de mantissa larga (até M = 22), com entradas de borda, pontos médios e padrões aleatórios;
//   2. oráculo independente, com níveis calculados em double, em formatos que só o caminho em execução alcança;
//   3. E8M23 é o FP32: identidade em todo float finito, nos dois arredondamentos; 4. limites e validação dos parâmetros;
//   5. distância direcional ao vizinho representável (fp_directional_gap_rt, X2), contra os níveis em double.
// Sai com código 1 se alguma verificação falhar.
#include "lowbit_float.hpp"

#include <cfloat>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <random>
#include <vector>

using stencil::FpFormat;
using stencil::FpSpecials;

static unsigned long long cases = 0, failures = 0;
static void require(bool ok, const char* what, double x = 0.0, unsigned long long a = 0, unsigned long long b = 0) {
    ++cases;
    if (!ok && failures++ < 20) std::fprintf(stderr, "FAIL %s (x=%a, %llx != %llx)\n", what, x, a, b);
}

static std::uint32_t bits(float x) { return stencil::float_to_bits(x); }

template <class L>
static FpFormat format_of(bool stochastic) {
    return FpFormat{L::kE, L::kM, L::kSpecials, stochastic};
}

// Entradas de borda do float e do formato L, pontos médios entre níveis vizinhos e padrões aleatórios.
template <class L>
static void compare_with_template(std::mt19937& rng) {
    const FpFormat rn = format_of<L>(false), sr = format_of<L>(true);
    std::uniform_int_distribution<std::uint32_t> any;
    std::vector<float> inputs = {0.0f, -0.0f, FLT_MIN, -FLT_MIN, FLT_MAX, -FLT_MAX, INFINITY, -INFINITY, NAN,
                                 std::ldexp(1.0f, -149), -std::ldexp(1.0f, -149), 1.0f, -1.0f};
    const std::uint32_t top = L::kMaxCode;
    const std::uint32_t stride = top > 4096u ? top / 4096u : 1u;
    for (std::uint32_t i = 0; i <= top; i += stride) {
        const float a = stencil::fp_decode<L>(i);
        inputs.push_back(a);
        inputs.push_back(std::nextafter(a, INFINITY));
        inputs.push_back(std::nextafter(a, -INFINITY));
        if (i < top) {
            const float b = stencil::fp_decode<L>(i + 1);
            const float mid = static_cast<float>((static_cast<double>(a) + static_cast<double>(b)) / 2);
            inputs.push_back(mid);
            inputs.push_back(std::nextafter(mid, INFINITY));
            inputs.push_back(std::nextafter(mid, -INFINITY));
        }
    }
    const float max_finite = stencil::fp_decode<L>(top);
    for (float x : {max_finite, std::nextafter(max_finite, INFINITY), 2.0f * max_finite}) inputs.push_back(x);
    for (int k = 0; k < 200000; ++k) inputs.push_back(stencil::bits_to_float(any(rng)));
    for (float x : inputs) {
        const std::uint32_t r = any(rng);
        for (float v : {x, -x}) {
            const std::uint32_t want_rn = stencil::fp_encode<L, false>(v, r), got_rn = stencil::fp_encode_rt(v, r, rn);
            require(got_rn == want_rn, "RN igual ao template", v, got_rn, want_rn);
            for (std::uint32_t rr : {r, 0u, 0xFFFFFFFFu}) {
                const std::uint32_t want_sr = stencil::fp_encode<L, true>(v, rr), got_sr = stencil::fp_encode_rt(v, rr, sr);
                require(got_sr == want_sr, "SR igual ao template", v, got_sr, want_sr);
            }
        }
    }
    const std::uint32_t codes = 2u * (L::kMagMask + 1u);
    const std::uint32_t code_stride = codes > (1u << 18) ? codes / (1u << 18) : 1u;
    for (std::uint32_t u = 0; u < codes; u += code_stride) {
        const std::uint32_t want = bits(stencil::fp_decode<L>(u)), got = bits(stencil::fp_decode_rt(u, rn));
        require(got == want, "decodificação igual ao template", u, got, want);
    }
    require(stencil::fp_format_max_finite(rn) == max_finite, "maior finito igual ao template", max_finite);
}

// Nível do código u (sem sinal) calculado em double, sem o codec.
static double level(std::uint32_t u, const FpFormat& f) {
    const int bias = (1 << (f.e - 1)) - 1, e = static_cast<int>(u >> f.m);
    const double m = static_cast<double>(u & ((1u << f.m) - 1u));
    return e ? std::ldexp(1.0 + std::ldexp(m, -f.m), e - bias) : std::ldexp(m, 1 - bias - f.m);
}

static void independent_oracle(const FpFormat& base, std::mt19937& rng) {
    const FpFormat rn{base.e, base.m, base.specials, false}, sr{base.e, base.m, base.specials, true};
    const std::uint32_t top = stencil::fp_format_max_code(rn), sign = 1u << (rn.e + rn.m);
    std::uniform_int_distribution<std::uint32_t> pick(0u, top - 1u);
    std::vector<std::uint32_t> codes = {0u, 1u, (1u << rn.m) - 1u, 1u << rn.m, top - 1u};
    for (int k = 0; k < 20000; ++k) codes.push_back(pick(rng));
    for (std::uint32_t i : codes) {
        const double a = level(i, rn), b = level(i + 1, rn);
        require(static_cast<double>(stencil::fp_decode_rt(i, rn)) == a, "decodificação no nível exato", a);
        require(static_cast<double>(stencil::fp_decode_rt(i | sign, rn)) == -a, "decodificação negativa", a);
        require(stencil::fp_encode_rt(static_cast<float>(a), 0u, rn) == i, "RN ida e volta", a);
        require(stencil::fp_encode_rt(static_cast<float>(a), 0x12345678u, sr) == i, "SR preserva nível exato", a);
        const float mid = static_cast<float>((a + b) / 2);
        for (float x : {std::nextafter(mid, -INFINITY), mid, std::nextafter(mid, INFINITY)}) {
            const double da = std::fabs(static_cast<double>(x) - a), db = std::fabs(static_cast<double>(x) - b);
            const std::uint32_t want = da < db ? i : db < da ? i + 1 : ((i & 1u) ? i + 1 : i);
            require(stencil::fp_encode_rt(x, 0u, rn) == want, "RN ao mais próximo, empate para par", x);
            require(stencil::fp_encode_rt(-x, 0u, rn) == (want | sign), "RN simétrico no sinal", x);
            // SR: só os dois vizinhos; o vizinho superior com r = 0 sempre que houver resto.
            const std::uint32_t up = stencil::fp_encode_rt(x, 0u, sr), down = stencil::fp_encode_rt(x, 0xFFFFFFFFu, sr);
            require((up == i || up == i + 1) && (down == i || down == i + 1), "SR entre os vizinhos", x);
            require(static_cast<double>(x) == a || up == i + 1, "SR com r = 0 sobe", x);
            require(static_cast<double>(x) == b || down == i, "SR com r máximo desce", x);
        }
    }
    // Probabilidades exatas 2^-k abaixo do menor subnormal, como em precision_contract_check.cpp.
    const double unit = level(1u, rn);
    for (int k = 1; k <= 32; ++k) {
        const float x = static_cast<float>(std::ldexp(unit, -k));
        if (x == 0.0f) continue;
        const auto threshold = static_cast<std::uint32_t>(std::ldexp(static_cast<double>(x) / unit, 32));
        require(stencil::fp_encode_rt(x, 0u, sr) == (threshold ? 1u : 0u), "SR probabilidade pequena, r = 0", x);
        if (threshold) require(stencil::fp_encode_rt(x, threshold - 1u, sr) == 1u, "SR limiar superior incluído", x);
        require(stencil::fp_encode_rt(x, threshold, sr) == 0u, "SR limiar inferior excluído", x);
    }
    require(stencil::fp_encode_rt(INFINITY, 0u, rn) == top, "satfinite no infinito");
    require(stencil::fp_encode_rt(-INFINITY, 0u, rn) == (sign | top), "satfinite no infinito negativo");
    require(stencil::fp_encode_rt(2.0f * stencil::fp_format_max_finite(rn), 0u, rn) == top || rn.e == 8,
            "satfinite no estouro");
}

// [X2, H1] fp_directional_gap_rt contra os níveis em double: de cada código, nos dois sinais, a distância ao vizinho
// para +inf e para -inf; do zero, o menor subnormal; para fora do maior finito, 0.
static void directional_gap(const FpFormat& base) {
    const FpFormat f{base.e, base.m, base.specials, false};
    const std::uint32_t top = stencil::fp_format_max_code(f);
    const std::uint32_t stride = top > (1u << 16) ? top / (1u << 16) : 1u;
    std::vector<std::uint32_t> mags = {0u, 1u, 2u, (1u << f.m) - 1u, 1u << f.m, top - 1u, top};
    for (std::uint32_t mag = 0; mag <= top - stride; mag += stride) mags.push_back(mag);
    for (std::uint32_t mag : mags) {
        const double v = level(mag, f);
        for (bool negative : {false, true}) {
            const float x = static_cast<float>(negative ? -v : v);
            for (bool upward : {false, true}) {
                const bool away = upward != negative;
                const double want = mag == 0 ? level(1u, f)
                                  : away     ? (mag == top ? 0.0 : level(mag + 1u, f) - v)
                                             : v - level(mag - 1u, f);
                const float got = stencil::fp_directional_gap_rt(x, upward, f);
                require(static_cast<double>(got) == want, "distância direcional igual aos níveis", x, bits(got),
                        bits(static_cast<float>(want)));
            }
        }
    }
    // Com SR no formato, a distância é a mesma: o sorteio não entra.
    FpFormat sr = f;
    sr.stochastic = true;
    require(stencil::fp_directional_gap_rt(static_cast<float>(level(1u, f)), true, sr) ==
                stencil::fp_directional_gap_rt(static_cast<float>(level(1u, f)), true, f), "distância sem sorteio");
}

static void fp32_identity(std::mt19937& rng) {
    std::uniform_int_distribution<std::uint32_t> any;
    for (bool stochastic : {false, true}) {
        const FpFormat f{8, 23, FpSpecials::Ieee, stochastic};
        for (int k = 0; k < 1000000; ++k) {
            const float x = stencil::bits_to_float(any(rng));
            if (!std::isfinite(x)) continue;
            const float y = stencil::fp_round_rt(x, any(rng), f);
            require(bits(y) == bits(x), "E8M23 é a identidade nos finitos", x, bits(y), bits(x));
        }
        for (float x : {0.0f, -0.0f, std::ldexp(1.0f, -149), FLT_MIN, std::nextafter(FLT_MIN, 0.0f), FLT_MAX, -FLT_MAX})
            require(bits(stencil::fp_round_rt(x, 0u, f)) == bits(x), "E8M23 nas bordas", x);
        require(stencil::fp_round_rt(INFINITY, 0u, f) == FLT_MAX, "E8M23 satfinite");
        require(stencil::fp_round_rt(-NAN, 0u, f) == -FLT_MAX, "E8M23 satfinite no NaN negativo");
    }
}

int main() {
    std::mt19937 rng(20261206u);
    using stencil::FpLayout;
    compare_with_template<stencil::LayoutF16>(rng);
    compare_with_template<stencil::LayoutBF16>(rng);
    compare_with_template<stencil::LayoutE4M3>(rng);
    compare_with_template<stencil::LayoutE5M2>(rng);
    compare_with_template<FpLayout<3, 3, FpSpecials::None>>(rng);
    compare_with_template<FpLayout<2, 3, FpSpecials::None>>(rng);
    compare_with_template<FpLayout<3, 2, FpSpecials::None>>(rng);
    compare_with_template<FpLayout<2, 2, FpSpecials::None>>(rng);
    compare_with_template<FpLayout<3, 1, FpSpecials::None>>(rng);
    compare_with_template<FpLayout<2, 1, FpSpecials::None>>(rng);
    compare_with_template<FpLayout<6, 9, FpSpecials::Ieee>>(rng);
    compare_with_template<FpLayout<8, 10, FpSpecials::Ieee>>(rng);
    compare_with_template<FpLayout<8, 15, FpSpecials::Ieee>>(rng);
    compare_with_template<FpLayout<8, 22, FpSpecials::Ieee>>(rng);
    compare_with_template<FpLayout<7, 12, FpSpecials::Fn>>(rng);
    compare_with_template<FpLayout<4, 3, FpSpecials::Ieee>>(rng);
    compare_with_template<FpLayout<8, 1, FpSpecials::Ieee>>(rng);
    for (const FpFormat& f : {FpFormat{5, 10, FpSpecials::Ieee}, FpFormat{6, 9, FpSpecials::Ieee},
                              FpFormat{8, 7, FpSpecials::Ieee}, FpFormat{8, 3, FpSpecials::Ieee},
                              FpFormat{8, 15, FpSpecials::Ieee}, FpFormat{8, 20, FpSpecials::Ieee},
                              FpFormat{3, 4, FpSpecials::None}, FpFormat{4, 12, FpSpecials::Fn}})
        independent_oracle(f, rng);
    fp32_identity(rng);
    for (const FpFormat& f : {FpFormat{5, 10, FpSpecials::Ieee}, FpFormat{8, 7, FpSpecials::Ieee},
                              FpFormat{8, 10, FpSpecials::Ieee}, FpFormat{8, 23, FpSpecials::Ieee},
                              FpFormat{6, 9, FpSpecials::Ieee}, FpFormat{4, 3, FpSpecials::Fn},
                              FpFormat{3, 4, FpSpecials::None}, FpFormat{2, 1, FpSpecials::None}})
        directional_gap(f);
    const auto max = [](int e, int m, FpSpecials s) { return stencil::fp_format_max_finite(FpFormat{e, m, s}); };
    require(max(5, 10, FpSpecials::Ieee) == 65504.0f, "E5M10: maior finito do FP16");
    require(max(8, 7, FpSpecials::Ieee) == std::ldexp(255.0f, 120), "E8M7: maior finito do BF16");
    require(max(4, 3, FpSpecials::Fn) == 448.0f, "E4M3 FN: 448");
    require(max(5, 2, FpSpecials::Ieee) == 57344.0f, "E5M2: 57344");
    require(max(3, 2, FpSpecials::None) == 28.0f, "E3M2 sem especiais: 28");
    require(max(2, 1, FpSpecials::None) == 6.0f, "E2M1 sem especiais: 6");
    require(max(8, 23, FpSpecials::Ieee) == FLT_MAX, "E8M23: FLT_MAX");
    require(stencil::fp_format_valid(FpFormat{2, 1, FpSpecials::None}), "E2M1 válido");
    require(stencil::fp_format_valid(FpFormat{8, 23, FpSpecials::Ieee}), "E8M23 válido");
    for (const FpFormat& f : {FpFormat{1, 3, FpSpecials::None}, FpFormat{9, 3, FpSpecials::Ieee},
                              FpFormat{5, 0, FpSpecials::Ieee}, FpFormat{5, 24, FpSpecials::Ieee},
                              FpFormat{8, 7, FpSpecials::Fn}, FpFormat{8, 7, FpSpecials::None}})
        require(!stencil::fp_format_valid(f), "parâmetros fora do domínio recusados", f.e * 100 + f.m);
    std::printf("runtime_format: %llu checks, %llu failures\n", cases, failures);
    return failures ? 1 : 0;
}
