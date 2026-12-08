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
    // Threads per block. The shared tile leaves room for one block per SM, so the warps of the block are all that
    // the SM runs: with the 128 threads of the first version, four warps. A pair of warps takes sixteen lines of a
    // sweep (sweep() below); the widest sweeps have 256 lines per field. Measured on an RTX 4090 (120^3, 500 steps,
    // tc16): 1.24 s with 128 threads, 0.77 s with 256, 0.64 s with 512, 0.67 s with 768; 1024 threads times the
    // registers of these kernels (up to 101) exceed the 65536 registers of a block. Results do not depend on it.
    static constexpr int threads=512;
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
// Stride between consecutive points of a line along Axis, in a cube of side W (full tile) or B (compact output).
template<int Side,int Axis> inline constexpr int line_stride=Axis==0?1:Axis==1?Side:Side*Side;
// One sweep: every line of the tile along Axis times the banded weight matrix. A pair of warps (one per field)
// takes sixteen lines at a time; the pairs of the block share the groups of sixteen lines, so the block may have
// any multiple of 64 threads. Each line is computed by the same lane arithmetic whatever the block size.
// Addresses: the index of point k of a line is the line's offset plus k times the stride along Axis, so each lane
// computes the offsets of its two lines once per group and reads its field directly (a Field2<float> is two floats).
// Bounds checks are compiled only where a line or a column can fall outside the tile (16 lines per group, at most
// 16 points per line): with B = 8 every group and every column is inside it.
template<int B,int Axis,bool Wide,int Order,stencil::tensor::Kind K,bool Scalar,int Parts=1,int Products=9,bool QuantScalar=false>
__device__ void sweep(const Field2<float>* input,Field2<float>* output) {
    namespace T=stencil::tensor;
    constexpr int W=Layout<B>::W,E=Wide?W:B,KS=line_stride<W,Axis>,KC=line_stride<B,Axis>;
    constexpr bool all_lines=(E*E)%16==0,all_columns=W>=16,all_outputs=B>=8;
    constexpr float ws=(K==stencil::tensor::Kind::E4M3 || K==stencil::tensor::Kind::E5M2)?128.0f:1.0f;
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3,warp=threadIdx.x/32,field=warp&1,pairs=blockDim.x/64;
    const float* in=reinterpret_cast<const float*>(input)+field;
    float* out=reinterpret_cast<float*>(output)+field;
    float sum=0,moment=0;
    #pragma unroll
    for(int j=-4;j<=4;++j) {
        // 3×TF32 (Parts = 2 com TF32): os pesos efetivos são grande + pequeno, sem quantização aparente.
        // [Etapa 3] Com QuantScalar, os pesos são os da MMA de K (a aritmética dos Tensor Cores em CUDA Cores).
        const float w=quant<K,(Scalar && !QuantScalar) || Parts==3 || (K==stencil::tensor::Kind::TF32 && Parts==2)>(weight(j,Order)*ws)/ws;
        sum+=w;moment+=w*(Order==2?0.5f*j*j:float(j));
    }
    // The weights are the same for every group of lines: their fragments are built once per sweep.
    unsigned br[3][2]={};
    unsigned bt[2][4]={};  // [Etapa 3] TF32: os pesos de duas MMAs k8 (parte grande e, no 3×TF32, a pequena)
    if constexpr(!Scalar) {
        const auto weights=[&](int k,int col){return col<B?weight(k-4-col,Order)*ws:0.0f;};
        if constexpr(K==stencil::tensor::Kind::TF32) {
            if constexpr(Parts==2) {
                T::fragment_b_tf32([&](int k,int col){float big,small;T::tf32_split(weights(k,col),big,small);return big;},bt[0]);
                T::fragment_b_tf32([&](int k,int col){float big,small;T::tf32_split(weights(k,col),big,small);return small;},bt[1]);
            } else T::fragment_b_tf32(weights,bt[0]);
        } else if constexpr(Parts==3) {
            #pragma unroll
            for(int part=0;part<3;++part)T::fragment_b<K>([&](int k,int col){return T::bf16_component(weights(k,col),part);},br[part]);
        } else T::fragment_b<K>(weights,br[0]);
    }
    for(int base=(warp/2)*16;base<E*E;base+=16*pairs) {
        const bool line0=all_lines || base+g<E*E,line1=all_lines || base+g+8<E*E;
        const int o0=line0?full_index<B,Axis,Wide>(base+g,0):0,o1=line1?full_index<B,Axis,Wide>(base+g+8,0):0;
        const auto get=[&](int r,int k) {  // point k of line g (r = 0) or g + 8 (r = 1); 0 outside the tile
            if(!(r?line1:line0) || !(all_columns || k<W))return 0.0f;
            return in[2*((r?o1:o0)+k*KS)];
        };
        const float anchor0=get(0,4),anchor1=get(1,4);
        int e0=0,e1=0;
        bool normal=true;
        float d[4]={};
        if constexpr(Scalar && QuantScalar) {
            // [Etapa 3] A aritmética da MMA de K em CUDA Cores: a mesma normalização por linha (expoente do maior desvio),
            // operandos arredondados a K, produto exato e soma em FP32 por FMA, na ordem das colunas.
            float m0=0,m1=0;
            for(int k=0;k<W && k<16;++k){m0=fmaxf(m0,fabsf(get(0,k)-anchor0));m1=fmaxf(m1,fabsf(get(1,k)-anchor1));}
            e0=T::line_scale_exponent(m0);e1=T::line_scale_exponent(m1);
            normal=T::pow2_is_normal(-e0)&&T::pow2_is_normal(e0)&&T::pow2_is_normal(-e1)&&T::pow2_is_normal(e1);
            #pragma unroll
            for(int i=0;i<4;++i) {
                const int col=2*t+(i&1),r=i>=2;
                const float anchor=r?anchor1:anchor0;const int e=r?e1:e0;
                if(all_outputs || col<B)for(int k=0;k<W && k<16;++k) {
                    const float a=T::rounded<K>(normal?__fmul_rn(get(r,k)-anchor,T::pow2(-e)):T::scale_pow2(get(r,k)-anchor,-e));
                    d[i]=__fmaf_rn(a,T::rounded<K>(col<B?weight(k-4-col,Order)*ws:0.0f),d[i]);
                }
            }
        } else if constexpr(Scalar) {
            #pragma unroll
            for(int i=0;i<4;++i) {
                const int col=2*t+(i&1);
                if(all_outputs || col<B)for(int k=0;k<W;++k)d[i]+=(get(i>=2,k)-(i>=2?anchor1:anchor0))*weight(k-4-col,Order);
            }
        } else {
            // This lane's four points of lines g and g+8, relative to the line anchors. The line exponent is the
            // one of the largest magnitude of the line, reduced over the four lanes that hold it.
            float v[2][4],m0=0,m1=0;
            #pragma unroll
            for(int j=0;j<4;++j) {
                const int k=T::line_column<K>(t,j);
                v[0][j]=(all_columns || k<W)?get(0,k)-anchor0:0.0f;v[1][j]=(all_columns || k<W)?get(1,k)-anchor1:0.0f;
                m0=fmaxf(m0,fabsf(v[0][j]));m1=fmaxf(m1,fabsf(v[1][j]));
            }
            m0=T::group_max(m0);m1=T::group_max(m1);
            e0=T::line_scale_exponent(m0);e1=T::line_scale_exponent(m1);
            // Scaling by 2^-e here and by 2^e at the output: one range check per line instead of one per value.
            normal=T::pow2_is_normal(-e0)&&T::pow2_is_normal(e0)&&T::pow2_is_normal(-e1)&&T::pow2_is_normal(e1);
            if(normal) {
                const float s0=T::pow2(-e0),s1=T::pow2(-e1);
                #pragma unroll
                for(int j=0;j<4;++j){v[0][j]=__fmul_rn(v[0][j],s0);v[1][j]=__fmul_rn(v[1][j],s1);}
            } else {
                #pragma unroll
                for(int j=0;j<4;++j){v[0][j]=T::scale_pow2(v[0][j],-e0);v[1][j]=T::scale_pow2(v[1][j],-e1);}
            }
            if constexpr(K==stencil::tensor::Kind::TF32) {
                // [Etapa 3] TF32: duas MMAs m16n8k8 por faixa; no 3×TF32, grande·grande + grande·pequeno + pequeno·grande.
                if constexpr(Parts==2) {
                    float big[2][4],small[2][4];
                    #pragma unroll
                    for(int r=0;r<2;++r)
                    #pragma unroll
                    for(int j=0;j<4;++j)T::tf32_split(v[r][j],big[r][j],small[r][j]);
                    unsigned ab[8],as[8];
                    T::fragment_line_tf32(big,ab);T::fragment_line_tf32(small,as);
                    T::mma_tf32x3(ab,as,bt[0],bt[1],d);
                } else {
                    unsigned ar[8];
                    T::fragment_line_tf32(v,ar);
                    T::mma_tf32(ar,bt[0],d);
                }
            } else if constexpr(Parts==3) {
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
                if constexpr(Products==9) T::mma_bf16x9_fragments(ar,br,d);
                else T::mma_bf16xn_fragments<Products==3?1:2>(ar,br,d);  // [Etapa 3] BF16×3 e BF16×6
            } else {
                unsigned ar[4];
                T::fragment_line<K>(v,ar);
                T::mma_fragments<K>(ar,br[0],d);
            }
        }
        // Outputs: compact tile (non-wide sweeps) or the same full-tile line (wide sweeps), column 4 + col.
        const int c0=Wide?o0:compact_index<B,Axis>(base+g,0),c1=Wide?o1:(line1?compact_index<B,Axis>(base+g+8,0):0);
        #pragma unroll
        for(int i=0;i<4;++i) {
            const int r=i>=2,col=2*t+(i&1);
            if((all_outputs || col<B) && (r?line1:line0)) {
                float v=(Scalar && !QuantScalar)?d[i]:(normal?__fmul_rn(d[i],T::pow2(r?e1:e0)):T::scale_pow2(d[i],r?e1:e0))/ws;
                // Quantized D2 weights must annihilate constants. Normalize the
                // leading moment as well; this is an explicit numerical variant.
                v=(v-sum*(get(r,4+col)-(r?anchor1:anchor0)))/moment;
                out[2*(Wide?(r?c1:c0)+(4+col)*KS:(r?c1:c0)+col*KC)]=v;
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
template<class Field,class Model,stencil::tensor::Kind K,bool Scalar=false,bool SR=false,int Parts=1,int B=8,int Products=9,bool QuantScalar=false>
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
    sweep<B,0,false,2,K,Scalar,Parts,Products,QuantScalar>(input,d);add_term<B>(d,hp,hq,lp,lq,cxx,dxx,0,sx,sy,sz,bord,true);
    sweep<B,1,false,2,K,Scalar,Parts,Products,QuantScalar>(input,d);add_term<B>(d,hp,hq,lp,lq,cyy,dyy,1,sx,sy,sz,bord,false);
    sweep<B,2,false,2,K,Scalar,Parts,Products,QuantScalar>(input,d);add_term<B>(d,hp,hq,lp,lq,czz,dzz,2,sx,sy,sz,bord,false);
    sweep<B,0,true,1,K,Scalar,Parts,Products,QuantScalar>(input,temp);
    sweep<B,1,false,1,K,Scalar,Parts,Products,QuantScalar>(temp,d);add_term<B>(d,hp,hq,lp,lq,cxy,dxy,3,sx,sy,sz,bord,false);
    sweep<B,2,false,1,K,Scalar,Parts,Products,QuantScalar>(temp,d);add_term<B>(d,hp,hq,lp,lq,cxz,dxz,4,sx,sy,sz,bord,false);
    sweep<B,1,true,1,K,Scalar,Parts,Products,QuantScalar>(input,temp);
    sweep<B,2,false,1,K,Scalar,Parts,Products,QuantScalar>(temp,d);add_term<B>(d,hp,hq,lp,lq,cyz,dyz,5,sx,sy,sz,bord,false);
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
