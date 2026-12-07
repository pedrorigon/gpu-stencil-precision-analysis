#pragma once

// [C1] Leapfrog na forma incremental (docs/11, estratégia C1). O estado guarda p^n e o incremento de meio passo
// u^n = p^n - p^{n-1}, cada um no seu buffer:
//     u^{n+1} = u^n + dt² L(p^n),    p^{n+1} = p^n + u^{n+1},
// que em aritmética exata é o leapfrog do original, p^{n+1} = 2 p^n - p^{n-1} + dt² L(p^n) (computeRHS). Operador L,
// meio, borda (nunca atualizada, nula), camada absorvente (velocidades aleatórias do meio) e níveis de tempo iniciais
// (campos nulos, logo u^0 = 0) são os do original. A fonte entra em p e em u (kernel_insert_source_incremental), o que
// mantém u^n = p^n - p^{n-1} com a fonte já somada a p^n, como o original a deixa no campo. Só a ordem das operações
// em ponto flutuante muda: o incremento não é arredondado junto com o valor absoluto do campo.
//
// p^{n+1} vai para outro buffer, porque os vizinhos ainda leem p^n; u é lido e escrito só no próprio ponto e fica no
// lugar. São três campos, contra dois do original.
//
// Com Logical (estado em FP32, política exmyi), cada escrita arredonda u ao formato do incremento e p ao do estado,
// cada um com RN ou SR e sorteio próprio: p com r e q com mix32(r), como storeLogical; o incremento com
// ri = mix32(r ^ 0x68E31DA4), a constante do incremento do HotSpot3D, e mix32(ri). A soma p^n + u^{n+1} usa o
// incremento já arredondado, o mesmo valor que a próxima leitura de u verá.
#include "kernel_propagate.hpp"

#include <cfloat>
#include <type_traits>

// Escritas do incremento: p em field[2], q em field[3] (o estado continua em field[0] e field[1]).
template<class C>
__device__ __forceinline__ void observe_increment(stencil::NumericDiagnostics* stats, const Field2<C>& raw,
                                                  const Field2<C>& stored, const Field2<C>& current, const C lo,
                                                  const C hi)
{
    if (!stats) return;
    stencil::observe_store(&stats->field[2], raw.x, stored.x, current.x, lo, hi);
    stencil::observe_store(&stats->field[3], raw.y, stored.y, current.y, lo, hi);
}

template<class Field, class Tile, class Compute, class Model, bool Logical = false>
__global__ void kernel_propagate_incremental(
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
    const Field2<Field> * const __restrict__ wc,   // p^n
    Field2<Field> * const __restrict__ wn,         // p^{n+1}
    Field2<Field> * const __restrict__ wu,         // u^n, substituído por u^{n+1}
    const std::uint32_t step_key, stencil::NumericDiagnostics* diagnostics,
    const stencil::FpFormat state_format, const stencil::FpFormat increment_format,
    const bool state_active, const bool increment_active)
{
    static_assert(!Logical || (std::is_same<Field, float>::value && std::is_same<Compute, float>::value),
                  "os formatos lógicos ficam guardados em FP32 e calculados em FP32");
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
            t.xx = der2<Compute>(s_wc, s, 1,  dxxinv);
            t.yy = der2<Compute>(s_wc, s, TX, dyyinv);
            t.zz = der2<Compute>(r_wc, R, 1, dzzinv);
            t.xy = derCross<Compute>(s_wc, s, 1, TX, dxyinv);
            t.xz = derCross<Compute>(wc, i, strideX, strideZ, dxzinv);
            t.yz = derCross<Compute>(wc, i, strideY, strideZ, dyzinv);

            const Coeffs<Compute> c = {
                static_cast<Compute>(ch1dxx[i]), static_cast<Compute>(ch1dyy[i]),
                static_cast<Compute>(ch1dzz[i]), static_cast<Compute>(ch1dxy[i]),
                static_cast<Compute>(ch1dyz[i]), static_cast<Compute>(ch1dxz[i]),
                static_cast<Compute>(v2px[i]),   static_cast<Compute>(v2pz[i]),
                static_cast<Compute>(v2sz[i]),   static_cast<Compute>(v2pn[i])};
            const Field2<Compute> du = computeIncrement<Compute>(t, c, dt);
            const Field2<Compute> p_old = r_wc[R];
            const Field2<Compute> u_old = convert<Compute>(wu[i]);
            const Field2<Compute> u_raw = u_old + du;
            if constexpr (Logical) {
                const std::uint32_t r = (state_format.stochastic || increment_format.stochastic)
                                            ? stencil::rounding_bits(i, step_key) : 0u;
                Field2<float> u_new = u_raw;
                if (increment_active) {
                    const std::uint32_t ri = stencil::mix32(r ^ 0x68E31DA4u);
                    u_new = Field2<float>{stencil::fp_round_rt(u_raw.x, ri, increment_format),
                                          stencil::fp_round_rt(u_raw.y, stencil::mix32(ri), increment_format)};
                    const float hi = stencil::fp_format_max_finite(increment_format);
                    observe_increment(diagnostics, u_raw, u_new, u_old, -hi, hi);
                    if (diagnostics) {  // [X2, H1] perda contra |δ|/gap nas escritas do incremento
                        stencil::observe_gap(&diagnostics->gap[2], u_raw.x, u_new.x, u_old.x, increment_format);
                        stencil::observe_gap(&diagnostics->gap[3], u_raw.y, u_new.y, u_old.y, increment_format);
                    }
                } else {
                    observe_increment(diagnostics, u_raw, u_new, u_old, -FLT_MAX, FLT_MAX);
                }
                const Field2<float> p_raw = p_old + u_new;
                Field2<float> p_new = p_raw;
                if (state_active) {
                    p_new = storeLogical(p_raw, i, step_key, state_format);
                    observe_logical(diagnostics, p_raw, p_new, p_old, state_format);
                } else {
                    observe_field(diagnostics, p_raw, p_new, p_old);
                }
                wu[i] = u_new;
                wn[i] = p_new;
            } else {
                const Field2<Field> u_new = convert<Field>(u_raw);
                const Field2<Compute> p_raw = p_old + convert<Compute>(u_new);
                const Field2<Field> p_new = convert<Field>(p_raw);
                observe_increment(diagnostics, u_raw, convert<Compute>(u_new), u_old,
                                  Compute(FieldLimits<Field>::lo), Compute(FieldLimits<Field>::hi));
                observe_field(diagnostics, p_raw, p_new, p_old);
                wu[i] = u_new;
                wn[i] = p_new;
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

// [C1] A fonte entra em p^n e em u^n. Com u^n = p^n - p^{n-1}, somar s só a p^n quebraria a identidade, e o passo
// seguinte somaria s uma vez, contra duas no original (2 p^n). Com formatos lógicos, cada soma volta ao seu formato ao
// mais próximo, como kernel_insert_source_logical.
template<class Field, class Compute>
__global__ void kernel_insert_source_incremental(
    const Compute value,
    const int index,
    Field2<Field> * const __restrict__ wc,
    Field2<Field> * const __restrict__ wu,
    const stencil::FpFormat state_format,
    const stencil::FpFormat increment_format,
    const bool state_active,
    const bool increment_active)
{
    Field2<Compute> p = convert<Compute>(wc[index]);
    Field2<Compute> u = convert<Compute>(wu[index]);
    p.x += value;
    p.y += value;
    u.x += value;
    u.y += value;
    if constexpr (std::is_same<Field, float>::value && std::is_same<Compute, float>::value) {
        if (state_active) {
            stencil::FpFormat nearest = state_format;
            nearest.stochastic = false;
            p = Field2<float>{stencil::fp_round_rt(p.x, 0u, nearest), stencil::fp_round_rt(p.y, 0u, nearest)};
        }
        if (increment_active) {
            stencil::FpFormat nearest = increment_format;
            nearest.stochastic = false;
            u = Field2<float>{stencil::fp_round_rt(u.x, 0u, nearest), stencil::fp_round_rt(u.y, 0u, nearest)};
        }
    }
    wc[index] = convert<Field>(p);
    wu[index] = convert<Field>(u);
}
