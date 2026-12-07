#pragma once
#include "numeric_diagnostics.hpp"
#include "lowbit_float.hpp"
#include <cuda_runtime.h>
namespace stencil {
template<class C> __device__ __forceinline__ void observe_store(StoreCounters* s,C raw,C stored,C current,C lo,C hi) {
    if(!s)return;
    atomicAdd(&s->stores,1ULL);
    if(!isfinite(raw)){atomicAdd(&s->nonfinite,1ULL);return;}
    if(raw<lo||raw>hi)atomicAdd(&s->clipped,1ULL);
    if(raw!=C(0)&&stored==C(0))atomicAdd(&s->zeroed,1ULL);
    if(raw!=current&&stored==current)atomicAdd(&s->stalled,1ULL);
    if(raw!=C(0)) {
        int e;if constexpr(sizeof(C)==8)e=ilogb(fabs(raw));else e=ilogbf(fabsf(raw));
        atomicMax(&s->max_exponent,e);
    }
}
// [X2, H1] Uma escrita num formato lógico f (GapHistogram): |δ|/gap, perda e as duas previsões. Ignora escritas sem
// atualização e valores não finitos; um passo para fora do maior finito conta como saturado.
__device__ __forceinline__ void observe_gap(GapHistogram* h,float raw,float stored,float current,const FpFormat& f) {
    if(!h)return;
    const float delta=raw-current;
    if(!isfinite(raw)||!isfinite(current)||delta==0.0f)return;
    const float gap=fp_directional_gap_rt(current,delta>0.0f,f);
    if(!(gap>0.0f)){atomicAdd(&h->saturated,1ULL);return;}
    const float ratio=fabsf(delta)/gap;
    int b;
    if(!(ratio<0x1p30f))b=GapHistogram::kBins-1;
    else if(ratio<0x1p-30f)b=0;
    else {int e;frexpf(ratio,&e);b=e-GapHistogram::kMinLog2;b=b<0?0:b>=GapHistogram::kBins?GapHistogram::kBins-1:b;}
    atomicAdd(&h->attempts[b],1ULL);
    if(stored==current)atomicAdd(&h->lost[b],1ULL);
    if(ratio<0.5f)atomicAdd(&h->predicted_lost_nearest,1ULL);
    if(ratio<1.0f)atomicAdd(&h->expected_lost_stochastic_q16,static_cast<unsigned long long>((1.0f-ratio)*65536.0f+0.5f));
}
} // namespace stencil
