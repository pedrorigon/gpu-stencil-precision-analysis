// Oráculo independente dos codecs: níveis calculados em double, sem fp_decode para decidir o arredondamento.
#include "lowbit_float.hpp"
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>

static unsigned long long cases = 0, failures = 0;
static void require(bool ok, const char* message) {
    ++cases;
    if (!ok && failures++ < 12) std::fprintf(stderr, "FAIL %s\n", message);
}
template<class L> double level(unsigned u) {
    const int e = u >> L::kM, m = u & ((1u << L::kM) - 1);
    return e ? std::ldexp(1.0 + std::ldexp(double(m), -L::kM), e-L::kBias)
             : std::ldexp(double(m), L::kEmin-L::kM);
}
template<class L> void test_layout() {
    const unsigned sign = 1u << (L::kE+L::kM);
    for (unsigned i=0; i<=L::kMaxCode; ++i) {
        const double a=level<L>(i);
        require(double(stencil::fp_decode<L>(i))==a, "decode exact positive level");
        require(double(stencil::fp_decode<L>(i|sign))==-a, "decode exact negative level");
        require(stencil::fp_encode<L,false>(float(a),0)==i, "RN roundtrip positive");
        require(stencil::fp_encode<L,false>(-float(a),0)==(i|sign), "RN roundtrip negative");
        if (i==L::kMaxCode) continue;
        const double b=level<L>(i+1);
        const float mid=float((a+b)/2);
        const float points[]={std::nextafter(mid,-INFINITY), mid, std::nextafter(mid,INFINITY)};
        for (float x:points) {
            const double da=std::fabs(double(x)-a), db=std::fabs(double(x)-b);
            const unsigned want=da<db?i:db<da?i+1:((i&1)?i+1:i);
            require(stencil::fp_encode<L,false>(x,0)==want, "RN nearest, ties even");
            require(stencil::fp_encode<L,false>(-x,0)==(want|sign), "RN sign symmetry");
        }
    }
    // Probabilidades exatas 2^-k; o contraexemplo antigo acontece em k=10.
    const double unit=level<L>(1);
    for (int k=1; k<=32; ++k) {
        const float x=float(std::ldexp(unit,-k));
        if (!x) continue;
        const double p=double(x)/unit;
        const auto threshold=static_cast<std::uint32_t>(std::ldexp(p,32));
        require(stencil::fp_encode<L,true>(x,0)==(threshold?1u:0u), "SR small probability, r=0");
        if (threshold) {
            require(stencil::fp_encode<L,true>(x,threshold-1)==1, "SR upper threshold included");
            require(stencil::fp_encode<L,true>(-x,threshold-1)==(sign|1u), "SR negative small probability");
        }
        require(stencil::fp_encode<L,true>(x,threshold)==0, "SR lower threshold excluded");
    }
    require(stencil::fp_encode<L,false>(INFINITY,0)==L::kMaxCode, "satfinite infinity");
    require(stencil::fp_encode<L,false>(-INFINITY,0)==(sign|L::kMaxCode), "satfinite negative infinity");
}
int main() {
    test_layout<stencil::LayoutF16>(); test_layout<stencil::LayoutBF16>();
    test_layout<stencil::LayoutE4M3>(); test_layout<stencil::LayoutE5M2>();
    test_layout<stencil::FpLayout<3,3,stencil::FpSpecials::None>>();
    test_layout<stencil::FpLayout<2,3,stencil::FpSpecials::None>>();
    test_layout<stencil::FpLayout<3,2,stencil::FpSpecials::None>>();
    test_layout<stencil::FpLayout<2,2,stencil::FpSpecials::None>>();
    test_layout<stencil::FpLayout<3,1,stencil::FpSpecials::None>>();
    test_layout<stencil::FpLayout<2,1,stencil::FpSpecials::None>>();
    require(std::isinf(stencil::fp_decode<stencil::LayoutF16>(0x7c00)), "FP16 infinity decoding");
    require(std::isnan(stencil::fp_decode<stencil::LayoutE4M3>(0x7f)), "E4M3 NaN decoding");
    std::printf("precision_contract: %llu checks, %llu failures\n",cases,failures);
    return failures?1:0;
}
