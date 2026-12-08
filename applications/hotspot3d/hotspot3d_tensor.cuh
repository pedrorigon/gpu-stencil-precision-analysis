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
// ar[part]: fragments of the three BF16 components of the A operand; br: the weights.
__device__ __forceinline__ void tensor_exact_weight_fragments(const unsigned (&ar)[3][4],const unsigned (&br)[2],float (&out)[4]) {
    float hi[4]={},lo[4]={};
    #pragma unroll
    for(int part=2;part>=0;--part) {
        float term[4]={};
        stencil::tensor::mma_fragments<stencil::tensor::Kind::BF16>(ar[part],br,term);
        #pragma unroll
        for(int i=0;i<4;++i) {
            const float x=stencil::tensor::scale_pow2(term[i],-8*part),s=hi[i]+x,z=s-hi[i];
            lo[i]+=(hi[i]-(s-z))+(x-z);hi[i]=s;
        }
    }
    #pragma unroll
    for(int i=0;i<4;++i)out[i]=hi[i]+lo[i];
}
template<class A,class B>__device__ void tensor_exact_weight_fp32(A a,B b,float (&out)[4]) {
    unsigned ar[3][4],br[2];
    #pragma unroll
    for(int part=0;part<3;++part)
        stencil::tensor::fragment_a<stencil::tensor::Kind::BF16>([&](int r,int k){return stencil::tensor::bf16_component(a(r,k),part);},ar[part]);
    stencil::tensor::fragment_b<stencil::tensor::Kind::BF16>(b,br);
    tensor_exact_weight_fragments(ar,br,out);
}
template<int Axis,stencil::tensor::Kind K,int Parts>
__device__ void tensor_axis(const float* in,float* delta,float coeff) {
    namespace T=stencil::tensor;
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3,base=(threadIdx.x/32)*16;
    const float a0=in[tensor_index<Axis>(base+g,1)],a1=in[tensor_index<Axis>(base+g+8,1)];
    // This lane's four points of lines g and g+8 (ten points per line), relative to the line anchors. The line
    // exponent is the one of the largest magnitude of the line, reduced over the four lanes that hold it.
    float v[2][4],m0=0,m1=0;
    #pragma unroll
    for(int j=0;j<4;++j) {
        const int k=T::line_column<K>(t,j);
        v[0][j]=k<10?in[tensor_index<Axis>(base+g,k)]-a0:0.0f;v[1][j]=k<10?in[tensor_index<Axis>(base+g+8,k)]-a1:0.0f;
        m0=fmaxf(m0,fabsf(v[0][j]));m1=fmaxf(m1,fabsf(v[1][j]));
    }
    m0=T::group_max(m0);m1=T::group_max(m1);
    const int e0=T::line_scale_exponent(m0),e1=T::line_scale_exponent(m1);
    const bool normal=T::pow2_is_normal(-e0)&&T::pow2_is_normal(e0)&&T::pow2_is_normal(-e1)&&T::pow2_is_normal(e1);
    if(normal) {
        const float s0=T::pow2(-e0),s1=T::pow2(-e1);
        #pragma unroll
        for(int j=0;j<4;++j){v[0][j]=__fmul_rn(v[0][j],s0);v[1][j]=__fmul_rn(v[1][j],s1);}
    } else {
        #pragma unroll
        for(int j=0;j<4;++j){v[0][j]=T::scale_pow2(v[0][j],-e0);v[1][j]=T::scale_pow2(v[1][j],-e1);}
    }
    const auto b=[](int k,int col){const int j=k-col-1;return j==0?-2.0f:(j==1||j==-1)?1.0f:0.0f;};
    float d[4]={};
    if constexpr(K==stencil::tensor::Kind::TF32) {
        // [Etapa 3] TF32: duas MMAs m16n8k8 por faixa. Com Parts = 2, o 3×TF32: dados em parte alta e baixa; os pesos
        // −2 e 1 são exatos em TF32, então o produto com a parte baixa dos pesos é zero e ficam duas MMAs por faixa.
        unsigned br[4];T::fragment_b_tf32(b,br);
        if constexpr(Parts==2) {
            float big[2][4],small[2][4];
            #pragma unroll
            for(int r=0;r<2;++r)
            #pragma unroll
            for(int j=0;j<4;++j)T::tf32_split(v[r][j],big[r][j],small[r][j]);
            unsigned ab[8],as[8];
            T::fragment_line_tf32(big,ab);T::fragment_line_tf32(small,as);
            T::mma_tf32x3_exact_weights(ab,as,br,d);
        } else {
            unsigned ar[8];
            T::fragment_line_tf32(v,ar);
            T::mma_tf32(ar,br,d);
        }
    } else {
    unsigned br[2];T::fragment_b<K>(b,br);
    if constexpr(Parts==3) {
        float component[3][2][4];
        #pragma unroll
        for(int r=0;r<2;++r)
        #pragma unroll
        for(int j=0;j<4;++j) {
            float c[3];T::bf16_components(v[r][j],c);
            component[0][r][j]=c[0];component[1][r][j]=c[1];component[2][r][j]=c[2];
        }
        unsigned ar[3][4];
        #pragma unroll
        for(int part=0;part<3;++part)T::fragment_line<K>(component[part],ar[part]);
        tensor_exact_weight_fragments(ar,br,d);
    } else {
        unsigned ar[4];
        T::fragment_line<K>(v,ar);
        T::mma_fragments<K>(ar,br,d);
    }
    }
    #pragma unroll
    for(int i=0;i<4;++i)delta[tensor_compact<Axis>(base+g+(i>=2?8:0),2*t+(i&1))]+=coeff*(normal?__fmul_rn(d[i],T::pow2(i>=2?e1:e0)):T::scale_pow2(d[i],i>=2?e1:e0));
    __syncthreads();
}
// Dedicated 3D tensor path: one 8³ tile, halo 1, three directional banded MMAs.
// Neumann boundaries are implemented by clamping the loads, including partial tiles.
template<class Cod, bool FacesOnly = false>
__global__ void hotspot_tensor_kernel(const typename Cod::U* power,const typename Cod::U* in,typename Cod::U* out,
                                     int nx,int ny,int nz,DeltaCoeffs c,std::uint32_t key,stencil::NumericDiagnostics* diagnostics=nullptr) {
    __shared__ float tile[1000],delta[512];
    const auto load = [&](int tx, int ty, int tz) {
        const int x = min(nx - 1, max(0, int(blockIdx.x) * 8 + tx - 1));
        const int y = min(ny - 1, max(0, int(blockIdx.y) * 8 + ty - 1));
        const int z = min(nz - 1, max(0, int(blockIdx.z) * 8 + tz - 1));
        tile[(tz * 10 + ty) * 10 + tx] = Cod::value(in[(static_cast<long long>(z) * ny + y) * nx + x]);
    };
    if constexpr (FacesOnly) {
        // Each directional MMA sees an axial line with both transverse coordinates in [1, 8].
        for (int i = threadIdx.x; i < 512; i += 128)
            load(i % 8 + 1, (i / 8) % 8 + 1, i / 64 + 1);
        for (int i = threadIdx.x; i < 384; i += 128) {
            const int face = i / 64;
            const int side = (face % 2) * 9;
            const int a = i % 8 + 1;
            const int b = (i / 8) % 8 + 1;
            if (face < 2) load(side, a, b);
            else if (face < 4) load(a, side, b);
            else load(a, b, side);
        }
    } else {
        for (int i = threadIdx.x; i < 1000; i += 128)
            load(i % 10, (i / 10) % 10, i / 100);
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
    namespace I=stencil::integer_tensor;
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3,base=(threadIdx.x/32)*16;
    // This lane's four points of lines g and g+8 (ten points per line); the line exponent comes from the largest
    // exponent field of the line, reduced over the four lanes that hold it.
    double v[2][4];int f0=0,f1=0;
    #pragma unroll
    for(int j=0;j<4;++j) {
        const int k=4*t+j;
        v[0][j]=k<10?in[tensor_index<Axis>(base+g,k)]:0.0;v[1][j]=k<10?in[tensor_index<Axis>(base+g+8,k)]:0.0;
        f0=max(f0,I::exponent_field(v[0][j]));f1=max(f1,I::exponent_field(v[1][j]));
    }
    const int e0=I::line_exponent(stencil::tensor::group_max(f0)),e1=I::line_exponent(stencil::tensor::group_max(f1));
    const auto w=[](int k,int col){const int j=k-col-1;return j==0?-2:(j==1||j==-1)?1:0;};
    double d[4]={};
    if constexpr(TensorInfo<Cod>::crt) {
        I::CrtWeights<9> residues;I::crt_weights<9>(w,residues);
        I::crt_line<9,1>(v,residues,e0,e1,d);
    } else {
        I::ExpansionWeights slices;I::expansion_weights<TensorInfo<Cod>::dp4a>(w,1,slices);
        I::expansion_line<TensorInfo<Cod>::dp4a,1>(v,slices,e0,e1,d);
    }
    #pragma unroll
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
template<class Cod, bool FacesOnly = false>auto tensor_kernel() {
    if constexpr(TensorInfo<Cod>::integer)return hotspot_integer_tensor_kernel<Cod>;
    else return hotspot_tensor_kernel<Cod, FacesOnly>;
}
} // namespace hotspot3d
