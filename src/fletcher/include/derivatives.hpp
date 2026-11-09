#pragma once

#include "accessor.hpp"
#include "field2.hpp"

// 8th-order coefficients, held in double so that each compute type rounds them
// from the same values.
namespace stencil {

constexpr double K0 = -2.84722222222222222222;
constexpr double K1 =  1.6;
constexpr double K2 = -0.2;
constexpr double K3 =  0.02539682539682539682;
constexpr double K4 = -0.00178571428571428571;

constexpr double L11 =  0.64;
constexpr double L12 = -0.16;
constexpr double L13 =  0.03047619047619047618;
constexpr double L14 = -0.00285714285714285713;
constexpr double L22 =  0.04;
constexpr double L23 = -0.00761904761904761904;
constexpr double L24 =  0.00071428571428571428;
constexpr double L33 =  0.00145124716553287981;
constexpr double L34 = -0.00013605442176870748;
constexpr double L44 =  0.00001275510204081632;

// Rounded to float, every coefficient must equal fletcher-baseline's float
// literal; this is part of what keeps the Fp32 policy bit-identical to it.
static_assert(static_cast<float>(K0)  == -2.84722222222222222222f, "K0");
static_assert(static_cast<float>(K1)  ==  1.6f, "K1");
static_assert(static_cast<float>(K2)  == -0.2f, "K2");
static_assert(static_cast<float>(K3)  ==  0.02539682539682539682f, "K3");
static_assert(static_cast<float>(K4)  == -0.00178571428571428571f, "K4");
static_assert(static_cast<float>(L11) ==  0.64f, "L11");
static_assert(static_cast<float>(L12) == -0.16f, "L12");
static_assert(static_cast<float>(L13) ==  0.03047619047619047618f, "L13");
static_assert(static_cast<float>(L14) == -0.00285714285714285713f, "L14");
static_assert(static_cast<float>(L22) ==  0.04f, "L22");
static_assert(static_cast<float>(L23) == -0.00761904761904761904f, "L23");
static_assert(static_cast<float>(L24) ==  0.00071428571428571428f, "L24");
static_assert(static_cast<float>(L33) ==  0.00145124716553287981f, "L33");
static_assert(static_cast<float>(L34) == -0.00013605442176870748f, "L34");
static_assert(static_cast<float>(L44) ==  0.00001275510204081632f, "L44");

} // namespace stencil

// Both operators read Field2<T> and evaluate in C: each neighbour is converted
// once, as it is loaded. The sums keep fletcher-baseline's term order exactly;
// reordering them changes the rounding.
//
// Forced inline because p may point into a register array, which only stays in
// registers once every index is a compile-time constant.

// Second derivative along stride s.
template<class C, class T>
FORCE_INLINE Field2<C> der2(const Field2<T>* const p, const int i, const int s, const C d2inv)
{
    const auto v = [p](const int k) { return convert<C>(p[k]); };
    return ( C(stencil::K0) * v(i)
           + C(stencil::K1) * (v(i + s)     + v(i - s))
           + C(stencil::K2) * (v(i + 2 * s) + v(i - 2 * s))
           + C(stencil::K3) * (v(i + 3 * s) + v(i - 3 * s))
           + C(stencil::K4) * (v(i + 4 * s) + v(i - 4 * s)) ) * d2inv;
}

// Mixed derivative along strides s11 and s21.
// Consistent form: constants vanish exactly even when individual coefficients are rounded to BF16/FP16.
template<class C,class T>
FORCE_INLINE Field2<C> der2_difference(const Field2<T>* p,const int i,const int s,const C dinv) {
    const auto v=[p](int k){return convert<C>(p[k]);};
    const Field2<C> center=v(i);
    return (C(stencil::K1)*((v(i+s)-center)+(v(i-s)-center))
          + C(stencil::K2)*((v(i+2*s)-center)+(v(i-2*s)-center))
          + C(stencil::K3)*((v(i+3*s)-center)+(v(i-3*s)-center))
          + C(stencil::K4)*((v(i+4*s)-center)+(v(i-4*s)-center)))*dinv;
}

template<class C, class T>
FORCE_INLINE Field2<C> derCross(const Field2<T>* const p, const int i,
                                const int s11, const int s21, const C dinv)
{
    const auto v = [p](const int k) { return convert<C>(p[k]); };
    return (
          C(stencil::L11) * ( v(i + s21 + s11) - v(i + s21 - s11)
                - v(i - s21 + s11) + v(i - s21 - s11) )
        + C(stencil::L12) * ( v(i + s21 + 2 * s11) - v(i + s21 - 2 * s11)
                - v(i - s21 + 2 * s11) + v(i - s21 - 2 * s11)
                + v(i + 2 * s21 + s11) - v(i + 2 * s21 - s11)
                - v(i - 2 * s21 + s11) + v(i - 2 * s21 - s11) )
        + C(stencil::L13) * ( v(i + s21 + 3 * s11) - v(i + s21 - 3 * s11)
                - v(i - s21 + 3 * s11) + v(i - s21 - 3 * s11)
                + v(i + 3 * s21 + s11) - v(i + 3 * s21 - s11)
                - v(i - 3 * s21 + s11) + v(i - 3 * s21 - s11) )
        + C(stencil::L14) * ( v(i + s21 + 4 * s11) - v(i + s21 - 4 * s11)
                - v(i - s21 + 4 * s11) + v(i - s21 - 4 * s11)
                + v(i + 4 * s21 + s11) - v(i + 4 * s21 - s11)
                - v(i - 4 * s21 + s11) + v(i - 4 * s21 - s11) )
        + C(stencil::L22) * ( v(i + 2 * s21 + 2 * s11) - v(i + 2 * s21 - 2 * s11)
                - v(i - 2 * s21 + 2 * s11) + v(i - 2 * s21 - 2 * s11) )
        + C(stencil::L23) * ( v(i + 2 * s21 + 3 * s11) - v(i + 2 * s21 - 3 * s11)
                - v(i - 2 * s21 + 3 * s11) + v(i - 2 * s21 - 3 * s11)
                + v(i + 3 * s21 + 2 * s11) - v(i + 3 * s21 - 2 * s11)
                - v(i - 3 * s21 + 2 * s11) + v(i - 3 * s21 - 2 * s11) )
        + C(stencil::L24) * ( v(i + 2 * s21 + 4 * s11) - v(i + 2 * s21 - 4 * s11)
                - v(i - 2 * s21 + 4 * s11) + v(i - 2 * s21 - 4 * s11)
                + v(i + 4 * s21 + 2 * s11) - v(i + 4 * s21 - 2 * s11)
                - v(i - 4 * s21 + 2 * s11) + v(i - 4 * s21 - 2 * s11) )
        + C(stencil::L33) * ( v(i + 3 * s21 + 3 * s11) - v(i + 3 * s21 - 3 * s11)
                - v(i - 3 * s21 + 3 * s11) + v(i - 3 * s21 - 3 * s11) )
        + C(stencil::L34) * ( v(i + 3 * s21 + 4 * s11) - v(i + 3 * s21 - 4 * s11)
                - v(i - 3 * s21 + 4 * s11) + v(i - 3 * s21 - 4 * s11)
                + v(i + 4 * s21 + 3 * s11) - v(i + 4 * s21 - 3 * s11)
                - v(i - 4 * s21 + 3 * s11) + v(i - 4 * s21 - 3 * s11) )
        + C(stencil::L44) * ( v(i + 4 * s21 + 4 * s11) - v(i + 4 * s21 - 4 * s11)
                - v(i - 4 * s21 + 4 * s11) + v(i - 4 * s21 - 4 * s11) )
    ) * dinv;
}
