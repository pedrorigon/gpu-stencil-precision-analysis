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
