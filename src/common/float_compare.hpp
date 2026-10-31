// Definições operacionais de comparação numérica (docs/05, seção 4; DEC-010).
//
// Distância ULP entre a e b no formato F (float ou double): número de valores representáveis em F
// entre a e b, calculado pela ordem monotônica dos padrões de bits (sinal-magnitude -> inteiro
// ordenado; +0 e -0 coincidem). Para comparar um candidato em F com a referência FP64, a referência é
// primeiro arredondada para F (round-to-nearest-even, conversão padrão de C++). Valores não finitos não
// entram nas estatísticas de ULP nem nas normas; são contados à parte.
#pragma once

#include <cmath>
#include <cstdint>
#include <cstring>

namespace stencil {

inline std::int64_t ordered_key(float x) {
    std::int32_t i;
    std::memcpy(&i, &x, sizeof i);
    return i < 0 ? static_cast<std::int64_t>(INT32_MIN) - static_cast<std::int64_t>(i) : static_cast<std::int64_t>(i);
}

inline __int128 ordered_key(double x) {
    std::int64_t i;
    std::memcpy(&i, &x, sizeof i);
    return i < 0 ? static_cast<__int128>(INT64_MIN) - static_cast<__int128>(i) : static_cast<__int128>(i);
}

// Distância ULP saturada em UINT64_MAX (só ocorre entre sinais opostos muito distantes em double).
template <typename F>
inline std::uint64_t ulp_distance(F a, F b) {
    const __int128 d = static_cast<__int128>(ordered_key(a)) - static_cast<__int128>(ordered_key(b));
    const __int128 m = d < 0 ? -d : d;
    return m > static_cast<__int128>(UINT64_MAX) ? UINT64_MAX : static_cast<std::uint64_t>(m);
}

template <typename F>
inline bool same_bits(F a, F b) {
    return std::memcmp(&a, &b, sizeof(F)) == 0;
}

// Soma compensada (Neumaier): normas de arrays com ~1e8 elementos sem perda relevante em double.
struct NeumaierSum {
    double sum = 0.0, comp = 0.0;
    void add(double v) {
        const double t = sum + v;
        comp += (std::fabs(sum) >= std::fabs(v)) ? (sum - t) + v : (v - t) + sum;
        sum = t;
    }
    double value() const { return sum + comp; }
};

}  // namespace stencil
