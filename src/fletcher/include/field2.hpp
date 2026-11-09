#pragma once

#include "accessor.hpp"

// Packed (p, q) pair: both wave fields of a grid point side by side (AoS).
// Every operation before the p/q coupling in computeRHS is lane-wise, which is
// what lets a reduced-precision Field2 specialise onto two-wide SIMD types.
//
// The alignment lets the compiler move a pair with a single load or store.
template<class T>
struct alignas(2 * sizeof(T)) Field2 { T x, y; };

static_assert(sizeof(Field2<float>) == 8 && alignof(Field2<float>) == 8,
              "Field2<float> must be one 64-bit word");

template<class T>
INLINE Field2<T> operator+(const Field2<T> a, const Field2<T> b) { return Field2<T>{a.x + b.x, a.y + b.y}; }

template<class T>
INLINE Field2<T> operator-(const Field2<T> a, const Field2<T> b) { return Field2<T>{a.x - b.x, a.y - b.y}; }

template<class T>
INLINE Field2<T> operator*(const T s, const Field2<T> a) { return Field2<T>{s * a.x, s * a.y}; }

template<class T>
INLINE Field2<T> operator*(const Field2<T> a, const T s) { return Field2<T>{a.x * s, a.y * s}; }

// Lane-wise precision conversion; the identity when To and From match.
template<class To, class From>
INLINE Field2<To> convert(const Field2<From> v)
{
    return Field2<To>{static_cast<To>(v.x), static_cast<To>(v.y)};
}

#if defined(__CUDACC__) && defined(FLETCHER_NATIVE_SIMD)
#include <cuda_fp16.h>
#include <cuda_bf16.h>
// Explicit SIMD for the independent p/q lanes; coupling still uses the declared scalar compute type.
template<> INLINE Field2<__half> operator+(Field2<__half> a,Field2<__half> b) {
    const __half2 v=__hadd2(__halves2half2(a.x,a.y),__halves2half2(b.x,b.y));
    return {__low2half(v),__high2half(v)};
}
template<> INLINE Field2<__half> operator-(Field2<__half> a,Field2<__half> b) {
    const __half2 v=__hsub2(__halves2half2(a.x,a.y),__halves2half2(b.x,b.y));
    return {__low2half(v),__high2half(v)};
}
template<> INLINE Field2<__half> operator*(__half a,Field2<__half> b) {
    const __half2 v=__hmul2(__halves2half2(a,a),__halves2half2(b.x,b.y));
    return {__low2half(v),__high2half(v)};
}
template<> INLINE Field2<__half> operator*(Field2<__half> a,__half b) {return b*a;}
template<> INLINE Field2<__nv_bfloat16> operator+(Field2<__nv_bfloat16> a,Field2<__nv_bfloat16> b) {
    const auto v=__hadd2(__halves2bfloat162(a.x,a.y),__halves2bfloat162(b.x,b.y));return {__low2bfloat16(v),__high2bfloat16(v)};
}
template<> INLINE Field2<__nv_bfloat16> operator-(Field2<__nv_bfloat16> a,Field2<__nv_bfloat16> b) {
    const auto v=__hsub2(__halves2bfloat162(a.x,a.y),__halves2bfloat162(b.x,b.y));return {__low2bfloat16(v),__high2bfloat16(v)};
}
template<> INLINE Field2<__nv_bfloat16> operator*(__nv_bfloat16 a,Field2<__nv_bfloat16> b) {
    const auto v=__hmul2(__halves2bfloat162(a,a),__halves2bfloat162(b.x,b.y));return {__low2bfloat16(v),__high2bfloat16(v)};
}
template<> INLINE Field2<__nv_bfloat16> operator*(Field2<__nv_bfloat16> a,__nv_bfloat16 b) {return b*a;}
#endif
