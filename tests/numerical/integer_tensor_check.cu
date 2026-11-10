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
        if(mode==4){stencil::integer_tensor::CrtWeights<11> cw;stencil::integer_tensor::crt_weights<11>(w,cw);stencil::integer_tensor::crt_line<11,5040>(v,cw,g%5+1,(g+8)%5+1,d);}
        else if(mode==3){stencil::integer_tensor::ExpansionWeights ew;stencil::integer_tensor::expansion_weights<false>(w,5040,ew);stencil::integer_tensor::expansion_line<false,5040>(v,ew,g%5+1,(g+8)%5+1,d);}
        else {stencil::integer_tensor::ExpansionWeights ew;stencil::integer_tensor::expansion_weights<true>(w,5040,ew);stencil::integer_tensor::expansion_line<true,5040>(v,ew,g%5+1,(g+8)%5+1,d);}
    }
    for(int i=0;i<4;++i)out[(g+(i>=2?8:0))*8+2*t+(i&1)]=d[i];
}
__global__ void convert(double* out) {
    const unsigned i=threadIdx.x;
    const stencil::integer_tensor::U128 v{0xfedcba9876543210ULL+173*i,(i%1023)+1};
    out[i]=stencil::integer_tensor::to_double(v);
}
__global__ void quant(long long* out,const double* in,const int* exponents,int n) {
    const int i=threadIdx.x+blockIdx.x*blockDim.x;if(i<n)out[i]=stencil::integer_tensor::quantize56(in[i],exponents[i]);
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
    if(__double_as_longlong(x)!=__double_as_longlong(y)&&!(isnan(x)&&isnan(y))){atomicAdd(bad,1ULL);atomicMin(first,id);}
}
int main() {
    cudaDeviceProp p{};if(cudaGetDeviceProperties(&p,0)!=cudaSuccess||p.major*10+p.minor<80)return 77;
    double *d,h[1024];if(cudaMalloc(&d,sizeof h)!=cudaSuccess)return 1;
    int errors=0,checks=0;
    double callback[3][128];
    for(int mode=0;mode<6;++mode) {
        run<<<1,32>>>(d,mode);if(cudaMemcpy(h,d,128*sizeof(double),cudaMemcpyDeviceToHost)!=cudaSuccess)return 1;
        if(mode<3)memcpy(callback[mode],h,sizeof callback[mode]);
        else {++checks;if(memcmp(callback[mode-3],h,sizeof callback[mode-3])){printf("mode%d differs bitwise from mode%d\n",mode,mode-3);++errors;}}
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
    double input[4096];int exponents[4096];long long got[4096];
    for(int i=0;i<4096;++i){
        const int e=(i%2046)-1022;input[i]=ldexp((i&1?-1.:1.)*(1.+double(i%997)/997.),e);
        if(i<128)input[i]=ldexp(double((i%31)+1),-1074)*(i&1?-1:1);
        const int ie=input[i]==0?-1022:ilogb(fabs(input[i]));exponents[i]=ie+2+(i%90);
    }
    double* di;int* de;long long* dq;
    if(cudaMalloc(&di,sizeof input)!=cudaSuccess||cudaMalloc(&de,sizeof exponents)!=cudaSuccess||cudaMalloc(&dq,sizeof got)!=cudaSuccess)return 1;
    cudaMemcpy(di,input,sizeof input,cudaMemcpyHostToDevice);cudaMemcpy(de,exponents,sizeof exponents,cudaMemcpyHostToDevice);
    quant<<<16,256>>>(dq,di,de,4096);if(cudaMemcpy(got,dq,sizeof got,cudaMemcpyDeviceToHost)!=cudaSuccess)return 1;
    for(int i=0;i<4096;++i){++checks;const auto ref=(long long)nearbyintl(ldexpl((long double)input[i],56-exponents[i]));if(got[i]!=ref)++errors;}
    cudaFree(di);cudaFree(de);cudaFree(dq);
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
