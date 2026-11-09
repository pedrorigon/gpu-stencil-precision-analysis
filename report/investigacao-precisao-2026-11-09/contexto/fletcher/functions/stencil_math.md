# Fletcher stencil and host-model context

## `ind` in `src/fletcher/include/accessor.hpp` (L15-L19)

**Purpose:** Flatten `(ix,iy,iz)` coordinates to C-order storage with x as the fastest axis.

**Inputs & Assumptions:** Integer coordinates and positive `sx`,`sy`; no range check is performed in `ind` itself (L16-L19). Callers establish bounds where needed.

**Outputs & Effects:** Returns `(iz*sy + iy)*sx + ix` as an `int` (L16-L19).

**Cross-function dependencies:** `RandomVelocityBoundary` uses `ind` for interior scans and neighbor interpolation (boundary.hpp L28-L36, L54, L115-L123); kernel code uses an equivalent `IDX_3D` macro (`kernel_propagate.hpp` L11, L139).

**Open Questions:** The range proof for products before conversion to `int` is supplied only by `CudaDriver::initialize`'s `n <= INT_MAX` check (cuda_driver.cpp L107-L111), not by `ind`.

---

## `Field2` operators and `convert` in `src/fletcher/include/field2.hpp` (L5-L33)

**Purpose:** Pack p and q lanes into one aligned pair and implement lane-wise arithmetic/conversion.

**Inputs & Assumptions:** `Field2<T>` has two scalar members `x`,`y` and alignment `2*sizeof(T)` (L10-L14). `T` must support the selected `+`, `-`, and `*` operators (L16-L26); this includes CUDA scalar types and `DW32`.

**Outputs & Effects:** Pair operators apply scalar operations independently to each lane (L16-L26). `convert<To>(Field2<From>)` performs `static_cast<To>` per lane (L28-L33), preserving lane correspondence.

**Invariants:** p and q remain in the same index and operation order; no cross-lane coupling occurs here. The physics layer introduces p/q coupling after derivative terms are formed (`physics.hpp` L24-L38).

**Open Questions:** The static assertion checks only `Field2<float>` size/alignment (L13-L14); no source-level assertions cover alignment/size of reduced or DW32 instantiations.

---

## `der2<C,T>` in `src/fletcher/include/derivatives.hpp` (L54-L64)

**Purpose:** Evaluate an eighth-order centered second derivative along one linear stride.

**Inputs & Assumptions:** `p` points to a contiguous `Field2<T>` neighborhood; `i` is the center; `s` is the x/y/z stride; `d2inv` is the reciprocal squared grid spacing in compute type `C` (L55-L58). The caller establishes halo coverage (`kernel_propagate.hpp` L123-L147).

**Block-by-block:**

```cpp
// derivatives.hpp L58-L63
const auto v = [p](int k) { return convert<C>(p[k]); };
return ( C(K0)*v(i) + C(K1)*(v(i+s)+v(i-s)) + ... + C(K4)*(v(i+4*s)+v(i-4*s)) ) * d2inv;
```
- **What:** Each neighbor pair is converted from `T` to `C` once and combined in the fixed coefficient/order sequence K0..K4.
- **Why here:** Centered radius-four accesses give an 8th-order spatial stencil; multiplication by `d2inv` applies the grid metric.
- **Establishes:** One `Field2<C>` containing both lane derivatives with identical offsets and term order.
- **Depended on by:** `kernel_propagate` maps x/y/z derivatives to `t.xx`, `t.yy`, `t.zz` (kernel_propagate.hpp L141-L146).

**Open Questions:** There is no local bounds guard; correctness depends on the kernel's halo geometry and caller-provided `bord >= STENCIL_R`.

---

## `derCross<C,T>` in `src/fletcher/include/derivatives.hpp` (L66-L106)

**Purpose:** Evaluate mixed spatial derivatives with separable centered differences along two strides.

**Inputs & Assumptions:** `s11` and `s21` are linear strides for the two axes; `dinv` is the reciprocal product of their spacings in `C` (L67-L71). The caller chooses `(strideX,strideZ)`, `(strideY,strideZ)`, or `(1,TX)` for x/y (kernel_propagate.hpp L142-L147).

**Block-by-block:** The expression groups offsets by coefficient families `L11`, `L12`, `L13`, `L14`, `L22`, `L23`, `L24`, `L33`, `L34`, `L44` (L73-L104). Each group is an antisymmetric four-point combination in the two axes; each neighbor is converted via `v(k)` before arithmetic (L71-L105).
- **Establishes:** `Field2<C>` mixed derivative with the same p/q lane order and fixed summation order; the signs encode centered cross differences.
- **Depended on by:** `computeRHS` combines `xy`, `xz`, and `yz` terms with per-point anisotropy coefficients (physics.hpp L24-L35).

**Open Questions:** No local proof ties each stride to a valid halo at all grid faces; this is established only by the kernel loop/interior guard and the `bord` input.

---

## `computeRHS<C>` in `src/fletcher/include/physics.hpp` (L17-L39)

**Purpose:** Form Fletcher TTI's per-point right-hand side and leapfrog update for p (`x`) and q (`y`).

**Inputs & Assumptions:** `Terms6<Field2<C>>` contains six derivative pairs; `Coeffs<C>` contains six anisotropy orientation factors and four squared velocities (physics.hpp L6-L15); `wc` is current `(p,q)`, `wp_old` is previous `(p,q)`, and `dt` is compute type (L20-L23).

**Block-by-block:**

```cpp
// physics.hpp L24-L26
const Field2<C> h1 = c.ch1dxx*t.xx + c.ch1dyy*t.yy + c.ch1dzz*t.zz
                 + c.ch1dxy*t.xy + c.ch1dxz*t.xz + c.ch1dyz*t.yz;
const Field2<C> h2 = t.xx + t.yy + t.zz - h1;
```
- **What:** `h1` is the orientation-weighted second-derivative combination; `h2` is the residual isotropic sum per lane.
- **Establishes:** p/q lane-wise intermediate fields in `C` before coupling.

```cpp
// physics.hpp L28-L35
const C h1p=h1.x, h1q=h1.y, h2p=h2.x, h2q=h2.y;
const C h1pmq=h1p-h1q, h2pmq=h2p-h2q;
const C rhsp=c.v2px*h2p+c.v2pz*h1q+c.v2sz*h1pmq;
const C rhsq=c.v2pn*h2p+c.v2pz*h1q-c.v2sz*h2pmq;
```
- **What:** Coupling uses p and q values asymmetrically: `rhsp` uses `h2p`, `h1q`, and `h1p-h1q`; `rhsq` uses `h2p`, `h1q`, and `h2p-h2q`.
- **Establishes:** The two RHS values share model coefficients and a fixed expression order.

```cpp
// physics.hpp L37-L38
return { C(2)*wc.x - wp_old.x + rhsp*dt*dt,
         C(2)*wc.y - wp_old.y + rhsq*dt*dt };
```
- **What:** Second-order time recurrence uses current and previous wave fields, then adds `dt²`-scaled RHS.
- **Establishes:** The output remains in compute type `C`; caller stores it back in `Field` after optional stochastic conversion (`kernel_propagate.hpp` L155).

**Open Questions:** The source does not state how `wp_old` is initialized for the first step; driver initialization zeroes both `dev_wc` and `dev_wp` (`cuda_driver.cpp` L160-L162).

---

## `Medium` and `buildHostModel` in `src/fletcher/include/model_setup.hpp` (L10-L98)

**Purpose:** Build all ten per-point model arrays on the host, including absorbing-boundary velocities and TTI orientation/velocity coefficients.

**Inputs & Assumptions:** `sx,sy,sz`, computational extents `nx,ny,nz`, border/absorption widths, and a homogeneous `Medium` (L30-L34). `SIGMA=0.75`, `MAX_SIGMA=10.0` are compile-time macros (`driver.hpp` L16-L17).

**Block-by-block:**

1. Allocate six medium arrays and four coefficient arrays for `n=sx*sy*sz` points (model_setup.hpp L35-L38, L62-L65).
2. Fill homogeneous `vpz`, `epsilon`, `delta`, `phi`, `theta`; compute `vsv = vpz*sqrt(abs(epsilon-delta)/SIGMA)` unless `SIGMA>MAX_SIGMA` (L39-L55).
3. Call `RandomVelocityBoundary` to populate absorbing/border values (L57-L60).
4. Cache trigonometric values when `theta` or `phi` changes, then set six orientation coefficients (`ch1d*`) pointwise (L67-L88).
5. Set squared velocities `v2sz`, `v2pz`, `v2px=v2pz*(1+2*epsilon)`, and `v2pn=v2pz*(1+2*delta)` (L90-L95).

**Invariants:** Host arrays are `float`; coefficients are calculated before any `Model` conversion. The CUDA driver converts each array to `Model` before upload (`cuda_driver.cpp` L125-L155). The default `Medium` values are fixed at 3000 m/s, epsilon .24, delta .1, phi 1, theta atan(1) (L13-L19).

**Cross-function dependencies:** `RandomVelocityBoundary` establishes boundary speed arrays consumed only while constructing coefficients; no device boundary kernel modifies coefficients later.

**Open Questions:** `rand()` is used for absorbing-zone interpolation (boundary.hpp L112-L123), but this file does not seed or record the stream; reproducibility of boundary coefficients across processes relies on the C runtime's initial state.
