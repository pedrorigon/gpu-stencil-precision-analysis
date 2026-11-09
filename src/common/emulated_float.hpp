#pragma once
// Logical arithmetic emulation: EVERY operator rounds back to the declared
// format. The physical instructions are FP32; this is not a native FP8 ALU.
#include "lowbit_float.hpp"
#include <cstdint>
#include <type_traits>
#if defined(__CUDACC__)
#define EMU_HD __host__ __device__ __forceinline__
#else
#define EMU_HD inline
#endif
namespace stencil {
template<class Layout> struct EmulatedFloat {
    std::uint8_t raw;
    static constexpr float max_value=Layout::max_finite(),min_value=-max_value;
    EMU_HD EmulatedFloat()=default;
    EMU_HD explicit EmulatedFloat(float x):raw(fp_encode<Layout,false>(x,0)){}
    EMU_HD explicit EmulatedFloat(double x):EmulatedFloat(float(x)){}
    EMU_HD explicit EmulatedFloat(int x):EmulatedFloat(float(x)){}
    EMU_HD explicit operator float() const{return fp_decode<Layout>(raw);}
    EMU_HD explicit operator double() const{return double(float(*this));}
    EMU_HD static EmulatedFloat stochastic(float x,std::uint32_t r){EmulatedFloat v{};v.raw=fp_encode<Layout,true>(x,r);return v;}
    EMU_HD EmulatedFloat& operator+=(EmulatedFloat b){*this=*this+b;return *this;}
    friend EMU_HD EmulatedFloat operator+(EmulatedFloat a,EmulatedFloat b){return EmulatedFloat(float(a)+float(b));}
    friend EMU_HD EmulatedFloat operator-(EmulatedFloat a,EmulatedFloat b){return EmulatedFloat(float(a)-float(b));}
    friend EMU_HD EmulatedFloat operator*(EmulatedFloat a,EmulatedFloat b){return EmulatedFloat(float(a)*float(b));}
    friend EMU_HD EmulatedFloat operator/(EmulatedFloat a,EmulatedFloat b){return EmulatedFloat(float(a)/float(b));}
};
template<class T> struct is_emulated:std::false_type{};
template<class L> struct is_emulated<EmulatedFloat<L>>:std::true_type{};
} // namespace stencil
