#pragma once
#include "tensor_mma.cuh"
#include "kernel_propagate.hpp"
#include "block_scaled_field.hpp"

namespace fletcher_tensor {
// A 16x(8+8) line tile multiplied by a banded Toeplitz matrix produces
// sixteen independent lines and eight output positions per warp. Intermediate
// mixed derivatives stay in shared memory; no global im2col or derivative volumes.
template<int B> struct Layout {
    static constexpr int W=B+8,N=B*B*B,V=W*W*W;
    static constexpr size_t bytes=(2*V+N)*sizeof(Field2<float>)+4*N*sizeof(float);
};
__device__ __forceinline__ float weight(int j,int order) {
    const int a=j<0?-j:j;
    if(order==2) {
        if(a==0)return float(stencil::K0);
        if(a==1)return float(stencil::K1);
        if(a==2)return float(stencil::K2);
        if(a==3)return float(stencil::K3);
        if(a==4)return float(stencil::K4);
    } else {
        const float w=a==1?0.8f:a==2?-0.2f:a==3?4.0f/105.0f:a==4?-1.0f/280.0f:0.0f;
        return j<0?-w:w;
    }
    return 0;
}
template<int B,int Axis,bool Wide>
__device__ __forceinline__ int full_index(int row,int k) {
    constexpr int W=Layout<B>::W,E=Wide?W:B,S=Wide?0:4;
    const int a=row%E+S,b=row/E+S;
    if constexpr(Axis==0)return (b*W+a)*W+k;
    if constexpr(Axis==1)return (b*W+k)*W+a;
    return (k*W+b)*W+a;
}
template<int B,int Axis>
__device__ __forceinline__ int compact_index(int row,int k) {
    const int a=row%B,b=row/B;
    if constexpr(Axis==0)return (b*B+a)*B+k;
    if constexpr(Axis==1)return (b*B+k)*B+a;
    return (k*B+b)*B+a;
}
template<stencil::tensor::Kind K,bool Scalar=false>
__device__ __forceinline__ float quant(float v) {
    if constexpr(Scalar)return v;
    else return stencil::tensor::rounded<K>(v);
}
template<int B,int Axis,bool Wide,int Order,stencil::tensor::Kind K,bool Scalar,int Parts=1>
__device__ void sweep(const Field2<float>* input,Field2<float>* output) {
    constexpr int W=Layout<B>::W,E=Wide?W:B;
    constexpr float ws=(K==stencil::tensor::Kind::E4M3 || K==stencil::tensor::Kind::E5M2)?128.0f:1.0f;
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3,warp=threadIdx.x/32,field=warp&1;
    float sum=0,moment=0;
    #pragma unroll
    for(int j=-4;j<=4;++j) {
        const float w=quant<K,Scalar || Parts==3>(weight(j,Order)*ws)/ws;
        sum+=w;moment+=w*(Order==2?0.5f*j*j:float(j));
    }
    for(int base=(warp/2)*16;base<E*E;base+=32) {
        const auto get=[&](int row,int k) {
            if(base+row>=E*E || k>=W)return 0.0f;
            const auto v=input[full_index<B,Axis,Wide>(base+row,k)];
            return field?v.y:v.x;
        };
        const float anchor0=get(g,4),anchor1=get(g+8,4);
        int e0=0,e1=0;
        if(t==0) {
            float a0=0,a1=0;
            #pragma unroll
            for(int k=0;k<W;++k) {a0=fmaxf(a0,fabsf(get(g,k)-anchor0));a1=fmaxf(a1,fabsf(get(g+8,k)-anchor1));}
            e0=a0>0?ilogbf(a0)+1:0;e1=a1>0?ilogbf(a1)+1:0;
        }
        e0=__shfl_sync(0xffffffff,e0,g*4);e1=__shfl_sync(0xffffffff,e1,g*4);
        float d[4]={};
        if constexpr(Scalar) {
            #pragma unroll
            for(int i=0;i<4;++i) {
                const int row=g+(i>=2?8:0),col=2*t+(i&1);
                if(col<B)for(int k=0;k<W;++k)d[i]+=(get(row,k)-(i>=2?anchor1:anchor0))*weight(k-4-col,Order);
            }
        } else {
            stencil::tensor::dot<K,Parts>([&](int row,int k) {
                return k<W?ldexpf(get(row,k)-(row>=8?anchor1:anchor0),-(row>=8?e1:e0)):0.0f;
            },[&](int k,int col){return col<B?weight(k-4-col,Order)*ws:0.0f;},d);
        }
        #pragma unroll
        for(int i=0;i<4;++i) {
            const int row=g+(i>=2?8:0),col=2*t+(i&1);
            if(col<B && base+row<E*E) {
                float v=Scalar?d[i]:ldexpf(d[i],i>=2?e1:e0)/ws;
                // Quantized D2 weights must annihilate constants. Normalize the
                // leading moment as well; this is an explicit numerical variant.
                v=(v-sum*(get(row,4+col)-(i>=2?anchor1:anchor0)))/moment;
                const int idx=Wide?full_index<B,Axis,true>(base+row,4+col):compact_index<B,Axis>(base+row,col);
                if(field)output[idx].y=v;else output[idx].x=v;
            }
        }
    }
    __syncthreads();
}
template<int B,class Model>
__device__ void add_term(const Field2<float>* d,float* h1p,float* h1q,float* lp,float* lq,
    const Model* coeff,float inv,int axis,int sx,int sy,int sz,int bord,bool first) {
    for(int n=threadIdx.x;n<Layout<B>::N;n+=blockDim.x) {
        const int x=blockIdx.x*B+n%B+bord,y=blockIdx.y*B+(n/B)%B+bord,z=blockIdx.z*B+n/(B*B)+bord;
        const bool valid=x<sx-bord && y<sy-bord && z<sz-bord;
        const int i=(z*sy+y)*sx+x;
        const float c=valid?float(coeff[i]):0.0f,p=d[n].x*inv,q=d[n].y*inv;
        if(first){h1p[n]=c*p;h1q[n]=c*q;lp[n]=p;lq[n]=q;}
        else {h1p[n]+=c*p;h1q[n]+=c*q;if(axis<3){lp[n]+=p;lq[n]+=q;}}
    }
    __syncthreads();
}
template<class Field,class Model,stencil::tensor::Kind K,bool Scalar=false,bool SR=false,int Parts=1,int B=8>
__global__ void kernel_propagate_tensor(int bord,float dt,int sx,int sy,int sz,
    float dxx,float dyy,float dzz,float dxy,float dxz,float dyz,
    const Model* cxx,const Model* cyy,const Model* czz,const Model* cxy,const Model* cyz,const Model* cxz,
    const Model* vpx,const Model* vpz,const Model* vsz,const Model* vpn,
    const Field2<Field>* wc,Field2<Field>* wp,std::uint32_t key,stencil::NumericDiagnostics* diagnostics=nullptr,
    const float2* scales_in=nullptr,float2* scales_out=nullptr) {
    constexpr int W=Layout<B>::W,N=Layout<B>::N,V=Layout<B>::V;
    auto* input=dynamicShared<Field2<float>>();auto* temp=input+V;auto* d=temp+V;
    float* hp=reinterpret_cast<float*>(d+N);float* hq=hp+N;float* lp=hq+N;float* lq=lp+N;
    for(int n=threadIdx.x;n<V;n+=blockDim.x) {
        const int x=blockIdx.x*B+n%W+bord-4,y=blockIdx.y*B+(n/W)%W+bord-4,z=blockIdx.z*B+n/(W*W)+bord-4;
        input[n]=(x>=0&&x<sx&&y>=0&&y<sy&&z>=0&&z<sz)?fletcher_bfp::load(wc,scales_in,x,y,z,sx,sy,sz,bord):Field2<float>{0,0};
    }
    __syncthreads();
    sweep<B,0,false,2,K,Scalar,Parts>(input,d);add_term<B>(d,hp,hq,lp,lq,cxx,dxx,0,sx,sy,sz,bord,true);
    sweep<B,1,false,2,K,Scalar,Parts>(input,d);add_term<B>(d,hp,hq,lp,lq,cyy,dyy,1,sx,sy,sz,bord,false);
    sweep<B,2,false,2,K,Scalar,Parts>(input,d);add_term<B>(d,hp,hq,lp,lq,czz,dzz,2,sx,sy,sz,bord,false);
    sweep<B,0,true,1,K,Scalar,Parts>(input,temp);
    sweep<B,1,false,1,K,Scalar,Parts>(temp,d);add_term<B>(d,hp,hq,lp,lq,cxy,dxy,3,sx,sy,sz,bord,false);
    sweep<B,2,false,1,K,Scalar,Parts>(temp,d);add_term<B>(d,hp,hq,lp,lq,cxz,dxz,4,sx,sy,sz,bord,false);
    sweep<B,1,true,1,K,Scalar,Parts>(input,temp);
    sweep<B,2,false,1,K,Scalar,Parts>(temp,d);add_term<B>(d,hp,hq,lp,lq,cyz,dyz,5,sx,sy,sz,bord,false);
    for(int n=threadIdx.x;n<N;n+=blockDim.x) {
        if(scales_out)d[n]={0,0};
        const int x=blockIdx.x*B+n%B+bord,y=blockIdx.y*B+(n/B)%B+bord,z=blockIdx.z*B+n/(B*B)+bord;
        if(x>=sx-bord||y>=sy-bord||z>=sz-bord)continue;
        const int i=(z*sy+y)*sx+x,si=((n/(B*B)+4)*W+(n/B)%B+4)*W+n%B+4;
        const float h2p=lp[n]-hp[n],h2q=lq[n]-hq[n];
        const float rp=float(vpx[i])*h2p+float(vpz[i])*hq[n]+float(vsz[i])*(hp[n]-hq[n]);
        const float rq=float(vpn[i])*h2p+float(vpz[i])*hq[n]-float(vsz[i])*(h2p-h2q);
        const auto old=fletcher_bfp::load(wp,scales_out,x,y,z,sx,sy,sz,bord),cur=input[si];
        const Field2<float> raw{2*cur.x-old.x+rp*dt*dt,2*cur.y-old.y+rq*dt*dt};
        if(scales_out)d[n]=raw;
        else {const auto stored=storeField<Field,SR>(raw,i,key);observe_field(diagnostics,raw,stored,cur);wp[i]=stored;}
    }
    if(scales_out) {
        __syncthreads();float pm=0,qm=0;
        for(int n=threadIdx.x;n<N;n+=blockDim.x){pm=fmaxf(pm,fabsf(d[n].x));qm=fmaxf(qm,fabsf(d[n].y));}
        const float2 s=fletcher_bfp::reduce_scales<Field>(pm,qm);
        for(int n=threadIdx.x;n<N;n+=blockDim.x) {
            const int x=blockIdx.x*B+n%B+bord,y=blockIdx.y*B+(n/B)%B+bord,z=blockIdx.z*B+n/(B*B)+bord;
            if(x>=sx-bord||y>=sy-bord||z>=sz-bord)continue;
            const int i=(z*sy+y)*sx+x;wp[i]=Field2<Field>{Field(d[n].x/s.x),Field(d[n].y/s.y)};
            if(diagnostics) {
                const auto stored=convert<float>(wp[i]);
                stencil::observe_store(&diagnostics->field[0],d[n].x,stored.x*s.x,input[((n/(B*B)+4)*W+(n/B)%B+4)*W+n%B+4].x,float(FieldLimits<Field>::lo)*s.x,float(FieldLimits<Field>::hi)*s.x);
                stencil::observe_store(&diagnostics->field[1],d[n].y,stored.y*s.y,input[((n/(B*B)+4)*W+(n/B)%B+4)*W+n%B+4].y,float(FieldLimits<Field>::lo)*s.y,float(FieldLimits<Field>::hi)*s.y);
            }
        }
        if(threadIdx.x==0)scales_out[(blockIdx.z*gridDim.y+blockIdx.y)*gridDim.x+blockIdx.x]=s;
    }
}
} // namespace fletcher_tensor
