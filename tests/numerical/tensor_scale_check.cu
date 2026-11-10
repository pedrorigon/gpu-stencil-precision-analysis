// stencil::tensor::scale_pow2 against ldexpf, bit for bit: the Tensor Core kernels scale every operand and every
// result by a power of two, and the product by an exact power of two replaced the library call. Inputs cover every
// exponent field with both signs and boundary and irregular significands, subnormals included; exponents cover the
// product range and the range left to ldexpf.
#include "tensor_mma.cuh"
#include <cstdio>
#include <cstring>
#include <vector>
__global__ void compare(const float* in,int n,unsigned* mismatches,int* first) {
    const int i=blockIdx.x*blockDim.x+threadIdx.x;if(i>=n)return;
    unsigned bad=0;
    for(int e=-160;e<=160;++e) {
        const float a=stencil::tensor::scale_pow2(in[i],e),b=ldexpf(in[i],e);
        if(__float_as_uint(a)!=__float_as_uint(b) && !(isnan(a)&&isnan(b))) {
            if(!bad)atomicMin(first,i*1000+e+160);
            ++bad;
        }
    }
    if(bad)atomicAdd(mismatches,bad);
}
// line_scale_exponent (bits) against m > 0 ? ilogbf(m) + 1 : 0, over every float bit pattern of a dense sample.
__global__ void exponents(unsigned* mismatches) {
    const unsigned bits=(blockIdx.x*blockDim.x+threadIdx.x)*65u+(threadIdx.x&7);
    const float m=__uint_as_float(bits);
    const int a=stencil::tensor::line_scale_exponent(m),b=m>0?ilogbf(m)+1:0;
    if(a!=b && !isnan(m))atomicAdd(mismatches,1u);
}
int main() {
    cudaDeviceProp p{};if(cudaGetDeviceProperties(&p,0)!=cudaSuccess)return 77;
    const unsigned significands[]={0u,1u,2u,3u,0x7fffffu,0x7ffffeu,0x400000u,0x400001u,0x3fffffu,0x200000u,0x555555u,
        0x2aaaaau,0x123456u,0x654321u,0x0000ffu,0x00ff00u,0x7f0000u,0x000100u,0x100001u,0x7fff7fu};
    std::vector<float> in;
    for(unsigned field=0;field<256;++field)for(unsigned sign=0;sign<2;++sign)for(unsigned m:significands) {
        const unsigned bits=(sign<<31)|(field<<23)|m;float v;memcpy(&v,&bits,sizeof v);in.push_back(v);
    }
    unsigned state=20261110u;  // irregular patterns, fixed sequence
    for(int i=0;i<200000;++i){state=state*1664525u+1013904223u;const unsigned bits=state^(state>>13);float v;memcpy(&v,&bits,sizeof v);in.push_back(v);}
    const int n=int(in.size());
    float* d;unsigned* count;int* first;
    if(cudaMalloc(&d,n*sizeof(float))!=cudaSuccess||cudaMalloc(&count,sizeof(unsigned))!=cudaSuccess||cudaMalloc(&first,sizeof(int))!=cudaSuccess)return 1;
    unsigned zero=0;int none=0x7fffffff;
    cudaMemcpy(d,in.data(),n*sizeof(float),cudaMemcpyHostToDevice);cudaMemcpy(count,&zero,sizeof zero,cudaMemcpyHostToDevice);
    cudaMemcpy(first,&none,sizeof none,cudaMemcpyHostToDevice);
    compare<<<(n+255)/256,256>>>(d,n,count,first);
    unsigned errors=0;int where=0;
    if(cudaMemcpy(&errors,count,sizeof errors,cudaMemcpyDeviceToHost)!=cudaSuccess||cudaMemcpy(&where,first,sizeof where,cudaMemcpyDeviceToHost)!=cudaSuccess)return 1;
    if(errors) {
        unsigned bits;memcpy(&bits,&in[where/1000],sizeof bits);
        printf("first mismatch: x=0x%08x e=%d\n",bits,where%1000-160);
    }
    cudaMemcpy(count,&zero,sizeof zero,cudaMemcpyHostToDevice);
    exponents<<<(1u<<26)/256,256>>>(count);  // 67 million bit patterns spread over the 32-bit range, both signs
    unsigned bad_exponents=0;
    if(cudaMemcpy(&bad_exponents,count,sizeof bad_exponents,cudaMemcpyDeviceToHost)!=cudaSuccess)return 1;
    if(bad_exponents)printf("line_scale_exponent: %u mismatches\n",bad_exponents);
    errors+=bad_exponents;
    cudaFree(d);cudaFree(count);cudaFree(first);
    printf("tensor_scale_check: %lld comparisons, %u errors\n",321LL*n,errors);
    return errors?1:0;
}
