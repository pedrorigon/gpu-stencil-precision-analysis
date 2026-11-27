// Kernel do HotSpot3D derivado de Rodinia 3.1, cuda/hotspot3D/opt1.cu (hotspotOpt1), University of
// Virginia (ver hotspot3d_model.hpp). Corpo e ordem das operações preservados; mudanças marcadas
// [ADAPTAÇÃO]:
//   1. tipo `float` -> parâmetro de template T (precisão de armazenamento = cálculo = acumulação);
//   2. guarda de limites (i < nx, j < ny): o original lança nx/64 x ny/4 blocos (divisão inteira) e
//      deixa colunas/linhas excedentes sem atualização quando nx % 64 != 0 ou ny % 4 != 0.
//   3. kernel misto (abaixo) para estratégias com formatos diferentes de armazenamento, cálculo e acumulação.
// Pré-condições herdadas (verificadas no host): nz >= 2 (com nz = 1 o original lê e escreve fora do
// array) e nx*ny*nz < 2^31 (índices int, como no original).
//
// hotspot_opt1_kernel<T> atende às estratégias uniformes nativas (fp32, fp64) e permanece idêntico ao
// validado; hotspot_mixed_kernel atende às demais (armazenamento, cálculo e acumulação independentes).
#pragma once

#include "hotspot3d_codec.cuh"
#include "hotspot3d_ozaki.cuh"
#include "hotspot3d_precision.cuh"

namespace hotspot3d {

template <typename T,bool Diagnostics=false>
__global__ void hotspot_opt1_kernel(T* p, T* tIn, T* tOut, T sdc, int nx, int ny, int nz, T ce, T cw, T cn,
                                    T cs, T ct, T cb, T cc,stencil::NumericDiagnostics* diagnostics=nullptr) {
    T amb_temp = 80.0;

    int i = blockDim.x * blockIdx.x + threadIdx.x;
    int j = blockDim.y * blockIdx.y + threadIdx.y;
    if (i >= nx || j >= ny) return;  // [ADAPTAÇÃO 2]

    int c = i + j * nx;
    int xy = nx * ny;

    int W = (i == 0) ? c : c - 1;
    int E = (i == nx - 1) ? c : c + 1;
    int N = (j == 0) ? c : c - nx;
    int S = (j == ny - 1) ? c : c + nx;

    T temp1, temp2, temp3;
    temp1 = temp2 = tIn[c];
    temp3 = tIn[c + xy];
    tOut[c] = cc * temp2 + cw * tIn[W] + ce * tIn[E] + cs * tIn[S] + cn * tIn[N] + cb * temp1 + ct * temp3 +
              sdc * p[c] + ct * amb_temp;
    if constexpr(Diagnostics)if(diagnostics)stencil::observe_store(&diagnostics->field[0],tOut[c],tOut[c],temp2,T(std::is_same<T,double>::value?-DBL_MAX:-FLT_MAX),T(std::is_same<T,double>::value?DBL_MAX:FLT_MAX));
    c += xy;
    W += xy;
    E += xy;
    N += xy;
    S += xy;

    for (int k = 1; k < nz - 1; ++k) {
        temp1 = temp2;
        temp2 = temp3;
        temp3 = tIn[c + xy];
        tOut[c] = cc * temp2 + cw * tIn[W] + ce * tIn[E] + cs * tIn[S] + cn * tIn[N] + cb * temp1 + ct * temp3 +
                  sdc * p[c] + ct * amb_temp;
        if constexpr(Diagnostics)if(diagnostics)stencil::observe_store(&diagnostics->field[0],tOut[c],tOut[c],temp2,T(std::is_same<T,double>::value?-DBL_MAX:-FLT_MAX),T(std::is_same<T,double>::value?DBL_MAX:FLT_MAX));
        c += xy;
        W += xy;
        E += xy;
        N += xy;
        S += xy;
    }
    temp1 = temp2;
    temp2 = temp3;
    tOut[c] = cc * temp2 + cw * tIn[W] + ce * tIn[E] + cs * tIn[S] + cn * tIn[N] + cb * temp1 + ct * temp3 +
              sdc * p[c] + ct * amb_temp;
    if constexpr(Diagnostics)if(diagnostics)stencil::observe_store(&diagnostics->field[0],tOut[c],tOut[c],temp2,T(std::is_same<T,double>::value?-DBL_MAX:-FLT_MAX),T(std::is_same<T,double>::value?DBL_MAX:FLT_MAX));
}

// [ADAPTAÇÃO 3, DEC-004] Mesmo percurso e mesma ordem de operações do kernel acima, com formatos
// independentes: lê o armazenamento S e converte para o cálculo C (FP8: valor * inv_escala + deslocamento);
// cada produto peso * valor é feito em C e somado em A, na ordem do original; o resultado em A é convertido
// para S (FP8: (valor - deslocamento) * escala, RN com saturação). Coeficientes já arredondados para C.
template <Fmt S, Fmt C, Fmt A>
__global__ void hotspot_mixed_kernel(const DevT<S>* p, const DevT<S>* tIn, DevT<S>* tOut, DevT<C> sdc, int nx,
                                     int ny, int nz, DevT<C> ce, DevT<C> cw, DevT<C> cn, DevT<C> cs, DevT<C> ct,
                                     DevT<C> cb, DevT<C> cc, stencil::ScaleCodec tcod, stencil::ScaleCodec pcod,stencil::NumericDiagnostics* diagnostics=nullptr) {
    const DevT<C> amb_temp = from_f32<C>(80.0f);

    int i = blockDim.x * blockIdx.x + threadIdx.x;
    int j = blockDim.y * blockIdx.y + threadIdx.y;
    if (i >= nx || j >= ny) return;

    auto load = [](DevT<S> v, const stencil::ScaleCodec& cod) -> DevT<C> {
        if constexpr (kScaled<S>) return from_f32<C>(to_f32<S>(v) * cod.inv_scale + cod.offset);
        else return cvt<C, S>(v);
    };
    auto term = [](DevT<C> w, DevT<C> x) -> DevT<A> { return cvt<A, C>(w * x); };
    auto store = [](DevT<A> acc, const stencil::ScaleCodec& cod) -> DevT<S> {
        if constexpr (kScaled<S>) return from_f32<S>((to_f32<A>(acc) - cod.offset) * cod.scale);
        else return cvt<S, A>(acc);
    };

    // Índices de 64 bits: em 8 e 16 bits, as malhas que cabem na memória passam de 2^31 células (DEC-028).
    long long c = i + static_cast<long long>(j) * nx;
    const long long xy = static_cast<long long>(nx) * ny;

    long long W = (i == 0) ? c : c - 1;
    long long E = (i == nx - 1) ? c : c + 1;
    long long N = (j == 0) ? c : c - nx;
    long long So = (j == ny - 1) ? c : c + nx;

    auto update = [&](DevT<C> below, DevT<C> center, DevT<C> above) {
        DevT<A> acc = term(cc, center);
        acc = acc + term(cw, load(tIn[W], tcod));
        acc = acc + term(ce, load(tIn[E], tcod));
        acc = acc + term(cs, load(tIn[So], tcod));
        acc = acc + term(cn, load(tIn[N], tcod));
        acc = acc + term(cb, below);
        acc = acc + term(ct, above);
        acc = acc + term(sdc, load(p[c], pcod));
        acc = acc + term(ct, amb_temp);
        tOut[c] = store(acc, tcod);
        if(diagnostics) {
            constexpr float hi=S==Fmt::F16?65504.0f:S==Fmt::BF16?0x1.fep127f:S==Fmt::E4M3?448.0f:S==Fmt::E5M2?57344.0f:FLT_MAX;
            const float lo=kScaled<S> ?tcod.offset-hi*tcod.inv_scale:-hi;
            const float upper=kScaled<S> ?tcod.offset+hi*tcod.inv_scale:hi;
            stencil::observe_store(&diagnostics->field[0],to_f32<A>(acc),to_f32<C>(load(tOut[c],tcod)),to_f32<C>(center),lo,upper);
        }
    };

    DevT<C> temp1, temp2, temp3;
    temp1 = temp2 = load(tIn[c], tcod);
    temp3 = load(tIn[c + xy], tcod);
    update(temp1, temp2, temp3);
    c += xy;
    W += xy;
    E += xy;
    N += xy;
    So += xy;

    for (int k = 1; k < nz - 1; ++k) {
        temp1 = temp2;
        temp2 = temp3;
        temp3 = load(tIn[c + xy], tcod);
        update(temp1, temp2, temp3);
        c += xy;
        W += xy;
        E += xy;
        N += xy;
        So += xy;
    }
    temp1 = temp2;
    temp2 = temp3;
    update(temp1, temp2, temp3);
}

// Estratégias estendidas (DEC-028): mesmo percurso, com a atualização de delta_update (hotspot3d_codec.cuh).
template <class K, bool ObserveIncrement = false>
__global__ void hotspot_delta_kernel(const typename K::U* p, const typename K::U* tIn, typename K::U* tOut, int nx, int ny,
                                     int nz, DeltaParams<K> d, std::uint32_t step_key,stencil::NumericDiagnostics* diagnostics=nullptr,
                                     IncrementSample* increments=nullptr) {
    using U = typename K::U;
    const int i = blockDim.x * blockIdx.x + threadIdx.x;
    const int j = blockDim.y * blockIdx.y + threadIdx.y;
    if (i >= nx || j >= ny) return;

    long long c = i + static_cast<long long>(j) * nx;
    const long long xy = static_cast<long long>(nx) * ny;
    long long W = (i == 0) ? c : c - 1;
    long long E = (i == nx - 1) ? c : c + 1;
    long long N = (j == 0) ? c : c - nx;
    long long So = (j == ny - 1) ? c : c + nx;

    auto update = [&](U below, U center, U above) {
        IncrementSample* sample = nullptr;
        if constexpr (ObserveIncrement) {
            if (c % increment_stride == 0) sample = increments + c / increment_stride;
        }
        const std::uint32_t r = K::kStochastic || sample ? stencil::rounding_bits(c, step_key) : 0u;
        tOut[c] = delta_update<K, ObserveIncrement>(center, tIn[W], tIn[E], tIn[So], tIn[N], below, above, p[c], d, r,
                                                   diagnostics, sample);
    };
    U temp1, temp2, temp3;
    temp1 = temp2 = tIn[c];
    temp3 = tIn[c + xy];
    update(temp1, temp2, temp3);
    c += xy;
    W += xy;
    E += xy;
    N += xy;
    So += xy;
    for (int k = 1; k < nz - 1; ++k) {
        temp1 = temp2;
        temp2 = temp3;
        temp3 = tIn[c + xy];
        update(temp1, temp2, temp3);
        c += xy;
        W += xy;
        E += xy;
        N += xy;
        So += xy;
    }
    temp1 = temp2;
    temp2 = temp3;
    update(temp1, temp2, temp3);
}

// Esquema de Ozaki (hotspot3d_ozaki.cuh): o estado são bits de FP64, sem instrução FP64 no kernel.
__global__ void hotspot_ozaki_kernel(const std::uint64_t* p, const std::uint64_t* tIn, std::uint64_t* tOut, int nx, int ny,
                                     int nz, OzakiCoeffs d) {
    const int i = blockDim.x * blockIdx.x + threadIdx.x;
    const int j = blockDim.y * blockIdx.y + threadIdx.y;
    if (i >= nx || j >= ny) return;

    long long c = i + static_cast<long long>(j) * nx;
    const long long xy = static_cast<long long>(nx) * ny;
    long long W = (i == 0) ? c : c - 1;
    long long E = (i == nx - 1) ? c : c + 1;
    long long N = (j == 0) ? c : c - nx;
    long long So = (j == ny - 1) ? c : c + nx;

    auto update = [&](std::uint64_t below, std::uint64_t center, std::uint64_t above) {
        tOut[c] = ozaki_update(center, tIn[W], tIn[E], tIn[So], tIn[N], below, above, p[c], d);
    };
    std::uint64_t temp1, temp2, temp3;
    temp1 = temp2 = tIn[c];
    temp3 = tIn[c + xy];
    update(temp1, temp2, temp3);
    c += xy;
    W += xy;
    E += xy;
    N += xy;
    So += xy;
    for (int k = 1; k < nz - 1; ++k) {
        temp1 = temp2;
        temp2 = temp3;
        temp3 = tIn[c + xy];
        update(temp1, temp2, temp3);
        c += xy;
        W += xy;
        E += xy;
        N += xy;
        So += xy;
    }
    temp1 = temp2;
    temp2 = temp3;
    update(temp1, temp2, temp3);
}

}  // namespace hotspot3d
