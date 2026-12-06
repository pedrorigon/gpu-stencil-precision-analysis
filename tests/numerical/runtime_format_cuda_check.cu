// Codec (E, M) escolhido na execução (lowbit_float.hpp; A1 e C2) x conversões de host do CUDA, que as estratégias
// compiladas usam para preparar dados no host (por exemplo, o modelo em BF16 de fp32mbf16):
//   1. FP16 (__float2half_rn) e BF16 (__float2bfloat16_rn): todos os floats não NaN, ao mais próximo;
//   2. FP8 E4M3 e E5M2 (construtores com saturação): um float a cada 61 padrões, mais as bordas de cada formato.
// O codec é satfinite; o CUDA leva o estouro de FP16 e BF16 ao infinito. Só resultados finitos do CUDA entram na
// igualdade, e os estouros têm de ser exatamente os casos em que o codec satura no maior finito.
// Sai com código 1 se alguma verificação falhar.
#include <cuda_bf16.h>
#include <cuda_fp16.h>
#include <cuda_fp8.h>

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "lowbit_float.hpp"

using stencil::FpFormat;
using stencil::FpSpecials;

static unsigned long long failures = 0;

static std::uint32_t bits(float x) {
    std::uint32_t u;
    std::memcpy(&u, &x, sizeof u);
    return u;
}

template <class Convert>
static void compare(const char* name, const FpFormat& format, std::uint64_t stride, Convert cuda) {
    const float top = stencil::fp_format_max_finite(format);
    unsigned long long checked = 0, overflow = 0, bad = 0;
    for (std::uint64_t u = 0; u <= 0xFFFFFFFFull; u += stride) {
        float x;
        const std::uint32_t v = static_cast<std::uint32_t>(u);
        std::memcpy(&x, &v, sizeof x);
        if (std::isnan(x)) continue;
        const float a = cuda(x), b = stencil::fp_round_rt(x, 0u, format);
        ++checked;
        if (!std::isfinite(a)) {  // estouro do CUDA: o codec satura no maior finito com o mesmo sinal
            ++overflow;
            if (b != std::copysign(top, x) && bad++ < 5) std::printf("FAIL %s: x=%a cuda=%a codec=%a\n", name, x, a, b);
        } else if (bits(a) != bits(b) && bad++ < 5) {
            std::printf("FAIL %s: x=%a cuda=%a codec=%a\n", name, x, a, b);
        }
    }
    failures += bad;
    std::printf("%s: %llu valores, %llu estouros no CUDA, %llu divergências\n", name, checked, overflow, bad);
}

int main() {
    compare("FP16 (E5M10)", FpFormat{5, 10, FpSpecials::Ieee}, 1,
            [](float x) { return __half2float(__float2half_rn(x)); });
    compare("BF16 (E8M7)", FpFormat{8, 7, FpSpecials::Ieee}, 1,
            [](float x) { return __bfloat162float(__float2bfloat16_rn(x)); });
    compare("FP8 E4M3 (E4M3 FN)", FpFormat{4, 3, FpSpecials::Fn}, 61,
            [](float x) { return static_cast<float>(__nv_fp8_e4m3(x)); });
    compare("FP8 E5M2", FpFormat{5, 2, FpSpecials::Ieee}, 61,
            [](float x) { return static_cast<float>(__nv_fp8_e5m2(x)); });
    // Bordas dos formatos de 8 bits que a amostragem pode pular: níveis, pontos médios e vizinhos.
    for (const FpFormat& f : {FpFormat{4, 3, FpSpecials::Fn}, FpFormat{5, 2, FpSpecials::Ieee}}) {
        for (std::uint32_t code = 0; code <= stencil::fp_format_max_code(f); ++code) {
            const float level = stencil::fp_decode_rt(code, f);
            const float next = code < stencil::fp_format_max_code(f) ? stencil::fp_decode_rt(code + 1, f) : level;
            const float mid = static_cast<float>((static_cast<double>(level) + next) / 2);
            for (float x : {level, mid, std::nextafter(mid, 0.0f), std::nextafter(mid, INFINITY), -mid}) {
                const float a = f.e == 4 ? static_cast<float>(__nv_fp8_e4m3(x)) : static_cast<float>(__nv_fp8_e5m2(x));
                const float b = stencil::fp_round_rt(x, 0u, f);
                if (bits(a) != bits(b) && failures++ < 25) std::printf("FAIL E%dM%d borda: x=%a cuda=%a codec=%a\n", f.e, f.m, x, a, b);
            }
        }
    }
    std::printf("runtime_format_cuda: %llu falhas\n", failures);
    return failures ? 1 : 0;
}
