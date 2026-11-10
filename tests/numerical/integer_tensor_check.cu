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
        if(mode==4){stencil::integer_tensor::CrtWeights<11> cw;stencil::integer_tensor::crt_weights<11>(w,cw);stencil::integer_tensor::crt_line<11>(v,cw,g%5+1,(g+8)%5+1,5040,d);}
        else if(mode==3){stencil::integer_tensor::ExpansionWeights ew;stencil::integer_tensor::expansion_weights<false>(w,5040,ew);stencil::integer_tensor::expansion_line<false>(v,ew,g%5+1,(g+8)%5+1,5040,d);}
        else {stencil::integer_tensor::ExpansionWeights ew;stencil::integer_tensor::expansion_weights<true>(w,5040,ew);stencil::integer_tensor::expansion_line<true>(v,ew,g%5+1,(g+8)%5+1,5040,d);}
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
    cudaFree(d);printf("integer_tensor_check: %d checks, %d errors\n",checks,errors);return errors?1:0;
}
