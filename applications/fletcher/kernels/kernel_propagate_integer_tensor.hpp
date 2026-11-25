#pragma once
#include "kernel_propagate_tensor.hpp"
#include "integer_tensor.cuh"
namespace fletcher_tensor {
template<int B> struct IntegerLayout {
    static constexpr int W=B+8,N=B*B*B,V=W*W*W;
    static constexpr size_t bytes=(2*V+N)*sizeof(Field2<double>)+4*N*sizeof(double);
    // As Layout::threads. One value for the three integer strategies, which then differ only in the arithmetic: the
    // CRT kernel needs 196 registers per thread, so 256 threads is the largest block that all three can launch.
    // Measured on an RTX 4090 (120^3, 50 steps): tci8fp64 1.11 s with 128 threads, 0.83 s with 256, 0.76 s with 512.
    static constexpr int threads=256;
};
__device__ __forceinline__ int integer_weight(int j,int order) {
    const int a=j<0?-j:j;
    if(order==2)return a==0?-14350:a==1?8064:a==2?-1008:a==3?128:a==4?-9:0;
    const int w=a==1?672:a==2?-168:a==3?32:a==4?-3:0;
    return j<0?-w:w;
}
template<int B,int Axis,bool Wide,int Order,bool CRT,bool DP4A>
__device__ void sweep_integer(const Field2<double>* input,Field2<double>* output) {
    namespace I=stencil::integer_tensor;
    constexpr int W=IntegerLayout<B>::W,E=Wide?W:B,divisor=Order==2?5040:840;
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3,warp=threadIdx.x/32,field=warp&1,pairs=blockDim.x/64;
    // The weights are the same for every group of lines: their operands are built once per sweep.
    const auto weights=[](int k,int col){return col<B?integer_weight(k-4-col,Order):0;};
    I::CrtWeights<11> residues;I::ExpansionWeights slices;
    if constexpr(CRT)I::crt_weights<11>(weights,residues);
    else I::expansion_weights<DP4A>(weights,divisor,slices);
    // As in sweep(): line offsets once per group, the field read directly, bounds checked only where needed.
    constexpr int KS=line_stride<W,Axis>,KC=line_stride<B,Axis>;
    const double* in=reinterpret_cast<const double*>(input)+field;
    double* out=reinterpret_cast<double*>(output)+field;
    for(int base=(warp/2)*16;base<E*E;base+=16*pairs) {
        const bool line0=base+g<E*E,line1=base+g+8<E*E;
        const int o0=line0?full_index<B,Axis,Wide>(base+g,0):0,o1=line1?full_index<B,Axis,Wide>(base+g+8,0):0;
        // This lane's four points of lines g and g+8; the line exponent comes from the largest exponent field of
        // the line, reduced over the four lanes that hold it.
        double v[2][4];int f0=0,f1=0;
        #pragma unroll
        for(int r=0;r<2;++r)
        #pragma unroll
        for(int j=0;j<4;++j) {
            const int k=4*t+j;
            const double value=(r?line1:line0)&&k<W?in[2*((r?o1:o0)+k*KS)]:0.0;
            v[r][j]=value;
            if(r)f1=max(f1,I::exponent_field(value));else f0=max(f0,I::exponent_field(value));
        }
        const int e0=I::line_exponent(stencil::tensor::group_max(f0)),e1=I::line_exponent(stencil::tensor::group_max(f1));
        double d[4]={};
        if constexpr(CRT)I::crt_line<11,divisor>(v,residues,e0,e1,d);
        else I::expansion_line<DP4A,divisor>(v,slices,e0,e1,d);
        const int c0=Wide?o0:compact_index<B,Axis>(base+g,0),c1=Wide?o1:(line1?compact_index<B,Axis>(base+g+8,0):0);
        #pragma unroll
        for(int i=0;i<4;++i) {
            const int r=i>=2,col=2*t+(i&1);
            if(col<B&&(r?line1:line0))out[2*(Wide?(r?c1:c0)+(4+col)*KS:(r?c1:c0)+col*KC)]=d[i];
        }
    }
    __syncthreads();
}
template<int B,class Model>
__device__ void add_integer_term(const Field2<double>* d,double* hp,double* hq,double* lp,double* lq,
    const Model* coeff,double inv,int axis,int sx,int sy,int sz,int bord,bool first) {
    for(int n=threadIdx.x;n<IntegerLayout<B>::N;n+=blockDim.x) {
        const int x=blockIdx.x*B+n%B+bord,y=blockIdx.y*B+(n/B)%B+bord,z=blockIdx.z*B+n/(B*B)+bord;
        const bool valid=x<sx-bord&&y<sy-bord&&z<sz-bord;
        const double c=valid?double(coeff[(z*sy+y)*sx+x]):0,p=d[n].x*inv,q=d[n].y*inv;
        if(first){hp[n]=c*p;hq[n]=c*q;lp[n]=p;lq[n]=q;}
        else{hp[n]+=c*p;hq[n]+=c*q;if(axis<3){lp[n]+=p;lq[n]+=q;}}
    }
    __syncthreads();
}
template<class Field,class Model,bool CRT=false,bool DP4A=false,int B=6>
__global__ void kernel_propagate_integer_tensor(int bord,double dt,int sx,int sy,int sz,
    double dxx,double dyy,double dzz,double dxy,double dxz,double dyz,
    const Model* cxx,const Model* cyy,const Model* czz,const Model* cxy,const Model* cyz,const Model* cxz,
    const Model* vpx,const Model* vpz,const Model* vsz,const Model* vpn,
    const Field2<Field>* wc,Field2<Field>* wp,std::uint32_t key,stencil::NumericDiagnostics* diagnostics=nullptr) {
    constexpr int W=IntegerLayout<B>::W,N=IntegerLayout<B>::N,V=IntegerLayout<B>::V;
    auto* input=dynamicShared<Field2<double>>();auto* temp=input+V;auto* d=temp+V;
    double* hp=reinterpret_cast<double*>(d+N);double* hq=hp+N;double* lp=hq+N;double* lq=lp+N;
    for(int n=threadIdx.x;n<V;n+=blockDim.x) {
        const int x=blockIdx.x*B+n%W+bord-4,y=blockIdx.y*B+(n/W)%W+bord-4,z=blockIdx.z*B+n/(W*W)+bord-4;
        input[n]=(x>=0&&x<sx&&y>=0&&y<sy&&z>=0&&z<sz)?convert<double>(wc[(z*sy+y)*sx+x]):Field2<double>{0,0};
    }
    __syncthreads();
    sweep_integer<B,0,false,2,CRT,DP4A>(input,d);add_integer_term<B>(d,hp,hq,lp,lq,cxx,dxx,0,sx,sy,sz,bord,true);
    sweep_integer<B,1,false,2,CRT,DP4A>(input,d);add_integer_term<B>(d,hp,hq,lp,lq,cyy,dyy,1,sx,sy,sz,bord,false);
    sweep_integer<B,2,false,2,CRT,DP4A>(input,d);add_integer_term<B>(d,hp,hq,lp,lq,czz,dzz,2,sx,sy,sz,bord,false);
    sweep_integer<B,0,true,1,CRT,DP4A>(input,temp);
    sweep_integer<B,1,false,1,CRT,DP4A>(temp,d);add_integer_term<B>(d,hp,hq,lp,lq,cxy,dxy,3,sx,sy,sz,bord,false);
    sweep_integer<B,2,false,1,CRT,DP4A>(temp,d);add_integer_term<B>(d,hp,hq,lp,lq,cxz,dxz,4,sx,sy,sz,bord,false);
    sweep_integer<B,1,true,1,CRT,DP4A>(input,temp);
    sweep_integer<B,2,false,1,CRT,DP4A>(temp,d);add_integer_term<B>(d,hp,hq,lp,lq,cyz,dyz,5,sx,sy,sz,bord,false);
    for(int n=threadIdx.x;n<N;n+=blockDim.x) {
        const int x=blockIdx.x*B+n%B+bord,y=blockIdx.y*B+(n/B)%B+bord,z=blockIdx.z*B+n/(B*B)+bord;
        if(x>=sx-bord||y>=sy-bord||z>=sz-bord)continue;
        const int i=(z*sy+y)*sx+x,si=((n/(B*B)+4)*W+(n/B)%B+4)*W+n%B+4;
        const double h2p=lp[n]-hp[n],h2q=lq[n]-hq[n];
        const double rp=double(vpx[i])*h2p+double(vpz[i])*hq[n]+double(vsz[i])*(hp[n]-hq[n]);
        const double rq=double(vpn[i])*h2p+double(vpz[i])*hq[n]-double(vsz[i])*(h2p-h2q);
        const auto old=convert<double>(wp[i]),cur=input[si];
        const Field2<double> raw{2*cur.x-old.x+rp*dt*dt,2*cur.y-old.y+rq*dt*dt};
        const auto stored=convert<Field>(raw);observe_field(diagnostics,raw,stored,cur);wp[i]=stored;
    }
}
} // namespace fletcher_tensor
