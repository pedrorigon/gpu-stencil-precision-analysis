#pragma once
// Ponto fixo computacional: produtos em int64, RN-even e saturação explícita em cada operação lógica.
// Conversões FP existem somente nas fronteiras (entrada/modelo/saída); o stencil opera em inteiros.
#include <cstdint>
#include <limits>
#include <type_traits>
#if defined(__CUDACC__)
#define FIXED_HD __host__ __device__ __forceinline__
#else
#define FIXED_HD inline
#endif
namespace stencil {
FIXED_HD constexpr std::int64_t rounded_shift(std::int64_t v, int shift, bool sr=false, std::uint32_t r=0) {
    if (shift<=0) return v * (std::int64_t(1)<<(-shift));
    const bool neg=v<0;
    const std::uint64_t a=neg?std::uint64_t(-(v+1))+1:std::uint64_t(v);
    std::uint64_t q=a>>shift, rem=a&((std::uint64_t(1)<<shift)-1);
    const std::uint64_t half=std::uint64_t(1)<<(shift-1);
    const bool up=sr ? std::uint64_t(r)<(rem<<(32-shift)) : rem>half || (rem==half && (q&1));
    q+=up;
    return neg?-std::int64_t(q):std::int64_t(q);
}
template<class Int, int F> struct FixedPoint {
    static_assert(std::is_signed<Int>::value && sizeof(Int)<=4 && F>0 && F<31,"fixed point layout");
    Int raw;
    static constexpr std::int64_t raw_min=std::numeric_limits<Int>::min(),raw_max=std::numeric_limits<Int>::max();
    static constexpr int fraction_bits=F;
    static constexpr double max_value=double(raw_max)/double(std::int64_t(1)<<F);
    static constexpr double min_value=double(raw_min)/double(std::int64_t(1)<<F);
    FIXED_HD FixedPoint() = default;
    FIXED_HD static constexpr Int clamp(std::int64_t v) {
        return Int(v>raw_max?raw_max:
                   v<raw_min?raw_min:v);
    }
    FIXED_HD static constexpr FixedPoint from_raw(std::int64_t v) { FixedPoint x{};x.raw=clamp(v);return x; }
    FIXED_HD explicit constexpr FixedPoint(int v):raw(clamp(std::int64_t(v)*(std::int64_t(1)<<F))) {}
    // Double literals are folded at compilation. This constructor is not used for varying kernel operands.
    FIXED_HD explicit constexpr FixedPoint(double v):raw(from_double(v)) {}
    FIXED_HD explicit FixedPoint(float v):raw(from_float(v)) {}
    FIXED_HD static constexpr Int from_double(double v) {
        if (!(v==v)) return 0;
        if (v>=max_value) return raw_max;
        if (v<=min_value) return raw_min;
        const double z=v*double(std::int64_t(1)<<F);
        const std::int64_t q=std::int64_t(z);
        const double rem=z-double(q), a=rem<0?-rem:rem;
        return clamp(q+((a>0.5 || (a==0.5 && (q&1)))?(z<0?-1:1):0));
    }
    FIXED_HD static Int from_float(float v) {
        if (!(v==v)) return 0;
        if (v>=float(max_value)) return raw_max;
        if (v<=float(min_value)) return raw_min;
        const float z=v*float(std::int64_t(1)<<F);
        const std::int64_t q=std::int64_t(z);
        const float rem=z-float(q), a=rem<0?-rem:rem;
        return clamp(q+((a>0.5f || (a==0.5f && (q&1)))?(z<0?-1:1):0));
    }
    template<class J,int G> FIXED_HD explicit constexpr FixedPoint(FixedPoint<J,G> x)
        :raw(clamp(rounded_shift(x.raw,G-F))) {}
    template<class J,int G> FIXED_HD static FixedPoint stochastic_from(FixedPoint<J,G> x,std::uint32_t r) {
        return from_raw(rounded_shift(x.raw,G-F,true,r));
    }
    FIXED_HD explicit operator float() const { return float(raw)/float(std::int64_t(1)<<F); }
    FIXED_HD explicit operator double() const { return double(raw)/double(std::int64_t(1)<<F); }
    FIXED_HD FixedPoint& operator+=(FixedPoint b) { *this=*this+b;return *this; }
    friend FIXED_HD constexpr FixedPoint operator+(FixedPoint a,FixedPoint b) { return from_raw(std::int64_t(a.raw)+b.raw); }
    friend FIXED_HD constexpr FixedPoint operator-(FixedPoint a,FixedPoint b) { return from_raw(std::int64_t(a.raw)-b.raw); }
    friend FIXED_HD constexpr FixedPoint operator-(FixedPoint a) { return from_raw(-std::int64_t(a.raw)); }
    friend FIXED_HD constexpr FixedPoint operator*(FixedPoint a,FixedPoint b) {
        return from_raw(rounded_shift(std::int64_t(a.raw)*b.raw,F));
    }
    friend FIXED_HD FixedPoint operator/(FixedPoint a,FixedPoint b) {
        if (!b.raw) return from_raw(a.raw<0?raw_min:raw_max);
        const std::int64_t num=std::int64_t(a.raw)*(std::int64_t(1)<<F);
        std::int64_t q=num/b.raw, rem=num%b.raw;
        const auto ar=rem<0?-rem:rem, ab=b.raw<0?-std::int64_t(b.raw):std::int64_t(b.raw);
        if (2*ar>ab || (2*ar==ab && (q&1))) q+=((num<0)!=(b.raw<0))?-1:1;
        return from_raw(q);
    }
};
template<class T> struct is_fixed:std::false_type {};
template<class I,int F> struct is_fixed<FixedPoint<I,F>>:std::true_type {};
using I16Q12=FixedPoint<std::int16_t,12>;
using I32Q24=FixedPoint<std::int32_t,24>;
} // namespace stencil
