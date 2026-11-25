// Formatos do HotSpot3D no host (DEC-004): representação dos arrays de armazenamento (bits), conversões
// valor <-> armazenamento com a semântica da GPU e o arredondamento usado pela referência CPU para emular o
// cálculo e a acumulação em formatos reduzidos. Sem dependência do CUDA.
#pragma once

#include <cstdint>

#include "float_compare.hpp"
#include "lowbit_float.hpp"
#include "minifloat.hpp"

namespace hotspot3d {

using stencil::Fmt;

template <Fmt F> struct HostBitsT;
template <> struct HostBitsT<Fmt::F64> { using type = double; };
template <> struct HostBitsT<Fmt::F32> { using type = float; };
template <> struct HostBitsT<Fmt::F16> { using type = std::uint16_t; };
template <> struct HostBitsT<Fmt::BF16> { using type = std::uint16_t; };
template <> struct HostBitsT<Fmt::E4M3> { using type = std::uint8_t; };
template <> struct HostBitsT<Fmt::E5M2> { using type = std::uint8_t; };
template <Fmt F> using HostBits = typename HostBitsT<F>::type;

// FP8 é só armazenamento, sempre com escala e deslocamento (o intervalo dinâmico é pequeno demais para valores
// absolutos de temperatura); FP16 e BF16 armazenam o valor diretamente.
constexpr bool is_scaled(Fmt f) { return f == Fmt::E4M3 || f == Fmt::E5M2; }
template <Fmt F> inline constexpr bool kScaled = (F == Fmt::E4M3 || F == Fmt::E5M2);  // também no dispositivo
constexpr bool is_native(Fmt f) { return f == Fmt::F32 || f == Fmt::F64; }

inline const stencil::MiniFloat& minifloat(Fmt f) {
    static const stencil::MiniFloat f16(Fmt::F16), bf16(Fmt::BF16), e4m3(Fmt::E4M3), e5m2(Fmt::E5M2);
    switch (f) {
        case Fmt::F16: return f16;
        case Fmt::BF16: return bf16;
        case Fmt::E4M3: return e4m3;
        default: return e5m2;
    }
}

// Arredondamento (RN) para o formato f de um valor exato em double: o produto ou a soma de dois valores do
// formato, como uma operação da GPU nesse formato.
inline double rnd(Fmt f, double x) {
    switch (f) {
        case Fmt::F64: return x;
        case Fmt::F32: return static_cast<double>(static_cast<float>(x));
        default: return minifloat(f).round(x, false);
    }
}

// Valor -> armazenamento: RN; em FP8, (x - deslocamento) * escala em float e saturação, como no kernel.
template <Fmt S>
HostBits<S> encode(double x, const stencil::ScaleCodec& c) {
    if constexpr (is_native(S)) {
        return static_cast<HostBits<S>>(x);
    } else if constexpr (is_scaled(S)) {
        const float u = (static_cast<float>(x) - c.offset) * c.scale;
        return static_cast<HostBits<S>>(minifloat(S).encode(u, true));
    } else {
        return static_cast<HostBits<S>>(minifloat(S).encode(x, false));
    }
}

// Mesmo resultado de encode<S> (conferido em minifloat_check), por operações de bits: a busca na tabela dominaria a
// preparação das malhas grandes.
template <Fmt F> struct LayoutOfT;
template <> struct LayoutOfT<Fmt::F16> { using type = stencil::LayoutF16; };
template <> struct LayoutOfT<Fmt::BF16> { using type = stencil::LayoutBF16; };
template <> struct LayoutOfT<Fmt::E4M3> { using type = stencil::LayoutE4M3; };
template <> struct LayoutOfT<Fmt::E5M2> { using type = stencil::LayoutE5M2; };

template <Fmt S>
HostBits<S> fast_encode(double x, const stencil::ScaleCodec& c) {
    if constexpr (is_native(S)) {
        return static_cast<HostBits<S>>(x);
    } else if constexpr (is_scaled(S)) {
        const float u = (static_cast<float>(x) - c.offset) * c.scale;
        return static_cast<HostBits<S>>(stencil::fp_encode<typename LayoutOfT<S>::type, false>(u, 0));
    } else {
        return static_cast<HostBits<S>>(stencil::fp_encode<typename LayoutOfT<S>::type, false>(static_cast<float>(x), 0));
    }
}

// Armazenamento -> valor, como o kernel o lê (FP8: armazenado * inv_escala + deslocamento, em float).
template <Fmt S>
double decode(HostBits<S> b, const stencil::ScaleCodec& c) {
    if constexpr (is_native(S)) {
        return static_cast<double>(b);
    } else if constexpr (is_scaled(S)) {
        return static_cast<double>(static_cast<float>(minifloat(S).decode(b)) * c.inv_scale + c.offset);
    } else {
        return minifloat(S).decode(b);
    }
}

template <Fmt S>
std::uint64_t ulp_bits(HostBits<S> a, HostBits<S> b) {
    if constexpr (is_native(S)) return stencil::ulp_distance(a, b);
    else return minifloat(S).ulp_distance(a, b);
}

// Valor no limite do formato (saturado na conversão para FP8).
template <Fmt S>
bool saturated(HostBits<S> b) {
    if constexpr (is_scaled(S)) return (b & 0x7Fu) == minifloat(S).max_finite_bits();
    else return false;
}

}  // namespace hotspot3d
