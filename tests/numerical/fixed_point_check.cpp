#include "fixed_point.hpp"
#include <cmath>
#include <cstdio>
#include <limits>
#include <cstdint>
static int errors=0,checks=0;
template<class Q> long long oracle(long double x) {
    const long double lo=std::numeric_limits<decltype(Q{}.raw)>::min(),hi=std::numeric_limits<decltype(Q{}.raw)>::max();
    const long double r=std::nearbyint(x);
    return r<lo?(long long)lo:r>hi?(long long)hi:(long long)r;
}
void check(bool v){++checks;if(!v)++errors;}
template<class Q> void suite() {
    std::uint64_t state=0x123456789abcdefULL;
    auto next=[&](){state^=state<<13;state^=state>>7;state^=state<<17;return state;};
    constexpr long double unit=(1ULL<<Q::fraction_bits);
    for(int i=0;i<100000;++i) {
        Q a=Q::from_raw((decltype(Q{}.raw))next()),b=Q::from_raw((decltype(Q{}.raw))next());
        check((a+b).raw==oracle<Q>((long double)a.raw+b.raw));
        check((a-b).raw==oracle<Q>((long double)a.raw-b.raw));
        check((a*b).raw==oracle<Q>((long double)a.raw*b.raw/unit));
        if(b.raw)check((a/b).raw==oracle<Q>((long double)a.raw*unit/b.raw));
    }
    for(int k=-100;k<=100;++k) {
        const double x=(k+.5)/double(unit);
        check(Q(x).raw==oracle<Q>(k+.5L));
        check(Q(float(x)).raw==oracle<Q>(k+.5L));
    }
    check(Q(INFINITY).raw==Q::raw_max);check(Q(-INFINITY).raw==Q::raw_min);check(Q(NAN).raw==0);
}
int main(){
    suite<stencil::I16Q12>();suite<stencil::I32Q24>();
    using S=stencil::I16Q12;using C=stencil::I32Q24;
    for(int i=-1000;i<=1000;++i) {
        const C x=C::from_raw((long long)i*4096+1024);
        check(S::stochastic_from(x,0).raw==(i<0?i:i+1));
        // Probability is based on magnitude, symmetric for negative values.
        check(S::stochastic_from(x,0xffffffffu).raw==(i<0?i+1:i));
    }
    printf("fixed_point_check: %d checks, %d errors\n",checks,errors);return errors?1:0;
}
