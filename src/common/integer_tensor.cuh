#pragma once
#include "tensor_mma.cuh"
#include "integer_rounding.hpp"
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
// expansion() and crt() take element callbacks and rebuild every operand for every MMA: they are the reference form,
// kept for tests/numerical/integer_tensor_check.cu. The kernels use the lane-local form further below (expansion_line,
// crt_line), which the same test compares with these bit for bit.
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
// ---- Lane-local form -------------------------------------------------------------------------------------------
// The functions above take element callbacks and rebuild every operand for every MMA. A stencil line has at most
// 16 points, so only reduction columns 0..15 of the m16n8k32 shape can be nonzero: lane t of a group holds columns
// 4t..4t+3 of rows g and g+8, and the upper half of the A fragment is zero (its products vanish whatever the weights
// are). The *_line functions below take those eight values, quantized once, and weights prepared once per sweep.
// The integer products and sums are exact, so any digit or residue representation of the same Q56 integers gives
// the same exact integer and therefore the same reconstructed FP64 bits as expansion() and crt().

// ---- FP64 epilogue with integer arithmetic ---------------------------------------------------------------------
// reconstruct() returns ldexp(±to_double(m), e - 56) / divisor: the 128-bit magnitude rounded to 53 significant bits
// (nearest even), an exact power-of-two scaling and the quotient rounded to nearest even. On GPUs whose FP64 rate is
// 1/64 of FP32 that FP64 division and conversion dominate the integer strategies. quotient_rn reproduces the same
// two roundings with integer arithmetic (an IEEE quotient is the exact rational rounded to nearest even) whenever
// every intermediate is a normal double, and falls back to the FP64 expression otherwise, so the bits are the same.
// tests/numerical/integer_tensor_check.cu compares the two over dense inputs.
// Out of line: it is the rare path (and the test reference), and inlining it at every call would bloat the kernels.
__device__ __noinline__ double reference_quotient(U128 m,bool neg,int exponent,int divisor) {
    const double v=to_double(m);
    return ldexp(neg?-v:v,exponent-56)/double(divisor);
}
__device__ __forceinline__ int top_bit(unsigned long long v){return 63-__clzll(v);}
template<int Divisor> __device__ __forceinline__ double quotient_rn(U128 m,bool neg,int exponent) {
    if(!m.hi&&!m.lo)return neg?-0.0:0.0;  // to_double(0) = +0, scaled and divided: a zero with the sign
    // (1) to_double: 53 significant bits, nearest even; the double is sig·2^e2.
    unsigned long long sig;int e2;
    if(!m.hi&&m.lo<(1ULL<<53)){sig=m.lo;e2=0;}
    else {
        const int s=m.hi?top_bit(m.hi)+12:top_bit(m.lo)-52;  // 64 + top - 52 for a nonzero high word
        if(s>63)return reference_quotient(m,neg,exponent,Divisor);
        sig=m.hi?(m.hi<<(64-s))|(m.lo>>s):m.lo>>s;
        const unsigned long long rem=m.lo&((1ULL<<s)-1),half=1ULL<<(s-1);
        sig+=(rem>half||(rem==half&&(sig&1)));
        e2=s;
    }
    // value = sig·2^E with 2^52 <= sig <= 2^53; the scaled double (ldexp) must be normal, or it would round again
    int E=e2+exponent-56;
    if(sig<(1ULL<<52)){const int z=52-top_bit(sig);sig<<=z;E-=z;}
    if(E<-1000||E>900)return reference_quotient(m,neg,exponent,Divisor);
    unsigned long long mant;int p2;  // the result is mant·2^p2 with 2^52 <= mant < 2^53
    if constexpr(Divisor==1) {
        mant=sig;p2=E;
        if(mant==(1ULL<<53)){mant>>=1;++p2;}
    } else {
        // (2) floor(sig·2^64 / Divisor) and its remainder, by long division in 16-bit digits: each step divides a
        // 32-bit number by the constant, which the compiler turns into multiplications (a 64-bit division would
        // call the generic routine, which itself uses the FP64 unit).
        static_assert(Divisor<(1<<16),"16-bit long division needs a divisor below 2^16");
        unsigned long long qh=0,ql=0;unsigned r=0;
        #pragma unroll
        for(int digit=7;digit>=0;--digit) {  // the dividend sig·2^64 has 8 digits of 16 bits; the 4 low ones are 0
            const unsigned cur=(r<<16)|(digit>=4?unsigned(sig>>(16*(digit-4)))&0xffffu:0u);
            const unsigned q=cur/unsigned(Divisor);r=cur-q*unsigned(Divisor);
            if(digit>=4)qh=(qh<<16)|q;else ql=(ql<<16)|q;
        }
        const bool remainder=r!=0;  // qh >= 2^52 / Divisor > 0
        const int shift=top_bit(qh)+12;  // 64 + top - 52: keeps 53 bits
        unsigned long long below;bool round;
        if(shift<64) {
            mant=(qh<<(64-shift))|(ql>>shift);
            round=(ql>>(shift-1))&1;below=ql&((1ULL<<(shift-1))-1);
        } else {
            mant=qh>>(shift-64);
            round=shift==64?(ql>>63)&1:(qh>>(shift-65))&1;
            below=shift==64?ql&~(1ULL<<63):(ql|(qh&((1ULL<<(shift-65))-1)));
        }
        if(round&&(below||remainder||(mant&1)))++mant;
        p2=E+shift-64;
        if(mant==(1ULL<<53)){mant>>=1;++p2;}
    }
    const int field=p2+52+1023;
    if(field<1||field>2046)return reference_quotient(m,neg,exponent,Divisor);
    return __longlong_as_double(static_cast<long long>((neg?1ULL<<63:0ULL)|(static_cast<unsigned long long>(field)<<52)|(mant&((1ULL<<52)-1))));
}
// The divisor is a compile-time constant at every use (1, 840 or 5040).
template<int Divisor> __device__ __forceinline__ double scaled_quotient(U128 m,bool neg,int exponent) {
    return quotient_rn<Divisor>(m,neg,exponent);
}
// Version 5 of the integer kernel (DEC-048): quantize56() and scaled_quotient() through integer_rounding.hpp, with the
// functions above where its paths do not apply (out of line: in the kernels, those paths cover every input).
__device__ __noinline__ long long quantize56_reference(double value,int exponent){return quantize56(value,exponent);}
__device__ __forceinline__ long long quantize56_fast(double value,int exponent) {
    std::int64_t q;
    if(try_quantize56(static_cast<std::uint64_t>(__double_as_longlong(value)),exponent,q))return q;
    return quantize56_reference(value,exponent);
}
template<int Divisor> __device__ __forceinline__ double scaled_quotient_fast(U128 m,bool neg,int exponent) {
    if(!m.hi&&!m.lo)return neg?-0.0:0.0;
    double out;
    if(try_scaled_quotient<Divisor>(m.hi,m.lo,neg,exponent,out))return out;
    return reference_quotient(m,neg,exponent,Divisor);
}

// Common exponent of a line from the largest IEEE exponent field among its values (the same as the exponent field
// of its largest magnitude). Balanced signed radix-128 requires |normalized| < 1/2: using +1 would permit a
// leading +128, which wraps to -128 in an INT8 MMA.
__device__ __forceinline__ int exponent_field(double v){return int((static_cast<unsigned long long>(__double_as_longlong(v))>>52)&0x7ff);}
__device__ __forceinline__ int line_exponent(int largest_field){return max(1,largest_field)-1021;}

// high·2^28 + low as a 128-bit two's-complement integer.
__device__ __forceinline__ U128 combine28(long long high,long long low) {
    const U128 h{static_cast<unsigned long long>(high)<<28,static_cast<unsigned long long>(high>>36)};
    const U128 l{static_cast<unsigned long long>(low),low<0?~0ULL:0ULL};
    return add(h,l);
}
struct ExpansionWeights {
    unsigned fragment[2];   // MMA: B fragment (rows 4t..4t+3, column g) of the two radix-128 weight components
    unsigned dot[2][2][4];  // dp4a: [component][output column 2t or 2t+1][chunk of four reduction columns]
};
template<bool DP4A,class W> __device__ __forceinline__ void expansion_weights(W w,int divisor,ExpansionWeights& out) {
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3;
    #pragma unroll
    for(int component=0;component<2;++component) {
        if(divisor==1&&component==0)continue;  // weights below 128 in magnitude: the high component is zero
        const auto coeff=[&](int k,int col){const int v=w(k,col),hi=v/128;return component?v-hi*128:hi;};
        if constexpr(!DP4A) {
            unsigned b=0;
            #pragma unroll
            for(int j=0;j<4;++j)b|=(unsigned(coeff(4*t+j,g))&255u)<<(8*j);
            out.fragment[component]=b;
        } else {
            #pragma unroll
            for(int c=0;c<2;++c)
            #pragma unroll
            for(int chunk=0;chunk<4;++chunk) {
                unsigned b=0;
                #pragma unroll
                for(int j=0;j<4;++j)b|=(unsigned(coeff(4*chunk+j,2*t+c))&255u)<<(8*j);
                out.dot[component][c][chunk]=b;
            }
        }
    }
}
// Four balanced radix-128 digits of rem[][] (most significant first, |rem| <= 2^27), their exact products with the
// weights, and the Horner sum of the four slices in acc.
template<bool DP4A,int Divisor> __device__ __forceinline__ void expansion_half(int (&rem)[2][4],const ExpansionWeights& w,long long (&acc)[4]) {
    const int lane=threadIdx.x&31,g=lane/4;
    #pragma unroll 1
    for(int shift=21;shift>=0;shift-=7) {
        unsigned packed[2]={0,0};
        #pragma unroll
        for(int r=0;r<2;++r)
        #pragma unroll
        for(int j=0;j<4;++j) {
            const int digit=shift?(rem[r][j]+(1<<(shift-1)))>>shift:rem[r][j];
            if(digit<-127||digit>127)__trap();
            rem[r][j]-=digit*(1<<shift);
            packed[r]|=(unsigned(digit)&255u)<<(8*j);
        }
        int part[2][4]={{},{}};
        if constexpr(!DP4A) {
            const unsigned ar[4]={packed[0],packed[1],0,0};
            #pragma unroll
            for(int component=0;component<2;++component) {
                if(Divisor==1&&component==0)continue;
                const unsigned br[2]={w.fragment[component],0};
                stencil::tensor::mma_int8_fragments(ar,br,part[component]);
            }
        } else {
            #pragma unroll
            for(int chunk=0;chunk<4;++chunk) {
                const int a0=int(__shfl_sync(0xffffffff,packed[0],g*4+chunk)),a1=int(__shfl_sync(0xffffffff,packed[1],g*4+chunk));
                #pragma unroll
                for(int component=0;component<2;++component) {
                    if(Divisor==1&&component==0)continue;
                    #pragma unroll
                    for(int i=0;i<4;++i)part[component][i]=__dp4a(i>=2?a1:a0,int(w.dot[component][i&1][chunk]),part[component][i]);
                }
            }
        }
        #pragma unroll
        for(int i=0;i<4;++i)acc[i]=acc[i]*128+(part[0][i]*128+part[1][i]);
    }
}
// The Q56 integer and the reconstructed quotient of expansion_line: those of version 1, or (Fast, version 5 of the
// integer kernel) the same bits from integer_rounding.hpp.
template<bool Fast> __device__ __forceinline__ long long line_quantize56(double value,int exponent) {
    if constexpr(Fast)return quantize56_fast(value,exponent);
    else return quantize56(value,exponent);
}
template<bool Fast,int Divisor> __device__ __forceinline__ double line_quotient(U128 m,bool neg,int exponent) {
    if constexpr(Fast)return scaled_quotient_fast<Divisor>(m,neg,exponent);
    else return scaled_quotient<Divisor>(m,neg,exponent);
}
// v[0][j], v[1][j]: column 4t+j of rows g and g+8. Eight balanced radix-128 slices = 56 significant places after
// normalization; INT8 products and INT32 partial sums are exact. FP64 reconstruction/epilogue are explicit.
template<bool DP4A,int Divisor,bool Fast=false> __device__ __forceinline__ void expansion_line(const double (&v)[2][4],
                                                                     const ExpansionWeights& w,int e0,int e1,double (&out)[4]) {
    // q = high·2^28 + low with |low| <= 2^27, so that the leading digit of each half fits in a signed byte.
    int low[2][4],high[2][4];
    #pragma unroll
    for(int r=0;r<2;++r)
    #pragma unroll
    for(int j=0;j<4;++j) {
        const long long q=line_quantize56<Fast>(v[r][j],r?e1:e0);
        const int l=int(q&0xfffffff),carry=l>>27;
        low[r][j]=l-(carry<<28);
        const long long h=(q>>28)+carry;
        if(h<-(1LL<<27)||h>(1LL<<27))__trap();  // |q| < 2^55 is the domain of the eight slices
        high[r][j]=int(h);
    }
    long long upper[4]={},lower[4]={};
    expansion_half<DP4A,Divisor>(high,w,upper);
    expansion_half<DP4A,Divisor>(low,w,lower);
    #pragma unroll
    for(int i=0;i<4;++i) {
        const U128 x=combine28(upper[i],lower[i]);
        const bool neg=x.hi>>63;
        out[i]=line_quotient<Fast,Divisor>(neg?sub({0,0},x):x,neg,i>=2?e1:e0);  // = reconstruct(x, e, Divisor)
    }
}
template<int Primes> struct CrtWeights {unsigned fragment[Primes];};
template<int Primes,class W> __device__ __forceinline__ void crt_weights(W w,CrtWeights<Primes>& out) {
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3;
    #pragma unroll
    for(int n=0;n<Primes;++n) {
        unsigned b=0;
        #pragma unroll
        for(int j=0;j<4;++j)b|=(unsigned(balanced(w(4*t+j,g),prime(n)))&255u)<<(8*j);
        out.fragment[n]=b;
    }
}
// Constants of the Garner reconstruction, evaluated by the compiler: inverse[n] = prefix(n)^-1 mod prime(n) and
// residue[m][n] = prefix(m) mod prime(n) for m < n.
template<int Primes> struct CrtTable {
    unsigned inverse[Primes]{},residue[Primes][Primes]{};
    U128 product[Primes+1]{};
    constexpr CrtTable() {
        for(int n=0;n<=Primes;++n)product[n]=prefix(n);
        for(int n=0;n<Primes;++n) {
            inverse[n]=crt_inverse(n);
            for(int m=0;m<n;++m)residue[m][n]=mod(product[m],prime(n));
        }
    }
};
// v[0][j], v[1][j]: column 4t+j of rows g and g+8. One INT8 MMA per prime on the balanced residues of the Q56
// integers; the exact integer result comes from the Chinese remainder theorem (Garner, mixed radix).
template<int Primes,int Divisor> __device__ __forceinline__ void crt_line(const double (&v)[2][4],const CrtWeights<Primes>& w,
                                                                       int e0,int e1,double (&out)[4]) {
    static constexpr CrtTable<Primes> table{};
    // q = a2·2^40 + a1·2^20 + a0 with 0 <= a0,a1 < 2^20: a residue is then one 32-bit reduction.
    int a0[2][4],a1[2][4],a2[2][4];
    #pragma unroll
    for(int r=0;r<2;++r)
    #pragma unroll
    for(int j=0;j<4;++j) {
        const long long q=quantize56(v[r][j],r?e1:e0);
        a0[r][j]=int(q&0xfffff);a1[r][j]=int((q>>20)&0xfffff);
        const long long top=q>>40;
        if(top<-32768||top>32767)__trap();  // |q| < 2^55: the range the prime product covers
        a2[r][j]=int(top);
    }
    // Mixed-radix digits of each output, one byte each: x = sum of digit[m]·prefix(m).
    unsigned long long digits_low[4]={},digits_high[4]={};
    const auto digit_of=[&](int i,int m){return unsigned((m<8?digits_low[i]>>(8*m):digits_high[i]>>(8*(m-8)))&127u);};
    #pragma unroll
    for(int n=0;n<Primes;++n) {
        const unsigned p=prime(n),c1=(1u<<20)%p,c2=unsigned((1ULL<<40)%p);
        unsigned ar[4]={0,0,0,0};
        #pragma unroll
        for(int r=0;r<2;++r)
        #pragma unroll
        for(int j=0;j<4;++j) {
            // Adding p·2^16 > 2^15·c2 keeps the sum nonnegative without changing its residue.
            const unsigned s=unsigned(a2[r][j]*int(c2)+int(p<<16))+unsigned(a1[r][j])*c1+unsigned(a0[r][j]);
            int residue=int(s%p);if(residue>int(p/2))residue-=int(p);
            ar[r]|=(unsigned(residue)&255u)<<(8*j);
        }
        int acc[4]={};
        const unsigned br[2]={w.fragment[n],0};
        stencil::tensor::mma_int8_fragments(ar,br,acc);
        #pragma unroll
        for(int i=0;i<4;++i) {
            int residue=acc[i]%int(p);if(residue<0)residue+=int(p);
            unsigned known=0;  // x mod p from the digits found so far
            #pragma unroll
            for(int m=0;m<n;++m)known+=digit_of(i,m)*table.residue[m][n];
            const unsigned delta=(unsigned(residue)+p-known%p)%p;
            const unsigned long long digit=(delta*table.inverse[n])%p;
            if(n<8)digits_low[i]|=digit<<(8*n);else digits_high[i]|=digit<<(8*(n-8));
        }
    }
    constexpr U128 P=prefix(Primes),half{(P.lo>>1)|(P.hi<<63),P.hi>>1};
    #pragma unroll
    for(int i=0;i<4;++i) {
        U128 x{};
        #pragma unroll
        for(int m=0;m<Primes;++m)x=add(x,mul_small(table.product[m],digit_of(i,m)));
        const bool neg=greater(x,half);
        out[i]=scaled_quotient<Divisor>(neg?sub(P,x):x,neg,i>=2?e1:e0);
    }
}
} // namespace stencil::integer_tensor
