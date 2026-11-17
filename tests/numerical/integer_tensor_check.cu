#include "integer_tensor.cuh"
#include <cstdio>
#include <cmath>
#include <cstring>
__host__ __device__ double value(int r,int k){return ldexp(double((r*13+k*7)%251-125),(r%5)-8)+ldexp(double(k%3-1),-30);}
__host__ __device__ int coeff(int k,int c){const int j=k-c-4,a=j<0?-j:j;return c>=4?0:a==0?-14350:a==1?8064:a==2?-1008:a==3?128:a==4?-9:0;}
__global__ void run(double* out,int mode) {
    const int g=(threadIdx.x&31)/4,t=threadIdx.x&3;double d[4]={};
    auto a=[](int r,int k){return k<12?value(r,k):0.0;};auto w=[](int k,int c){return coeff(k,c);};
    if(mode==1)stencil::integer_tensor::crt(a,w,g%5+1,(g+8)%5+1,5040,d);
    else if(mode<3)stencil::integer_tensor::expansion(a,w,g%5+1,(g+8)%5+1,5040,d,mode==2);
    else {
        // Lane-local form used by the kernels (modes 3, 4, 5 = modes 0, 1, 2): same exact integers, same bits.
        double v[2][4];for(int r=0;r<2;++r)for(int j=0;j<4;++j)v[r][j]=a(g+8*r,4*t+j);
        // Modes 6 and 7: modes 3 and 5 with the quantization and quotient of version 5 (integer_rounding.hpp, DEC-048).
        if(mode==4){stencil::integer_tensor::CrtWeights<11> cw;stencil::integer_tensor::crt_weights<11>(w,cw);stencil::integer_tensor::crt_line<11,5040>(v,cw,g%5+1,(g+8)%5+1,d);}
        else if(mode==3){stencil::integer_tensor::ExpansionWeights ew;stencil::integer_tensor::expansion_weights<false>(w,5040,ew);stencil::integer_tensor::expansion_line<false,5040>(v,ew,g%5+1,(g+8)%5+1,d);}
        else if(mode==6){stencil::integer_tensor::ExpansionWeights ew;stencil::integer_tensor::expansion_weights<false>(w,5040,ew);stencil::integer_tensor::expansion_line<false,5040,true>(v,ew,g%5+1,(g+8)%5+1,d);}
        else if(mode==7){stencil::integer_tensor::ExpansionWeights ew;stencil::integer_tensor::expansion_weights<true>(w,5040,ew);stencil::integer_tensor::expansion_line<true,5040,true>(v,ew,g%5+1,(g+8)%5+1,d);}
        else {stencil::integer_tensor::ExpansionWeights ew;stencil::integer_tensor::expansion_weights<true>(w,5040,ew);stencil::integer_tensor::expansion_line<true,5040>(v,ew,g%5+1,(g+8)%5+1,d);}
    }
    for(int i=0;i<4;++i)out[(g+(i>=2?8:0))*8+2*t+(i&1)]=d[i];
}
__global__ void convert(double* out) {
    const unsigned i=threadIdx.x;
    const stencil::integer_tensor::U128 v{0xfedcba9876543210ULL+173*i,(i%1023)+1};
    out[i]=stencil::integer_tensor::to_double(v);
}
__global__ void quant(long long* out,long long* fast,const double* in,const int* exponents,int n) {
    const int i=threadIdx.x+blockIdx.x*blockDim.x;
    if(i<n){out[i]=stencil::integer_tensor::quantize56(in[i],exponents[i]);fast[i]=stencil::integer_tensor::quantize56_fast(in[i],exponents[i]);}
}
// scaled_quotient (integer arithmetic) against the FP64 expression it replaces, bit for bit: magnitudes of 0 to 120
// bits with ties and boundary patterns, both signs, exponents across and beyond the normal range, divisors 1, 840, 5040.
__device__ unsigned long long mix(unsigned long long z){z+=0x9e3779b97f4a7c15ULL;z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;z=(z^(z>>27))*0x94d049bb133111ebULL;return z^(z>>31);}
__global__ void quotient(unsigned long long* bad,unsigned long long* first,int n) {
    const unsigned long long id=blockIdx.x*blockDim.x+threadIdx.x;if(id>=static_cast<unsigned long long>(n))return;
    const unsigned long long a=mix(id),b=mix(id^0x5555),c=mix(id^0xaaaa);
    const int bits=int(a%121);  // magnitude length
    stencil::integer_tensor::U128 m{b,c};
    if(bits<64){m.hi=0;m.lo=bits?m.lo&(~0ULL>>(64-bits)):0;}else if(bits<128){m.hi&=(bits==64?0:~0ULL>>(128-bits));}
    if((a>>8)%5==0)m.lo=(m.lo&~0xffffULL)|0x8000ULL;           // rounding ties at many positions
    if((a>>12)%7==0){m.lo|=(1ULL<<53)-1;}                        // carries through 53 bits
    const int exponent=int((a>>20)%2400)-1200;
    const int divisors[3]={1,840,5040},divisor=divisors[(a>>40)%3];
    const bool neg=(a>>50)&1;
    namespace I=stencil::integer_tensor;
    const double x=divisor==1?I::scaled_quotient<1>(m,neg,exponent):divisor==840?I::scaled_quotient<840>(m,neg,exponent)
                                                                                :I::scaled_quotient<5040>(m,neg,exponent),
                 y=I::reference_quotient(m,neg,exponent,divisor);
    // Version 5 (DEC-048): scaled_quotient_fast for the two divisors of the kernels; with divisor 1, the same x.
    const double z=divisor==840?I::scaled_quotient_fast<840>(m,neg,exponent):divisor==5040?I::scaled_quotient_fast<5040>(m,neg,exponent):x;
    const auto same=[](double a,double b){return __double_as_longlong(a)==__double_as_longlong(b)||(isnan(a)&&isnan(b));};
    if(!same(x,y)||!same(z,y)){atomicAdd(bad,1ULL);atomicMin(first,id);}
}
// quantize56_fast (version 5, DEC-048) against quantize56, bit for bit: every exponent field, shifts from -2 (the least
// the kernels produce) to 70, random fractions and the patterns around the rounding position, both signs.
__global__ void quant_dense(unsigned long long* bad) {
    const unsigned long long id=blockIdx.x*blockDim.x+threadIdx.x;if(id>=2047ULL*73*16)return;
    const int eb=int(id/(73*16)),shift=int(id/16%73)-2,rep=int(id%16)/2,sign=int(id&1);
    unsigned long long f=mix(id)&0xfffffffffffffULL;
    if(shift>=1&&shift<=52) {
        const unsigned long long low=(1ULL<<shift)-1,half=1ULL<<(shift-1);
        if(rep==1)f=(f&~low)|half;else if(rep==2)f=(f&~low)|(half-1);else if(rep==3)f=(f&~low)|(half+1);
        else if(rep==4)f=((f&~low)|half|(1ULL<<shift))&0xfffffffffffffULL;
    }
    if(rep==5)f=0xfffffffffffffULL;else if(rep==6)f=0;
    const double value=__longlong_as_double(static_cast<long long>((static_cast<unsigned long long>(sign)<<63)|(static_cast<unsigned long long>(eb)<<52)|f));
    const int exponent=shift-1019+(eb>1?eb:1);
    if(stencil::integer_tensor::quantize56_fast(value,exponent)!=stencil::integer_tensor::quantize56(value,exponent))atomicAdd(bad,1ULL);
}
int main() {
    cudaDeviceProp p{};if(cudaGetDeviceProperties(&p,0)!=cudaSuccess||p.major*10+p.minor<80)return 77;
    double *d,h[1024];if(cudaMalloc(&d,sizeof h)!=cudaSuccess)return 1;
    int errors=0,checks=0;
    double callback[3][128];
    for(int mode=0;mode<8;++mode) {
        run<<<1,32>>>(d,mode);if(cudaMemcpy(h,d,128*sizeof(double),cudaMemcpyDeviceToHost)!=cudaSuccess)return 1;
        const int ref=mode<6?mode-3:mode==6?0:2;  // the callback form computing the same thing
        if(mode<3)memcpy(callback[mode],h,sizeof callback[mode]);
        else {++checks;if(memcmp(callback[ref],h,sizeof callback[ref])){printf("mode%d differs bitwise from mode%d\n",mode,ref);++errors;}}
        for(int r=0;r<16;++r)for(int c=0;c<8;++c){
            long double ref=0;for(int k=0;k<12;++k)ref+=(long double)value(r,k)*coeff(k,c);ref/=5040;
            ++checks;if(fabsl((long double)h[r*8+c]-ref)>2e-15L*(1+fabsl(ref))) {
                if(errors<5)printf("mode%d [%d,%d] %.17g ref %.21Lg\n",mode,r,c,h[r*8+c],ref);++errors;
            }
        }
    }
    convert<<<1,1024>>>(d);if(cudaMemcpy(h,d,sizeof h,cudaMemcpyDeviceToHost)!=cudaSuccess)return 1;
    for(unsigned i=0;i<1024;++i){const unsigned __int128 v=((unsigned __int128)((i%1023)+1)<<64)|(0xfedcba9876543210ULL+173*i);++checks;if(h[i]!=double(v))++errors;}
    // Independently compare bit-based conversion with long-double power-of-two
    // scaling and RN-even, including subnormals and the tiny-value boundary.
    double input[4096];int exponents[4096];long long got[4096],fast[4096];
    for(int i=0;i<4096;++i){
        const int e=(i%2046)-1022;input[i]=ldexp((i&1?-1.:1.)*(1.+double(i%997)/997.),e);
        if(i<128)input[i]=ldexp(double((i%31)+1),-1074)*(i&1?-1:1);
        const int ie=input[i]==0?-1022:ilogb(fabs(input[i]));exponents[i]=ie+2+(i%90);
    }
    double* di;int* de;long long *dq,*dfast;
    if(cudaMalloc(&di,sizeof input)!=cudaSuccess||cudaMalloc(&de,sizeof exponents)!=cudaSuccess||cudaMalloc(&dq,sizeof got)!=cudaSuccess||
       cudaMalloc(&dfast,sizeof fast)!=cudaSuccess)return 1;
    cudaMemcpy(di,input,sizeof input,cudaMemcpyHostToDevice);cudaMemcpy(de,exponents,sizeof exponents,cudaMemcpyHostToDevice);
    quant<<<16,256>>>(dq,dfast,di,de,4096);
    if(cudaMemcpy(got,dq,sizeof got,cudaMemcpyDeviceToHost)!=cudaSuccess||cudaMemcpy(fast,dfast,sizeof fast,cudaMemcpyDeviceToHost)!=cudaSuccess)return 1;
    for(int i=0;i<4096;++i){
        checks+=2;const auto ref=(long long)nearbyintl(ldexpl((long double)input[i],56-exponents[i]));
        if(got[i]!=ref)++errors;if(fast[i]!=got[i])++errors;  // fast: also the subnormals below the domain (fallback)
    }
    cudaFree(di);cudaFree(de);cudaFree(dq);cudaFree(dfast);
    {
        unsigned long long* db,hb=0;const unsigned n=2047u*73u*16u;
        if(cudaMalloc(&db,8)!=cudaSuccess)return 1;
        cudaMemcpy(db,&hb,8,cudaMemcpyHostToDevice);quant_dense<<<(n+255)/256,256>>>(db);
        if(cudaMemcpy(&hb,db,8,cudaMemcpyDeviceToHost)!=cudaSuccess)return 1;
        checks+=int(n);errors+=int(hb);if(hb)printf("quantize56_fast: %llu of %u differ\n",hb,n);
        cudaFree(db);
    }
    {
        const int n=1<<24;unsigned long long *db,*df,hb=0,hf=~0ULL;
        if(cudaMalloc(&db,8)!=cudaSuccess||cudaMalloc(&df,8)!=cudaSuccess)return 1;
        cudaMemcpy(db,&hb,8,cudaMemcpyHostToDevice);cudaMemcpy(df,&hf,8,cudaMemcpyHostToDevice);
        quotient<<<n/256,256>>>(db,df,n);
        if(cudaMemcpy(&hb,db,8,cudaMemcpyDeviceToHost)!=cudaSuccess||cudaMemcpy(&hf,df,8,cudaMemcpyDeviceToHost)!=cudaSuccess)return 1;
        checks+=n;errors+=int(hb);
        if(hb)printf("scaled_quotient: %llu of %d differ (first case %llu)\n",hb,n,hf);
        cudaFree(db);cudaFree(df);
    }
    cudaFree(d);printf("integer_tensor_check: %d checks, %d errors\n",checks,errors);return errors?1:0;
}
