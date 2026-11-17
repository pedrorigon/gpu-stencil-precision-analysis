#pragma once
// [ADAPTAÇÃO] Divisão pelo momento das varreduras de 16 bits sem a instrução de divisão (DEC-048, versão 6 do tc16).
// O momento das duas ordens (pesos das diferenças finitas arredondados para FP16 e somados em float) é m = 1 - 2^-12.
// Com o par de recíprocos zh = RN(1/m) e zl = RN(1/m - zh) (Brisebarre, Muller e Raina, "Accelerating correctly rounded
// floating-point division when the divisor is known in advance", IEEE Trans. Computers, 2004), copysign(fma(zh, x,
// RN(zl*x)), x) tem os mesmos bits de x/m para todo x finito com |x| >= 2^-100 e para os dois zeros; os outros valores
// (|x| < 2^-100 não nulo, infinitos e NaN) passam pela divisão IEEE. Qualquer outro momento também. O teste exaustivo
// dos 2^32 valores de float está em tests/numerical/moment_division_check.cpp.
#include <cmath>

namespace stencil {
constexpr float f16_moment=0x1.ffep-1f;         // 1 - 2^-12
constexpr float f16_moment_hi=0x1.001002p+0f;   // RN(1/m)
constexpr float f16_moment_lo=-0x1.ffdffep-25f; // RN(1/m - RN(1/m))

#if defined(__CUDACC__)
__host__ __device__
#endif
inline float moment_quotient(float x,float m) {
    const float a=fabsf(x);
    if(m==f16_moment && (x==0.0f || (a>=0x1p-100f && a<INFINITY)))
        return copysignf(fmaf(f16_moment_hi,x,f16_moment_lo*x),x);
    return x/m;
}
} // namespace stencil
