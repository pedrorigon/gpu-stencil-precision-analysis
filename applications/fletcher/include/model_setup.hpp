#pragma once

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <type_traits>
#include <utility>
#include <vector>

#include "boundary.hpp"
#include "driver.hpp"

// [ADAPTAÇÃO] Parâmetros do meio homogêneo, antes fixos no laço abaixo. Os valores padrão são exatamente os do
// original (mesmas expressões em float), de modo que o modelo construído é idêntico bit a bit; outros valores
// servem à validação física (ex.: meio isotrópico ou VTI com velocidades conhecidas).
struct Medium {
    float vpz     = 3000.0f;
    float epsilon = 0.24f;
    float delta   = 0.1f;
    float phi     = 1.0f;
    float theta   = atanf(1.0f);
};

// Per-point model coefficients, built on the host in float with
// fletcher-baseline's expressions and loop order (the rand() stream of the
// absorbing zone depends on that order). The drivers convert them to the
// Model precision when uploading.
struct HostModel {
    std::vector<float> ch1dxx, ch1dyy, ch1dzz, ch1dxy, ch1dyz, ch1dxz;
    std::vector<float> v2px, v2pz, v2sz, v2pn;
};

inline HostModel buildHostModel(const int sx, const int sy, const int sz,
                                const int nx, const int ny, const int nz,
                                const int bord, const int absorb,
                                const Medium& medium = Medium{})
{
    const size_t n = (size_t)sx * sy * sz;

    std::vector<float> vpz(n), vsv(n), epsilon(n), delta(n), phi(n), theta(n);

    if (SIGMA > MAX_SIGMA) {
        printf("Since sigma (%f) is greater that threshold (%f), sigma is considered infinity and vsv is set to zero\n",
                  SIGMA, MAX_SIGMA);
    }

    for (size_t i = 0; i < n; i++) {
        vpz[i]      = medium.vpz;
        epsilon[i]  = medium.epsilon;
        delta[i]    = medium.delta;
        phi[i]      = medium.phi;
        theta[i]    = medium.theta;
        if (SIGMA > MAX_SIGMA) {
            vsv[i]  = 0.0f;
        } else {
            vsv[i]  = vpz[i] * sqrtf(fabsf(epsilon[i] - delta[i]) / SIGMA);
        }
    }

    RandomVelocityBoundary(sx, sy, sz,
                           nx, ny, nz,
                           bord, absorb,
                           vpz.data(), vsv.data());

    HostModel m;
    m.ch1dxx.resize(n); m.ch1dyy.resize(n); m.ch1dzz.resize(n);
    m.ch1dxy.resize(n); m.ch1dyz.resize(n); m.ch1dxz.resize(n);
    m.v2px.resize(n);   m.v2pz.resize(n);   m.v2sz.resize(n);   m.v2pn.resize(n);

    // [ADAPTAÇÃO, DEC-028] As funções trigonométricas só são recalculadas quando o ângulo muda (meio homogêneo: uma
    // vez); os valores são os mesmos, sem bilhões de chamadas nas malhas grandes.
    float lastTheta = 0.0f, lastPhi = 0.0f;
    float sinTheta = 0.0f, cosTheta = 1.0f, sin2Theta = 0.0f, sinPhi = 0.0f, cosPhi = 1.0f, sin2Phi = 0.0f;
    for (size_t i = 0; i < n; i++) {
        if (i == 0 || theta[i] != lastTheta || phi[i] != lastPhi) {
            lastTheta = theta[i];
            lastPhi = phi[i];
            sinTheta=sinf(theta[i]);
            cosTheta=cosf(theta[i]);
            sin2Theta=sinf(2.0f*theta[i]);
            sinPhi=sinf(phi[i]);
            cosPhi=cosf(phi[i]);
            sin2Phi=sinf(2.0f*phi[i]);
        }
        m.ch1dxx[i]=sinTheta*sinTheta * cosPhi*cosPhi;
        m.ch1dyy[i]=sinTheta*sinTheta * sinPhi*sinPhi;
        m.ch1dzz[i]=cosTheta*cosTheta;
        m.ch1dxy[i]=sinTheta*sinTheta * sin2Phi;
        m.ch1dyz[i]=sin2Theta         * sinPhi;
        m.ch1dxz[i]=sin2Theta         * cosPhi;
    }

    for (size_t i = 0; i < n; i++) {
        m.v2sz[i]=vsv[i]*vsv[i];
        m.v2pz[i]=vpz[i]*vpz[i];
        m.v2px[i]=m.v2pz[i]*(1.0f+2.0f*epsilon[i]);
        m.v2pn[i]=m.v2pz[i]*(1.0f+2.0f*delta[i]);
    }

    return m;
}

// Mesmo operador em unidades de h_ref e dt (políticas "nondimensional"): v2 * dt^2 / h^2, calculado em FP64, o que
// evita o estouro de h*h em Q24 e o subfluxo dos inversos dimensionais do espaçamento em FP16.
inline void nondimensionalize(HostModel& m, const float dx, const float dy, const float dz, const float dt)
{
    const double h = std::min(double(dx), std::min(double(dy), double(dz)));
    for (auto* a : {&m.v2px, &m.v2pz, &m.v2sz, &m.v2pn})
        for (float& v : *a) v = static_cast<float>(double(v) * double(dt) * double(dt) / (h * h));
}

// [DEC-046] Política degenerada: o primeiro coeficiente do meio que é não nulo no domínio físico e vira 0 na conversão
// para o formato do modelo M (no emufp4, os termos de velocidade somem e só o ponto da fonte evolui); nullptr se
// nenhum. `border` = halo + camada absorvente, cujas velocidades aleatórias tendem a 0 e ficam de fora. O meio é
// homogêneo no domínio: só converte quando o valor muda.
template<class M>
const char* lostDomainCoefficient(const HostModel& m, const int sx, const int sy, const int sz, const int border)
{
    if constexpr (std::is_same<M, float>::value || std::is_same<M, double>::value) {
        return nullptr;  // a conversão de float para float ou double não zera valor algum
    } else {
        const std::pair<const char*, const std::vector<float>*> arrays[] = {
            {"ch1dxx", &m.ch1dxx}, {"ch1dyy", &m.ch1dyy}, {"ch1dzz", &m.ch1dzz}, {"ch1dxy", &m.ch1dxy},
            {"ch1dyz", &m.ch1dyz}, {"ch1dxz", &m.ch1dxz}, {"v2px", &m.v2px}, {"v2pz", &m.v2pz},
            {"v2sz", &m.v2sz}, {"v2pn", &m.v2pn}};
        for (const auto& [name, values] : arrays) {
            float last = 0.0f;
            bool lost = false;
            for (int z = border; z < sz - border; ++z)
                for (int y = border; y < sy - border; ++y)
                    for (int x = border; x < sx - border; ++x) {
                        const float v = (*values)[(static_cast<size_t>(z) * sy + y) * sx + x];
                        if (v != last) {
                            last = v;
                            lost = v != 0.0f && static_cast<float>(static_cast<M>(v)) == 0.0f;
                        }
                        if (lost) return name;
                    }
        }
        return nullptr;
    }
}
