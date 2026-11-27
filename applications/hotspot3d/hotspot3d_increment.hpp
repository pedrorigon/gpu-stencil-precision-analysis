#pragma once

#include "lowbit_float.hpp"

namespace hotspot3d {

// Observe a sparse, fixed set of cells on the first and last updates in validate mode.
inline constexpr unsigned increment_stride = 127;

struct IncrementSample {
    float state, increment, sum, stored, rn, sr;
    double gap;
    bool in_domain;
};

template<class Layout>
#ifdef __CUDACC__
__host__ __device__
#endif
inline double directional_gap(std::uint32_t code, bool upward) {
    constexpr std::uint32_t sign = 1u << (Layout::kBits - 1);
    const auto magnitude = code & Layout::kMagMask;
    const bool negative = (code & sign) != 0;
    if (magnitude > Layout::kMaxCode) return 0;
    if (magnitude == 0) return stencil::fp_decode<Layout>(1);
    const bool away = upward != negative;
    if (away && magnitude == Layout::kMaxCode) return 0;
    const auto next = (code & sign) | (away ? magnitude + 1 : magnitude - 1);
    const double diff = double(stencil::fp_decode<Layout>(next)) - double(stencil::fp_decode<Layout>(code));
    return upward ? diff : -diff;
}

} // namespace hotspot3d
