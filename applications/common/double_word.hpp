#pragma once
// Etapa 3: palavra dupla FP32 para o HotSpot3D, o valor como soma não avaliada hi + lo de dois FP32 (Joldes, Muller e
// Popescu, ACM TOMS 44(2), 2017). Os algoritmos são os do DW32 do Fletcher (lowbit_field.hpp): soma "AccurateDWPlusDW"
// (erro relativo até ~3·2^-48) e produto com FMA (até ~5·2^-48). Aqui as operações usam os intrínsecos sem contração
// (rounded_arith.hpp), então o resultado não depende de -fmad, e o host repete os mesmos bits. Nenhuma instrução FP64 no
// dispositivo: as constantes chegam do host já divididas em hi e lo.
#include "rounded_arith.hpp"

namespace stencil {
struct DWord {
    float hi, lo;
    static constexpr float max_value = FLT_MAX, min_value = -FLT_MAX;
    RA_HD DWord() = default;
    RA_HD constexpr DWord(float h, float l) : hi(h), lo(l) {}
    RA_HD explicit DWord(float v) : hi(v), lo(0.0f) {}
    RA_HD explicit DWord(int v) : hi(static_cast<float>(v)), lo(0.0f) {}
    // Só no host: a divisão exata de um double em hi + lo (lo = resto arredondado).
    RA_HOST explicit DWord(double v)
        : hi(static_cast<float>(v)), lo(static_cast<float>(v - static_cast<double>(static_cast<float>(v)))) {}
    RA_HD explicit operator float() const { return ra::add_rn(hi, lo); }
    RA_HOST explicit operator double() const { return static_cast<double>(hi) + static_cast<double>(lo); }
    RA_HD static void fast_two_sum(float a, float b, float& s, float& e) {
        s = ra::add_rn(a, b);
        e = ra::sub_rn(b, ra::sub_rn(s, a));
    }
    RA_HD static void two_sum(float a, float b, float& s, float& e) {
        s = ra::add_rn(a, b);
        const float bb = ra::sub_rn(s, a);
        e = ra::add_rn(ra::sub_rn(a, ra::sub_rn(s, bb)), ra::sub_rn(b, bb));
    }
    friend RA_HD DWord operator+(DWord x, DWord y) {
        float sh, sl, th, tl, vh, vl, zh, zl;
        two_sum(x.hi, y.hi, sh, sl);
        two_sum(x.lo, y.lo, th, tl);
        const float c = ra::add_rn(sl, th);
        fast_two_sum(sh, c, vh, vl);
        const float w = ra::add_rn(tl, vl);
        fast_two_sum(vh, w, zh, zl);
        return DWord(zh, zl);
    }
    friend RA_HD DWord operator-(DWord x) { return DWord(-x.hi, -x.lo); }
    friend RA_HD DWord operator-(DWord x, DWord y) { return x + (-y); }
    friend RA_HD DWord operator*(DWord x, DWord y) {
        const float ch = ra::mul_rn(x.hi, y.hi);
        const float cl1 = ra::fma_rn(x.hi, y.hi, -ch);
        const float tl0 = ra::mul_rn(x.lo, y.lo);
        const float tl1 = ra::fma_rn(x.hi, y.lo, tl0);
        const float cl2 = ra::fma_rn(x.lo, y.hi, tl1);
        const float cl3 = ra::add_rn(cl1, cl2);
        float zh, zl;
        fast_two_sum(ch, cl3, zh, zl);
        return DWord(zh, zl);
    }
    RA_HD DWord& operator+=(DWord v) { return *this = *this + v; }
    static const char* name() { return "dw32"; }
};
}  // namespace stencil
