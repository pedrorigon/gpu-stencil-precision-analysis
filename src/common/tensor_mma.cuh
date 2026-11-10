#pragma once
// Register fragments follow PTX ISA 9.7.16.5 (m16n8k16 / m16n8k32).
// All 32 lanes must call each operation. There is deliberately no scalar fallback.
//
// Two levels. mma<K>(a,b,d) builds both operand fragments from element callbacks and issues one MMA. The
// fragment builders and mma_fragments<K> let a kernel keep operands that do not change between MMAs: stencil
// weights are the same for every row group, and the three BF16 components of a line feed several products.
// The registers are the same in both levels, hence the same result bits.
#include <cuda_runtime.h>
#include <cuda_fp16.h>
#include <cuda_bf16.h>
#include <cuda_fp8.h>
#include <cstdint>
namespace stencil::tensor {
enum class Kind { F16, BF16, E4M3, E5M2 };
template<Kind K> inline constexpr bool is_fp8=(K==Kind::E4M3 || K==Kind::E5M2);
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
// x·2^e. A single correctly rounded product by an exact power of two has the same bits as ldexpf, also when the
// result is subnormal (tests/numerical/tensor_scale_check.cu compares them); the library call remains for
// exponents outside the range of a normal float. __fmul_rn keeps the product from being contracted into a later
// sum, which the call it replaces could not be.
__device__ __noinline__ float scale_pow2_wide(float x,int e){return ldexpf(x,e);}  // rare: kept out of line
__device__ __forceinline__ bool pow2_is_normal(int e){return e>=-126 && e<=127;}
__device__ __forceinline__ float pow2(int e){return __int_as_float((e+127)<<23);}  // 2^e for a normal exponent
__device__ __forceinline__ float scale_pow2(float x,int e) {
    if(!pow2_is_normal(e))return scale_pow2_wide(x,e);
    return __fmul_rn(x,pow2(e));
}
// The exponent of a line, ilogbf(m) + 1 for m > 0 and 0 for m = 0, read from the bits of a normal m (the same value).
__device__ __forceinline__ int line_scale_exponent(float m) {
    const int bits=__float_as_int(m),field=(bits>>23)&0xff;
    if(bits>0 && field && field<255)return field-127+1;  // positive and normal
    return m>0?ilogbf(m)+1:0;  // zero, negative, subnormal, infinite or NaN: the original expression
}
// The largest of a per-lane value over the four lanes that hold one pair of rows (lanes 4g..4g+3).
__device__ __forceinline__ float group_max(float v) {
    v=fmaxf(v,__shfl_xor_sync(0xffffffff,v,1));
    return fmaxf(v,__shfl_xor_sync(0xffffffff,v,2));
}
__device__ __forceinline__ int group_max(int v) {
    v=max(v,__shfl_xor_sync(0xffffffff,v,1));
    return max(v,__shfl_xor_sync(0xffffffff,v,2));
}
template<Kind K,class A> __device__ __forceinline__ void fragment_a(A a,unsigned (&ar)[4]) {
    const int lane=threadIdx.x&31,g=lane>>2,t=lane&3;
    if constexpr(!is_fp8<K>) {
        #pragma unroll
        for(int r=0;r<4;++r) {
            const int row=g+((r&1)?8:0),k=2*t+(r>=2?8:0);
            ar[r]=encode<K>(a(row,k))|(encode<K>(a(row,k+1))<<16);
        }
    } else {
        #pragma unroll
        for(int r=0;r<4;++r) {
            const int row=g+((r&1)?8:0),k=4*t+(r>=2?16:0);
            ar[r]=0;
            #pragma unroll
            for(int j=0;j<4;++j)ar[r]|=encode<K>(a(row,k+j))<<(8*j);
        }
    }
}
template<Kind K,class B> __device__ __forceinline__ void fragment_b(B b,unsigned (&br)[2]) {
    const int lane=threadIdx.x&31,g=lane>>2,t=lane&3;
    if constexpr(!is_fp8<K>) {
        #pragma unroll
        for(int r=0;r<2;++r) {
            const int k=2*t+8*r;
            br[r]=encode<K>(b(k,g))|(encode<K>(b(k+1,g))<<16);
        }
    } else {
        #pragma unroll
        for(int r=0;r<2;++r) {
            br[r]=0;
            #pragma unroll
            for(int j=0;j<4;++j)br[r]|=encode<K>(b(4*t+16*r+j,g))<<(8*j);
        }
    }
}
// A stencil line has at most 16 points, so only reduction columns 0..15 are populated. Lane t of a group then
// holds, for rows g and g+8, the four columns line_column<K>(t,0..3); the four lanes cover 0..15 exactly once.
template<Kind K> __device__ __forceinline__ int line_column(int t,int j) {
    if constexpr(is_fp8<K>)return 4*t+j;
    else return 2*t+(j&1)+((j&2)?8:0);
}
// Fragment A from those lane-local values: v[0][j] of row g and v[1][j] of row g+8, column line_column<K>(t,j).
template<Kind K> __device__ __forceinline__ void fragment_line(const float (&v)[2][4],unsigned (&ar)[4]) {
    if constexpr(is_fp8<K>) {
        #pragma unroll
        for(int r=0;r<2;++r) {
            ar[r]=0;
            #pragma unroll
            for(int j=0;j<4;++j)ar[r]|=encode<K>(v[r][j])<<(8*j);
        }
        ar[2]=ar[3]=0;  // columns 16..31 of the k32 shape: +0
    } else {
        #pragma unroll
        for(int r=0;r<4;++r)ar[r]=encode<K>(v[r&1][r&2])|(encode<K>(v[r&1][(r&2)+1])<<16);
    }
}
template<Kind K> __device__ __forceinline__ void mma_fragments(const unsigned (&ar)[4],const unsigned (&br)[2],float (&d)[4]) {
    if constexpr(!is_fp8<K>) {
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
template<Kind K,class A,class B>
__device__ __forceinline__ void mma(A a,B b,float (&d)[4]) {
    unsigned ar[4],br[2];
    fragment_a<K>(a,ar);fragment_b<K>(b,br);
    mma_fragments<K>(ar,br,d);
}
__device__ __forceinline__ void mma_int8_fragments(const unsigned (&ar)[4],const unsigned (&br)[2],int (&d)[4]) {
#if __CUDA_ARCH__ >= 800
    asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.s8.s8.s32 {%0,%1,%2,%3}, {%4,%5,%6,%7}, {%8,%9}, {%0,%1,%2,%3};"
        : "+r"(d[0]),"+r"(d[1]),"+r"(d[2]),"+r"(d[3])
        : "r"(ar[0]),"r"(ar[1]),"r"(ar[2]),"r"(ar[3]),"r"(br[0]),"r"(br[1]));
#else
    __trap();
#endif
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
    mma_int8_fragments(ar,br,d);
}
__device__ __forceinline__ float bf16_component(float v,int part) {
    const float h=rounded<Kind::BF16>(v);
    if(part==0)return h;
    const float r=(v-h)*256.0f,m=rounded<Kind::BF16>(r);
    return part==1?m:rounded<Kind::BF16>((r-m)*256.0f);
}
// The three components at once (the same expressions as bf16_component).
__device__ __forceinline__ void bf16_components(float v,float (&c)[3]) {
    c[0]=rounded<Kind::BF16>(v);
    const float r=(v-c[0])*256.0f;
    c[1]=rounded<Kind::BF16>(r);
    c[2]=rounded<Kind::BF16>((r-c[1])*256.0f);
}
// Software decomposition into three BF16 components, using nine real BF16
// MMAs. Not the Blackwell-only cuBLAS BF16x9 execution mode. No speedup implied.
// ar[i], br[j]: fragments of component i of the A operand and component j of the B operand. The kernels build them once
// per line and per sweep; mma_bf16x9 below, with element callbacks, is the reference form the tests compare against.
__device__ __forceinline__ void mma_bf16x9_fragments(const unsigned (&ar)[3][4],const unsigned (&br)[3][2],float (&d)[4]) {
    float hi[4]={},lo[4]={};
    // Accumulate small components first with FP32 compensated summation.
    #pragma unroll
    for(int sum=4;sum>=0;--sum)
    #pragma unroll
    for(int i=0;i<3;++i) {
        const int j=sum-i;if(j<0||j>=3)continue;
        float tmp[4]={};
        mma_fragments<Kind::BF16>(ar[i],br[j],tmp);
        #pragma unroll
        for(int q=0;q<4;++q) {
            const float x=scale_pow2(tmp[q],-8*sum),s=hi[q]+x;
            const float z=s-hi[q];lo[q]+=(hi[q]-(s-z))+(x-z);hi[q]=s;
        }
    }
    #pragma unroll
    for(int q=0;q<4;++q)d[q]+=hi[q]+lo[q];
}
template<class A,class B> __device__ __forceinline__ void mma_bf16x9(A a,B b,float (&d)[4]) {
    unsigned ar[3][4],br[3][2];
    #pragma unroll
    for(int i=0;i<3;++i) {
        fragment_a<Kind::BF16>([&](int r,int k){return bf16_component(a(r,k),i);},ar[i]);
        fragment_b<Kind::BF16>([&](int k,int c){return bf16_component(b(k,c),i);},br[i]);
    }
    mma_bf16x9_fragments(ar,br,d);
}
} // namespace stencil::tensor
