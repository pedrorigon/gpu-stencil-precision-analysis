// Formatos de ponto flutuante usados como armazenamento ou cálculo (DEC-004): identificação e, para os de 8
// e 16 bits (FP16, BF16, FP8 E4M3 e E5M2), decodificação exata, arredondamento ao mais próximo com empate
// para par (RN) e ordem monotônica dos padrões de bits para a distância ULP. A saturação "satfinite"
// reproduz a conversão para FP8 do CUDA (estouro vai ao maior finito). Implementação por tabela (no máximo
// 2^16 valores), independente das rotinas da NVIDIA: é a referência dos testes cruzados com a GPU.
// Só C++17 no host, usada por stencil_compare, pela referência CPU e pelo programa principal.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <string>
#include <vector>

namespace stencil {

enum class Fmt : int { F64, F32, F16, BF16, E4M3, E5M2 };

// ieee_specials: expoente todo em 1 codifica infinito/NaN (FP16, BF16, E5M2). E4M3 é a variante "fn" do
// OCP/CUDA: sem infinito, NaN apenas em S.1111.111 e valores finitos até 448.
struct FmtInfo {
    const char* id;    // dtype dos arquivos de estado e do stencil_compare
    const char* name;  // nome registrado em result.json
    int bytes, exp_bits, man_bits, bias;
    bool ieee_specials;
};

constexpr FmtInfo fmt_info(Fmt f) {
    switch (f) {
        case Fmt::F64: return {"f64", "fp64", 8, 11, 52, 1023, true};
        case Fmt::F32: return {"f32", "fp32", 4, 8, 23, 127, true};
        case Fmt::F16: return {"f16", "fp16", 2, 5, 10, 15, true};
        case Fmt::BF16: return {"bf16", "bf16", 2, 8, 7, 127, true};
        case Fmt::E4M3: return {"e4m3", "fp8-e4m3", 1, 4, 3, 7, false};
        case Fmt::E5M2: return {"e5m2", "fp8-e5m2", 1, 5, 2, 15, true};
    }
    return {"?", "?", 0, 0, 0, 0, true};
}

inline bool parse_fmt(const std::string& id, Fmt& out) {
    for (Fmt f : {Fmt::F64, Fmt::F32, Fmt::F16, Fmt::BF16, Fmt::E4M3, Fmt::E5M2})
        if (id == fmt_info(f).id) { out = f; return true; }
    return false;
}

constexpr bool is_minifloat(Fmt f) { return fmt_info(f).bytes <= 2; }

class MiniFloat {
public:
    explicit MiniFloat(Fmt fmt) : info_(fmt_info(fmt)) {
        const int bits = 8 * info_.bytes;
        sign_ = 1u << (bits - 1);
        const std::uint32_t exp_ones = (1u << info_.exp_bits) - 1, man_ones = (1u << info_.man_bits) - 1;
        for (std::uint32_t m = 0; m < sign_; ++m) {
            const std::uint32_t e = m >> info_.man_bits, frac = m & man_ones;
            if (info_.ieee_specials ? e == exp_ones : (e == exp_ones && frac == man_ones)) break;  // inf/NaN
            pos_.push_back(e == 0 ? std::ldexp(static_cast<double>(frac), 1 - info_.bias - info_.man_bits)
                                  : std::ldexp(static_cast<double>((1u << info_.man_bits) + frac),
                                               static_cast<int>(e) - info_.bias - info_.man_bits));
        }
        inf_ = info_.ieee_specials ? exp_ones << info_.man_bits : 0;
        nan_ = info_.ieee_specials ? (exp_ones << info_.man_bits) | (1u << (info_.man_bits - 1)) : sign_ - 1;
    }

    const FmtInfo& info() const { return info_; }
    double max_finite() const { return pos_.back(); }
    std::uint32_t max_finite_bits() const { return static_cast<std::uint32_t>(pos_.size() - 1); }
    bool is_finite(std::uint32_t bits) const { return (bits & (sign_ - 1)) < pos_.size(); }
    bool is_nan(std::uint32_t bits) const {
        const std::uint32_t m = bits & (sign_ - 1);
        return m >= pos_.size() && !(info_.ieee_specials && m == inf_);
    }

    double decode(std::uint32_t bits) const {
        const std::uint32_t m = bits & (sign_ - 1);
        double v;
        if (m < pos_.size()) v = pos_[m];
        else if (info_.ieee_specials && m == inf_) v = std::numeric_limits<double>::infinity();
        else return std::numeric_limits<double>::quiet_NaN();
        return (bits & sign_) ? -v : v;
    }

    // Arredondamento ao mais próximo, empate para o padrão de bits par. Sem saturação, o estouro segue o IEEE
    // (infinito; NaN no E4M3, que não tem infinito); com saturação, vai ao maior finito.
    std::uint32_t encode(double x, bool satfinite) const {
        if (std::isnan(x)) return nan_;
        const std::uint32_t s = std::signbit(x) ? sign_ : 0;
        const double a = std::fabs(x);
        const std::uint32_t last = max_finite_bits();
        std::uint32_t m;
        if (a > pos_[last]) {
            const double ulp = pos_[last] - pos_[last - 1];
            const bool overflow = std::isinf(a) || a >= pos_[last] + 0.5 * ulp;  // empate: o máximo tem mantissa ímpar
            if (!overflow || satfinite) m = last;
            else return info_.ieee_specials ? (s | inf_) : nan_;
        } else {
            const std::uint32_t hi = static_cast<std::uint32_t>(std::lower_bound(pos_.begin(), pos_.end(), a) - pos_.begin());
            if (pos_[hi] == a || hi == 0) m = hi;
            else {
                const std::uint32_t lo = hi - 1;
                const double mid = 0.5 * (pos_[lo] + pos_[hi]);  // exato: valores com poucos bits
                m = a < mid ? lo : a > mid ? hi : ((lo & 1u) ? hi : lo);
            }
        }
        return s | m;
    }

    double round(double x, bool satfinite) const { return decode(encode(x, satfinite)); }

    // Ordem monotônica (+0 e -0 coincidem): distância ULP = diferença de ordens.
    std::int64_t ordered(std::uint32_t bits) const {
        const std::int64_t m = bits & (sign_ - 1);
        return (bits & sign_) ? -m : m;
    }
    std::uint64_t ulp_distance(std::uint32_t a, std::uint32_t b) const {
        const std::int64_t d = ordered(a) - ordered(b);
        return static_cast<std::uint64_t>(d < 0 ? -d : d);
    }

private:
    FmtInfo info_;
    std::uint32_t sign_ = 0, inf_ = 0, nan_ = 0;
    std::vector<double> pos_;  // valores finitos não negativos, indexados pela magnitude dos bits
};

// Codificação com escala de potência de 2 e deslocamento, usada pelo armazenamento em FP8 (DEC-004):
//   armazenado = RN_sat((x - offset) * scale)     x' = armazenado * inv_scale + offset
// As operações são em float, na mesma ordem do kernel; com scale = 2^k o produto é exato.
struct ScaleCodec {
    float scale = 1.0f, inv_scale = 1.0f, offset = 0.0f;
    bool identity() const { return scale == 1.0f && offset == 0.0f; }
};

// Escala e deslocamento para um campo cujo intervalo inicial é [lo, hi]: deslocamento no centro do intervalo e
// a maior potência de 2 que leva o maior desvio a no máximo `headroom` do maior finito do formato (a folga
// acomoda a evolução do campo; o estouro satura e é contado em result.json).
inline ScaleCodec make_scale_codec(double lo, double hi, double fmt_max, double headroom) {
    ScaleCodec c;
    c.offset = static_cast<float>(0.5 * (lo + hi));
    const double dev = std::max(std::fabs(hi - c.offset), std::fabs(lo - c.offset));
    if (dev > 0) {
        const int k = static_cast<int>(std::floor(std::log2(headroom * fmt_max / dev)));
        c.scale = std::ldexp(1.0f, k);
        c.inv_scale = std::ldexp(1.0f, -k);
    }
    return c;
}

}  // namespace stencil
