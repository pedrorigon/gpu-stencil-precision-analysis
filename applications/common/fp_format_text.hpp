#pragma once
// Texto dos formatos (E, M) escolhidos na execução (lowbit_float.hpp; A1 e C2): "e5m10" reserva o expoente todo em 1
// para infinito e NaN (IEEE, como FP16, BF16 e FP32), "e4m3-fn" só a magnitude toda em 1 (NaN, como o E4M3 do OCP) e
// "e3m2-finite" usa todos os códigos como finitos (FP6 e FP4 do OCP). Só a forma canônica é aceita.
#include "lowbit_float.hpp"

#include <cstdio>
#include <string>

namespace stencil {

inline std::string fp_format_name(const FpFormat& f) {
    std::string s = "e" + std::to_string(f.e) + "m" + std::to_string(f.m);
    if (f.specials == FpSpecials::Fn) s += "-fn";
    else if (f.specials == FpSpecials::None) s += "-finite";
    return s;
}

// Lê `text` em `out`, sem o arredondamento (out.stochastic não muda). Devolve false fora do domínio de fp_format_valid.
inline bool parse_fp_format(const std::string& text, FpFormat& out) {
    int e = 0, m = 0, used = 0;
    if (std::sscanf(text.c_str(), "e%dm%d%n", &e, &m, &used) != 2) return false;
    const std::string suffix = text.substr(static_cast<std::size_t>(used));
    FpFormat f{e, m, FpSpecials::Ieee, out.stochastic};
    if (suffix == "-fn") f.specials = FpSpecials::Fn;
    else if (suffix == "-finite") f.specials = FpSpecials::None;
    else if (!suffix.empty()) return false;
    if (!fp_format_valid(f) || fp_format_name(f) != text) return false;
    out = f;
    return true;
}

// "nearest" ou "stochastic".
inline bool parse_fp_rounding(const std::string& text, bool& stochastic) {
    if (text == "nearest") stochastic = false;
    else if (text == "stochastic") stochastic = true;
    else return false;
    return true;
}

}  // namespace stencil
