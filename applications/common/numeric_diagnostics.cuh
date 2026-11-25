#pragma once
#include "numeric_diagnostics.hpp"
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
} // namespace stencil
