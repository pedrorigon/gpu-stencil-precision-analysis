#include "hotspot3d_increment.hpp"

template<class Layout>
bool check_boundaries() {
    constexpr unsigned one = Layout::kBias << Layout::kM;
    constexpr unsigned sign = 1u << (Layout::kBits - 1);
    constexpr float below_one = 1.0f / (2u << Layout::kM);
    const float min_subnormal = stencil::fp_decode<Layout>(1);
    using hotspot3d::directional_gap;
    return directional_gap<Layout>(one, true) == 2 * below_one &&
           directional_gap<Layout>(one, false) == below_one &&
           directional_gap<Layout>(sign | one, true) == below_one &&
           directional_gap<Layout>(sign | one, false) == 2 * below_one &&
           directional_gap<Layout>(0, false) == min_subnormal &&
           directional_gap<Layout>(sign, true) == min_subnormal &&
           directional_gap<Layout>(Layout::kMaxCode, true) == 0 &&
           directional_gap<Layout>(sign | Layout::kMaxCode, false) == 0 &&
           directional_gap<Layout>(Layout::kMaxCode + 1, false) == 0;
}

int main() {
    return check_boundaries<stencil::LayoutF16>() && check_boundaries<stencil::LayoutBF16>() ? 0 : 1;
}
