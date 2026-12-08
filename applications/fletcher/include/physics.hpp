#pragma once

#include "accessor.hpp"
#include "field2.hpp"

// The stencil terms for one point: second derivatives plus cross terms.
template<class T>
struct Terms6 { T xx, yy, zz, xy, xz, yz; };

// Per-point coefficients, shared between p and q.
template<class C>
struct Coeffs {
    C ch1dxx, ch1dyy, ch1dzz, ch1dxy, ch1dyz, ch1dxz;
    C v2px, v2pz, v2sz, v2pn;
};

// Fletcher's TTI right-hand side and the leapfrog update of one point, with p
// in .x and q in .y. The expressions and their evaluation order are
// fletcher-baseline's; changing either changes the rounding.
template<class C, bool ScaledTime=false,bool WideTemporal=false>
INLINE auto computeRHS(const Terms6<Field2<C>>& t, const Coeffs<C>& c,
                            const Field2<C> wc, const Field2<C> wp_old, const C dt)
{
    const Field2<C> h1 = c.ch1dxx * t.xx + c.ch1dyy * t.yy + c.ch1dzz * t.zz
                       + c.ch1dxy * t.xy + c.ch1dxz * t.xz + c.ch1dyz * t.yz;
    const Field2<C> h2 = t.xx + t.yy + t.zz - h1;

    const C h1p = h1.x, h1q = h1.y;
    const C h2p = h2.x, h2q = h2.y;

    const C h1pmq = h1p - h1q;
    const C h2pmq = h2p - h2q;

    const C rhsp = c.v2px * h2p + c.v2pz * h1q + c.v2sz * h1pmq;
    const C rhsq = c.v2pn * h2p + c.v2pz * h1q - c.v2sz * h2pmq;

    if constexpr(WideTemporal) {
        static_assert(ScaledTime,"the mixed temporal update requires nondimensional coefficients");
        // The spatial operator and coupled RHS above remain in C. Only the
        // leapfrog sum is widened, so SR sees the unrounded temporal result.
        return Field2<float>{2.0f*float(wc.x)-float(wp_old.x)+float(rhsp),
                             2.0f*float(wc.y)-float(wp_old.y)+float(rhsq)};
    } else if constexpr (ScaledTime)
        return Field2<C>{C(2)*wc.x-wp_old.x+rhsp,C(2)*wc.y-wp_old.y+rhsq};
    else
        return Field2<C>{C(2) * wc.x - wp_old.x + rhsp * dt * dt,
                         C(2) * wc.y - wp_old.y + rhsq * dt * dt};
}

// [Etapa 3] Estado FP32 e tendência em C: as expressões e a ordem de computeRHS no ramo WideTemporal, com os níveis de
// tempo em FP32 lidos do campo (wc32, wp32) em vez dos convertidos a C. computeRHS fica intocada.
template<class C>
INLINE Field2<float> computeRHSWideState(const Terms6<Field2<C>>& t, const Coeffs<C>& c,
                                         const Field2<float> wc32, const Field2<float> wp32)
{
    const Field2<C> h1 = c.ch1dxx * t.xx + c.ch1dyy * t.yy + c.ch1dzz * t.zz
                       + c.ch1dxy * t.xy + c.ch1dxz * t.xz + c.ch1dyz * t.yz;
    const Field2<C> h2 = t.xx + t.yy + t.zz - h1;

    const C h1p = h1.x, h1q = h1.y;
    const C h2p = h2.x, h2q = h2.y;

    const C h1pmq = h1p - h1q;
    const C h2pmq = h2p - h2q;

    const C rhsp = c.v2px * h2p + c.v2pz * h1q + c.v2sz * h1pmq;
    const C rhsq = c.v2pn * h2p + c.v2pz * h1q - c.v2sz * h2pmq;
    return Field2<float>{2.0f*wc32.x-wp32.x+float(rhsp), 2.0f*wc32.y-wp32.y+float(rhsq)};
}

// [C1] O termo dt² L(p^n) do leapfrog na forma incremental (kernel_propagate_incremental.hpp): as expressões e a ordem
// de computeRHS até rhs·dt·dt, sem a soma com os níveis de tempo. computeRHS fica intocada, para não mudar o código
// gerado das políticas existentes; uma mudança aqui tem de acompanhar a de lá.
template<class C>
INLINE Field2<C> computeIncrement(const Terms6<Field2<C>>& t, const Coeffs<C>& c, const C dt)
{
    const Field2<C> h1 = c.ch1dxx * t.xx + c.ch1dyy * t.yy + c.ch1dzz * t.zz
                       + c.ch1dxy * t.xy + c.ch1dxz * t.xz + c.ch1dyz * t.yz;
    const Field2<C> h2 = t.xx + t.yy + t.zz - h1;

    const C h1p = h1.x, h1q = h1.y;
    const C h2p = h2.x, h2q = h2.y;

    const C h1pmq = h1p - h1q;
    const C h2pmq = h2p - h2q;

    const C rhsp = c.v2px * h2p + c.v2pz * h1q + c.v2sz * h1pmq;
    const C rhsq = c.v2pn * h2p + c.v2pz * h1q - c.v2sz * h2pmq;

    return Field2<C>{rhsp * dt * dt, rhsq * dt * dt};
}
