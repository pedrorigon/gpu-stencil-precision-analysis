#pragma once

#include "accessor.hpp"
#include "derivatives.hpp"
#include "field2.hpp"
#include "lowbit_float.hpp"
#include "fixed_point.hpp"
#include "physics.hpp"
#include "numeric_diagnostics.cuh"
#include "field_limits.hpp"

#include <type_traits>

#define IDX_3D(x, y, z, sx, sy) (((z) * (sy) + (y)) * (sx) + (x))

#define STENCIL_R 4   // 8th order stencil radius

// Dynamic shared memory viewed as T. A typed `extern __shared__ T buf[]` cannot
// be declared at two different types in one program, which instantiating the
// kernel for two precisions would do.
template<class T>
__device__ __forceinline__ T* dynamicShared()
{
    alignas(16) extern __shared__ unsigned char fletcher_smem[];
    return reinterpret_cast<T*>(fletcher_smem);
}

// [ADAPTAÇÃO, DEC-028] Escrita do campo com arredondamento estocástico: os dois valores do par com sorteios próprios,
// determinísticos em (ponto, passo). Sem SR, a conversão de sempre.
template<class Field> struct FieldBits;
template<> struct FieldBits<__half> {
    using Layout = stencil::LayoutF16;
    static __device__ __forceinline__ __half from(std::uint32_t u) { return __ushort_as_half(static_cast<unsigned short>(u)); }
};
template<> struct FieldBits<__nv_bfloat16> {
    using Layout = stencil::LayoutBF16;
    static __device__ __forceinline__ __nv_bfloat16 from(std::uint32_t u) { return __ushort_as_bfloat16(static_cast<unsigned short>(u)); }
};

// Valor com sorteio: formatos do CUDA pelos bits; os da lowbit_field.hpp pela própria função, que já aplica a escala.
template<class Field, class = void> struct HasStochastic : std::false_type {};
template<class Field>
struct HasStochastic<Field, std::void_t<decltype(Field::stochastic(0.0f, 0u))>> : std::true_type {};

template<class Field>
__device__ __forceinline__ Field stochasticValue(const float v, const std::uint32_t r)
{
    if constexpr (HasStochastic<Field>::value) {
        return Field::stochastic(v, r);
    } else {
        return FieldBits<Field>::from(stencil::fp_encode<typename FieldBits<Field>::Layout, true>(v, r));
    }
}

template<class Field, bool SR, class Compute>
__device__ __forceinline__ Field2<Field> storeField(const Field2<Compute> v, const long long i, const std::uint32_t step_key)
{
    if constexpr (SR) {
        const std::uint32_t r = stencil::rounding_bits(i, step_key);
        if constexpr (stencil::is_fixed<Field>::value && stencil::is_fixed<Compute>::value)
            return Field2<Field>{Field::stochastic_from(v.x,r),Field::stochastic_from(v.y,stencil::mix32(r))};
        else
            return Field2<Field>{stochasticValue<Field>(static_cast<float>(v.x), r), stochasticValue<Field>(static_cast<float>(v.y), stencil::mix32(r))};
    } else {
        return convert<Field>(v);
    }
}
template<class Field,class C,class Current>
__device__ __forceinline__ void observe_field(stencil::NumericDiagnostics* stats,const Field2<C>& raw,const Field2<Field>& stored,const Field2<Current>& current) {
    if(!stats)return;
    using O=std::conditional_t<std::is_same<C,double>::value,double,float>;
    stencil::observe_store(&stats->field[0],O(raw.x),O(stored.x),O(current.x),O(FieldLimits<Field>::lo),O(FieldLimits<Field>::hi));
    stencil::observe_store(&stats->field[1],O(raw.y),O(stored.y),O(current.y),O(FieldLimits<Field>::lo),O(FieldLimits<Field>::hi));
}

// [A1, C2] Estado num formato lógico (E, M) escolhido na execução, guardado em FP32: cada escrita arredonda p e q ao
// formato, com os mesmos sorteios de storeField (p com r, q com mix32(r)). Com E5M10 e E8M7, reproduz as escritas de
// fp16s/fp16ssr e de bf16s; com E8M23, as do FP32.
__device__ __forceinline__ Field2<float> storeLogical(const Field2<float> v, const long long i, const std::uint32_t step_key,
                                                      const stencil::FpFormat& f)
{
    const std::uint32_t r = f.stochastic ? stencil::rounding_bits(i, step_key) : 0u;
    return Field2<float>{stencil::fp_round_rt(v.x, r, f), stencil::fp_round_rt(v.y, stencil::mix32(r), f)};
}
__device__ __forceinline__ void observe_logical(stencil::NumericDiagnostics* stats, const Field2<float>& raw,
                                                const Field2<float>& stored, const Field2<float>& current,
                                                const stencil::FpFormat& f)
{
    if (!stats) return;
    const float hi = stencil::fp_format_max_finite(f);
    stencil::observe_store(&stats->field[0], raw.x, stored.x, current.x, -hi, hi);
    stencil::observe_store(&stats->field[1], raw.y, stored.y, current.y, -hi, hi);
    stencil::observe_gap(&stats->gap[0], raw.x, stored.x, current.x, f);  // [X2, H1] perda contra |δ|/gap
    stencil::observe_gap(&stats->gap[1], raw.y, stored.y, current.y, f);
}

// One time step of the fused TTI update with 2.5D blocking
// (fletcher-baseline kernel_type 11).
//
// 2D grid over (ix, iy); each block sweeps Z, reading each class of term from
// its own storage tier:
//   * the XY tile of wc, halo corners included, in shared memory -> xx, yy, xy
//   * the central Z column in a register window                  -> zz
//   * global memory, reuse left to the caches                    -> xz, yz
//
// The tile is stored as Tile and every read is converted to Compute; the
// register window holds Compute values.
template<class Field, class Tile, class Compute, class Model, bool SR = false, bool Difference=false, bool ScaledTime=false,bool WideTemporal=false,bool Logical=false>
__global__ void kernel_propagate(
    const int bord, const Compute dt,
    const int sx, const int sy, const int sz,
    const int strideX, const int strideY, const int strideZ,
    const Compute dxxinv, const Compute dyyinv, const Compute dzzinv,
    const Compute dxyinv, const Compute dxzinv, const Compute dyzinv,
    const Model * const __restrict__ ch1dxx,
    const Model * const __restrict__ ch1dyy,
    const Model * const __restrict__ ch1dzz,
    const Model * const __restrict__ ch1dxy,
    const Model * const __restrict__ ch1dyz,
    const Model * const __restrict__ ch1dxz,
    const Model * const __restrict__ v2px,
    const Model * const __restrict__ v2pz,
    const Model * const __restrict__ v2sz,
    const Model * const __restrict__ v2pn,
    const Field2<Field> * const __restrict__ wc,
    Field2<Field> * const __restrict__ wp,
    const std::uint32_t step_key,stencil::NumericDiagnostics* diagnostics=nullptr,
    const stencil::FpFormat state_format=stencil::FpFormat{})
{
    constexpr int R = STENCIL_R;
    const int BX = blockDim.x;
    const int BY = blockDim.y;
    const int TX = BX + 2 * R;
    const int TY = BY + 2 * R;

    Field2<Tile> * const s_wc = dynamicShared<Field2<Tile>>();

    const int ix = blockIdx.x * BX + threadIdx.x;
    const int iy = blockIdx.y * BY + threadIdx.y;
    const int tx = threadIdx.x + R;
    const int ty = threadIdx.y + R;

    const Field2<Tile>    tile_zero    = {Tile(0), Tile(0)};
    const Field2<Compute> compute_zero = {Compute(0), Compute(0)};

    Field2<Compute> r_wc[2 * R + 1];

    #pragma unroll
    for (int k = 0; k < 2 * R + 1; k++) {
        const int iz0 = bord - R + k;
        if (iz0 >= 0 && iz0 < sz && ix < sx && iy < sy) {
            r_wc[k] = convert<Compute>(wc[IDX_3D(ix, iy, iz0, sx, sy)]);
        } else {
            r_wc[k] = compute_zero;
        }
    }

    for (int iz = bord; iz < sz - bord; iz++) {
        for (int j = threadIdx.y; j < TY; j += BY) {
            const int gy = blockIdx.y * BY + j - R;
            for (int i2 = threadIdx.x; i2 < TX; i2 += BX) {
                const int gx = blockIdx.x * BX + i2 - R;
                Field2<Tile> v = tile_zero;
                if (gx >= 0 && gx < sx && gy >= 0 && gy < sy) {
                    v = convert<Tile>(wc[IDX_3D(gx, gy, iz, sx, sy)]);
                }
                s_wc[j * TX + i2] = v;
            }
        }
        __syncthreads();

        if (ix >= bord && ix < sx - bord && iy >= bord && iy < sy - bord) {
            const int s = ty * TX + tx;
            const int i = IDX_3D(ix, iy, iz, sx, sy);

            Terms6<Field2<Compute>> t;
            if constexpr (Difference) {
                t.xx=der2_difference<Compute>(s_wc,s,1,dxxinv);
                t.yy=der2_difference<Compute>(s_wc,s,TX,dyyinv);
                t.zz=der2_difference<Compute>(r_wc,R,1,dzzinv);
            } else {
                t.xx = der2<Compute>(s_wc, s, 1,  dxxinv);
                t.yy = der2<Compute>(s_wc, s, TX, dyyinv);
                t.zz = der2<Compute>(r_wc, R, 1, dzzinv);
            }
            t.xy = derCross<Compute>(s_wc, s, 1, TX, dxyinv);
            t.xz = derCross<Compute>(wc, i, strideX, strideZ, dxzinv);
            t.yz = derCross<Compute>(wc, i, strideY, strideZ, dyzinv);

            const Coeffs<Compute> c = {
                static_cast<Compute>(ch1dxx[i]), static_cast<Compute>(ch1dyy[i]),
                static_cast<Compute>(ch1dzz[i]), static_cast<Compute>(ch1dxy[i]),
                static_cast<Compute>(ch1dyz[i]), static_cast<Compute>(ch1dxz[i]),
                static_cast<Compute>(v2px[i]),   static_cast<Compute>(v2pz[i]),
                static_cast<Compute>(v2sz[i]),   static_cast<Compute>(v2pn[i])};
            if constexpr (WideTemporal && fletcher_field::is_wide_state<Field>::value && !std::is_same<Compute, float>::value) {
                // [Etapa 3] Estado FP32 (ou em dois FP16) e tendência em Compute: a soma do leapfrog usa os níveis de
                // tempo inteiros, em FP32.
                const auto raw=computeRHSWideState<Compute>(t,c,convert<float>(wc[i]),convert<float>(wp[i]));
                const auto stored=storeField<Field,SR>(raw,i,step_key);
                observe_field(diagnostics,raw,stored,r_wc[R]);wp[i]=stored;
            } else {
            const auto raw=computeRHS<Compute,ScaledTime,WideTemporal>(t,c,r_wc[R],convert<Compute>(wp[i]),dt);
            if constexpr (Logical) {
                const auto stored=storeLogical(raw,i,step_key,state_format);
                observe_logical(diagnostics,raw,stored,r_wc[R],state_format);wp[i]=stored;
            } else {
                const auto stored=storeField<Field,SR>(raw,i,step_key);
                observe_field(diagnostics,raw,stored,r_wc[R]);wp[i]=stored;
            }
            }
        }
        __syncthreads();

        #pragma unroll
        for (int k = 0; k < 2 * R; k++) {
            r_wc[k] = r_wc[k + 1];
        }
        const int iz_new = iz + 1 + R;
        if (iz_new < sz && ix < sx && iy < sy) {
            r_wc[2 * R] = convert<Compute>(wc[IDX_3D(ix, iy, iz_new, sx, sy)]);
        } else {
            r_wc[2 * R] = compute_zero;
        }
    }
}
