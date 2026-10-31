#include "hotspot3d_cpu.hpp"

#include <cstddef>
#include <cstring>
#include <utility>

namespace hotspot3d {

template <typename T>
void cpu_reference(const T* power, T* state, T* scratch, int nx, int ny, int nz, int steps, const Params<T>& P) {
    const T amb = AMB_TEMP;
    const std::size_t plane = static_cast<std::size_t>(nx) * ny;
    T* in = state;
    T* out = scratch;
    for (int s = 0; s < steps; ++s) {
        for (int z = 0; z < nz; ++z)
            for (int y = 0; y < ny; ++y)
                for (int x = 0; x < nx; ++x) {
                    const std::size_t c = x + static_cast<std::size_t>(y) * nx + z * plane;
                    const std::size_t w = (x == 0) ? c : c - 1;
                    const std::size_t e = (x == nx - 1) ? c : c + 1;
                    const std::size_t n = (y == 0) ? c : c - nx;
                    const std::size_t so = (y == ny - 1) ? c : c + nx;
                    const std::size_t b = (z == 0) ? c : c - plane;
                    const std::size_t t = (z == nz - 1) ? c : c + plane;
                    // Mesma ordem do kernel: cc*centro + cw*W + ce*E + cs*S + cn*N + cb*abaixo + ct*acima
                    //                        + sdc*p + ct*amb
                    out[c] = P.cc * in[c] + P.cw * in[w] + P.ce * in[e] + P.cs * in[so] + P.cn * in[n] +
                             P.cb * in[b] + P.ct * in[t] + P.stepDivCap * power[c] + P.ct * amb;
                }
        std::swap(in, out);
    }
    if (in != state) std::memcpy(state, in, sizeof(T) * plane * nz);
}

template void cpu_reference<float>(const float*, float*, float*, int, int, int, int, const Params<float>&);
template void cpu_reference<double>(const double*, double*, double*, int, int, int, int, const Params<double>&);

template <Fmt S, Fmt C, Fmt A>
void cpu_reference_mixed(const HostBits<S>* power, HostBits<S>* state, HostBits<S>* scratch, int nx, int ny, int nz,
                         int steps, const MixedCoeffs& K, const stencil::ScaleCodec& tcod,
                         const stencil::ScaleCodec& pcod) {
    const std::size_t plane = static_cast<std::size_t>(nx) * ny;
    HostBits<S>* in = state;
    HostBits<S>* out = scratch;
    // Leitura S -> C, produto em C, conversão para A e soma em A (exatos em double antes do arredondamento).
    auto load = [](HostBits<S> b, const stencil::ScaleCodec& cod) { return rnd(C, decode<S>(b, cod)); };
    auto term = [](double w, double x) { return rnd(A, rnd(C, w * x)); };
    auto add = [](double acc, double t) { return rnd(A, acc + t); };
    for (int s = 0; s < steps; ++s) {
        for (int z = 0; z < nz; ++z)
            for (int y = 0; y < ny; ++y)
                for (int x = 0; x < nx; ++x) {
                    const std::size_t c = x + static_cast<std::size_t>(y) * nx + z * plane;
                    const std::size_t w = (x == 0) ? c : c - 1;
                    const std::size_t e = (x == nx - 1) ? c : c + 1;
                    const std::size_t n = (y == 0) ? c : c - nx;
                    const std::size_t so = (y == ny - 1) ? c : c + nx;
                    const std::size_t b = (z == 0) ? c : c - plane;
                    const std::size_t t = (z == nz - 1) ? c : c + plane;
                    double acc = term(K.cc, load(in[c], tcod));
                    acc = add(acc, term(K.cw, load(in[w], tcod)));
                    acc = add(acc, term(K.ce, load(in[e], tcod)));
                    acc = add(acc, term(K.cs, load(in[so], tcod)));
                    acc = add(acc, term(K.cn, load(in[n], tcod)));
                    acc = add(acc, term(K.cb, load(in[b], tcod)));
                    acc = add(acc, term(K.ct, load(in[t], tcod)));
                    acc = add(acc, term(K.sdc, load(power[c], pcod)));
                    acc = add(acc, term(K.ct, K.amb));
                    out[c] = encode<S>(acc, tcod);
                }
        std::swap(in, out);
    }
    if (in != state) std::memcpy(state, in, sizeof(HostBits<S>) * plane * nz);
}

#define HOTSPOT3D_MIXED(S, C, A)                                                                                 \
    template void cpu_reference_mixed<Fmt::S, Fmt::C, Fmt::A>(const HostBits<Fmt::S>*, HostBits<Fmt::S>*,      \
                                                              HostBits<Fmt::S>*, int, int, int, int,            \
                                                              const MixedCoeffs&, const stencil::ScaleCodec&,   \
                                                              const stencil::ScaleCodec&);
HOTSPOT3D_MIXED(F16, F32, F32)
HOTSPOT3D_MIXED(BF16, F32, F32)
HOTSPOT3D_MIXED(F16, F16, F16)
HOTSPOT3D_MIXED(F16, F16, F32)
HOTSPOT3D_MIXED(BF16, BF16, BF16)
HOTSPOT3D_MIXED(BF16, BF16, F32)
HOTSPOT3D_MIXED(E4M3, F32, F32)
HOTSPOT3D_MIXED(E5M2, F32, F32)
#undef HOTSPOT3D_MIXED

}  // namespace hotspot3d
