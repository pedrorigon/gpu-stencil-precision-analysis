#pragma once
#include "hotspot3d_codec.cuh"
#include "tensor_mma.cuh"
#include "integer_tensor.cuh"
namespace hotspot3d {
template<class Base,stencil::tensor::Kind K,int Parts=1> struct TensorCodec:Base {
    static constexpr bool kTensor=true;
    static constexpr bool kInteger=false,kCRT=false,kDP4A=false;
    static constexpr stencil::tensor::Kind kTensorKind=K;
    static constexpr int kTensorParts=Parts;
    static CodecRange make_range(double lo,double hi){return fp_range(lo,hi,4.0);}
};
template<bool CRT=false,bool DP=false>struct F64TensorCodec:ComputeCodec<double,double> {
    static constexpr bool kTensor=true,kInteger=true,kCRT=CRT,kDP4A=DP;
    static constexpr auto kTensorKind=stencil::tensor::Kind::BF16;
    static constexpr int kTensorParts=1;
    static CodecRange make_range(double,double){return {};}
    static constexpr float max_units(){return FLT_MAX;}static constexpr float min_units(){return -FLT_MAX;}
    static const char* compute_name(){return "fp64_reconstruction_and_epilogue";}
};
template<class T,class=void> struct TensorInfo {
    static constexpr bool active=false;
    static constexpr bool integer=false,crt=false,dp4a=false;
    static constexpr stencil::tensor::Kind kind=stencil::tensor::Kind::F16;
    static constexpr int parts=1,minimum_cc=0;
};
template<class T> struct TensorInfo<T,std::void_t<decltype(T::kTensor)>> {
    static constexpr bool active=true;
    static constexpr bool integer=T::kInteger,crt=T::kCRT,dp4a=T::kDP4A;
    static constexpr stencil::tensor::Kind kind=T::kTensorKind;
    static constexpr int parts=T::kTensorParts;
    static constexpr int minimum_cc=dp4a?61:(kind==stencil::tensor::Kind::E4M3||kind==stencil::tensor::Kind::E5M2)?89:80;
};
template<int Axis> __device__ __forceinline__ int tensor_index(int row,int k) {
    const int a=row%8+1,b=row/8+1;
    if constexpr(Axis==0)return (b*10+a)*10+k;
    if constexpr(Axis==1)return (b*10+k)*10+a;
    return (k*10+b)*10+a;
}
template<int Axis> __device__ __forceinline__ int tensor_compact(int row,int k) {
    const int a=row%8,b=row/8;
    if constexpr(Axis==0)return (b*8+a)*8+k;
    if constexpr(Axis==1)return (b*8+k)*8+a;
    return (k*8+b)*8+a;
}
// The directional weights are exactly {-2,0,1} in BF16. Their second/third
// components are identically zero: eliminate six zero MMAs from the general
// nine-product decomposition while retaining the same ordered nonzero sums.
template<class A,class B>__device__ void tensor_exact_weight_fp32(A a,B b,float (&out)[4]) {
    float hi[4]={},lo[4]={};
    #pragma unroll
    for(int part=2;part>=0;--part) {
        float term[4]={};
        stencil::tensor::mma<stencil::tensor::Kind::BF16>([&](int r,int k){return stencil::tensor::bf16_component(a(r,k),part);},b,term);
        #pragma unroll
        for(int i=0;i<4;++i) {
            const float x=ldexpf(term[i],-8*part),s=hi[i]+x,z=s-hi[i];
            lo[i]+=(hi[i]-(s-z))+(x-z);hi[i]=s;
        }
    }
    #pragma unroll
    for(int i=0;i<4;++i)out[i]=hi[i]+lo[i];
}
template<int Axis,stencil::tensor::Kind K,int Parts>
__device__ void tensor_axis(const float* in,float* delta,float coeff) {
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3,base=(threadIdx.x/32)*16;
    const float a0=in[tensor_index<Axis>(base+g,1)],a1=in[tensor_index<Axis>(base+g+8,1)];
    int e0=0,e1=0;
    if(t==0) {
        float m0=0,m1=0;
        #pragma unroll
        for(int k=0;k<10;++k){m0=fmaxf(m0,fabsf(in[tensor_index<Axis>(base+g,k)]-a0));m1=fmaxf(m1,fabsf(in[tensor_index<Axis>(base+g+8,k)]-a1));}
        e0=m0>0?ilogbf(m0)+1:0;e1=m1>0?ilogbf(m1)+1:0;
    }
    e0=__shfl_sync(0xffffffff,e0,g*4);e1=__shfl_sync(0xffffffff,e1,g*4);
    float d[4]={};
    const auto a=[&](int row,int k){
        return k<10?ldexpf(in[tensor_index<Axis>(base+row,k)]-(row>=8?a1:a0),-(row>=8?e1:e0)):0.0f;
    };
    const auto b=[](int k,int col){const int j=k-col-1;return j==0?-2.0f:(j==1||j==-1)?1.0f:0.0f;};
    if constexpr(Parts==3)tensor_exact_weight_fp32(a,b,d);
    else stencil::tensor::dot<K,Parts>(a,b,d);
    #pragma unroll
    for(int i=0;i<4;++i)delta[tensor_compact<Axis>(base+g+(i>=2?8:0),2*t+(i&1))]+=coeff*ldexpf(d[i],i>=2?e1:e0);
    __syncthreads();
}
// Dedicated 3D tensor path: one 8³ tile, halo 1, three directional banded MMAs.
// Neumann boundaries are implemented by clamping the loads, including partial tiles.
template<class Cod>
__global__ void hotspot_tensor_kernel(const typename Cod::U* power,const typename Cod::U* in,typename Cod::U* out,
                                     int nx,int ny,int nz,DeltaCoeffs c,std::uint32_t key,stencil::NumericDiagnostics* diagnostics=nullptr) {
    __shared__ float tile[1000],delta[512];
    for(int i=threadIdx.x;i<1000;i+=128) {
        const int x=min(nx-1,max(0,int(blockIdx.x)*8+i%10-1));
        const int y=min(ny-1,max(0,int(blockIdx.y)*8+(i/10)%10-1));
        const int z=min(nz-1,max(0,int(blockIdx.z)*8+i/100-1));
        tile[i]=Cod::value(in[(static_cast<long long>(z)*ny+y)*nx+x]);
    }
    for(int i=threadIdx.x;i<512;i+=128)delta[i]=0;
    __syncthreads();
    tensor_axis<0,TensorInfo<Cod>::kind,TensorInfo<Cod>::parts>(tile,delta,c.ce);
    tensor_axis<1,TensorInfo<Cod>::kind,TensorInfo<Cod>::parts>(tile,delta,c.cn);
    tensor_axis<2,TensorInfo<Cod>::kind,TensorInfo<Cod>::parts>(tile,delta,c.ct);
    for(int i=threadIdx.x;i<512;i+=128) {
        const int x=blockIdx.x*8+i%8,y=blockIdx.y*8+(i/8)%8,z=blockIdx.z*8+i/64;
        if(x>=nx||y>=ny||z>=nz)continue;
        const long long n=(static_cast<long long>(z)*ny+y)*nx+x;
        const float v=tile[((i/64+1)*10+(i/8)%8+1)*10+i%8+1];
        const float inc=delta[i]+c.src_a*Cod::value(power[n])+c.src_b+c.ct*(c.amb-v);
        out[n]=Cod::step(in[n],v,inc,Cod::kStochastic?stencil::rounding_bits(n,key):0u);
        if(diagnostics)stencil::observe_store(&diagnostics->field[0],v+inc,Cod::value(out[n]),v,CodecBounds<Cod>::lo,CodecBounds<Cod>::hi);
    }
}
template<int Axis,class Cod>
__device__ void tensor_axis_integer(const double* in,double* delta,double coeff) {
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3,base=(threadIdx.x/32)*16;
    int e0=0,e1=0;
    if(t==0) {
        unsigned long long m0=0,m1=0;
        for(int k=0;k<10;++k){m0=max(m0,static_cast<unsigned long long>(__double_as_longlong(in[tensor_index<Axis>(base+g,k)]))&0x7fffffffffffffffULL);m1=max(m1,static_cast<unsigned long long>(__double_as_longlong(in[tensor_index<Axis>(base+g+8,k)]))&0x7fffffffffffffffULL);}
        e0=max(1,int(m0>>52))-1021;e1=max(1,int(m1>>52))-1021;
    }
    e0=__shfl_sync(0xffffffff,e0,g*4);e1=__shfl_sync(0xffffffff,e1,g*4);
    const auto a=[&](int row,int k){return k<10?in[tensor_index<Axis>(base+row,k)]:0.0;};
    const auto w=[](int k,int col){const int j=k-col-1;return j==0?-2:(j==1||j==-1)?1:0;};
    double d[4]={};
    if constexpr(TensorInfo<Cod>::crt)stencil::integer_tensor::crt<9>(a,w,e0,e1,1,d);
    else stencil::integer_tensor::expansion(a,w,e0,e1,1,d,TensorInfo<Cod>::dp4a);
    for(int i=0;i<4;++i)delta[tensor_compact<Axis>(base+g+(i>=2?8:0),2*t+(i&1))]+=coeff*d[i];
    __syncthreads();
}
template<class Cod>
__global__ void hotspot_integer_tensor_kernel(const double* power,const double* in,double* out,int nx,int ny,int nz,
                                              DeltaParams<Cod> c,std::uint32_t key,stencil::NumericDiagnostics* diagnostics=nullptr) {
    __shared__ double tile[1000],delta[512];
    for(int i=threadIdx.x;i<1000;i+=128) {
        const int x=min(nx-1,max(0,int(blockIdx.x)*8+i%10-1)),y=min(ny-1,max(0,int(blockIdx.y)*8+(i/10)%10-1)),z=min(nz-1,max(0,int(blockIdx.z)*8+i/100-1));
        tile[i]=in[(static_cast<long long>(z)*ny+y)*nx+x];
    }
    for(int i=threadIdx.x;i<512;i+=128)delta[i]=0;
    __syncthreads();
    tensor_axis_integer<0,Cod>(tile,delta,c.ce);tensor_axis_integer<1,Cod>(tile,delta,c.cn);tensor_axis_integer<2,Cod>(tile,delta,c.ct);
    for(int i=threadIdx.x;i<512;i+=128) {
        const int x=blockIdx.x*8+i%8,y=blockIdx.y*8+(i/8)%8,z=blockIdx.z*8+i/64;
        if(x>=nx||y>=ny||z>=nz)continue;
        const long long n=(static_cast<long long>(z)*ny+y)*nx+x;
        const double v=tile[((i/64+1)*10+(i/8)%8+1)*10+i%8+1];
        out[n]=v+(delta[i]+c.src_a*power[n]+c.src_b+c.ct*(c.amb-v));
        if(diagnostics)stencil::observe_store(&diagnostics->field[0],out[n],out[n],v,-DBL_MAX,DBL_MAX);
    }
}
template<class Cod>auto tensor_kernel() {
    if constexpr(TensorInfo<Cod>::integer)return hotspot_integer_tensor_kernel<Cod>;
    else return hotspot_tensor_kernel<Cod>;
}
} // namespace hotspot3d
