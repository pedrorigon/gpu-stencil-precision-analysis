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

}  // namespace hotspot3d
