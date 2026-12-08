// Etapa 3: confere no host as aritméticas de rounded_arith.hpp e double_word.hpp contra referências independentes.
//  1. Os caminhos sem código (ao mais próximo, estocástico, empacotamento e posit) dão os mesmos bits do caminho com o
//     código a cada operação: fp_decode(fp_encode(x)), fp_encode(x) e Posit16::decode(Posit16::encode(x)). Por padrão,
//     numa amostra estruturada (todo expoente e sinal, as fronteiras de arredondamento de cada posição de corte e
//     mantissas sorteadas); com --exhaustive, em todos os 2^32 floats (o SR com um sorteio por float).
//  2. Soma, subtração e produto de RoundedFloat são o arredondamento correto do resultado exato: a referência
//     calcula em FP64 (soma e produto exatos para estes operandos) e arredonda ao formato por um caminho próprio.
//  3. Posit16: o decodificador é monotônico, codificar o valor decodificado devolve o mesmo padrão, e o codificador
//     arredonda como o padrão de posits (fronteira = posit de 17 bits entre os vizinhos, empate no padrão par), por
//     busca exaustiva entre os 65.536 padrões.
//  4. DWord: soma e produto dentro do limite de erro de Joldes, Muller e Popescu contra FP64.
//  5. TF32 no host: arredondamento ao mais próximo, empate para longe do zero, em 10 bits de mantissa.
#include "rounded_arith.hpp"
#include "double_word.hpp"
#include "tensor_mma.cuh"
#include <algorithm>
#include <array>
#include <atomic>
#include <cstdio>
#include <cstring>
#include <random>
#include <thread>
#include <vector>

using namespace stencil;
static int failures = 0;
static void check(bool ok, const char* what) {
    if (!ok) {
        ++failures;
        std::printf("FAIL %s\n", what);
    }
}

// Referência: arredonda o double exato ao formato L (normais, subnormais, satfinite), sem passar por float.
template <class L> static double reference_round(double x) {
    if (x == 0.0) return x;
    const double a = std::fabs(x), top = L::max_finite();
    int e;
    std::frexp(a, &e);  // a = f·2^e, f em [0.5, 1): o expoente IEEE é e − 1
    int exp = e - 1;
    if (exp < L::kEmin) exp = L::kEmin;  // subnormal: o passo do menor expoente normal
    const double ulp = std::ldexp(1.0, exp - L::kM);
    double q = a / ulp;  // exato: potência de 2
    double fl = std::floor(q), rem = q - fl;
    if (rem > 0.5 || (rem == 0.5 && std::fmod(fl, 2.0) == 1.0)) fl += 1.0;
    double r = fl * ulp;
    if (r > top) r = top;
    return std::copysign(r, x);
}

template <class L> static void check_format(std::mt19937& g, const char* name) {
    std::uniform_real_distribution<double> mant(-1.0, 1.0);
    std::uniform_int_distribution<int> expd(-10, 10);  // diferença de expoentes <= 20: soma exata em FP64
    int op_bad = 0;
    for (int i = 0; i < 200000; ++i) {
        // 2. operações corretamente arredondadas
        const RoundedFloat<L> a(static_cast<float>(std::ldexp(mant(g), expd(g)))),
            b(static_cast<float>(std::ldexp(mant(g), expd(g))));
        const double da = a.value(), db = b.value();
        // Soma, subtração e produto exatos em FP64 (operandos de até 22 bits significativos e expoentes em ±21).
        const double sums[3] = {da + db, da - db, da * db};
        const float got[3] = {(a + b).value(), (a - b).value(), (a * b).value()};
        for (int k = 0; k < 3; ++k) {
            if (static_cast<double>(got[k]) != reference_round<L>(sums[k])) ++op_bad;
        }
    }
    char text[160];
    std::snprintf(text, sizeof text, "%s: operações corretamente arredondadas (%d divergências)", name, op_bad);
    check(op_bad == 0, text);
    std::printf("ok?  %s\n", text);
}

// 1. Caminhos sem código contra o caminho com o código a cada operação (a implementação anterior).
template <class L> static int path_failures(float x, std::uint32_t r) {
    int bad = ra::bits(ra::round_rn<L>(x)) != ra::bits(fp_decode<L>(fp_encode<L, false>(x, 0)));
    bad += ra::bits(ra::round_sr<L>(x, r)) != ra::bits(fp_decode<L>(fp_encode<L, true>(x, r)));
    if constexpr (L::kBits <= 16) {
        bad += ra::pack<L>(ra::round_rn<L>(x)) != fp_encode<L, false>(x, 0);
        bad += PackedFloat<L>(x).raw != fp_encode<L, false>(x, 0);
    }
    return bad;
}
using L5m10 = FpLayout<5, 10, FpSpecials::Ieee>;
using L8m7 = FpLayout<8, 7, FpSpecials::Ieee>;
using L6m9 = FpLayout<6, 9, FpSpecials::Ieee>;
using L8m10 = FpLayout<8, 10, FpSpecials::Ieee>;
using L8m13 = FpLayout<8, 13, FpSpecials::Ieee>;
using L8m16 = FpLayout<8, 16, FpSpecials::Ieee>;
using L8m19 = FpLayout<8, 19, FpSpecials::Ieee>;
// Falhas por caminho: os sete formatos e o posit.
static void paths_of(float x, std::uint32_t r, long long* bad) {
    bad[0] += path_failures<L5m10>(x, r);
    bad[1] += path_failures<L8m7>(x, r);
    bad[2] += path_failures<L6m9>(x, r);
    bad[3] += path_failures<L8m10>(x, r);
    bad[4] += path_failures<L8m13>(x, r);
    bad[5] += path_failures<L8m16>(x, r);
    bad[6] += path_failures<L8m19>(x, r);
    bad[7] += ra::bits(ra::posit16_round(x)) != ra::bits(Posit16::decode(Posit16::encode(x)));
    bad[7] += Posit16(Posit16Value(x)).raw != Posit16::encode(x);
}
static const char* kPathNames[8] = {"e5m10", "e8m7", "e6m9", "e8m10", "e8m13", "e8m16", "e8m19", "posit16"};
static void report_paths(const long long* bad, long long n, const char* how) {
    for (int k = 0; k < 8; ++k) {
        char text[200];
        std::snprintf(text, sizeof text, "%s: caminho sem código = caminho com código em %lld floats, %s (%lld divergências)",
                      kPathNames[k], n, how, bad[k]);
        check(bad[k] == 0, text);
        std::printf("ok?  %s\n", text);
    }
}
// Amostra estruturada: os dois sinais, todo expoente do FP32 e, em cada um, as mantissas nas fronteiras de cada posição de
// corte (o meio, os vizinhos do meio, com o bit acima par e ímpar), os extremos e 2.048 mantissas sorteadas.
static void check_paths_sample(std::mt19937& g) {
    std::vector<std::uint32_t> mants = {0u, 1u, 2u, 3u, 0x7FFFFFu, 0x7FFFFEu, 0x400000u, 0x3FFFFFu, 0x400001u};
    for (int cut = 1; cut <= 23; ++cut) {
        const std::uint32_t half = 1u << (cut - 1);
        for (std::uint32_t above : {0u, 1u}) {
            const std::uint32_t base = cut < 23 ? (above << cut) : 0u;
            for (std::uint32_t m : {half - 1u, half, half + 1u, 2u * half - 1u}) mants.push_back((base | m) & 0x7FFFFFu);
        }
    }
    std::uniform_int_distribution<std::uint32_t> bitsd;
    for (int i = 0; i < 2048; ++i) mants.push_back(bitsd(g) & 0x7FFFFFu);
    long long bad[8] = {}, n = 0;
    for (std::uint32_t sign : {0u, 0x80000000u})
        for (std::uint32_t e = 0; e < 256; ++e)
            for (std::uint32_t m : mants) {
                const float x = ra::from_bits(sign | (e << 23) | m);
                for (std::uint32_t r : {0u, 0xFFFFFFFFu, 0x80000000u, bitsd(g)}) paths_of(x, r, bad);
                ++n;
            }
    report_paths(bad, n, "amostra estruturada");
}
// Todos os 2^32 floats, em paralelo; o sorteio do SR de cada float vem de mix32 dos seus bits.
static void check_paths_exhaustive() {
    const unsigned threads = std::max(1u, std::thread::hardware_concurrency());
    std::vector<std::array<long long, 8>> part(threads);
    std::vector<std::thread> pool;
    for (unsigned t = 0; t < threads; ++t)
        pool.emplace_back([t, threads, &part] {
            long long bad[8] = {};
            const std::uint64_t lo = (1ull << 32) * t / threads, hi = (1ull << 32) * (t + 1) / threads;
            for (std::uint64_t u = lo; u < hi; ++u) {
                const std::uint32_t b = static_cast<std::uint32_t>(u);
                paths_of(ra::from_bits(b), mix32(b ^ 0x5BD1E995u), bad);
            }
            for (int k = 0; k < 8; ++k) part[t][k] = bad[k];
        });
    for (auto& th : pool) th.join();
    long long bad[8] = {};
    for (const auto& p : part)
        for (int k = 0; k < 8; ++k) bad[k] += p[k];
    report_paths(bad, 1ll << 32, "todos os floats");
}
// Códigos de 16 bits: desempacotar e empacotar de volta dá o mesmo código (os finitos do formato).
template <class L> static void check_codes(const char* name) {
    int bad = 0;
    for (std::uint32_t c = 0; c < (1u << L::kBits); ++c) {
        const std::uint32_t mag = c & L::kMagMask;
        if ((mag >> L::kM) == (1u << L::kE) - 1u) continue;  // infinito e NaN: fora do contêiner satfinite
        PackedFloat<L> p;
        p.raw = static_cast<std::uint16_t>(c);
        if (ra::pack<L>(p.value()) != c || PackedFloat<L>(RoundedFloat<L>(p)).raw != c) ++bad;
    }
    char text[120];
    std::snprintf(text, sizeof text, "%s: empacotar o código desempacotado devolve o código (%d divergências)", name, bad);
    check(bad == 0, text);
}

static double posit_value(std::uint16_t p) { return static_cast<double>(Posit16::decode(p)); }
// Decodificador independente de um posit de n bits com es = 1 (padrão positivo, sem sinal), em FP64.
static double posit_n(std::uint32_t a, int n) {
    if (a == 0) return 0.0;
    const int top = n - 2;
    const std::uint32_t first = (a >> top) & 1u;
    int pos = top, run = 0;
    while (pos >= 0 && ((a >> pos) & 1u) == first) { ++run; --pos; }
    const int k = first ? run - 1 : -run;
    --pos;
    int e = 0;
    if (pos >= 0) { e = static_cast<int>((a >> pos) & 1u); --pos; }
    const int nf = pos + 1;
    const double f = nf > 0 ? static_cast<double>(a & ((1u << nf) - 1u)) / std::ldexp(1.0, nf) : 0.0;
    return (1.0 + f) * std::ldexp(1.0, 2 * k + e);
}
// O posit16 do padrão de posits para um valor exato x > 0: entre os vizinhos lo < x < hi, a fronteira é o posit de 17
// bits de padrão 2·lo + 1 (a sequência de bits com um bit a mais), e o empate vai para o padrão par.
static std::uint32_t posit_reference(double x, const std::vector<double>& values) {
    if (x >= values[0x7FFFu]) return 0x7FFFu;
    if (x <= values[1]) return 1u;
    const auto it = std::lower_bound(values.begin() + 1, values.end(), x);
    const std::uint32_t hi = static_cast<std::uint32_t>(it - values.begin()), lo = hi - 1;
    if (values[hi] == x) return hi;
    const double boundary = posit_n((lo << 1) | 1u, 17);
    return x > boundary ? hi : x < boundary ? lo : ((lo & 1u) ? hi : lo);
}

static void check_posit(std::mt19937& g) {
    // Monotonicidade e ida e volta.
    int mono = 0, round_trip = 0;
    double prev = 0.0;
    for (std::uint32_t p = 1; p < 0x8000u; ++p) {
        const double v = posit_value(static_cast<std::uint16_t>(p));
        if (!(v > prev)) ++mono;
        prev = v;
        if (Posit16::encode(static_cast<float>(v)) != p) ++round_trip;
        const std::uint16_t n = static_cast<std::uint16_t>((0x10000u - p) & 0xFFFFu);
        if (posit_value(n) != -v || Posit16::encode(static_cast<float>(-v)) != n) ++round_trip;
    }
    check(mono == 0, "posit16: decodificação estritamente crescente nos padrões positivos");
    check(round_trip == 0, "posit16: encode(decode(p)) = p e simetria do negativo");
    check(posit_value(0x7FFFu) == std::ldexp(1.0, 28) && posit_value(0x0001u) == std::ldexp(1.0, -28) &&
              posit_value(0x4000u) == 1.0,
          "posit16: maxpos 2^28, minpos 2^-28 e 1.0 = 0x4000");
    // Arredondamento contra a busca exaustiva entre todos os positivos.
    std::vector<double> values(0x8000u);
    for (std::uint32_t p = 1; p < 0x8000u; ++p) values[p] = posit_value(static_cast<std::uint16_t>(p));
    std::uniform_real_distribution<double> mant(0.5, 1.0);
    std::uniform_int_distribution<int> expd(-31, 31);
    int bad = 0;
    for (int i = 0; i < 300000; ++i) {
        const float x = static_cast<float>(std::ldexp(mant(g), expd(g)));
        if (Posit16::encode(x) != posit_reference(static_cast<double>(x), values)) ++bad;
    }
    char text[96];
    std::snprintf(text, sizeof text, "posit16: arredondamento igual ao do padrão de posits, por busca exaustiva (%d divergências)", bad);
    check(bad == 0, text);
    // Operações: corretamente arredondadas contra a soma e o produto exatos em FP64.
    std::uniform_int_distribution<std::uint32_t> pd(1, 0x7FFFu);
    int ops = 0;
    for (int i = 0; i < 200000; ++i) {
        const Posit16Value a(Posit16::of_raw(static_cast<std::uint16_t>(pd(g)))), b(Posit16::of_raw(static_cast<std::uint16_t>(pd(g))));
        const double da = float(a), db = float(b);
        const double exact[2] = {da + db, da * db};
        const Posit16 got[2] = {Posit16(a + b), Posit16(a * b)};
        for (int k = 0; k < 2; ++k) {
            if (got[k].raw != posit_reference(exact[k], values)) ++ops;
        }
    }
    std::snprintf(text, sizeof text, "posit16: soma e produto corretamente arredondados (%d divergências)", ops);
    check(ops == 0, text);
}

static void check_dword(std::mt19937& g) {
    std::uniform_real_distribution<double> d(-4.0, 4.0);
    double worst_add = 0, worst_mul = 0;
    for (int i = 0; i < 200000; ++i) {
        const double x = d(g), y = d(g);
        const DWord a(x), b(y);
        const double xa = static_cast<double>(a), yb = static_cast<double>(b);
        const double s = static_cast<double>(a + b), p = static_cast<double>(a * b);
        const double es = std::fabs(s - (xa + yb)) / std::max(std::fabs(xa + yb), 1e-300);
        const double ep = std::fabs(p - xa * yb) / std::max(std::fabs(xa * yb), 1e-300);
        worst_add = std::max(worst_add, es);
        worst_mul = std::max(worst_mul, ep);
    }
    char text[128];
    std::snprintf(text, sizeof text, "dw32: erro relativo máximo da soma %.3g e do produto %.3g (limites 3·2^-48 e 5·2^-48)",
                  worst_add, worst_mul);
    check(worst_add <= 3 * std::ldexp(1.0, -48) * 1.0001 && worst_mul <= 5 * std::ldexp(1.0, -48) * 1.0001, text);
    std::printf("ok?  %s\n", text);
}

static void check_tf32() {
    const float one = 1.0f;
    const std::uint32_t u = ra::bits(one);
    check(stencil::tensor::tf32_bits_host(one) == u, "tf32: 1.0 exato");
    // 1 + 2^-11 é o empate entre 1 e 1 + 2^-10: arredonda para longe do zero.
    check(ra::from_bits(stencil::tensor::tf32_bits_host(1.0f + std::ldexp(1.0f, -11))) == 1.0f + std::ldexp(1.0f, -10),
          "tf32: empate para longe do zero");
    check(ra::from_bits(stencil::tensor::tf32_bits_host(1.0f + std::ldexp(1.0f, -12))) == 1.0f,
          "tf32: abaixo da metade fica em 1");
    check(ra::from_bits(stencil::tensor::tf32_bits_host(-1.0f - std::ldexp(1.0f, -11))) == -1.0f - std::ldexp(1.0f, -10),
          "tf32: simetria do negativo");
}

int main(int argc, char** argv) {
    std::mt19937 g(20261208u);
    if (argc > 1 && std::strcmp(argv[1], "--exhaustive") == 0) check_paths_exhaustive();
    else check_paths_sample(g);
    check_codes<L5m10>("e5m10");
    check_codes<L8m7>("e8m7");
    check_codes<L6m9>("e6m9");
    check_format<FpLayout<5, 10, FpSpecials::Ieee>>(g, "e5m10");
    check_format<FpLayout<8, 7, FpSpecials::Ieee>>(g, "e8m7");
    check_format<FpLayout<6, 9, FpSpecials::Ieee>>(g, "e6m9");
    check_format<FpLayout<8, 10, FpSpecials::Ieee>>(g, "e8m10");
    check_format<FpLayout<8, 13, FpSpecials::Ieee>>(g, "e8m13");
    check_format<FpLayout<8, 16, FpSpecials::Ieee>>(g, "e8m16");
    check_format<FpLayout<8, 19, FpSpecials::Ieee>>(g, "e8m19");
    check_posit(g);
    check_dword(g);
    check_tf32();
    std::printf("%s: %d falhas\n", failures ? "FAIL" : "ok", failures);
    return failures ? 1 : 0;
}
