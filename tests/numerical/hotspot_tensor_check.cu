#include "hotspot3d_tensor.cuh"
#include <cstdio>
#include <cstring>
__global__ void compare(float* out) {
    const int test=blockIdx.x;
    const auto a=[&](int r,int k){
        const unsigned u=unsigned(r*1234567+k*7654321+test*98765);
        const float v=__uint_as_float((u&0x7fffff)|((127+(test%7-3)*20)<<23));
        return u&0x10000?-v:v;
    };
    const auto b=[](int k,int c){const int j=k-c-1;return j==0?-2.0f:(j==1||j==-1)?1.0f:0.0f;};
    float generic[4]={},optimized[4]={};
    stencil::tensor::mma_bf16x9(a,b,generic);
    hotspot3d::tensor_exact_weight_fp32(a,b,optimized);
    const int g=threadIdx.x/4,t=threadIdx.x&3;
    for(int i=0;i<4;++i){const int n=test*128+(g+(i>=2?8:0))*8+2*t+(i&1);out[n]=generic[i];out[n+64*128]=optimized[i];}
}
int main(){
    cudaDeviceProp p{};if(cudaGetDeviceProperties(&p,0)!=cudaSuccess||p.major*10+p.minor<80)return 77;
    constexpr int n=64*128;float *d,h[2*n];
    if(cudaMalloc(&d,sizeof h)!=cudaSuccess)return 1;
    compare<<<64,32>>>(d);if(cudaMemcpy(h,d,sizeof h,cudaMemcpyDeviceToHost)!=cudaSuccess)return 1;
    int errors=0;for(int i=0;i<n;++i)if(std::memcmp(h+i,h+n+i,sizeof(float)))++errors;
    cudaFree(d);printf("hotspot_tensor_check: %d bitwise comparisons, %d errors\n",n,errors);return errors?1:0;
}
