// Teste da biblioteca de formatos reduzidos (applications/common/minifloat.hpp), base do armazenamento em 8/16 bits,
// da referência CPU e da métrica ULP (DEC-004, DEC-010):
//   1. limites conhecidos de cada formato e casos de empate (RN com empate para par) e estouro;
//   2. todos os padrões de bits: decodificar e recodificar devolve o mesmo padrão; ordem monotônica;
//   3. na GPU: as conversões do CUDA (__float2half_rn, __float2bfloat16_rn, construtores FP8 com saturação)
//      coincidem bit a bit com a codificação do host em valores aleatórios, empates exatos, subnormais e
//      estouros; a decodificação de todos os padrões pela GPU coincide com a do host.
// Sai com código 1 se alguma verificação falhar.
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>

#include <cuda_bf16.h>
#include <cuda_fp16.h>
#include <cuda_fp8.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <utility>
#include <vector>

#include "cuda_check.hpp"
#include "hotspot3d_ozaki.cuh"
#include "lowbit_float.hpp"

static constexpr double AMB_TEMP_TEST = 80.0;
#include "minifloat.hpp"

using stencil::Fmt;
using stencil::MiniFloat;

static int checks = 0, failures = 0;
static void check(bool ok, const char* what) {
    ++checks;
    if (!ok) { ++failures; std::printf("FAIL %s\n", what); }
}

__global__ void encode_kernel(const float* in, unsigned short* f16, unsigned short* bf16, unsigned char* e4m3,
                              unsigned char* e5m2, int n) {
    const int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= n) return;
    const float x = in[i];
    f16[i] = __half_as_ushort(__float2half_rn(x));
    bf16[i] = __bfloat16_as_ushort(__float2bfloat16_rn(x));
    e4m3[i] = __nv_fp8_e4m3(x).__x;
    e5m2[i] = __nv_fp8_e5m2(x).__x;
}

__global__ void decode_kernel(float* f16, float* bf16, float* e4m3, float* e5m2) {
    const int i = blockIdx.x * blockDim.x + threadIdx.x;  // todos os padrões de 16 bits
    if (i >= 65536) return;
    f16[i] = __half2float(__ushort_as_half(static_cast<unsigned short>(i)));
    bf16[i] = __bfloat162float(__ushort_as_bfloat16(static_cast<unsigned short>(i)));
    if (i < 256) {
        __nv_fp8_e4m3 a;
        a.__x = static_cast<__nv_fp8_storage_t>(i);
        __nv_fp8_e5m2 b;
        b.__x = static_cast<__nv_fp8_storage_t>(i);
        e4m3[i] = static_cast<float>(a);
        e5m2[i] = static_cast<float>(b);
    }
}

static bool same_value(double a, double b) { return (std::isnan(a) && std::isnan(b)) || a == b; }

template<class L>
__global__ void small_probability_sr(unsigned* out, float x) {
    const int i=threadIdx.x;
    if (i<4) {
        const unsigned r=i==0?0u:i==1?(1u<<22)-1u:(1u<<22);
        out[i]=stencil::fp_encode<L,true>(i==3?-x:x,r);
    }
}
template<class L> static void check_small_probability_gpu(const char* name) {
    unsigned *d, h[4];
    CUDA_CHECK(cudaMalloc(&d,sizeof(h)));
    const float x=std::ldexp(1.0f,L::kEmin-L::kM-10);
    small_probability_sr<L><<<1,32>>>(d,x);
    CUDA_CHECK(cudaGetLastError());
    CUDA_CHECK(cudaMemcpy(h,d,sizeof(h),cudaMemcpyDeviceToHost));
    CUDA_CHECK(cudaFree(d));
    char what[128];
    std::snprintf(what,sizeof(what),"%s: GPU SR subnormal p=1/1024, ambos os lados do limiar",name);
    check(h[0]==1 && h[1]==1 && h[2]==0 && h[3]==(1u<<(L::kE+L::kM)),what);
}
__global__ void fixed_difference_extremes(float* out) {
    out[0]=hotspot3d::FixedCodec<32,false>::diff(0xffffffffu,0u,0);
    out[1]=hotspot3d::FixedCodec<32,false>::diff(0u,0xffffffffu,0);
}
static void check_fixed_difference_gpu() {
    float *d,h[2]; CUDA_CHECK(cudaMalloc(&d,sizeof(h)));
    fixed_difference_extremes<<<1,1>>>(d);
    CUDA_CHECK(cudaMemcpy(h,d,sizeof(h),cudaMemcpyDeviceToHost)); CUDA_CHECK(cudaFree(d));
    check(h[0]==4294967296.0f && h[1]==-4294967296.0f,"Q32: diferenças extremas com sinal correto na GPU");
}


// Formatos em software (lowbit_float.hpp) contra a tabela do host, e esquema de Ozaki contra aritmética exata (DEC-028).
template <class L>
static void check_lowbit(stencil::Fmt fmt, const char* name) {
    stencil::MiniFloat mf(fmt);
    std::mt19937 gen(12345);
    std::uniform_real_distribution<float> uni(-1.0f, 1.0f);
    long long bad = 0;
    for (int i = 0; i < 2000000; ++i) {
        const float magnitude = std::ldexp(1.0f, static_cast<int>(gen() % 40) - 20);
        const float x = uni(gen) * magnitude;
        if (stencil::fp_encode<L, false>(x, 0) != mf.encode(x, true)) ++bad;
    }
    char what[128];
    std::snprintf(what, sizeof what, "%s: fp_encode (mais próximo) == tabela em 2e6 valores (%lld diferenças)", name, bad);
    check(bad == 0, what);
}

template <class L>
static void check_decode_all(stencil::Fmt fmt, const char* name) {
    stencil::MiniFloat mf(fmt);
    long long bad = 0;
    for (std::uint32_t u = 0; u < (1u << L::kBits); ++u)
        if (mf.is_finite(u) && static_cast<double>(stencil::fp_decode<L>(u)) != mf.decode(u)) ++bad;
    char what[128];
    std::snprintf(what, sizeof what, "%s: fp_decode == tabela em todos os códigos finitos (%lld diferenças)", name, bad);
    check(bad == 0, what);
}

// Sorteio sem viés: a média do valor codificado é o valor original, a menos do erro amostral.
template <class L>
static void check_stochastic(const char* name) {
    long double sum = 0, target = 0;
    const int n = 4000000;
    std::mt19937 gen(777);
    std::uniform_real_distribution<float> uni(0.1f, 0.9f);
    const float x = uni(gen);
    for (int i = 0; i < n; ++i) {
        sum += stencil::fp_decode<L>(stencil::fp_encode<L, true>(x, stencil::rounding_bits(i, 0x12345u)));
        target += x;
    }
    const double bias = std::fabs(static_cast<double>((sum - target) / n));
    char what[128];
    std::snprintf(what, sizeof what, "%s: arredondamento estocástico sem viés (|média - x| = %.2e)", name, bias);
    check(bias < 2e-3 * std::max(1.0, static_cast<double>(L::max_finite()) / 8.0), what);
}

static void check_ozaki() {
    using namespace hotspot3d;
    std::mt19937_64 gen(2026);
    std::uniform_real_distribution<double> temp(80.0, 500.0), weight(0.0, 0.2), powerd(0.0, 1.0);
    long long worse = 0, slices_bad = 0;
    double max_ulp = 0;
    for (int it = 0; it < 300000; ++it) {
        const double t[7] = {temp(gen), temp(gen), temp(gen), temp(gen), temp(gen), temp(gen), temp(gen)};
        const double pw = powerd(gen);
        const double ce = weight(gen) * 0.5, cn = weight(gen) * 0.5, ct = weight(gen) * 0.1, sdc = weight(gen) * 8.0;
        const double cc = 1.0 - (2 * ce + 2 * cn + 3 * ct);
        const OzakiCoeffs d = ozaki_coeffs(cc, ce, ce, cn, cn, ct, ct, sdc, AMB_TEMP_TEST);
        std::uint64_t bits[8];
        for (int k = 0; k < 7; ++k) std::memcpy(&bits[k], &t[k], 8);
        std::memcpy(&bits[7], &pw, 8);
        const std::uint64_t out = ozaki_update(bits[0], bits[1], bits[2], bits[3], bits[4], bits[5], bits[6], bits[7], d);
        double got;
        std::memcpy(&got, &out, 8);
        // Soma exata em inteiros de 128 bits, a partir das mesmas fatias de pesos e valores.
        __int128 exact = 0;  // unidades de 2^-113
        const double w[8] = {cc, ce, ce, cn, cn, ct, ct, sdc * std::ldexp(1.0, -d.power_shift)};
        for (int k = 0; k < 8; ++k) {
            const __int128 q = static_cast<__int128>(std::llround(std::ldexp(w[k], 59))) << 1;  // peso em 2^-60
            const __int128 x = ozaki_fixed(bits[k], k == 7 ? d.power_shift : 0);                 // valor em 2^-53
            exact += q * x;
        }
        const long double exact_t = static_cast<long double>(exact) * std::ldexp(1.0L, -113) + static_cast<long double>(ct * AMB_TEMP_TEST);
        const double ulp = std::ldexp(1.0, std::ilogb(got) - 52);
        const double e_ulp = static_cast<double>(std::fabs(static_cast<long double>(got) - exact_t) / ulp);
        max_ulp = std::max(max_ulp, e_ulp);
        if (e_ulp > 1.0) ++worse;
        float s[kOzakiSlices];
        ozaki_slices(ozaki_fixed(bits[0], 0), s);
        for (float v : s) if (v != std::floor(v) || v < 0 || v > 1023) ++slices_bad;
    }
    char what[160];
    std::snprintf(what, sizeof what, "Ozaki: atualização a até %.3f ULP da soma exata em 128 bits, em 3e5 casos", max_ulp);
    check(worse == 0, what);
    check(slices_bad == 0, "Ozaki: fatias inteiras de 10 bits");
}

int main() {
    using stencil::Fmt;
    check_small_probability_gpu<stencil::LayoutF16>("FP16");
    check_small_probability_gpu<stencil::LayoutBF16>("BF16");
    check_small_probability_gpu<stencil::LayoutE4M3>("FP8 E4M3");
    check_small_probability_gpu<stencil::LayoutE5M2>("FP8 E5M2");
    check_small_probability_gpu<stencil::FpLayout<2,1,stencil::FpSpecials::None>>("FP4 E2M1");
    check_fixed_difference_gpu();
    check_lowbit<stencil::LayoutF16>(Fmt::F16, "FP16");
    check_lowbit<stencil::LayoutBF16>(Fmt::BF16, "BF16");
    check_lowbit<stencil::LayoutE4M3>(Fmt::E4M3, "E4M3");
    check_lowbit<stencil::LayoutE5M2>(Fmt::E5M2, "E5M2");
    check_decode_all<stencil::LayoutF16>(Fmt::F16, "FP16");
    check_decode_all<stencil::LayoutE4M3>(Fmt::E4M3, "E4M3");
    check_decode_all<stencil::LayoutE5M2>(Fmt::E5M2, "E5M2");
    check_stochastic<stencil::LayoutF16>("FP16");
    check_stochastic<stencil::LayoutE4M3>("E4M3");
    check_stochastic<stencil::FpLayout<2, 2, stencil::FpSpecials::None>>("FP5 E2M2");
    check_stochastic<stencil::FpLayout<2, 1, stencil::FpSpecials::None>>("FP4 E2M1");
    check_ozaki();
    const MiniFloat f16(Fmt::F16), bf16(Fmt::BF16), e4m3(Fmt::E4M3), e5m2(Fmt::E5M2);
    const MiniFloat* all[] = {&f16, &bf16, &e4m3, &e5m2};

    // 1. Limites e casos conhecidos.
    check(f16.max_finite() == 65504.0 && f16.decode(1) == std::ldexp(1.0, -24) && f16.decode(0x0400) == std::ldexp(1.0, -14),
          "FP16: maior finito 65504, menor subnormal 2^-24, menor normal 2^-14");
    check(bf16.max_finite() == std::ldexp(255.0, 120) && bf16.decode(1) == std::ldexp(1.0, -133), "BF16: limites");
    check(e4m3.max_finite() == 448.0 && e4m3.decode(1) == std::ldexp(1.0, -9) && std::isnan(e4m3.decode(0x7F)),
          "E4M3: maior finito 448, menor subnormal 2^-9, NaN em 0x7F (sem infinito)");
    check(e5m2.max_finite() == 57344.0 && e5m2.decode(1) == std::ldexp(1.0, -16) && std::isinf(e5m2.decode(0x7C)),
          "E5M2: maior finito 57344, menor subnormal 2^-16, infinito em 0x7C");
    check(f16.encode(1.0 + std::ldexp(1.0, -11), false) == 0x3C00 && f16.encode(1.0 + 3 * std::ldexp(1.0, -11), false) == 0x3C02,
          "FP16: empate vai para o par (1 + 2^-11 -> 1; 1 + 3*2^-11 -> 1 + 2^-9)");
    check(f16.encode(65519.0, false) == 0x7BFF && f16.encode(65520.0, false) == 0x7C00, "FP16: estouro a partir de 65520 (RN)");
    check(e4m3.encode(1000.0, true) == 0x7E && e4m3.encode(-1000.0, true) == 0xFE && e4m3.encode(1000.0, false) == 0x7F,
          "E4M3: saturação em +-448; sem saturação, NaN");
    check(e5m2.encode(1e6, true) == 0x7B && e5m2.encode(1e6, false) == 0x7C, "E5M2: saturação em 57344; sem saturação, infinito");
    check(f16.encode(-0.0, false) == 0x8000 && f16.ordered(0x8000) == f16.ordered(0x0000), "zero com sinal preservado; +0 e -0 com a mesma ordem");
    check(f16.ulp_distance(0x3C00, 0x3C02) == 2 && f16.ulp_distance(0x8001, 0x0001) == 2, "distância ULP, inclusive cruzando o zero");

    // 2. Todos os padrões de bits: ida e volta e monotonicidade.
    for (const MiniFloat* mf : all) {
        const std::uint32_t n = 1u << (8 * mf->info().bytes);
        bool roundtrip = true, monotonic = true;
        double prev = -INFINITY;
        std::int64_t prev_key = INT64_MIN;
        std::vector<std::pair<std::int64_t, double>> finite;
        for (std::uint32_t b = 0; b < n; ++b) {
            const double v = mf->decode(b);
            if (std::isnan(v)) continue;
            if (mf->encode(v, false) != b) roundtrip = false;
            if (std::isfinite(v)) finite.emplace_back(mf->ordered(b), v);
        }
        std::sort(finite.begin(), finite.end());
        for (const auto& kv : finite) {
            if (kv.first == prev_key ? kv.second != prev : kv.second < prev) monotonic = false;
            prev_key = kv.first;
            prev = kv.second;
        }
        char msg[96];
        std::snprintf(msg, sizeof msg, "%s: ida e volta de todos os padrões e ordem monotônica", mf->info().id);
        check(roundtrip && monotonic, msg);
    }

    // 3. GPU: codificação de valores aleatórios e de casos difíceis.
    std::vector<float> in;
    std::mt19937_64 rng(20261031);
    std::uniform_real_distribution<double> mag(-40.0, 20.0), u01(0.0, 1.0);
    for (int i = 0; i < 200000; ++i) {
        const double x = std::ldexp(1.0 + u01(rng), static_cast<int>(std::floor(mag(rng))));
        in.push_back(static_cast<float>(u01(rng) < 0.5 ? -x : x));
    }
    for (const MiniFloat* mf : all) {  // pontos médios exatos entre valores consecutivos (empates) e vizinhos
        const std::uint32_t last = mf->max_finite_bits();
        for (std::uint32_t b = 0; b < last; ++b) {
            const double mid = 0.5 * (mf->decode(b) + mf->decode(b + 1));
            if (static_cast<double>(static_cast<float>(mid)) != mid) continue;  // só empates representáveis em float
            in.push_back(static_cast<float>(mid));
            in.push_back(-static_cast<float>(mid));
            in.push_back(std::nextafter(static_cast<float>(mid), INFINITY));
            in.push_back(std::nextafter(static_cast<float>(mid), -INFINITY));
        }
        in.push_back(static_cast<float>(mf->max_finite()));
        in.push_back(static_cast<float>(mf->max_finite() * 1.0001));
    }
    in.insert(in.end(), {0.0f, -0.0f, INFINITY, -INFINITY, NAN, 1e30f, -1e30f, 1e-30f, 65520.0f, 65519.0f});
    const int n = static_cast<int>(in.size());
    float* d_in;
    unsigned short *d16, *dbf;
    unsigned char *d43, *d52;
    CUDA_CHECK(cudaMalloc(&d_in, n * sizeof(float)));
    CUDA_CHECK(cudaMalloc(&d16, n * 2));
    CUDA_CHECK(cudaMalloc(&dbf, n * 2));
    CUDA_CHECK(cudaMalloc(&d43, n));
    CUDA_CHECK(cudaMalloc(&d52, n));
    CUDA_CHECK(cudaMemcpy(d_in, in.data(), n * sizeof(float), cudaMemcpyHostToDevice));
    encode_kernel<<<(n + 255) / 256, 256>>>(d_in, d16, dbf, d43, d52, n);
    CUDA_CHECK(cudaGetLastError());
    std::vector<unsigned short> h16(n), hbf(n);
    std::vector<unsigned char> h43(n), h52(n);
    CUDA_CHECK(cudaMemcpy(h16.data(), d16, n * 2, cudaMemcpyDeviceToHost));
    CUDA_CHECK(cudaMemcpy(hbf.data(), dbf, n * 2, cudaMemcpyDeviceToHost));
    CUDA_CHECK(cudaMemcpy(h43.data(), d43, n, cudaMemcpyDeviceToHost));
    CUDA_CHECK(cudaMemcpy(h52.data(), d52, n, cudaMemcpyDeviceToHost));
    long long bad[4] = {0, 0, 0, 0};
    for (int i = 0; i < n; ++i) {
        const double x = in[i];
        const std::uint32_t dev[4] = {h16[i], hbf[i], h43[i], h52[i]};
        const bool sat[4] = {false, false, true, true};  // FP8 do CUDA: RN com saturação
        for (int k = 0; k < 4; ++k) {
            const std::uint32_t host = all[k]->encode(x, sat[k]);
            const bool ok = std::isnan(x) ? all[k]->is_nan(dev[k]) : dev[k] == host;
            if (!ok && bad[k]++ < 3)
                std::printf("  %s: x=%.9g gpu=0x%X host=0x%X\n", all[k]->info().id, x, dev[k], host);
        }
    }
    for (int k = 0; k < 4; ++k) {
        char msg[96];
        std::snprintf(msg, sizeof msg, "%s: conversão da GPU = codificação do host em %d valores", all[k]->info().id, n);
        check(bad[k] == 0, msg);
    }

    // 4. GPU: decodificação de todos os padrões.
    float *o16, *obf, *o43, *o52;
    CUDA_CHECK(cudaMalloc(&o16, 65536 * sizeof(float)));
    CUDA_CHECK(cudaMalloc(&obf, 65536 * sizeof(float)));
    CUDA_CHECK(cudaMalloc(&o43, 256 * sizeof(float)));
    CUDA_CHECK(cudaMalloc(&o52, 256 * sizeof(float)));
    decode_kernel<<<256, 256>>>(o16, obf, o43, o52);
    CUDA_CHECK(cudaGetLastError());
    std::vector<float> g16(65536), gbf(65536), g43(256), g52(256);
    CUDA_CHECK(cudaMemcpy(g16.data(), o16, 65536 * sizeof(float), cudaMemcpyDeviceToHost));
    CUDA_CHECK(cudaMemcpy(gbf.data(), obf, 65536 * sizeof(float), cudaMemcpyDeviceToHost));
    CUDA_CHECK(cudaMemcpy(g43.data(), o43, 256 * sizeof(float), cudaMemcpyDeviceToHost));
    CUDA_CHECK(cudaMemcpy(g52.data(), o52, 256 * sizeof(float), cudaMemcpyDeviceToHost));
    bool dec_ok[4] = {true, true, true, true};
    for (std::uint32_t b = 0; b < 65536; ++b) {
        dec_ok[0] = dec_ok[0] && same_value(g16[b], f16.decode(b));
        dec_ok[1] = dec_ok[1] && same_value(gbf[b], bf16.decode(b));
        if (b < 256) {
            dec_ok[2] = dec_ok[2] && same_value(g43[b], e4m3.decode(b));
            dec_ok[3] = dec_ok[3] && same_value(g52[b], e5m2.decode(b));
        }
    }
    for (int k = 0; k < 4; ++k) {
        char msg[96];
        std::snprintf(msg, sizeof msg, "%s: decodificação da GPU = do host em todos os padrões", all[k]->info().id);
        check(dec_ok[k], msg);
    }
    for (void* p : {static_cast<void*>(d_in), static_cast<void*>(d16), static_cast<void*>(dbf), static_cast<void*>(d43),
                    static_cast<void*>(d52), static_cast<void*>(o16), static_cast<void*>(obf), static_cast<void*>(o43),
                    static_cast<void*>(o52)})
        CUDA_CHECK(cudaFree(p));
    std::printf("%d/%d verificações aprovadas\n", checks - failures, checks);
    return failures ? 1 : 0;
}
