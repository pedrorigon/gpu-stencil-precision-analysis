#pragma once
#include "hotspot3d_model.hpp"
#include "hotspot3d_codec.cuh"
#include "numeric_diagnostics.cuh"
#include <cfloat>
namespace hotspot3d {
template<class T>struct TemporalAbsolute {
    Params<T> p;
    __device__ T operator()(T m,T w,T e,T s,T n,T b,T t,T power) const {
        return p.cc*m+p.cw*w+p.ce*e+p.cs*s+p.cn*n+p.cb*b+p.ct*t+p.stepDivCap*power+p.ct*T(80);
    }
};
struct TemporalDelta {
    DeltaCoeffs d;
    __device__ float operator()(float m,float w,float e,float s,float n,float b,float t,float p)const {
        return delta_update<F32DeltaCodec<false>>(m,w,e,s,n,b,t,p,d,0);
    }
};
template<int Time>struct TemporalTile {
    static constexpr int B=Time==4?14:16,W=B+2*Time,V=W*W*W,threads=256,slots=(V+threads-1)/threads;
};
template<class T,int Time,class Update>
__global__ void hotspot_temporal_kernel(const T* power,const T* in,T* out,int nx,int ny,int nz,Update update,int count,
                                       stencil::NumericDiagnostics* diagnostics=nullptr) {
    using L=TemporalTile<Time>;
    alignas(16) extern __shared__ unsigned char temporal_storage[];
    T* old=reinterpret_cast<T*>(temporal_storage);T* next=old+L::V;
    T power_register[L::slots];
    const int ox=int(blockIdx.x)*L::B-Time,oy=int(blockIdx.y)*L::B-Time,oz=int(blockIdx.z)*L::B-Time;
    #pragma unroll
    for(int slot=0;slot<L::slots;++slot) {
        const int n=threadIdx.x+L::threads*slot;
        if(n<L::V) {
            const int x=min(nx-1,max(0,ox+n%L::W)),y=min(ny-1,max(0,oy+(n/L::W)%L::W)),z=min(nz-1,max(0,oz+n/(L::W*L::W)));
            const long long i=(static_cast<long long>(z)*ny+y)*nx+x;old[n]=in[i];power_register[slot]=power[i];
        }
    }
    __syncthreads();
    for(int step=0;step<count;++step) {
        #pragma unroll
        for(int slot=0;slot<L::slots;++slot) {
            const int n=threadIdx.x+L::threads*slot,x=n%L::W,y=(n/L::W)%L::W,z=n/(L::W*L::W);
            if(n>=L::V||x<=step||y<=step||z<=step||x>=L::W-step-1||y>=L::W-step-1||z>=L::W-step-1)continue;
            // Clamp GLOBAL coordinates at every substep. Updating ghost cells
            // with local +/-1 alone would violate the original Neumann boundary.
            const int gx=min(nx-1,max(0,ox+x)),gy=min(ny-1,max(0,oy+y)),gz=min(nz-1,max(0,oz+z));
            const auto at=[&](int xx,int yy,int zz){return old[((min(nz-1,max(0,zz))-oz)*L::W+min(ny-1,max(0,yy))-oy)*L::W+min(nx-1,max(0,xx))-ox];};
            const T center=at(gx,gy,gz);
            const T value=update(center,at(gx-1,gy,gz),at(gx+1,gy,gz),at(gx,gy+1,gz),at(gx,gy-1,gz),at(gx,gy,gz-1),at(gx,gy,gz+1),power_register[slot]);
            next[n]=value;
            // Count only the owned cells; redundant halo work is not a physical update.
            if(diagnostics&&x>=Time&&x<Time+L::B&&y>=Time&&y<Time+L::B&&z>=Time&&z<Time+L::B&&ox+x<nx&&oy+y<ny&&oz+z<nz)
                stencil::observe_store(&diagnostics->field[0],value,value,center,T(-FLT_MAX),T(FLT_MAX));
        }
        __syncthreads();T* swap=old;old=next;next=swap;
    }
    for(int n=threadIdx.x;n<L::B*L::B*L::B;n+=L::threads) {
        const int x=int(blockIdx.x)*L::B+n%L::B,y=int(blockIdx.y)*L::B+(n/L::B)%L::B,z=int(blockIdx.z)*L::B+n/(L::B*L::B);
        if(x<nx&&y<ny&&z<nz)out[(static_cast<long long>(z)*ny+y)*nx+x]=old[((n/(L::B*L::B)+Time)*L::W+(n/L::B)%L::B+Time)*L::W+n%L::B+Time];
    }
}
} // namespace hotspot3d
