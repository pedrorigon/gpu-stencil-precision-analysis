#pragma once
#include "tensor_mma.cuh"
#include <cstdint>
namespace stencil::integer_tensor {
struct U128 {unsigned long long lo,hi;};
__host__ __device__ constexpr U128 mul_small(U128 a,unsigned b) {
    // 32-bit limbs make this available in both constexpr host setup and CUDA.
    const auto l=(a.lo&0xffffffffULL)*b,h=(a.lo>>32)*b+(l>>32);
    return {(h<<32)|(l&0xffffffffULL),a.hi*b+(h>>32)};
}
__device__ __forceinline__ U128 add(U128 a,U128 b){const auto l=a.lo+b.lo;return {l,a.hi+b.hi+(l<a.lo)};}
__device__ __forceinline__ U128 sub(U128 a,U128 b){return {a.lo-b.lo,a.hi-b.hi-(a.lo<b.lo)};}
__device__ __forceinline__ bool greater(U128 a,U128 b){return a.hi>b.hi||(a.hi==b.hi&&a.lo>b.lo);}
__host__ __device__ constexpr unsigned prime(int i) {
    return i==0?127:i==1?113:i==2?109:i==3?107:i==4?103:i==5?101:i==6?97:i==7?89:i==8?83:i==9?79:i==10?73:71;
}
__host__ __device__ constexpr U128 prefix(int count){U128 p{1,0};for(int i=0;i<count;++i)p=mul_small(p,prime(i));return p;}
__host__ __device__ constexpr unsigned mod(U128 a,unsigned p) {
    unsigned r=unsigned(a.hi%p);
    r=unsigned((std::uint64_t(r)*4294967296ULL+(a.lo>>32))%p);
    return unsigned((std::uint64_t(r)*4294967296ULL+(a.lo&0xffffffffULL))%p);
}
__host__ __device__ constexpr unsigned inverse(unsigned a,unsigned p){for(unsigned i=1;i<p;++i)if((a*i)%p==1)return i;return 0;}
__host__ __device__ constexpr unsigned crt_inverse(int i){return inverse(mod(prefix(i),prime(i)),prime(i));}
__device__ __forceinline__ int balanced(long long x,int p){int r=int(x%p);if(r<0)r+=p;return r>p/2?r-p:r;}
__device__ __forceinline__ double to_double(U128 x) {
    if(!x.hi)return __ull2double_rn(x.lo);
    const int top=127-__clzll(x.hi),shift=top-52;
    unsigned long long sig=(x.hi<<(64-shift))|(x.lo>>shift),rem=x.lo&((1ULL<<shift)-1),half=1ULL<<(shift-1);
    if(rem>half||(rem==half&&(sig&1)))++sig;
    return ldexp(__ull2double_rn(sig),shift);
}
// Convert the IEEE binary64 significand directly to the normalized Q56
// integer. No FP64 multiply, divide, subtraction, or conversion is used here.
__device__ __forceinline__ long long quantize56(double value,int exponent) {
    const unsigned long long bits=__double_as_longlong(value),mag=bits&0x7fffffffffffffffULL;
    const int eb=int(mag>>52);if(eb==2047)__trap();
    const unsigned long long m=(mag&0xfffffffffffffULL)|(eb?1ULL<<52:0);
    const int shift=exponent+1023-4-(eb?eb:1);
    unsigned long long q;
    if(shift<=0)q=m<<(-shift);
    else if(shift>=64)q=0;
    else {q=m>>shift;const auto r=m&((1ULL<<shift)-1),half=1ULL<<(shift-1);q+=(r>half||(r==half&&(q&1)));}
    return bits>>63?-static_cast<long long>(q):static_cast<long long>(q);
}
__device__ __forceinline__ long long round_shift(long long x,int shift) {
    if(!shift)return x;const bool neg=x<0;const auto m=neg?static_cast<unsigned long long>(-x):static_cast<unsigned long long>(x);
    auto q=m>>shift;const auto r=m&((1ULL<<shift)-1),half=1ULL<<(shift-1);q+=(r>half||(r==half&&(q&1)));
    return neg?-static_cast<long long>(q):static_cast<long long>(q);
}
__device__ __forceinline__ U128 shifted(unsigned value,int shift){return {static_cast<unsigned long long>(value)<<shift,shift?static_cast<unsigned long long>(value)>>(64-shift):0};}
__device__ __forceinline__ double reconstruct(U128 x,int exponent,int divisor) {
    const bool neg=x.hi>>63;const double v=to_double(neg?sub({0,0},x):x);
    return ldexp(neg?-v:v,exponent-56)/double(divisor);
}
template<class A,class W> __device__ void expansion(A a,W w,const int e0,const int e1,int divisor,double (&out)[4],bool dp4a=false) {
    // Eight balanced radix-128 slices = 56 significant places after normalization.
    // INT8 products/INT32 partial sums are exact. FP64 reconstruction/epilogue are explicit.
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3;
    long long rem[16];int digits[16];U128 exact[4]={{},{},{},{}};
    #pragma unroll
    for(int n=0;n<16;++n){const int r=n/4,k=4*t+(r>=2?16:0)+(n&3);rem[n]=quantize56(a(g+((r&1)?8:0),k),r&1?e1:e0);}
    #pragma unroll 1
    for(int slice=0;slice<8;++slice) {
        #pragma unroll
        for(int n=0;n<16;++n){const int shift=49-7*slice;digits[n]=int(round_shift(rem[n],shift));if(digits[n]<-127||digits[n]>127)__trap();rem[n]-=static_cast<long long>(digits[n])*(1LL<<shift);}
        int part[2][4]={{},{}};
        #pragma unroll
        for(int component=0;component<2;++component) {
            if(divisor==1&&component==0)continue;
            const auto coeff=[&](int k,int col){const int v=w(k,col),hi=v/128;return component? v-hi*128:hi;};
            if(!dp4a)stencil::tensor::mma_int8([&](int row,int k){
                const int r=(row>=8?1:0)+(k>=16?2:0),j=(k&15)-4*t;
                return j>=0&&j<4?digits[r*4+j]:0;
            },coeff,part[component]);
            else {
                unsigned packed[4]={};
                #pragma unroll
                for(int r=0;r<4;++r)for(int j=0;j<4;++j)packed[r]|=(unsigned(digits[r*4+j])&255u)<<(8*j);
                #pragma unroll
                for(int i=0;i<4;++i)for(int chunk=0;chunk<8;++chunk) {
                    const unsigned av=__shfl_sync(0xffffffff,packed[(i>=2?1:0)+(chunk>=4?2:0)],g*4+(chunk&3));
                    unsigned bv=0;
                    #pragma unroll
                    for(int j=0;j<4;++j)bv|=(unsigned(coeff(4*chunk+j,2*t+(i&1)))&255u)<<(8*j);
                    part[component][i]=__dp4a(int(av),int(bv),part[component][i]);
                }
            }
        }
        #pragma unroll
        for(int i=0;i<4;++i) {
            const int z=part[0][i]*128+part[1][i];
            const auto term=shifted(unsigned(z<0?-z:z),49-7*slice);exact[i]=z<0?sub(exact[i],term):add(exact[i],term);
        }
    }
    #pragma unroll
    for(int i=0;i<4;++i)out[i]=reconstruct(exact[i],i>=2?e1:e0,divisor);
}
template<int Primes=11,class A,class W> __device__ void crt(A a,W w,const int e0,const int e1,int divisor,double (&out)[4]) {
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3;
    U128 x[4]={{},{},{},{}};
    #pragma unroll
    for(int j=0;j<Primes;++j) {
        const unsigned p=prime(j);int acc[4]={};
        stencil::tensor::mma_int8([&](int row,int k){
            const long long q=quantize56(a(row,k),row>=8?e1:e0);
            return balanced(q,p);
        },[&](int k,int col){return balanced(w(k,col),p);},acc);
        #pragma unroll
        for(int i=0;i<4;++i) {
            int residue=acc[i]%int(p);if(residue<0)residue+=p;
            const unsigned delta=(unsigned(residue)+p-mod(x[i],p))%p;
            const unsigned digit=(delta*crt_inverse(j))%p;
            x[i]=add(x[i],mul_small(prefix(j),digit));
        }
    }
    constexpr U128 P=prefix(Primes),half{(P.lo>>1)|(P.hi<<63),P.hi>>1};
    #pragma unroll
    for(int i=0;i<4;++i){const bool neg=greater(x[i],half);const double value=to_double(neg?sub(P,x[i]):x[i]);out[i]=ldexp(neg?-value:value,(i>=2?e1:e0)-56)/double(divisor);}
}
} // namespace stencil::integer_tensor
