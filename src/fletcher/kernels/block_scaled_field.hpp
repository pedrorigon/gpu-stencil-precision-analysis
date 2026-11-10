#pragma once
#include "field2.hpp"
#include "precision.hpp"
namespace fletcher_bfp {
__host__ __device__ inline int count(int sx,int sy,int sz,int b){return ((sx-2*b+7)/8)*((sy-2*b+7)/8)*((sz-2*b+7)/8);}
__host__ __device__ inline int index(int x,int y,int z,int sx,int sy,int sz,int b) {
    if(x<b||x>=sx-b||y<b||y>=sy-b||z<b||z>=sz-b)return -1;
    return (((z-b)/8)*((sy-2*b+7)/8)+(y-b)/8)*((sx-2*b+7)/8)+(x-b)/8;
}
__global__ inline void initialize(float2* a,float2* b,int n) {for(int i=threadIdx.x+blockIdx.x*blockDim.x;i<n;i+=blockDim.x*gridDim.x)a[i]=b[i]=make_float2(1,1);}
template<class F>__device__ __forceinline__ float scale(float a) {
    constexpr int target=std::is_same<F,__nv_fp8_e4m3>::value?7:14;
    return a>0?ldexpf(1.0f,max(-120,min(120,ilogbf(a)-target))):1.0f;
}
template<class F>__device__ float2 reduce_scales(float px,float qx) {
    const int lane=threadIdx.x&31,warp=threadIdx.x/32;
    for(int s=16;s;s/=2){px=fmaxf(px,__shfl_down_sync(0xffffffff,px,s));qx=fmaxf(qx,__shfl_down_sync(0xffffffff,qx,s));}
    __shared__ float maxima[64];  // two per warp, for blocks of up to 1024 threads
    if(lane==0){maxima[2*warp]=px;maxima[2*warp+1]=qx;}
    __syncthreads();
    if(threadIdx.x==0){float p=0,q=0;for(int w=0;w<int(blockDim.x)/32;++w){p=fmaxf(p,maxima[2*w]);q=fmaxf(q,maxima[2*w+1]);}maxima[0]=scale<F>(p);maxima[1]=scale<F>(q);}
    __syncthreads();return make_float2(maxima[0],maxima[1]);
}
template<class F>__device__ Field2<float> load(const Field2<F>* field,const float2* scales,int x,int y,int z,int sx,int sy,int sz,int b) {
    auto v=convert<float>(field[(z*sy+y)*sx+x]);
    if(scales){const int s=index(x,y,z,sx,sy,sz,b);if(s>=0){v.x*=scales[s].x;v.y*=scales[s].y;}}
    return v;
}
template<class F>__global__ void insert_source(Field2<F>* field,float2* scales,int source,float value,int sx,int sy,int sz,int b) {
    const int x=source%sx,y=(source/sx)%sy,z=source/(sx*sy);
    const int bx=(x-b)/8,by=(y-b)/8,bz=(z-b)/8,si=index(x,y,z,sx,sy,sz,b);
    __shared__ Field2<float> values[512];float pm=0,qm=0;
    for(int n=threadIdx.x;n<512;n+=128) {
        const int gx=bx*8+b+n%8,gy=by*8+b+(n/8)%8,gz=bz*8+b+n/64;
        Field2<float> v{0,0};
        if(gx<sx-b&&gy<sy-b&&gz<sz-b){v=load(field,scales,gx,gy,gz,sx,sy,sz,b);if((gz*sy+gy)*sx+gx==source){v.x+=value;v.y+=value;}}
        values[n]=v;pm=fmaxf(pm,fabsf(v.x));qm=fmaxf(qm,fabsf(v.y));
    }
    const float2 s=reduce_scales<F>(pm,qm);
    for(int n=threadIdx.x;n<512;n+=128) {
        const int gx=bx*8+b+n%8,gy=by*8+b+(n/8)%8,gz=bz*8+b+n/64;
        if(gx<sx-b&&gy<sy-b&&gz<sz-b)field[(gz*sy+gy)*sx+gx]=Field2<F>{F(values[n].x/s.x),F(values[n].y/s.y)};
    }
    if(threadIdx.x==0)scales[si]=s;
}
} // namespace fletcher_bfp
