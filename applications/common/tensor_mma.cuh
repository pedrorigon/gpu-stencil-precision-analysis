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
// TF32 (Etapa 3): operandos FP32 arredondados a 10 bits de mantissa (cvt.rna, ao mais próximo com empate para longe do
// zero) e MMA m16n8k8 com acumulação FP32. Tem funções próprias (fragment_line_tf32, fragment_b_tf32, mma_tf32), porque
// o fragmento tem um elemento de 32 bits por registrador e a redução k = 8: uma faixa de 16 colunas são duas MMAs. As
// funções dos outros tipos não mudam, e com elas o código gerado das estratégias existentes.
// F16H: os operandos e o produto do FP16, com a soma da MMA em FP16 (mma .f16.f16.f16.f16); na RTX 4090, o pico dessa
// forma é o dobro do da acumulação FP32. A saída da MMA volta a FP32 no epílogo.
enum class Kind { F16, BF16, E4M3, E5M2, TF32, F16H };
template<Kind K> inline constexpr bool is_fp8=(K==Kind::E4M3 || K==Kind::E5M2);
// TF32 no host (testes e referência): o mesmo arredondamento de cvt.rna.tf32.f32 nos finitos.
__host__ __device__ __forceinline__ unsigned tf32_bits_host(float x) {
#if defined(__CUDA_ARCH__)
    const unsigned u=__float_as_uint(x);
#else
    unsigned u;
    static_assert(sizeof u == sizeof x, "float de 32 bits");
    __builtin_memcpy(&u, &x, sizeof u);
#endif
    if ((u & 0x7F800000u) == 0x7F800000u) return u;  // infinito e NaN: sem arredondar
    return (u + 0x1000u) & 0xFFFFE000u;              // meia unidade do 10.º bit: empate para longe do zero
}
__device__ __forceinline__ unsigned tf32_bits(float x) {
#if __CUDA_ARCH__ >= 800
    unsigned u;
    asm("cvt.rna.tf32.f32 %0, %1;" : "=r"(u) : "f"(x));
    return u;
#else
    return tf32_bits_host(x);
#endif
}
template<Kind K> __device__ __forceinline__ unsigned encode(float x) {
    if constexpr(K==Kind::F16)return __half_as_ushort(__float2half_rn(x));
    if constexpr(K==Kind::BF16)return __bfloat16_as_ushort(__float2bfloat16_rn(x));
    if constexpr(K==Kind::E4M3)return __nv_fp8_e4m3(x).__x;
    if constexpr(K==Kind::E5M2)return __nv_fp8_e5m2(x).__x;
    if constexpr(K==Kind::TF32)return tf32_bits(x);
    if constexpr(K==Kind::F16H)return __half_as_ushort(__float2half_rn(x));
}
template<Kind K> __device__ __forceinline__ float rounded(float x) {
    if constexpr(K==Kind::F16)return __half2float(__float2half_rn(x));
    if constexpr(K==Kind::BF16)return __bfloat162float(__float2bfloat16_rn(x));
    if constexpr(K==Kind::E4M3)return float(__nv_fp8_e4m3(x));
    if constexpr(K==Kind::E5M2)return float(__nv_fp8_e5m2(x));
    if constexpr(K==Kind::TF32)return __uint_as_float(tf32_bits(x));
    if constexpr(K==Kind::F16H)return __half2float(__float2half_rn(x));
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
    else if constexpr(K==Kind::TF32)return t+4*j;  // colunas t e t+4 da primeira MMA k8, t+8 e t+12 da segunda
    else return 2*t+(j&1)+((j&2)?8:0);
}
// TF32, PTX ISA 9.7.16.5 (m16n8k8 .tf32): a0 (linha g, coluna t), a1 (g+8, t), a2 (g, t+4), a3 (g+8, t+4);
// b0 (linha t, coluna g), b1 (t+4, g); c como no m16n8k16. Uma faixa de 16 colunas: ar[0..3] e br[0..1] para as
// colunas 0..7, ar[4..7] e br[2..3] para 8..15. v[r][j] é a coluna line_column<TF32>(t,j) da linha g (r = 0) ou g+8.
__device__ __forceinline__ void fragment_line_tf32(const float (&v)[2][4],unsigned (&ar)[8]) {
    #pragma unroll
    for(int half=0;half<2;++half) {
        ar[4*half+0]=tf32_bits(v[0][2*half]);ar[4*half+1]=tf32_bits(v[1][2*half]);
        ar[4*half+2]=tf32_bits(v[0][2*half+1]);ar[4*half+3]=tf32_bits(v[1][2*half+1]);
    }
}
template<class B> __device__ __forceinline__ void fragment_b_tf32(B b,unsigned (&br)[4]) {
    const int lane=threadIdx.x&31,g=lane>>2,t=lane&3;
    #pragma unroll
    for(int half=0;half<2;++half){br[2*half]=tf32_bits(b(8*half+t,g));br[2*half+1]=tf32_bits(b(8*half+t+4,g));}
}
__device__ __forceinline__ void mma_tf32(const unsigned (&ar)[8],const unsigned (&br)[4],float (&d)[4]) {
#if __CUDA_ARCH__ >= 800
    #pragma unroll
    for(int half=0;half<2;++half)
        asm volatile("mma.sync.aligned.m16n8k8.row.col.f32.tf32.tf32.f32 {%0,%1,%2,%3}, {%4,%5,%6,%7}, {%8,%9}, {%0,%1,%2,%3};"
            : "+f"(d[0]),"+f"(d[1]),"+f"(d[2]),"+f"(d[3])
            : "r"(ar[4*half]),"r"(ar[4*half+1]),"r"(ar[4*half+2]),"r"(ar[4*half+3]),"r"(br[2*half]),"r"(br[2*half+1]));
#else
    __trap();
#endif
}
// 3×TF32 (Ootomo e Yokota, 2022; o "3xTF32" do CUTLASS): x = grande + pequeno, com grande = tf32(x) e
// pequeno = tf32(x − grande) (x − grande é exato em FP32). O produto usa grande·grande + grande·pequeno + pequeno·grande,
// sem o pequeno·pequeno; os termos pequenos somam primeiro, cada termo numa MMA com acumulador zerado e a soma em FP32.
__device__ __forceinline__ void tf32_split(float x,float& big,float& small) {
    big=__uint_as_float(tf32_bits(x));
    small=__uint_as_float(tf32_bits(__fsub_rn(x,big)));
}
// Pesos exatos em TF32 (HotSpot3D: −2, 0 e 1): o termo grande·pequeno é zero; ficam duas MMAs por faixa.
__device__ __forceinline__ void mma_tf32x3_exact_weights(const unsigned (&big)[8],const unsigned (&small)[8],
                                                       const unsigned (&br)[4],float (&d)[4]) {
    float s[4]={},b[4]={};
    mma_tf32(small,br,s);mma_tf32(big,br,b);
    #pragma unroll
    for(int q=0;q<4;++q)d[q]+=__fadd_rn(b[q],s[q]);
}
__device__ __forceinline__ void mma_tf32x3(const unsigned (&a_big)[8],const unsigned (&a_small)[8],
                                         const unsigned (&b_big)[4],const unsigned (&b_small)[4],float (&d)[4]) {
    float s[4]={},b[4]={};
    mma_tf32(a_small,b_big,s);mma_tf32(a_big,b_small,s);mma_tf32(a_big,b_big,b);
    #pragma unroll
    for(int q=0;q<4;++q)d[q]+=__fadd_rn(b[q],s[q]);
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
    if constexpr(K==Kind::F16H) {
#if __CUDA_ARCH__ >= 800
        // [Etapa 3] Acumuladores em FP16: d entra e sai convertido, cada par num registrador (c0 = d0,d1; c1 = d2,d3).
        unsigned c0=__half_as_ushort(__float2half_rn(d[0]))|(unsigned(__half_as_ushort(__float2half_rn(d[1])))<<16);
        unsigned c1=__half_as_ushort(__float2half_rn(d[2]))|(unsigned(__half_as_ushort(__float2half_rn(d[3])))<<16);
        asm volatile("mma.sync.aligned.m16n8k16.row.col.f16.f16.f16.f16 {%0,%1}, {%2,%3,%4,%5}, {%6,%7}, {%0,%1};"
            : "+r"(c0),"+r"(c1)
            : "r"(ar[0]),"r"(ar[1]),"r"(ar[2]),"r"(ar[3]),"r"(br[0]),"r"(br[1]));
        d[0]=__half2float(__ushort_as_half(static_cast<unsigned short>(c0&0xFFFFu)));d[1]=__half2float(__ushort_as_half(static_cast<unsigned short>(c0>>16)));
        d[2]=__half2float(__ushort_as_half(static_cast<unsigned short>(c1&0xFFFFu)));d[3]=__half2float(__ushort_as_half(static_cast<unsigned short>(c1>>16)));
#else
        __trap();
#endif
    } else if constexpr(!is_fp8<K>) {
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
// BF16×3 e BF16×6 (Henry, Tang e Heinecke, ARITH 2019): só os produtos entre componentes i e j com i + j ≤ MaxSum,
// 3 produtos com MaxSum = 1 e 6 com MaxSum = 2, na mesma ordem e com a mesma soma compensada de mma_bf16x9_fragments
// (que segue intocada, com os nove produtos, MaxSum = 4).
template<int MaxSum> __device__ __forceinline__ void mma_bf16xn_fragments(const unsigned (&ar)[3][4],const unsigned (&br)[3][2],float (&d)[4]) {
    static_assert(MaxSum==1 || MaxSum==2,"BF16x3 (MaxSum 1) ou BF16x6 (MaxSum 2); o x9 é mma_bf16x9_fragments");
    float hi[4]={},lo[4]={};
    #pragma unroll
    for(int sum=MaxSum;sum>=0;--sum)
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
