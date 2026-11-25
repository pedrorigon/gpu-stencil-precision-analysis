// Modelo físico e discretização do HotSpot3D, derivados de Rodinia 3.1 (HPC-FAIR/rodinia_3.1 @ 366b283,
// cuda/hotspot3D/3D.cu e opt1.cu). Copyright (c) 2008-2011 University of Virginia; licença em
// applications/third_party/src/rodinia_3.1/LICENSE (ver applications/third_party/README.md).
//
// Regra de preservação: as fórmulas abaixo reproduzem as do original na mesma ordem e com os mesmos
// tipos de literais (macros double/int), trocando apenas `float` pelo tipo T. Com T=float o resultado é
// bit a bit igual ao do original (verificado em tests/regression); com T=double obtém-se a mesma
// discretização avaliada em FP64.
#pragma once

#include <cstdint>

namespace hotspot3d {

// 3D.cu, linhas 14-20 (macros do original; os tipos dos literais são preservados).
constexpr double MAX_PD = 3.0e6;        // potência máxima por unidade
constexpr double PRECISION = 0.001;     // precisão requerida em graus
constexpr double SPEC_HEAT_SI = 1.75e6;
constexpr int K_SI = 100;
constexpr double FACTOR_CHIP = 0.5;     // fator de ajuste da capacitância
// Temperatura ambiente: global `float amb_temp = 80.0` (3D.cu:27) e local no kernel (opt1.cu:14).
constexpr double AMB_TEMP = 80.0;

template <typename T>
struct Params {
    T dx, dy, dz, Cap, Rx, Ry, Rz, max_slope, dt;
    T stepDivCap;              // `sdc` no kernel
    T ce, cw, cn, cs, ct, cb;  // pesos dos vizinhos
    T cc;                      // peso do próprio ponto
};

// Reproduz 3D.cu:165-177 (main) e opt1.cu:63-69 (hotspot_opt1).
// No original numRows = numCols = argv[1]; aqui ny = linhas e nx = colunas, como na chamada
// hotspot_opt1(..., numCols, numRows, layers, ...). Para malhas quadradas é idêntico.
// dt_scale != 1 multiplica o passo de tempo (e todos os pesos que dele derivam) apenas para estimar o erro de
// discretização temporal (DEC-024); com 1, nenhuma operação muda em relação ao original.
template <typename T>
Params<T> compute_params(int nx, int ny, int nz, double dt_scale = 1.0) {
    // 3D.cu:25-26 — globais float no original.
    const T t_chip = 0.0005;
    const T chip_height = 0.016;
    const T chip_width = 0.016;
    const int numRows = ny, numCols = nx, layers = nz;

    Params<T> P{};
    P.dx = chip_height / numRows;
    P.dy = chip_width / numCols;
    P.dz = t_chip / layers;
    P.Cap = FACTOR_CHIP * SPEC_HEAT_SI * t_chip * P.dx * P.dy;
    P.Rx = P.dy / (2.0 * K_SI * t_chip * P.dx);
    P.Ry = P.dx / (2.0 * K_SI * t_chip * P.dy);
    P.Rz = P.dz / (K_SI * P.dx * P.dy);
    P.max_slope = MAX_PD / (FACTOR_CHIP * t_chip * SPEC_HEAT_SI);
    P.dt = PRECISION / P.max_slope;
    if (dt_scale != 1.0) P.dt = P.dt * static_cast<T>(dt_scale);

    P.stepDivCap = P.dt / P.Cap;
    P.ce = P.cw = P.stepDivCap / P.Rx;
    P.cn = P.cs = P.stepDivCap / P.Ry;
    P.ct = P.cb = P.stepDivCap / P.Rz;
    P.cc = 1.0 - (2.0 * P.ce + 2.0 * P.cn + 3.0 * P.ct);
    return P;
}

// Gerador sintético determinístico e portátil (independente de compilador/biblioteca padrão).
// Os dados do Rodinia são ruído i.i.d. uniforme (T ~ U(320,340), P ~ U(0,1); autocorrelação de lag 1
// |r| < 0,01 em todos os eixos — ver docs/06, DEC-006); este gerador reproduz essas distribuições para
// qualquer tamanho. O valor depende apenas de (seed, campo, índice linear), não da ordem de geração.
inline std::uint64_t splitmix64(std::uint64_t x) {
    x += 0x9E3779B97F4A7C15ull;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
    return x ^ (x >> 31);
}

inline double uniform01(std::uint64_t seed, std::uint64_t field, std::uint64_t index) {
    const std::uint64_t key = splitmix64(seed ^ splitmix64(field));
    return static_cast<double>(splitmix64(key + index) >> 11) * 0x1.0p-53;  // [0,1) com 53 bits
}

enum class Field : std::uint64_t { Temperature = 1, Power = 2 };

// Mesmos valores de uniform01, com a chave do campo já calculada (malhas grandes).
inline std::uint64_t field_key(std::uint64_t seed, Field field) {
    return splitmix64(seed ^ splitmix64(static_cast<std::uint64_t>(field)));
}
inline double uniform01_keyed(std::uint64_t key, std::uint64_t index) {
    return static_cast<double>(splitmix64(key + index) >> 11) * 0x1.0p-53;
}

inline double synthetic_temperature(std::uint64_t seed, std::uint64_t index) {
    return 320.0 + 20.0 * uniform01(seed, static_cast<std::uint64_t>(Field::Temperature), index);
}
inline double synthetic_power(std::uint64_t seed, std::uint64_t index) {
    return uniform01(seed, static_cast<std::uint64_t>(Field::Power), index);
}

}  // namespace hotspot3d
