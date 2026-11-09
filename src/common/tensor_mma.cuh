#pragma once
// Register fragments follow PTX ISA 9.7.16.5 (m16n8k16 / m16n8k32).
// All 32 lanes must call each operation. There is deliberately no scalar fallback.
#include <cuda_runtime.h>
#include <cuda_fp16.h>
#include <cuda_bf16.h>
#include <cuda_fp8.h>
#include <cstdint>
namespace stencil::tensor {
enum class Kind { F16, BF16, E4M3, E5M2 };
template<Kind K> __device__ __forceinline__ unsigned encode(float x) {
    if constexpr(K==Kind::F16)return __half_as_ushort(__float2half_rn(x));
    if constexpr(K==Kind::BF16)return __bfloat16_as_ushort(__float2bfloat16_rn(x));
    if constexpr(K==Kind::E4M3)return __nv_fp8_e4m3(x).__x;
    if constexpr(K==Kind::E5M2)return __nv_fp8_e5m2(x).__x;
}
template<Kind K> __device__ __forceinline__ float rounded(float x) {
    if constexpr(K==Kind::F16)return __half2float(__float2half_rn(x));
    if constexpr(K==Kind::BF16)return __bfloat162float(__float2bfloat16_rn(x));
    if constexpr(K==Kind::E4M3)return float(__nv_fp8_e4m3(x));
    if constexpr(K==Kind::E5M2)return float(__nv_fp8_e5m2(x));
}
template<Kind K,class A,class B>
__device__ __forceinline__ void mma(A a,B b,float (&d)[4]) {
    const int lane=threadIdx.x&31,g=lane>>2,t=lane&3;
    unsigned ar[4],br[2];
    if constexpr(K==Kind::F16 || K==Kind::BF16) {
        #pragma unroll
        for(int r=0;r<4;++r) {
            const int row=g+((r&1)?8:0),k=2*t+(r>=2?8:0);
            ar[r]=encode<K>(a(row,k))|(encode<K>(a(row,k+1))<<16);
        }
        #pragma unroll
        for(int r=0;r<2;++r) {
            const int k=2*t+8*r;
            br[r]=encode<K>(b(k,g))|(encode<K>(b(k+1,g))<<16);
        }
#if __CUDA_ARCH__ >= 800
        if constexpr(K==Kind::F16)
            asm volatile("mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32 {%0,%1,%2,%3}, {%4,%5,%6,%7}, {%8,%9}, {%0,%1,%2,%3};"
                : "+f"(d[0]),"+f"(d[1]),"+f"(d[2]),"+f"(d[3])
                : "r"(ar[0]),"r"(ar[1]),"r"(ar[2]),"r"(ar[3]),"r"(br[0]),"r"(br[1]));
        else
            asm volatile("mma.sync.aligned.m16n8k16.row.col.f32.bf16.bf16.f32 {%0,%1,%2,%3}, {%4,%5,%6,%7}, {%8,%9}, {%0,%1,%2,%3};"
                : "+f"(d[0]),"+f"(d[1]),"+f"(d[2]),"+f"(d[3])
                : "r"(ar[0]),"r"(ar[1]),"r"(ar[2]),"r"(ar[3]),"r"(br[0]),"r"(br[1]));
#else
        __trap();
#endif
    } else {
        #pragma unroll
        for(int r=0;r<4;++r) {
            const int row=g+((r&1)?8:0),k=4*t+(r>=2?16:0);
            ar[r]=0;
            #pragma unroll
            for(int j=0;j<4;++j)ar[r]|=encode<K>(a(row,k+j))<<(8*j);
        }
        #pragma unroll
        for(int r=0;r<2;++r) {
            br[r]=0;
            #pragma unroll
            for(int j=0;j<4;++j)br[r]|=encode<K>(b(4*t+16*r+j,g))<<(8*j);
        }
#if __CUDA_ARCH__ >= 890
        if constexpr(K==Kind::E4M3)
            asm volatile("mma.sync.aligned.m16n8k32.row.col.f32.e4m3.e4m3.f32 {%0,%1,%2,%3}, {%4,%5,%6,%7}, {%8,%9}, {%0,%1,%2,%3};"
                : "+f"(d[0]),"+f"(d[1]),"+f"(d[2]),"+f"(d[3])
                : "r"(ar[0]),"r"(ar[1]),"r"(ar[2]),"r"(ar[3]),"r"(br[0]),"r"(br[1]));
        else
            asm volatile("mma.sync.aligned.m16n8k32.row.col.f32.e5m2.e5m2.f32 {%0,%1,%2,%3}, {%4,%5,%6,%7}, {%8,%9}, {%0,%1,%2,%3};"
                : "+f"(d[0]),"+f"(d[1]),"+f"(d[2]),"+f"(d[3])
                : "r"(ar[0]),"r"(ar[1]),"r"(ar[2]),"r"(ar[3]),"r"(br[0]),"r"(br[1]));
#else
        __trap();
#endif
    }
}
template<class A,class B> __device__ __forceinline__ void mma_int8(A a,B b,int (&d)[4]) {
    const int lane=threadIdx.x&31,g=lane>>2,t=lane&3;
    unsigned ar[4]={},br[2]={};
    #pragma unroll
    for(int r=0;r<4;++r) {
        const int row=g+((r&1)?8:0),k=4*t+(r>=2?16:0);
        #pragma unroll
        for(int j=0;j<4;++j)ar[r]|=(unsigned(a(row,k+j))&255u)<<(8*j);
    }
    #pragma unroll
    for(int r=0;r<2;++r) {
        #pragma unroll
        for(int j=0;j<4;++j)br[r]|=(unsigned(b(4*t+16*r+j,g))&255u)<<(8*j);
    }
#if __CUDA_ARCH__ >= 800
    asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.s8.s8.s32 {%0,%1,%2,%3}, {%4,%5,%6,%7}, {%8,%9}, {%0,%1,%2,%3};"
        : "+r"(d[0]),"+r"(d[1]),"+r"(d[2]),"+r"(d[3])
        : "r"(ar[0]),"r"(ar[1]),"r"(ar[2]),"r"(ar[3]),"r"(br[0]),"r"(br[1]));
#else
    __trap();
#endif
}
__device__ __forceinline__ float bf16_component(float v,int part) {
    const float h=rounded<Kind::BF16>(v);
    if(part==0)return h;
    const float r=(v-h)*256.0f,m=rounded<Kind::BF16>(r);
    return part==1?m:rounded<Kind::BF16>((r-m)*256.0f);
}
// Software decomposition into three BF16 components, using nine real BF16
// MMAs. Not the Blackwell-only cuBLAS BF16x9 execution mode. No speedup implied.
template<class A,class B> __device__ __forceinline__ void mma_bf16x9(A a,B b,float (&d)[4]) {
    float hi[4]={},lo[4]={};
    // Accumulate small components first with FP32 compensated summation.
    for(int sum=4;sum>=0;--sum)for(int i=0;i<3;++i) {
        const int j=sum-i;if(j<0||j>=3)continue;
        float tmp[4]={};
        mma<Kind::BF16>([&](int r,int k){return bf16_component(a(r,k),i);},
                       [&](int k,int c){return bf16_component(b(k,c),j);},tmp);
        #pragma unroll
        for(int q=0;q<4;++q) {
            const float x=ldexpf(tmp[q],-8*sum),s=hi[q]+x;
            const float z=s-hi[q];lo[q]+=(hi[q]-(s-z))+(x-z);hi[q]=s;
        }
    }
    #pragma unroll
    for(int q=0;q<4;++q)d[q]+=hi[q]+lo[q];
}
template<Kind K,int Parts=1,class A,class B>
__device__ __forceinline__ void dot(A a,B b,float (&d)[4]) {
    if constexpr(Parts==3)mma_bf16x9(a,b,d);else mma<K>(a,b,d);
}
} // namespace stencil::tensor
