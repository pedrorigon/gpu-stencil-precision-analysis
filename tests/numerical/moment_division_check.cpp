// Teste exaustivo de stencil::moment_quotient (applications/common/moment_division.hpp; DEC-048): os 2^32 valores de float contra
// a divisão IEEE pelo momento, e as constantes contra a definição (m = 1 - 2^-12, zh = RN(1/m), zl = RN(1/m - zh)).
// Compilado sem contração de multiplicação e soma (-ffp-contract=off), como os kernels de Tensor Core (-fmad=false).
#include "moment_division.hpp"
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace {
float as_float(std::uint32_t u){float f;std::memcpy(&f,&u,sizeof f);return f;}
std::uint32_t bits(float f){std::uint32_t u;std::memcpy(&u,&f,sizeof u);return u;}
}

int main() {
    const float m=stencil::f16_moment;
    volatile float one=1.0f;
    const float hi=one/m;                  // RN(1/m)
    const float lo=std::fma(-hi,m,one)/m;  // 1 - hi·m é exato; dividido por m e arredondado: RN(1/m - hi)
    const bool constants=m==1.0f-std::ldexp(1.0f,-12) && stencil::f16_moment_hi==hi && stencil::f16_moment_lo==lo;
    unsigned long long different=0;
    for(std::uint64_t u=0;u<(1ULL<<32);++u) {
        const float x=as_float(static_cast<std::uint32_t>(u));
        volatile float divided=x/m;
        const float q=stencil::moment_quotient(x,m),d=divided;
        if(bits(q)!=bits(d) && !(std::isnan(q) && std::isnan(d)))++different;
    }
    std::printf("moment_division_check: constantes %s; %llu de 2^32 valores com bits diferentes da divisão IEEE\n",
                constants?"certas":"ERRADAS",different);
    return constants && different==0?0:1;
}
