#include "tensor_mma.cuh"
#include <cstdio>
#include <cmath>
template<stencil::tensor::Kind K> __global__ void check(float* out) {
    float d[4]={};
    stencil::tensor::mma<K>([](int r,int k){return float((r*3+k*7)%11-5);},
        [](int k,int c){return float((k*5+c*3)%9-4);},d);
    const int g=(threadIdx.x&31)/4,t=threadIdx.x&3;
    for(int i=0;i<4;++i)out[(g+(i>=2?8:0))*8+2*t+(i&1)]=d[i];
}
__global__ void check_i(int* out) {
    int d[4]={};
    stencil::tensor::mma_int8([](int r,int k){return (r*13+k*7)%251-125;},
        [](int k,int c){return (k*17+c*3)%253-126;},d);
    const int g=(threadIdx.x&31)/4,t=threadIdx.x&3;
    for(int i=0;i<4;++i)out[(g+(i>=2?8:0))*8+2*t+(i&1)]=d[i];
}
int main() {
    cudaDeviceProp p{};if(cudaGetDeviceProperties(&p,0)!=cudaSuccess)return 77;
    if(p.major*10+p.minor<80)return 77;
    float *a,h[128];int *b,hi[128],errors=0,checks=0;
    if(cudaMalloc(&a,sizeof h)!=cudaSuccess || cudaMalloc(&b,sizeof hi)!=cudaSuccess)return 1;
    for(int mode=0;mode<(p.major*10+p.minor>=89?4:2);++mode) {
        if(mode==0)check<stencil::tensor::Kind::F16><<<1,32>>>(a);
        if(mode==1)check<stencil::tensor::Kind::BF16><<<1,32>>>(a);
        if(mode==2)check<stencil::tensor::Kind::E4M3><<<1,32>>>(a);
        if(mode==3)check<stencil::tensor::Kind::E5M2><<<1,32>>>(a);
        if(cudaMemcpy(h,a,sizeof h,cudaMemcpyDeviceToHost)!=cudaSuccess)return 1;
        for(int r=0;r<16;++r)for(int c=0;c<8;++c) {
            int ref=0;for(int k=0;k<(mode<2?16:32);++k)ref+=((r*3+k*7)%11-5)*((k*5+c*3)%9-4);
            ++checks;if(h[r*8+c]!=ref)++errors;
        }
    }
    check_i<<<1,32>>>(b);if(cudaMemcpy(hi,b,sizeof hi,cudaMemcpyDeviceToHost)!=cudaSuccess)return 1;
    for(int r=0;r<16;++r)for(int c=0;c<8;++c) {
        int ref=0;for(int k=0;k<32;++k)ref+=((r*13+k*7)%251-125)*((k*17+c*3)%253-126);
        ++checks;if(hi[r*8+c]!=ref)++errors;
    }
    cudaFree(a);cudaFree(b);printf("tensor_mma_check: %d checks, %d errors; FP8 %s\n",checks,errors,p.major*10+p.minor>=89?"tested":"unsupported on this device");
    return errors?1:0;
}
