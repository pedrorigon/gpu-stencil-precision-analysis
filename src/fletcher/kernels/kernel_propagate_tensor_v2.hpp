#pragma once
// [ADAPTAÇÃO] Versão 2 dos kernels de Tensor Core do Fletcher (tc16v2 e tci8fp64v2; docs/06, DEC-048). A aritmética é a
// das versões 1 (kernel_propagate_tensor.hpp e kernel_propagate_integer_tensor.hpp), operando por operando; muda só a
// organização da memória compartilhada, guiada pelos perfis do Nsight Compute na tupi3 (16/11/2026), em que as versões
// 1 faziam de 4,3 a 5,8 acessos efetivos por instrução de memória compartilhada (conflitos de banco) e esperavam mais
// nas barreiras do que em qualquer outra coisa:
// - p e q em planos separados, com linhas e planos preenchidos: as linhas que um warp lê juntas caem em bancos
//   distintos. Os passos vêm de um modelo exato dos acessos de cada varredura (de 5,15 para 1,49 acessos por
//   instrução no kernel de ponto flutuante; de 6,54 para 2,68 no de 64 bits, cujo preenchimento é o maior que cabe);
// - cada thread acumula os termos do seu ponto em registradores: o bloco tem uma thread por ponto (o de ponto
//   flutuante, exatamente uma; o inteiro, 512 threads para 216 pontos), sem a memória compartilhada dos acumuladores
//   nem a barreira depois de cada termo;
// - a saída das varreduras alterna entre dois buffers: um termo lê o seu enquanto a varredura seguinte escreve no
//   outro, e a barreira do fim de cada varredura basta (9 barreiras por bloco, eram 15).
// Os estados finais têm de ser idênticos bit a bit aos das versões 1 (tests/correctness/test_precision_v2.py).
//
// Versão 3 do kernel de ponto flutuante (tc16v3; DEC-048): a versão 2 com três mudanças que também não mudam nenhum
// bit, guiadas pelo perfil por instrução da versão 1 (ncu, tupi3, 16/11/2026):
// - a divisão pelo momento, no fim de cada varredura, deixa o zero de fora: com dividendo zero, a divisão do compilador
//   cai no caminho lento, e o campo de ondas é zero na maior parte da malha (24% das instruções executadas da versão 1);
// - os coeficientes e o campo anterior do ponto são lidos antes do ladrilho, e a espera por eles fica escondida atrás da
//   carga dele, em vez de parar cada termo e o fim do kernel (cerca de um terço das amostras de espera da versão 1);
// - a carga do ladrilho desenrolada: as oito leituras de cada thread saem juntas.
//
// Versão 4 (tc16v4; DEC-048): a versão 3 com as varreduras independentes na mesma fase, repartidas entre todos os warps
// (as três segundas derivadas; depois, as duas que leem o temporário da primeira varredura larga). Nas fases curtas da
// versão 3, só metade dos warps tinha linhas, e a outra metade esperava na barreira; agora são 6 barreiras, eram 9. Um
// terceiro buffer de saída compacta (4 KB) guarda a terceira derivada da fase; a ordem dos termos de cada ponto não muda.
//
// Versão 5 (tc16v5; DEC-048): a versão 4 sem as linhas das varreduras largas que nenhum termo cruzado lê. Ao longo de
// x, só as 192 linhas com z ou y dentro do bloco (eram 256); ao longo de y, só as 128 com x dentro do bloco (eram 256).
// As outras gravavam em lugares do temporário que as varreduras seguintes não leem.
//
// Versão 6 (tc16v6; DEC-048): a versão 5 sem a divisão nem o desvio do fim de cada varredura, e com a carga do ladrilho
// em leituras de 16 bytes. O momento das varreduras de 16 bits é a constante 1 - 2^-12, e o quociente sai de um par de
// recíprocos com os mesmos bits da divisão IEEE (moment_division.hpp, com teste exaustivo dos 2^32 valores); no perfil
// da versão 5 (tupi1, 16/11), o desvio que pulava o zero divergia quando parte das linhas era zero. Cada thread lê 4
// pontos vizinhos em x de uma vez, em vez de um: a fila de leituras globais saturava (lg_throttle) na carga do
// ladrilho, que tinha 28,6% das amostras de espera.
//
// Versão 7 (tc16v7; DEC-048): a versão 6 com o mínimo de um bloco por SM no __launch_bounds__. Sem ele, o ptxas (CUDA
// 12.9) mira dois blocos de 512 threads e limita o kernel a 64 registradores, com 84 bytes de derramamento por thread,
// embora a memória compartilhada já limite o SM a um bloco; com ele, 80 registradores e nenhum derramamento.
//
// Versão 8 (tc16v8; DEC-048): a versão 5 com dois blocos por SM (a 6 ficou mais lenta que a 5 na tupi1, e a 8 parte das
// escolhas da 5). Até aqui, cada bloco usava 95 KB de memória compartilhada, e o SM só tinha um bloco: as barreiras e a
// carga do ladrilho não se sobrepunham a nada (no perfil da versão 5, 28,6% das amostras de espera estavam na carga).
// Agora o bloco usa 47.872 bytes. O ladrilho de entrada fica em FP16, exato porque o estado do tc16 já é FP16: os
// mesmos floats que as outras versões guardavam saem da conversão na leitura. O temporário só guarda x em [4, 12), as
// colunas que as varreduras largas gravam. Os passos dos dois vêm do modelo exato dos acessos (bank_model_v8.py): 1,65
// acesso por instrução de memória compartilhada. O __launch_bounds__ pede dois blocos de 512 threads por SM, o que
// limita o kernel a 64 registradores, e o driver pede a divisão do SM com o máximo de memória compartilhada.
//
// Versão 3 do kernel inteiro (tci8fp64v3; DEC-048): as mudanças das versões 3 a 5 do kernel de 16 bits aplicadas a ele,
// com a aritmética de cada linha intacta. No perfil do tci8fp64v2 (tupi1, 16/11), a maior espera era a barreira (4,0
// dos 10,8 ciclos por instrução): o bloco tem 512 threads para 216 pontos, e as varreduras curtas (36 linhas por campo)
// só ocupavam 6 dos 16 warps. Agora os coeficientes e o campo anterior do ponto são lidos antes do ladrilho, a carga
// dele é desenrolada, as varreduras independentes rodam na mesma fase (6 barreiras, eram 9) e as varreduras largas só
// calculam as linhas que os termos cruzados leem (132 e 84 de 196). O terceiro buffer de saída pede o preenchimento
// (14, 199), com 99.520 bytes: mais acessos por instrução de memória compartilhada (3,44 no modelo exato, eram 2,68), num
// kernel em que essas instruções são menos de 1% das executadas. E o mínimo de um bloco por SM no __launch_bounds__:
// sem ele, o ptxas (CUDA 12.9) mira dois blocos de 512 threads, limita o kernel a 64 registradores e derrama o resto na
// memória local (176 bytes de pilha nesta versão), embora a memória compartilhada já limite o SM a um bloco; com ele,
// 109 registradores e nenhum derramamento.
//
// Versão 4 do kernel inteiro (tci8fp64v4; DEC-048): a versão 3 com os temporários compactos, um para cada varredura larga
// (só x em [4, 10)), e por isso as duas varreduras largas na mesma fase e as três derivadas sobre os temporários em outra:
// 4 barreiras (eram 6) e 6 voltas das tarefas pelos 16 warps (eram 7). Com os temporários menores, o ladrilho volta ao
// preenchimento 15 x 210 da versão 2, de menos conflitos de banco: 89.216 bytes por bloco.
//
// Versão 5 do kernel inteiro (tci8fp64v5; DEC-048): a versão 4 com a quantização Q56 e o quociente reconstruído de
// integer_rounding.hpp, os mesmos bits por menos instruções. No perfil do tci8fp64v3 nos passos 11 e 301 da c248 (tupi1
// e tupi2, 16 e 17/11), as instruções por ponto passavam de 529 a 770 conforme o campo de ondas se enchia, e o
// crescimento vinha todo dessas duas funções: o quociente, de 13,7 para 198,8 (a divisão longa de cada valor não nulo),
// e a quantização, de 58,0 para 114,3 (dois caminhos que divergem no warp).
#include <cstdint>
#include <cstring>
#include <type_traits>
#include <cuda_fp16.h>
#include "kernel_propagate_integer_tensor.hpp"
#include "moment_division.hpp"

namespace fletcher_tensor::v2 {
// O ladrilho em memória compartilhada: o cubo de lado W (o bloco B e o halo de 4 de cada lado), um plano por campo, com
// passo de linha PX e de plano PP, em elementos.
template<int B,int PX,int PP> struct Tile {
    static constexpr int W=B+8,N=B*B*B,plane=W*PP;
    static_assert(PX>=W && PP>=W*PX,"o preenchimento não cobre o ladrilho");
    __host__ __device__ static constexpr int at(int z,int y,int x){return z*PP+y*PX+x;}
    template<int Axis> static constexpr int stride=Axis==0?1:Axis==1?PX:PP;
    // O ponto k = 0 da linha `row` de uma varredura ao longo de Axis: as linhas de full_index (versão 1).
    template<int Axis,bool Wide> __device__ static int line(int row) {
        constexpr int E=Wide?W:B,S=Wide?0:4;
        const int a=row%E+S,b=row/E+S;
        if constexpr(Axis==0)return at(b,a,0);
        if constexpr(Axis==1)return at(b,0,a);
        return at(0,b,a);
    }
};
using FloatTile=Tile<8,20,324>;
// O mesmo ladrilho, só com as linhas largas que os termos cruzados leem (versão 5): ao longo de x, as 128 com z no bloco
// e as 64 com y no bloco e z no halo; ao longo de y, as 128 com x no bloco.
struct NeededFloatTile:FloatTile {
    template<int Axis> static constexpr int rows=Axis==0?192:128;
    template<int Axis,bool Wide> __device__ static int line(int row) {
        static_assert(Wide && (Axis==0 || Axis==1),"só as varreduras largas de x e de y alimentam termos cruzados");
        if constexpr(Axis==0) {
            if(row<128)return at(4+row/16,row%16,0);
            const int r=row-128,z=r/8;
            return at(z<4?z:z+8,4+r%8,0);
        } else return at(row/8,0,4+row%8);
    }
};
struct FloatLayout {
    static constexpr int B=8,N=FloatTile::N,threads=N;
    // Entrada e temporário (dois planos cada) e a saída compacta dupla (dois buffers de p e q).
    static constexpr size_t bytes=(2*2*size_t(FloatTile::plane)+2*2*size_t(N))*sizeof(float);
};
// A versão 4: um terceiro buffer de saída compacta, para as três segundas derivadas na mesma fase.
struct FloatLayoutV4:FloatLayout {
    static constexpr size_t bytes=FloatLayout::bytes+2*size_t(N)*sizeof(float);
};
// A versão 8: o ladrilho de entrada em FP16 (passos em meias palavras), as linhas largas lidas depois sobre ele e o
// temporário compacto (só x em [4, 12), em floats), com os passos do modelo exato dos acessos (bank_model_v8.py).
using HalfTile=Tile<8,18,292>;
template<class Base> struct NeededLines:Base {
    template<int Axis> static constexpr int rows=Axis==0?192:128;
    template<int Axis,bool Wide> __device__ static int line(int row) {
        static_assert(Wide && (Axis==0 || Axis==1),"só as varreduras largas de x e de y alimentam termos cruzados");
        if constexpr(Axis==0) {
            if(row<128)return Base::at(4+row/16,row%16,0);
            const int r=row-128,z=r/8;
            return Base::at(z<4?z:z+8,4+r%8,0);
        } else return Base::at(row/8,0,4+row%8);
    }
};
using NeededHalfTile=NeededLines<HalfTile>;
struct TempTileV8 {
    static constexpr int W=16,PX=8,PP=132,plane=W*PP;
    __host__ __device__ static constexpr int at(int z,int y,int xc){return z*PP+y*PX+xc;}
    template<int Axis> static constexpr int stride=Axis==0?1:Axis==1?PX:PP;
    // As varreduras curtas que leem o temporário (ao longo de y e de z): as linhas de Tile::line, com x deslocado de 4.
    template<int Axis,bool Wide> __device__ static int line(int row) {
        static_assert(!Wide && Axis!=0,"o temporário só é lido ao longo de y e de z");
        const int a=row%8,b=row/8+4;
        if constexpr(Axis==1)return at(b,0,a);
        return at(0,b,a);
    }
    // Onde a varredura larga grava a linha row de NeededLines: o ponto 4 + col da linha fica na coluna col.
    template<int Axis> __device__ static int wide_out(int row) {
        if constexpr(Axis==0) {
            if(row<128)return at(4+row/16,row%16,0);
            const int r=row-128,z=r/8;
            return at(z<4?z:z+8,4+r%8,0);
        } else return at(row/8,4,row%8);
    }
};
struct FloatLayoutV8 {
    static constexpr int B=8,N=FloatTile::N,threads=N;
    static constexpr size_t bytes=2*size_t(HalfTile::plane)*sizeof(__half)+2*size_t(TempTileV8::plane)*sizeof(float)+
                                  3*2*size_t(N)*sizeof(float);
};
static_assert(FloatLayoutV8::bytes==47872 && 2*(FloatLayoutV8::bytes+1024)<=102400,"dois blocos por SM");

// O valor do ladrilho como float: o FP16 da versão 8 vira o mesmo float que a carga das outras versões guardava.
__device__ __forceinline__ float to_float(float v){return v;}
__device__ __forceinline__ float to_float(__half v){return __half2float(v);}
using IntegerTile=Tile<6,15,210>;
struct IntegerLayout {
    static constexpr int B=6,N=IntegerTile::N,threads=512;
    static constexpr size_t bytes=(2*2*size_t(IntegerTile::plane)+2*2*size_t(N))*sizeof(double);
};
// O ladrilho da versão 3 do kernel inteiro (cabem três buffers de saída) e o mesmo só com as linhas largas que os termos
// cruzados leem: ao longo de x, as 84 com z no bloco e as 48 com y no bloco e z no halo; ao longo de y, as 84 com x no
// bloco.
using IntegerTileV3=Tile<6,14,199>;
struct NeededIntegerTileV3:IntegerTileV3 {
    template<int Axis> static constexpr int rows=Axis==0?132:84;
    template<int Axis,bool Wide> __device__ static int line(int row) {
        static_assert(Wide && (Axis==0 || Axis==1),"só as varreduras largas de x e de y alimentam termos cruzados");
        if constexpr(Axis==0) {
            if(row<84)return at(4+row/14,row%14,0);
            const int r=row-84,z=r/6;
            return at(z<4?z:z+6,4+r%6,0);
        } else return at(row/6,0,4+row%6);
    }
};
struct IntegerLayoutV3 {
    static constexpr int B=6,N=IntegerTileV3::N,threads=512;
    // Entrada e temporário (dois planos cada) e três buffers de saída compacta.
    static constexpr size_t bytes=(2*2*size_t(IntegerTileV3::plane)+3*2*size_t(N))*sizeof(double);
};
// A versão 4 do kernel inteiro: as linhas largas lidas depois, no ladrilho da versão 2 (de lado W = B + 8), e os
// temporários compactos, só com x em [4, 10): o da varredura larga em x guarda y inteiro (Y0 = 0); o da varredura larga em
// y, só y em [4, 10) (Y0 = 4).
template<class Base> struct NeededLinesOf:Base {
    static constexpr int Bn=Base::W-8,Wn=Base::W;
    template<int Axis> static constexpr int rows=Axis==0?Bn*Wn+(Wn-Bn)*Bn:Wn*Bn;
    template<int Axis,bool Wide> __device__ static int line(int row) {
        static_assert(Wide && (Axis==0 || Axis==1),"só as varreduras largas de x e de y alimentam termos cruzados");
        if constexpr(Axis==0) {
            if(row<Bn*Wn)return Base::at(4+row/Wn,row%Wn,0);
            const int r=row-Bn*Wn,z=r/Bn;
            return Base::at(z<4?z:z+Bn,4+r%Bn,0);
        } else return Base::at(row/Bn,0,4+row%Bn);
    }
};
using NeededIntegerTile=NeededLinesOf<IntegerTile>;
template<int PX,int PP,int Y0> struct IntegerTemp {
    static constexpr int B=6,W=B+8,plane=W*PP;
    __host__ __device__ static constexpr int at(int z,int yc,int xc){return z*PP+yc*PX+xc;}
    template<int Axis> static constexpr int stride=Axis==0?1:Axis==1?PX:PP;
    // As varreduras curtas que leem o temporário: ao longo de y (só o de Y0 = 0) e de z, com x e y deslocados.
    template<int Axis,bool Wide> __device__ static int line(int row) {
        static_assert(!Wide && Axis!=0 && (Axis==2 || Y0==0),"o temporário só é lido ao longo de y (inteiro) e de z");
        const int a=row%B,b=row/B+4;
        if constexpr(Axis==1)return at(b,0,a);
        return at(0,b-Y0,a);
    }
    // Onde a varredura larga grava a linha row de NeededLinesOf: o ponto 4 + col da linha fica na coluna col.
    template<int Axis> __device__ static int wide_out(int row) {
        if constexpr(Axis==0) {
            if(row<B*W)return at(4+row/W,row%W,0);
            const int r=row-B*W,z=r/B;
            return at(z<4?z:z+B,4+r%B,0);
        } else return at(row/B,4-Y0,row%B);
    }
};
using IntegerTempX=IntegerTemp<7,99,0>;  // z e y inteiros, x em [4, 10)
using IntegerTempY=IntegerTemp<7,43,4>;  // z inteiro, y e x em [4, 10)
struct IntegerLayoutV4 {
    static constexpr int B=6,N=IntegerTile::N,threads=512;
    static constexpr size_t bytes=(2*size_t(IntegerTile::plane)+2*size_t(IntegerTempX::plane)+2*size_t(IntegerTempY::plane)+
                                   3*2*size_t(N))*sizeof(double);
};
static_assert(FloatLayout::bytes<=101376 && FloatLayoutV4::bytes<=101376 && IntegerLayout::bytes<=101376 &&
              IntegerLayoutV3::bytes<=101376 && IntegerLayoutV4::bytes==89216,"memória compartilhada além do limite do sm_89");

// sweep() da versão 1 com os endereços do ladrilho preenchido: input e output apontam para os dois planos (p, q) de
// uma área; cada warp do par lê e escreve o plano do seu campo. SkipZero (versão 3) tira o dividendo zero da divisão.
// Tasked (versão 4): o warp faz só a tarefa dada (o campo task_field e os grupos de 16 linhas de task_first em diante, de
// task_stride em task_stride) e não para na barreira do fim; quem chama reparte as tarefas e sincroniza. Needed (versão
// 5, só nas varreduras largas): só as linhas que os termos cruzados leem (NeededFloatTile). PairDivision (versão 6): o
// quociente pelo momento sem divisão nem desvio (stencil::moment_quotient). InTile, OutTile e InElem (versão 8): o
// ladrilho e o tipo da entrada (HalfTile em FP16 ou o temporário compacto) e onde a varredura larga grava (TempTileV8).
template<int Axis,bool Wide,int Order,stencil::tensor::Kind K,bool Scalar,int Parts=1,bool SkipZero=false,bool Tasked=false,
         bool Needed=false,bool PairDivision=false,class InTile=void,class OutTile=void,class InElem=float>
__device__ void sweep(const InElem* input,float* output,int task_field=0,int task_first=0,int task_stride=0) {
    namespace T=stencil::tensor;
    using L=std::conditional_t<std::is_void_v<InTile>,std::conditional_t<Needed,NeededFloatTile,FloatTile>,InTile>;
    using O=std::conditional_t<std::is_void_v<OutTile>,L,OutTile>;
    constexpr bool own_output=!std::is_void_v<OutTile>;
    constexpr int B=FloatLayout::B,W=L::W,E=Wide?W:B,KS=L::template stride<Axis>,KC=line_stride<B,Axis>;
    constexpr int rows=Needed?NeededFloatTile::rows<Axis>:E*E;
    constexpr bool all_lines=rows%16==0,all_columns=W>=16,all_outputs=B>=8;
    constexpr float ws=(K==stencil::tensor::Kind::E4M3 || K==stencil::tensor::Kind::E5M2)?128.0f:1.0f;
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3,warp=threadIdx.x/32,field=Tasked?task_field:warp&1,pairs=blockDim.x/64;
    const InElem* in=input+field*L::plane;
    float* out=output+field*(Wide?O::plane:FloatLayout::N);
    float sum=0,moment=0;
    #pragma unroll
    for(int j=-4;j<=4;++j) {
        const float w=quant<K,Scalar || Parts==3>(weight(j,Order)*ws)/ws;
        sum+=w;moment+=w*(Order==2?0.5f*j*j:float(j));
    }
    unsigned br[3][2]={};
    if constexpr(!Scalar) {
        const auto weights=[&](int k,int col){return col<B?weight(k-4-col,Order)*ws:0.0f;};
        if constexpr(Parts==3) {
            #pragma unroll
            for(int part=0;part<3;++part)T::fragment_b<K>([&](int k,int col){return T::bf16_component(weights(k,col),part);},br[part]);
        } else T::fragment_b<K>(weights,br[0]);
    }
    for(int base=Tasked?task_first:(warp/2)*16;base<rows;base+=Tasked?task_stride:16*pairs) {
        const bool line0=all_lines || base+g<rows,line1=all_lines || base+g+8<rows;
        const int o0=line0?L::template line<Axis,Wide>(base+g):0,o1=line1?L::template line<Axis,Wide>(base+g+8):0;
        const auto get=[&](int r,int k) {
            if(!(r?line1:line0) || !(all_columns || k<W))return 0.0f;
            return to_float(in[(r?o1:o0)+k*KS]);
        };
        const float anchor0=get(0,4),anchor1=get(1,4);
        int e0=0,e1=0;
        bool normal=true;
        float d[4]={};
        if constexpr(Scalar) {
            #pragma unroll
            for(int i=0;i<4;++i) {
                const int col=2*t+(i&1);
                if(all_outputs || col<B)for(int k=0;k<W;++k)d[i]+=(get(i>=2,k)-(i>=2?anchor1:anchor0))*weight(k-4-col,Order);
            }
        } else {
            float v[2][4],m0=0,m1=0;
            #pragma unroll
            for(int j=0;j<4;++j) {
                const int k=T::line_column<K>(t,j);
                v[0][j]=(all_columns || k<W)?get(0,k)-anchor0:0.0f;v[1][j]=(all_columns || k<W)?get(1,k)-anchor1:0.0f;
                m0=fmaxf(m0,fabsf(v[0][j]));m1=fmaxf(m1,fabsf(v[1][j]));
            }
            m0=T::group_max(m0);m1=T::group_max(m1);
            e0=T::line_scale_exponent(m0);e1=T::line_scale_exponent(m1);
            normal=T::pow2_is_normal(-e0)&&T::pow2_is_normal(e0)&&T::pow2_is_normal(-e1)&&T::pow2_is_normal(e1);
            if(normal) {
                const float s0=T::pow2(-e0),s1=T::pow2(-e1);
                #pragma unroll
                for(int j=0;j<4;++j){v[0][j]=__fmul_rn(v[0][j],s0);v[1][j]=__fmul_rn(v[1][j],s1);}
            } else {
                #pragma unroll
                for(int j=0;j<4;++j){v[0][j]=T::scale_pow2(v[0][j],-e0);v[1][j]=T::scale_pow2(v[1][j],-e1);}
            }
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
                T::mma_bf16x9_fragments(ar,br,d);
            } else {
                unsigned ar[4];
                T::fragment_line<K>(v,ar);
                T::mma_fragments<K>(ar,br[0],d);
            }
        }
        int c0,c1;
        if constexpr(own_output) {
            c0=Wide?O::template wide_out<Axis>(base+g):compact_index<B,Axis>(base+g,0);
            c1=line1?(Wide?O::template wide_out<Axis>(base+g+8):compact_index<B,Axis>(base+g+8,0)):0;
        } else {
            c0=Wide?o0:compact_index<B,Axis>(base+g,0);c1=Wide?o1:(line1?compact_index<B,Axis>(base+g+8,0):0);
        }
        #pragma unroll
        for(int i=0;i<4;++i) {
            const int r=i>=2,col=2*t+(i&1);
            if((all_outputs || col<B) && (r?line1:line0)) {
                float v=Scalar?d[i]:(normal?__fmul_rn(d[i],T::pow2(r?e1:e0)):T::scale_pow2(d[i],r?e1:e0))/ws;
                if constexpr(PairDivision) {
                    v=stencil::moment_quotient(v-sum*(get(r,4+col)-(r?anchor1:anchor0)),moment);
                } else if constexpr(SkipZero) {
                    // Com m > 0, 0/m é o próprio dividendo, com o mesmo sinal; qualquer outro caso divide como antes.
                    const float numerator=v-sum*(get(r,4+col)-(r?anchor1:anchor0));
                    if(numerator!=0.0f || !(moment>0.0f))v=numerator/moment;
                    else v=numerator;
                } else v=(v-sum*(get(r,4+col)-(r?anchor1:anchor0)))/moment;
                if constexpr(own_output)out[Wide?(r?c1:c0)+col*O::template stride<Axis>:(r?c1:c0)+col*KC]=v;
                else out[Wide?(r?c1:c0)+(4+col)*KS:(r?c1:c0)+col*KC]=v;
            }
        }
    }
    if constexpr(!Tasked)__syncthreads();
}

// sweep_integer() da versão 1 com os endereços do ladrilho preenchido (planos de doubles). Tile, Tasked e Needed (versão
// 3 do kernel inteiro): o ladrilho (IntegerTileV3), o modo por tarefas e as linhas largas lidas depois, como em sweep().
// InTile e OutTile (versão 4): o ladrilho da entrada (com as linhas lidas depois ou um temporário compacto) e onde a
// varredura larga grava. Fast (versão 5): a quantização e o quociente de integer_rounding.hpp, com os mesmos bits.
template<int Axis,bool Wide,int Order,bool CRT,bool DP4A,bool Tasked=false,bool Needed=false,class Base=IntegerTile,
         class InTile=void,class OutTile=void,bool Fast=false>
__device__ void sweep_integer(const double* input,double* output,int task_field=0,int task_first=0,int task_stride=0) {
    namespace I=stencil::integer_tensor;
    using L=std::conditional_t<std::is_void_v<InTile>,std::conditional_t<Needed,NeededIntegerTileV3,Base>,InTile>;
    using O=std::conditional_t<std::is_void_v<OutTile>,L,OutTile>;
    constexpr bool own_output=!std::is_void_v<OutTile>;
    constexpr int B=IntegerLayout::B,W=L::W,E=Wide?W:B,divisor=Order==2?5040:840;
    constexpr int rows=Needed?NeededIntegerTileV3::rows<Axis>:E*E;
    const int lane=threadIdx.x&31,g=lane/4,t=lane&3,warp=threadIdx.x/32,field=Tasked?task_field:warp&1,pairs=blockDim.x/64;
    const auto weights=[](int k,int col){return col<B?integer_weight(k-4-col,Order):0;};
    I::CrtWeights<11> residues;I::ExpansionWeights slices;
    if constexpr(CRT)I::crt_weights<11>(weights,residues);
    else I::expansion_weights<DP4A>(weights,divisor,slices);
    constexpr int KS=L::template stride<Axis>,KC=line_stride<B,Axis>;
    const double* in=input+field*L::plane;
    double* out=output+field*(Wide?O::plane:IntegerLayout::N);
    for(int base=Tasked?task_first:(warp/2)*16;base<rows;base+=Tasked?task_stride:16*pairs) {
        const bool line0=base+g<rows,line1=base+g+8<rows;
        const int o0=line0?L::template line<Axis,Wide>(base+g):0,o1=line1?L::template line<Axis,Wide>(base+g+8):0;
        double v[2][4];int f0=0,f1=0;
        #pragma unroll
        for(int r=0;r<2;++r)
        #pragma unroll
        for(int j=0;j<4;++j) {
            const int k=4*t+j;
            const double value=(r?line1:line0)&&k<W?in[(r?o1:o0)+k*KS]:0.0;
            v[r][j]=value;
            if(r)f1=max(f1,I::exponent_field(value));else f0=max(f0,I::exponent_field(value));
        }
        const int e0=I::line_exponent(stencil::tensor::group_max(f0)),e1=I::line_exponent(stencil::tensor::group_max(f1));
        double d[4]={};
        if constexpr(CRT)I::crt_line<11,divisor>(v,residues,e0,e1,d);
        else I::expansion_line<DP4A,divisor,Fast>(v,slices,e0,e1,d);
        int c0,c1;
        if constexpr(own_output) {
            c0=Wide?O::template wide_out<Axis>(base+g):compact_index<B,Axis>(base+g,0);
            c1=line1?(Wide?O::template wide_out<Axis>(base+g+8):compact_index<B,Axis>(base+g+8,0)):0;
        } else {
            c0=Wide?o0:compact_index<B,Axis>(base+g,0);c1=Wide?o1:(line1?compact_index<B,Axis>(base+g+8,0):0);
        }
        #pragma unroll
        for(int i=0;i<4;++i) {
            const int r=i>=2,col=2*t+(i&1);
            if(col<B&&(r?line1:line0)) {
                if constexpr(own_output)out[Wide?(r?c1:c0)+col*O::template stride<Axis>:(r?c1:c0)+col*KC]=d[i];
                else out[Wide?(r?c1:c0)+(4+col)*KS:(r?c1:c0)+col*KC]=d[i];
            }
        }
    }
    if constexpr(!Tasked)__syncthreads();
}

// add_term() e add_integer_term() da versão 1 para o ponto desta thread: d são os dois planos (p, q) da saída compacta;
// os acumuladores ficam em registradores. Threads além do último ponto do bloco não acumulam nada.
template<int B,class Real,class Model>
__device__ __forceinline__ void add_term(const Real* d,Real& hp,Real& hq,Real& lp,Real& lq,const Model* coeff,Real inv,
    int axis,int sx,int sy,int sz,int bord,bool first) {
    constexpr int N=B*B*B;
    const int n=threadIdx.x;
    if(n>=N)return;
    const int x=blockIdx.x*B+n%B+bord,y=blockIdx.y*B+(n/B)%B+bord,z=blockIdx.z*B+n/(B*B)+bord;
    const bool valid=x<sx-bord && y<sy-bord && z<sz-bord;
    const int i=(z*sy+y)*sx+x;
    const Real c=valid?Real(coeff[i]):Real(0),p=d[n]*inv,q=d[N+n]*inv;
    if(first){hp=c*p;hq=c*q;lp=p;lq=q;}
    else {hp+=c*p;hq+=c*q;if(axis<3){lp+=p;lq+=q;}}
}

// add_term() com o coeficiente já lido (versão 3): c é zero fora da malha útil, como lá.
template<int B,class Real>
__device__ __forceinline__ void add_loaded_term(const Real* d,Real& hp,Real& hq,Real& lp,Real& lq,Real c,Real inv,int axis,
    bool first) {
    constexpr int N=B*B*B;
    const int n=threadIdx.x;
    if(n>=N)return;
    const Real p=d[n]*inv,q=d[N+n]*inv;
    if(first){hp=c*p;hq=c*q;lp=p;lq=q;}
    else {hp+=c*p;hq+=c*q;if(axis<3){lp+=p;lq+=q;}}
}

template<class Field,class Model,stencil::tensor::Kind K,bool Scalar=false,bool SR=false,int Parts=1>
__global__ void __launch_bounds__(FloatLayout::threads) kernel_propagate_tensor_v2(int bord,float dt,int sx,int sy,int sz,
    float dxx,float dyy,float dzz,float dxy,float dxz,float dyz,
    const Model* cxx,const Model* cyy,const Model* czz,const Model* cxy,const Model* cyz,const Model* cxz,
    const Model* vpx,const Model* vpz,const Model* vsz,const Model* vpn,
    const Field2<Field>* wc,Field2<Field>* wp,std::uint32_t key,stencil::NumericDiagnostics* diagnostics=nullptr) {
    using L=FloatTile;
    constexpr int B=FloatLayout::B,W=L::W,N=FloatLayout::N,V=W*W*W;
    static_assert(FloatLayout::threads==N,"uma thread por ponto do bloco");
    float* input=dynamicShared<float>();float* temp=input+2*L::plane;float* d0=temp+2*L::plane;float* d1=d0+2*N;
    const float2* no_scales=nullptr;
    for(int n=threadIdx.x;n<V;n+=blockDim.x) {
        const int lx=n%W,ly=(n/W)%W,lz=n/(W*W);
        const int x=blockIdx.x*B+lx+bord-4,y=blockIdx.y*B+ly+bord-4,z=blockIdx.z*B+lz+bord-4;
        const Field2<float> v=(x>=0&&x<sx&&y>=0&&y<sy&&z>=0&&z<sz)?fletcher_bfp::load(wc,no_scales,x,y,z,sx,sy,sz,bord):Field2<float>{0,0};
        const int s=L::at(lz,ly,lx);input[s]=v.x;input[L::plane+s]=v.y;
    }
    __syncthreads();
    float hp=0,hq=0,lp=0,lq=0;
    sweep<0,false,2,K,Scalar,Parts>(input,d0);add_term<B>(d0,hp,hq,lp,lq,cxx,dxx,0,sx,sy,sz,bord,true);
    sweep<1,false,2,K,Scalar,Parts>(input,d1);add_term<B>(d1,hp,hq,lp,lq,cyy,dyy,1,sx,sy,sz,bord,false);
    sweep<2,false,2,K,Scalar,Parts>(input,d0);add_term<B>(d0,hp,hq,lp,lq,czz,dzz,2,sx,sy,sz,bord,false);
    sweep<0,true,1,K,Scalar,Parts>(input,temp);
    sweep<1,false,1,K,Scalar,Parts>(temp,d1);add_term<B>(d1,hp,hq,lp,lq,cxy,dxy,3,sx,sy,sz,bord,false);
    sweep<2,false,1,K,Scalar,Parts>(temp,d0);add_term<B>(d0,hp,hq,lp,lq,cxz,dxz,4,sx,sy,sz,bord,false);
    sweep<1,true,1,K,Scalar,Parts>(input,temp);
    sweep<2,false,1,K,Scalar,Parts>(temp,d1);add_term<B>(d1,hp,hq,lp,lq,cyz,dyz,5,sx,sy,sz,bord,false);
    const int n=threadIdx.x,lx=n%B,ly=(n/B)%B,lz=n/(B*B);
    const int x=blockIdx.x*B+lx+bord,y=blockIdx.y*B+ly+bord,z=blockIdx.z*B+lz+bord;
    if(x>=sx-bord||y>=sy-bord||z>=sz-bord)return;
    const int i=(z*sy+y)*sx+x,si=L::at(lz+4,ly+4,lx+4);
    const float h2p=lp-hp,h2q=lq-hq;
    const float rp=float(vpx[i])*h2p+float(vpz[i])*hq+float(vsz[i])*(hp-hq);
    const float rq=float(vpn[i])*h2p+float(vpz[i])*hq-float(vsz[i])*(h2p-h2q);
    const auto old=fletcher_bfp::load(wp,no_scales,x,y,z,sx,sy,sz,bord);
    const Field2<float> cur{input[si],input[L::plane+si]};
    const Field2<float> raw{2*cur.x-old.x+rp*dt*dt,2*cur.y-old.y+rq*dt*dt};
    const auto stored=storeField<Field,SR>(raw,i,key);observe_field(diagnostics,raw,stored,cur);wp[i]=stored;
}

// A carga do ladrilho da versão 6: cada thread lê 4 pontos vizinhos em x de uma vez (16 bytes de Field2 de 16 bits),
// quando o pedaço está dentro da malha e alinhado (bord e sx múltiplos de 4, wc alinhado a 16 bytes); senão, ponto a
// ponto. Os mesmos valores nos mesmos lugares da carga da versão 3; quem chama sincroniza.
template<class Field>
__device__ __forceinline__ void load_tile_wide(float* input,const Field2<Field>* wc,int bord,int sx,int sy,int sz) {
    using L=FloatTile;
    constexpr int B=FloatLayout::B,W=L::W,T=FloatLayout::threads,row_chunks=W/4,chunks=W*W*row_chunks;
    static_assert(sizeof(Field2<Field>)==4 && W%4==0 && chunks%T==0,"pedaços de 4 pontos de 4 bytes, em voltas inteiras");
    const float2* no_scales=nullptr;
    const bool aligned=bord%4==0 && sx%4==0 && (reinterpret_cast<std::uintptr_t>(wc)&15)==0;
    #pragma unroll
    for(int k=0;k<chunks/T;++k) {
        const int t=threadIdx.x+k*T,tx=4*(t%row_chunks),ty=(t/row_chunks)%W,tz=t/(row_chunks*W);
        const int gx=blockIdx.x*B+tx+bord-4,gy=blockIdx.y*B+ty+bord-4,gz=blockIdx.z*B+tz+bord-4;
        const bool rows_inside=gy>=0 && gy<sy && gz>=0 && gz<sz;
        Field2<float> v[4];
        if(aligned && rows_inside && gx>=0 && gx+3<sx) {
            const uint4 raw=*reinterpret_cast<const uint4*>(wc+(gz*sy+gy)*sx+gx);
            Field2<Field> f[4];
            memcpy(f,&raw,sizeof raw);
            #pragma unroll
            for(int e=0;e<4;++e)v[e]=convert<float>(f[e]);
        } else {
            #pragma unroll
            for(int e=0;e<4;++e)
                v[e]=rows_inside && gx+e>=0 && gx+e<sx?fletcher_bfp::load(wc,no_scales,gx+e,gy,gz,sx,sy,sz,bord):Field2<float>{0,0};
        }
        const int s=L::at(tz,ty,tx);
        *reinterpret_cast<float4*>(input+s)=make_float4(v[0].x,v[1].x,v[2].x,v[3].x);
        *reinterpret_cast<float4*>(input+L::plane+s)=make_float4(v[0].y,v[1].y,v[2].y,v[3].y);
    }
}

// Reparte entre todos os warps do bloco as tarefas de Sweeps varreduras curtas (Lines linhas por campo: 8x8 no kernel de
// 16 bits, 6x6 no inteiro) e sincroniza: a tarefa é (varredura, campo, grupo de 16 linhas), e run(s, field, first) faz
// uma.
template<int Sweeps,int Lines=FloatLayout::B*FloatLayout::B,class Run>
__device__ __forceinline__ void share_short_sweeps(Run run) {
    constexpr int groups=(Lines+15)/16,tasks=Sweeps*2*groups;
    for(int task=threadIdx.x/32;task<tasks;task+=blockDim.x/32)run(task/(2*groups),(task/groups)%2,(task%groups)*16);
    __syncthreads();
}

// O corpo das versões 3 a 7: kernel_propagate_tensor_v2 com as leituras do ponto antes do ladrilho, a carga dele
// desenrolada e as varreduras com SkipZero; da versão 4 em diante, as varreduras independentes na mesma fase; da 5 em
// diante, as varreduras largas só com as linhas lidas depois; da 6 em diante, a divisão pelo par de recíprocos e a carga
// larga. A 7 só muda o __launch_bounds__ do kernel.
template<int Version,class Field,class Model,stencil::tensor::Kind K,bool Scalar,bool SR,int Parts>
__device__ __forceinline__ void propagate_tensor_v3(int bord,float dt,int sx,int sy,int sz,
    float dxx,float dyy,float dzz,float dxy,float dxz,float dyz,
    const Model* cxx,const Model* cyy,const Model* czz,const Model* cxy,const Model* cyz,const Model* cxz,
    const Model* vpx,const Model* vpz,const Model* vsz,const Model* vpn,
    const Field2<Field>* wc,Field2<Field>* wp,std::uint32_t key,stencil::NumericDiagnostics* diagnostics) {
    using L=FloatTile;
    constexpr int B=FloatLayout::B,W=L::W,N=FloatLayout::N,V=W*W*W,short_lines=B*B;  // linhas de uma varredura curta
    static_assert(FloatLayout::threads==N,"uma thread por ponto do bloco");
    float* input=dynamicShared<float>();float* temp=input+2*L::plane;float* d0=temp+2*L::plane;float* d1=d0+2*N;
    float* d2=d1+2*N;  // da versão 4 em diante (FloatLayoutV4)
    constexpr bool needed=Version>=5,pair=Version>=6;
    const float2* no_scales=nullptr;
    const int n=threadIdx.x,lx=n%B,ly=(n/B)%B,lz=n/(B*B);
    const int x=blockIdx.x*B+lx+bord,y=blockIdx.y*B+ly+bord,z=blockIdx.z*B+lz+bord;
    const bool valid=x<sx-bord && y<sy-bord && z<sz-bord;
    const int i=(z*sy+y)*sx+x;
    float c[6]={},m[4]={};  // coeficientes na ordem dos termos (xx, yy, zz, xy, xz, yz); modelo (vpx, vpz, vsz, vpn)
    Field2<float> old{0,0};
    if(valid) {
        c[0]=float(cxx[i]);c[1]=float(cyy[i]);c[2]=float(czz[i]);c[3]=float(cxy[i]);c[4]=float(cxz[i]);c[5]=float(cyz[i]);
        m[0]=float(vpx[i]);m[1]=float(vpz[i]);m[2]=float(vsz[i]);m[3]=float(vpn[i]);
        old=fletcher_bfp::load(wp,no_scales,x,y,z,sx,sy,sz,bord);
    }
    // Passo fixo de T threads (o lançamento usa exatamente FloatLayout::threads): o laço desenrola, e as V/T leituras de
    // cada thread saem juntas, em vez de uma por volta.
    constexpr int T=FloatLayout::threads;
    static_assert(V%T==0,"o ladrilho em voltas inteiras do bloco");
    if constexpr(Version>=6)load_tile_wide(input,wc,bord,sx,sy,sz);
    else {
        #pragma unroll
        for(int k=0;k<V/T;++k) {
            const int t=threadIdx.x+k*T,tx=t%W,ty=(t/W)%W,tz=t/(W*W);
            const int gx=blockIdx.x*B+tx+bord-4,gy=blockIdx.y*B+ty+bord-4,gz=blockIdx.z*B+tz+bord-4;
            const Field2<float> v=(gx>=0&&gx<sx&&gy>=0&&gy<sy&&gz>=0&&gz<sz)?fletcher_bfp::load(wc,no_scales,gx,gy,gz,sx,sy,sz,bord):Field2<float>{0,0};
            const int s=L::at(tz,ty,tx);input[s]=v.x;input[L::plane+s]=v.y;
        }
    }
    __syncthreads();
    float hp=0,hq=0,lp=0,lq=0;
    if constexpr(Version>=4) {
        // Entre o último termo que leu um buffer e a varredura que o reescreve, sempre há uma barreira.
        share_short_sweeps<3>([&](int s,int field,int first) {
            if(s==0)sweep<0,false,2,K,Scalar,Parts,true,true,false,pair>(input,d0,field,first,short_lines);
            else if(s==1)sweep<1,false,2,K,Scalar,Parts,true,true,false,pair>(input,d1,field,first,short_lines);
            else sweep<2,false,2,K,Scalar,Parts,true,true,false,pair>(input,d2,field,first,short_lines);
        });
        add_loaded_term<B>(d0,hp,hq,lp,lq,c[0],dxx,0,true);
        add_loaded_term<B>(d1,hp,hq,lp,lq,c[1],dyy,1,false);
        add_loaded_term<B>(d2,hp,hq,lp,lq,c[2],dzz,2,false);
        sweep<0,true,1,K,Scalar,Parts,true,false,needed,pair>(input,temp);
        share_short_sweeps<2>([&](int s,int field,int first) {
            if(s==0)sweep<1,false,1,K,Scalar,Parts,true,true,false,pair>(temp,d0,field,first,short_lines);
            else sweep<2,false,1,K,Scalar,Parts,true,true,false,pair>(temp,d1,field,first,short_lines);
        });
        add_loaded_term<B>(d0,hp,hq,lp,lq,c[3],dxy,3,false);
        add_loaded_term<B>(d1,hp,hq,lp,lq,c[4],dxz,4,false);
        sweep<1,true,1,K,Scalar,Parts,true,false,needed,pair>(input,temp);
        sweep<2,false,1,K,Scalar,Parts,true,false,false,pair>(temp,d2);add_loaded_term<B>(d2,hp,hq,lp,lq,c[5],dyz,5,false);
    } else {
        sweep<0,false,2,K,Scalar,Parts,true>(input,d0);add_loaded_term<B>(d0,hp,hq,lp,lq,c[0],dxx,0,true);
        sweep<1,false,2,K,Scalar,Parts,true>(input,d1);add_loaded_term<B>(d1,hp,hq,lp,lq,c[1],dyy,1,false);
        sweep<2,false,2,K,Scalar,Parts,true>(input,d0);add_loaded_term<B>(d0,hp,hq,lp,lq,c[2],dzz,2,false);
        sweep<0,true,1,K,Scalar,Parts,true>(input,temp);
        sweep<1,false,1,K,Scalar,Parts,true>(temp,d1);add_loaded_term<B>(d1,hp,hq,lp,lq,c[3],dxy,3,false);
        sweep<2,false,1,K,Scalar,Parts,true>(temp,d0);add_loaded_term<B>(d0,hp,hq,lp,lq,c[4],dxz,4,false);
        sweep<1,true,1,K,Scalar,Parts,true>(input,temp);
        sweep<2,false,1,K,Scalar,Parts,true>(temp,d1);add_loaded_term<B>(d1,hp,hq,lp,lq,c[5],dyz,5,false);
    }
    if(!valid)return;
    const int si=L::at(lz+4,ly+4,lx+4);
    const float h2p=lp-hp,h2q=lq-hq;
    const float rp=m[0]*h2p+m[1]*hq+m[2]*(hp-hq);
    const float rq=m[3]*h2p+m[1]*hq-m[2]*(h2p-h2q);
    const Field2<float> cur{input[si],input[L::plane+si]};
    const Field2<float> raw{2*cur.x-old.x+rp*dt*dt,2*cur.y-old.y+rq*dt*dt};
    const auto stored=storeField<Field,SR>(raw,i,key);observe_field(diagnostics,raw,stored,cur);wp[i]=stored;
}

#define FLETCHER_TENSOR_V3_PARAMETERS int bord,float dt,int sx,int sy,int sz,float dxx,float dyy,float dzz,float dxy, \
    float dxz,float dyz,const Model* cxx,const Model* cyy,const Model* czz,const Model* cxy,const Model* cyz, \
    const Model* cxz,const Model* vpx,const Model* vpz,const Model* vsz,const Model* vpn,const Field2<Field>* wc, \
    Field2<Field>* wp,std::uint32_t key,stencil::NumericDiagnostics* diagnostics=nullptr
#define FLETCHER_TENSOR_V3_ARGUMENTS bord,dt,sx,sy,sz,dxx,dyy,dzz,dxy,dxz,dyz,cxx,cyy,czz,cxy,cyz,cxz,vpx,vpz,vsz,vpn,wc,wp, \
    key,diagnostics
template<class Field,class Model,stencil::tensor::Kind K,bool Scalar=false,bool SR=false,int Parts=1>
__global__ void __launch_bounds__(FloatLayout::threads) kernel_propagate_tensor_v3(FLETCHER_TENSOR_V3_PARAMETERS) {
    propagate_tensor_v3<3,Field,Model,K,Scalar,SR,Parts>(FLETCHER_TENSOR_V3_ARGUMENTS);
}
template<class Field,class Model,stencil::tensor::Kind K,bool Scalar=false,bool SR=false,int Parts=1>
__global__ void __launch_bounds__(FloatLayout::threads) kernel_propagate_tensor_v4(FLETCHER_TENSOR_V3_PARAMETERS) {
    propagate_tensor_v3<4,Field,Model,K,Scalar,SR,Parts>(FLETCHER_TENSOR_V3_ARGUMENTS);
}
template<class Field,class Model,stencil::tensor::Kind K,bool Scalar=false,bool SR=false,int Parts=1>
__global__ void __launch_bounds__(FloatLayout::threads) kernel_propagate_tensor_v5(FLETCHER_TENSOR_V3_PARAMETERS) {
    propagate_tensor_v3<5,Field,Model,K,Scalar,SR,Parts>(FLETCHER_TENSOR_V3_ARGUMENTS);
}
template<class Field,class Model,stencil::tensor::Kind K,bool Scalar=false,bool SR=false,int Parts=1>
__global__ void __launch_bounds__(FloatLayout::threads) kernel_propagate_tensor_v6(FLETCHER_TENSOR_V3_PARAMETERS) {
    propagate_tensor_v3<6,Field,Model,K,Scalar,SR,Parts>(FLETCHER_TENSOR_V3_ARGUMENTS);
}
template<class Field,class Model,stencil::tensor::Kind K,bool Scalar=false,bool SR=false,int Parts=1>
__global__ void __launch_bounds__(FloatLayout::threads,1) kernel_propagate_tensor_v7(FLETCHER_TENSOR_V3_PARAMETERS) {
    propagate_tensor_v3<7,Field,Model,K,Scalar,SR,Parts>(FLETCHER_TENSOR_V3_ARGUMENTS);
}

// A carga do ladrilho da versão 8: a da versão 3 (um ponto por volta, laço desenrolado), guardando o FP16 lido sem
// conversão (o estado do tc16 já é FP16) nos planos de p e q; quem chama sincroniza. No perfil da versão 6 (tupi1,
// 17/11), as leituras de 16 bytes deixaram a carga mais lenta que a ponto a ponto.
template<class Field>
__device__ __forceinline__ void load_tile_half(__half* input,const Field2<Field>* wc,int bord,int sx,int sy,int sz) {
    static_assert(std::is_same_v<Field,__half>,"o ladrilho em FP16 só é exato com o estado em FP16");
    using L=HalfTile;
    constexpr int B=FloatLayoutV8::B,W=L::W,T=FloatLayoutV8::threads,V=W*W*W;
    static_assert(V%T==0,"o ladrilho em voltas inteiras do bloco");
    const Field2<__half> zero{__float2half(0.0f),__float2half(0.0f)};
    #pragma unroll
    for(int k=0;k<V/T;++k) {
        const int t=threadIdx.x+k*T,tx=t%W,ty=(t/W)%W,tz=t/(W*W);
        const int gx=blockIdx.x*B+tx+bord-4,gy=blockIdx.y*B+ty+bord-4,gz=blockIdx.z*B+tz+bord-4;
        const Field2<__half> v=(gx>=0&&gx<sx&&gy>=0&&gy<sy&&gz>=0&&gz<sz)?wc[(gz*sy+gy)*sx+gx]:zero;
        const int s=L::at(tz,ty,tx);input[s]=v.x;input[L::plane+s]=v.y;
    }
}

// A carga do ladrilho da versão 10: dois pontos vizinhos em x por volta, com uma leitura de 8 bytes quando os dois estão
// dentro da malha e alinhados (sx e o x do par pares), e os FP16 de p e de q gravados aos pares (metade das gravações na
// memória compartilhada). Os mesmos valores nos mesmos lugares da carga da versão 8.
template<class Field>
__device__ __forceinline__ void load_tile_half_pairs(__half* input,const Field2<Field>* wc,int bord,int sx,int sy,int sz) {
    static_assert(std::is_same_v<Field,__half>,"o ladrilho em FP16 só é exato com o estado em FP16");
    using L=HalfTile;
    constexpr int B=FloatLayoutV8::B,W=L::W,T=FloatLayoutV8::threads,pairs=W*W*W/2;
    static_assert(pairs%T==0 && W%2==0 && L::plane%2==0,"pares em voltas inteiras; pares de FP16 alinhados");
    const Field2<__half> zero{__float2half(0.0f),__float2half(0.0f)};
    const bool even=sx%2==0 && (bord-4)%2==0 && (reinterpret_cast<std::uintptr_t>(wc)&7)==0;
    #pragma unroll
    for(int k=0;k<pairs/T;++k) {
        const int t=threadIdx.x+k*T,tx=2*(t%(W/2)),ty=(t/(W/2))%W,tz=t/(W/2*W);
        const int gx=blockIdx.x*B+tx+bord-4,gy=blockIdx.y*B+ty+bord-4,gz=blockIdx.z*B+tz+bord-4;
        const bool rows_inside=gy>=0 && gy<sy && gz>=0 && gz<sz;
        Field2<__half> f[2];
        if(even && rows_inside && gx>=0 && gx+1<sx) {
            const uint2 raw=*reinterpret_cast<const uint2*>(wc+(gz*sy+gy)*sx+gx);
            memcpy(f,&raw,sizeof raw);
        } else {
            #pragma unroll
            for(int e=0;e<2;++e)f[e]=rows_inside && gx+e>=0 && gx+e<sx?wc[(gz*sy+gy)*sx+gx+e]:zero;
        }
        const int s=L::at(tz,ty,tx);
        *reinterpret_cast<__half2*>(input+s)=__halves2half2(f[0].x,f[1].x);
        *reinterpret_cast<__half2*>(input+L::plane+s)=__halves2half2(f[0].y,f[1].y);
    }
}

// O corpo das versões 8 a 10: o da versão 5 (o desvio que pula o zero e a carga ponto a ponto, mais rápidos que os da
// versão 6 nas cargas medidas), com o ladrilho de entrada em FP16 e o temporário compacto. Na 9, os coeficientes, o modelo
// e o campo anterior do ponto são lidos onde são usados, como na versão 2: com dois blocos por SM, o outro bloco cobre a
// espera, e os 11 valores lidos antes do ladrilho não cabiam nos 64 registradores (derramamento na memória local, 22% das
// esperas da fila de memória no perfil da versão 8). Na 10, a carga do ladrilho em pares de pontos.
template<int Version,class Field,class Model,stencil::tensor::Kind K,bool Scalar,bool SR,int Parts>
__device__ __forceinline__ void propagate_tensor_v8(int bord,float dt,int sx,int sy,int sz,
    float dxx,float dyy,float dzz,float dxy,float dxz,float dyz,
    const Model* cxx,const Model* cyy,const Model* czz,const Model* cxy,const Model* cyz,const Model* cxz,
    const Model* vpx,const Model* vpz,const Model* vsz,const Model* vpn,
    const Field2<Field>* wc,Field2<Field>* wp,std::uint32_t key,stencil::NumericDiagnostics* diagnostics) {
    using L=HalfTile;
    constexpr int B=FloatLayoutV8::B,N=FloatLayoutV8::N,short_lines=B*B;  // linhas de uma varredura curta
    static_assert(FloatLayoutV8::threads==N,"uma thread por ponto do bloco");
    __half* input=dynamicShared<__half>();
    float* temp=reinterpret_cast<float*>(input+2*L::plane);
    float* d0=temp+2*TempTileV8::plane;float* d1=d0+2*N;float* d2=d1+2*N;
    const float2* no_scales=nullptr;
    const int n=threadIdx.x,lx=n%B,ly=(n/B)%B,lz=n/(B*B);
    const int x=blockIdx.x*B+lx+bord,y=blockIdx.y*B+ly+bord,z=blockIdx.z*B+lz+bord;
    const bool valid=x<sx-bord && y<sy-bord && z<sz-bord;
    const int i=(z*sy+y)*sx+x;
    float c[6]={},m[4]={};  // coeficientes na ordem dos termos (xx, yy, zz, xy, xz, yz); modelo (vpx, vpz, vsz, vpn)
    Field2<float> old{0,0};
    if constexpr(Version==8) {
        if(valid) {
            c[0]=float(cxx[i]);c[1]=float(cyy[i]);c[2]=float(czz[i]);c[3]=float(cxy[i]);c[4]=float(cxz[i]);c[5]=float(cyz[i]);
            m[0]=float(vpx[i]);m[1]=float(vpz[i]);m[2]=float(vsz[i]);m[3]=float(vpn[i]);
            old=fletcher_bfp::load(wp,no_scales,x,y,z,sx,sy,sz,bord);
        }
    }
    if constexpr(Version>=10)load_tile_half_pairs(input,wc,bord,sx,sy,sz);
    else load_tile_half(input,wc,bord,sx,sy,sz);
    __syncthreads();
    float hp=0,hq=0,lp=0,lq=0;
    // Entre o último termo que leu um buffer e a varredura que o reescreve, sempre há uma barreira.
    share_short_sweeps<3>([&](int s,int field,int first) {
        if(s==0)sweep<0,false,2,K,Scalar,Parts,true,true,false,false,L>(input,d0,field,first,short_lines);
        else if(s==1)sweep<1,false,2,K,Scalar,Parts,true,true,false,false,L>(input,d1,field,first,short_lines);
        else sweep<2,false,2,K,Scalar,Parts,true,true,false,false,L>(input,d2,field,first,short_lines);
    });
    if constexpr(Version>=9)c[0]=valid?float(cxx[i]):0.0f;
    add_loaded_term<B>(d0,hp,hq,lp,lq,c[0],dxx,0,true);
    if constexpr(Version>=9)c[1]=valid?float(cyy[i]):0.0f;
    add_loaded_term<B>(d1,hp,hq,lp,lq,c[1],dyy,1,false);
    if constexpr(Version>=9)c[2]=valid?float(czz[i]):0.0f;
    add_loaded_term<B>(d2,hp,hq,lp,lq,c[2],dzz,2,false);
    sweep<0,true,1,K,Scalar,Parts,true,false,true,false,NeededHalfTile,TempTileV8>(input,temp);
    share_short_sweeps<2>([&](int s,int field,int first) {
        if(s==0)sweep<1,false,1,K,Scalar,Parts,true,true,false,false,TempTileV8>(temp,d0,field,first,short_lines);
        else sweep<2,false,1,K,Scalar,Parts,true,true,false,false,TempTileV8>(temp,d1,field,first,short_lines);
    });
    if constexpr(Version>=9)c[3]=valid?float(cxy[i]):0.0f;
    add_loaded_term<B>(d0,hp,hq,lp,lq,c[3],dxy,3,false);
    if constexpr(Version>=9)c[4]=valid?float(cxz[i]):0.0f;
    add_loaded_term<B>(d1,hp,hq,lp,lq,c[4],dxz,4,false);
    sweep<1,true,1,K,Scalar,Parts,true,false,true,false,NeededHalfTile,TempTileV8>(input,temp);
    sweep<2,false,1,K,Scalar,Parts,true,false,false,false,TempTileV8>(temp,d2);
    if constexpr(Version>=9)c[5]=valid?float(cyz[i]):0.0f;
    add_loaded_term<B>(d2,hp,hq,lp,lq,c[5],dyz,5,false);
    if(!valid)return;
    const int si=L::at(lz+4,ly+4,lx+4);
    const float h2p=lp-hp,h2q=lq-hq;
    if constexpr(Version>=9) {
        m[0]=float(vpx[i]);m[1]=float(vpz[i]);m[2]=float(vsz[i]);m[3]=float(vpn[i]);
        old=fletcher_bfp::load(wp,no_scales,x,y,z,sx,sy,sz,bord);
    }
    const float rp=m[0]*h2p+m[1]*hq+m[2]*(hp-hq);
    const float rq=m[3]*h2p+m[1]*hq-m[2]*(h2p-h2q);
    const Field2<float> cur{__half2float(input[si]),__half2float(input[L::plane+si])};
    const Field2<float> raw{2*cur.x-old.x+rp*dt*dt,2*cur.y-old.y+rq*dt*dt};
    const auto stored=storeField<Field,SR>(raw,i,key);observe_field(diagnostics,raw,stored,cur);wp[i]=stored;
}
template<class Field,class Model,stencil::tensor::Kind K,bool Scalar=false,bool SR=false,int Parts=1>
__global__ void __launch_bounds__(FloatLayoutV8::threads,2) kernel_propagate_tensor_v8(FLETCHER_TENSOR_V3_PARAMETERS) {
    propagate_tensor_v8<8,Field,Model,K,Scalar,SR,Parts>(FLETCHER_TENSOR_V3_ARGUMENTS);
}
template<class Field,class Model,stencil::tensor::Kind K,bool Scalar=false,bool SR=false,int Parts=1>
__global__ void __launch_bounds__(FloatLayoutV8::threads,2) kernel_propagate_tensor_v9(FLETCHER_TENSOR_V3_PARAMETERS) {
    propagate_tensor_v8<9,Field,Model,K,Scalar,SR,Parts>(FLETCHER_TENSOR_V3_ARGUMENTS);
}
template<class Field,class Model,stencil::tensor::Kind K,bool Scalar=false,bool SR=false,int Parts=1>
__global__ void __launch_bounds__(FloatLayoutV8::threads,2) kernel_propagate_tensor_v10(FLETCHER_TENSOR_V3_PARAMETERS) {
    propagate_tensor_v8<10,Field,Model,K,Scalar,SR,Parts>(FLETCHER_TENSOR_V3_ARGUMENTS);
}
#undef FLETCHER_TENSOR_V3_ARGUMENTS
#undef FLETCHER_TENSOR_V3_PARAMETERS

template<class Field,class Model,bool CRT=false,bool DP4A=false>
__global__ void __launch_bounds__(IntegerLayout::threads) kernel_propagate_integer_tensor_v2(int bord,double dt,int sx,int sy,int sz,
    double dxx,double dyy,double dzz,double dxy,double dxz,double dyz,
    const Model* cxx,const Model* cyy,const Model* czz,const Model* cxy,const Model* cyz,const Model* cxz,
    const Model* vpx,const Model* vpz,const Model* vsz,const Model* vpn,
    const Field2<Field>* wc,Field2<Field>* wp,std::uint32_t key,stencil::NumericDiagnostics* diagnostics=nullptr) {
    using L=IntegerTile;
    constexpr int B=IntegerLayout::B,W=L::W,N=IntegerLayout::N,V=W*W*W;
    static_assert(IntegerLayout::threads>=N,"uma thread por ponto do bloco");
    double* input=dynamicShared<double>();double* temp=input+2*L::plane;double* d0=temp+2*L::plane;double* d1=d0+2*N;
    for(int n=threadIdx.x;n<V;n+=blockDim.x) {
        const int lx=n%W,ly=(n/W)%W,lz=n/(W*W);
        const int x=blockIdx.x*B+lx+bord-4,y=blockIdx.y*B+ly+bord-4,z=blockIdx.z*B+lz+bord-4;
        const Field2<double> v=(x>=0&&x<sx&&y>=0&&y<sy&&z>=0&&z<sz)?convert<double>(wc[(z*sy+y)*sx+x]):Field2<double>{0,0};
        const int s=L::at(lz,ly,lx);input[s]=v.x;input[L::plane+s]=v.y;
    }
    __syncthreads();
    double hp=0,hq=0,lp=0,lq=0;
    sweep_integer<0,false,2,CRT,DP4A>(input,d0);add_term<B>(d0,hp,hq,lp,lq,cxx,dxx,0,sx,sy,sz,bord,true);
    sweep_integer<1,false,2,CRT,DP4A>(input,d1);add_term<B>(d1,hp,hq,lp,lq,cyy,dyy,1,sx,sy,sz,bord,false);
    sweep_integer<2,false,2,CRT,DP4A>(input,d0);add_term<B>(d0,hp,hq,lp,lq,czz,dzz,2,sx,sy,sz,bord,false);
    sweep_integer<0,true,1,CRT,DP4A>(input,temp);
    sweep_integer<1,false,1,CRT,DP4A>(temp,d1);add_term<B>(d1,hp,hq,lp,lq,cxy,dxy,3,sx,sy,sz,bord,false);
    sweep_integer<2,false,1,CRT,DP4A>(temp,d0);add_term<B>(d0,hp,hq,lp,lq,cxz,dxz,4,sx,sy,sz,bord,false);
    sweep_integer<1,true,1,CRT,DP4A>(input,temp);
    sweep_integer<2,false,1,CRT,DP4A>(temp,d1);add_term<B>(d1,hp,hq,lp,lq,cyz,dyz,5,sx,sy,sz,bord,false);
    const int n=threadIdx.x;
    if(n>=N)return;
    const int lx=n%B,ly=(n/B)%B,lz=n/(B*B);
    const int x=blockIdx.x*B+lx+bord,y=blockIdx.y*B+ly+bord,z=blockIdx.z*B+lz+bord;
    if(x>=sx-bord||y>=sy-bord||z>=sz-bord)return;
    const int i=(z*sy+y)*sx+x,si=L::at(lz+4,ly+4,lx+4);
    const double h2p=lp-hp,h2q=lq-hq;
    const double rp=double(vpx[i])*h2p+double(vpz[i])*hq+double(vsz[i])*(hp-hq);
    const double rq=double(vpn[i])*h2p+double(vpz[i])*hq-double(vsz[i])*(h2p-h2q);
    const auto old=convert<double>(wp[i]);
    const Field2<double> cur{input[si],input[L::plane+si]};
    const Field2<double> raw{2*cur.x-old.x+rp*dt*dt,2*cur.y-old.y+rq*dt*dt};
    const auto stored=convert<Field>(raw);observe_field(diagnostics,raw,stored,cur);wp[i]=stored;
}
// Versão 3 do kernel inteiro: kernel_propagate_integer_tensor_v2 com as leituras do ponto antes do ladrilho, a carga dele
// desenrolada, as varreduras independentes na mesma fase e as varreduras largas só com as linhas lidas depois.
template<class Field,class Model,bool CRT=false,bool DP4A=false>
__global__ void __launch_bounds__(IntegerLayoutV3::threads,1) kernel_propagate_integer_tensor_v3(int bord,double dt,int sx,int sy,int sz,
    double dxx,double dyy,double dzz,double dxy,double dxz,double dyz,
    const Model* cxx,const Model* cyy,const Model* czz,const Model* cxy,const Model* cyz,const Model* cxz,
    const Model* vpx,const Model* vpz,const Model* vsz,const Model* vpn,
    const Field2<Field>* wc,Field2<Field>* wp,std::uint32_t key,stencil::NumericDiagnostics* diagnostics=nullptr) {
    using L=IntegerTileV3;
    constexpr int B=IntegerLayoutV3::B,W=L::W,N=IntegerLayoutV3::N,V=W*W*W,T=IntegerLayoutV3::threads;
    constexpr int short_lines=B*B;  // linhas de uma varredura curta, por campo
    double* input=dynamicShared<double>();double* temp=input+2*L::plane;double* d0=temp+2*L::plane;double* d1=d0+2*N;
    double* d2=d1+2*N;
    const int n=threadIdx.x,lx=n%B,ly=(n/B)%B,lz=n/(B*B);
    const int x=blockIdx.x*B+lx+bord,y=blockIdx.y*B+ly+bord,z=blockIdx.z*B+lz+bord;
    const bool valid=n<N && x<sx-bord && y<sy-bord && z<sz-bord;
    const int i=(z*sy+y)*sx+x;
    double c[6]={},m[4]={};  // coeficientes na ordem dos termos (xx, yy, zz, xy, xz, yz); modelo (vpx, vpz, vsz, vpn)
    Field2<double> old{0,0};
    if(valid) {
        c[0]=double(cxx[i]);c[1]=double(cyy[i]);c[2]=double(czz[i]);c[3]=double(cxy[i]);c[4]=double(cxz[i]);c[5]=double(cyz[i]);
        m[0]=double(vpx[i]);m[1]=double(vpz[i]);m[2]=double(vsz[i]);m[3]=double(vpn[i]);
        old=convert<double>(wp[i]);
    }
    // Passo fixo de T threads (o lançamento usa exatamente IntegerLayoutV3::threads): o laço desenrola.
    #pragma unroll
    for(int k=0;k<(V+T-1)/T;++k) {
        const int t=threadIdx.x+k*T;
        if(t<V) {
            const int tx=t%W,ty=(t/W)%W,tz=t/(W*W);
            const int gx=blockIdx.x*B+tx+bord-4,gy=blockIdx.y*B+ty+bord-4,gz=blockIdx.z*B+tz+bord-4;
            const Field2<double> v=(gx>=0&&gx<sx&&gy>=0&&gy<sy&&gz>=0&&gz<sz)?convert<double>(wc[(gz*sy+gy)*sx+gx]):Field2<double>{0,0};
            const int s=L::at(tz,ty,tx);input[s]=v.x;input[L::plane+s]=v.y;
        }
    }
    __syncthreads();
    double hp=0,hq=0,lp=0,lq=0;
    // Entre o último termo que leu um buffer e a varredura que o reescreve, sempre há uma barreira.
    share_short_sweeps<3,short_lines>([&](int s,int field,int first) {
        if(s==0)sweep_integer<0,false,2,CRT,DP4A,true,false,L>(input,d0,field,first,short_lines);
        else if(s==1)sweep_integer<1,false,2,CRT,DP4A,true,false,L>(input,d1,field,first,short_lines);
        else sweep_integer<2,false,2,CRT,DP4A,true,false,L>(input,d2,field,first,short_lines);
    });
    add_loaded_term<B>(d0,hp,hq,lp,lq,c[0],dxx,0,true);
    add_loaded_term<B>(d1,hp,hq,lp,lq,c[1],dyy,1,false);
    add_loaded_term<B>(d2,hp,hq,lp,lq,c[2],dzz,2,false);
    sweep_integer<0,true,1,CRT,DP4A,false,true,L>(input,temp);
    share_short_sweeps<2,short_lines>([&](int s,int field,int first) {
        if(s==0)sweep_integer<1,false,1,CRT,DP4A,true,false,L>(temp,d0,field,first,short_lines);
        else sweep_integer<2,false,1,CRT,DP4A,true,false,L>(temp,d1,field,first,short_lines);
    });
    add_loaded_term<B>(d0,hp,hq,lp,lq,c[3],dxy,3,false);
    add_loaded_term<B>(d1,hp,hq,lp,lq,c[4],dxz,4,false);
    sweep_integer<1,true,1,CRT,DP4A,false,true,L>(input,temp);
    sweep_integer<2,false,1,CRT,DP4A,false,false,L>(temp,d2);add_loaded_term<B>(d2,hp,hq,lp,lq,c[5],dyz,5,false);
    if(!valid)return;
    const int si=L::at(lz+4,ly+4,lx+4);
    const double h2p=lp-hp,h2q=lq-hq;
    const double rp=m[0]*h2p+m[1]*hq+m[2]*(hp-hq);
    const double rq=m[3]*h2p+m[1]*hq-m[2]*(h2p-h2q);
    const Field2<double> cur{input[si],input[L::plane+si]};
    const Field2<double> raw{2*cur.x-old.x+rp*dt*dt,2*cur.y-old.y+rq*dt*dt};
    const auto stored=convert<Field>(raw);observe_field(diagnostics,raw,stored,cur);wp[i]=stored;
}
// Reparte entre todos os warps do bloco as tarefas de duas varreduras com G0 e G1 grupos de 16 linhas por campo e
// sincroniza: run(s, field, first) faz uma.
template<int G0,int G1,class Run>
__device__ __forceinline__ void share_two_sweeps(Run run) {
    constexpr int tasks=2*G0+2*G1;
    for(int task=threadIdx.x/32;task<tasks;task+=blockDim.x/32) {
        if(task<2*G0)run(0,task/G0,(task%G0)*16);
        else {const int u=task-2*G0;run(1,u/G1,(u%G1)*16);}
    }
    __syncthreads();
}

// O corpo das versões 4 e 5 do kernel inteiro. A 4: a 3 com os temporários compactos (as duas varreduras largas numa
// fase, as três derivadas sobre os temporários em outra) e o ladrilho da versão 2. A 5: a 4 com a quantização e o
// quociente de integer_rounding.hpp (Fast em sweep_integer).
template<int Version,class Field,class Model,bool CRT,bool DP4A>
__device__ __forceinline__ void propagate_integer_tensor_v4(int bord,double dt,int sx,int sy,int sz,
    double dxx,double dyy,double dzz,double dxy,double dxz,double dyz,
    const Model* cxx,const Model* cyy,const Model* czz,const Model* cxy,const Model* cyz,const Model* cxz,
    const Model* vpx,const Model* vpz,const Model* vsz,const Model* vpn,
    const Field2<Field>* wc,Field2<Field>* wp,stencil::NumericDiagnostics* diagnostics) {
    using L=IntegerTile;
    using TX=IntegerTempX;using TY=IntegerTempY;
    constexpr bool Fast=Version>=5;
    constexpr int B=IntegerLayoutV4::B,W=L::W,N=IntegerLayoutV4::N,V=W*W*W,T=IntegerLayoutV4::threads;
    constexpr int short_lines=B*B,x_rows=NeededIntegerTile::rows<0>,y_rows=NeededIntegerTile::rows<1>;
    double* input=dynamicShared<double>();double* tx=input+2*L::plane;double* ty=tx+2*TX::plane;
    double* d0=ty+2*TY::plane;double* d1=d0+2*N;double* d2=d1+2*N;
    const int n=threadIdx.x,lx=n%B,ly=(n/B)%B,lz=n/(B*B);
    const int x=blockIdx.x*B+lx+bord,y=blockIdx.y*B+ly+bord,z=blockIdx.z*B+lz+bord;
    const bool valid=n<N && x<sx-bord && y<sy-bord && z<sz-bord;
    const int i=(z*sy+y)*sx+x;
    double c[6]={},m[4]={};  // coeficientes na ordem dos termos (xx, yy, zz, xy, xz, yz); modelo (vpx, vpz, vsz, vpn)
    Field2<double> old{0,0};
    if(valid) {
        c[0]=double(cxx[i]);c[1]=double(cyy[i]);c[2]=double(czz[i]);c[3]=double(cxy[i]);c[4]=double(cxz[i]);c[5]=double(cyz[i]);
        m[0]=double(vpx[i]);m[1]=double(vpz[i]);m[2]=double(vsz[i]);m[3]=double(vpn[i]);
        old=convert<double>(wp[i]);
    }
    #pragma unroll
    for(int k=0;k<(V+T-1)/T;++k) {
        const int t=threadIdx.x+k*T;
        if(t<V) {
            const int tx_=t%W,ty_=(t/W)%W,tz_=t/(W*W);
            const int gx=blockIdx.x*B+tx_+bord-4,gy=blockIdx.y*B+ty_+bord-4,gz=blockIdx.z*B+tz_+bord-4;
            const Field2<double> v=(gx>=0&&gx<sx&&gy>=0&&gy<sy&&gz>=0&&gz<sz)?convert<double>(wc[(gz*sy+gy)*sx+gx]):Field2<double>{0,0};
            const int s=L::at(tz_,ty_,tx_);input[s]=v.x;input[L::plane+s]=v.y;
        }
    }
    __syncthreads();
    double hp=0,hq=0,lp=0,lq=0;
    // Entre o último termo que leu um buffer e a varredura que o reescreve, sempre há uma barreira.
    share_short_sweeps<3,short_lines>([&](int s,int field,int first) {
        if(s==0)sweep_integer<0,false,2,CRT,DP4A,true,false,L,void,void,Fast>(input,d0,field,first,short_lines);
        else if(s==1)sweep_integer<1,false,2,CRT,DP4A,true,false,L,void,void,Fast>(input,d1,field,first,short_lines);
        else sweep_integer<2,false,2,CRT,DP4A,true,false,L,void,void,Fast>(input,d2,field,first,short_lines);
    });
    add_loaded_term<B>(d0,hp,hq,lp,lq,c[0],dxx,0,true);
    add_loaded_term<B>(d1,hp,hq,lp,lq,c[1],dyy,1,false);
    add_loaded_term<B>(d2,hp,hq,lp,lq,c[2],dzz,2,false);
    share_two_sweeps<(x_rows+15)/16,(y_rows+15)/16>([&](int s,int field,int first) {
        if(s==0)sweep_integer<0,true,1,CRT,DP4A,true,true,L,NeededIntegerTile,TX,Fast>(input,tx,field,first,x_rows);
        else sweep_integer<1,true,1,CRT,DP4A,true,true,L,NeededIntegerTile,TY,Fast>(input,ty,field,first,y_rows);
    });
    share_short_sweeps<3,short_lines>([&](int s,int field,int first) {
        if(s==0)sweep_integer<1,false,1,CRT,DP4A,true,false,L,TX,void,Fast>(tx,d0,field,first,short_lines);
        else if(s==1)sweep_integer<2,false,1,CRT,DP4A,true,false,L,TX,void,Fast>(tx,d1,field,first,short_lines);
        else sweep_integer<2,false,1,CRT,DP4A,true,false,L,TY,void,Fast>(ty,d2,field,first,short_lines);
    });
    add_loaded_term<B>(d0,hp,hq,lp,lq,c[3],dxy,3,false);
    add_loaded_term<B>(d1,hp,hq,lp,lq,c[4],dxz,4,false);
    add_loaded_term<B>(d2,hp,hq,lp,lq,c[5],dyz,5,false);
    if(!valid)return;
    const int si=L::at(lz+4,ly+4,lx+4);
    const double h2p=lp-hp,h2q=lq-hq;
    const double rp=m[0]*h2p+m[1]*hq+m[2]*(hp-hq);
    const double rq=m[3]*h2p+m[1]*hq-m[2]*(h2p-h2q);
    const Field2<double> cur{input[si],input[L::plane+si]};
    const Field2<double> raw{2*cur.x-old.x+rp*dt*dt,2*cur.y-old.y+rq*dt*dt};
    const auto stored=convert<Field>(raw);observe_field(diagnostics,raw,stored,cur);wp[i]=stored;
}
#define FLETCHER_INTEGER_TENSOR_V4_PARAMETERS int bord,double dt,int sx,int sy,int sz,double dxx,double dyy,double dzz, \
    double dxy,double dxz,double dyz,const Model* cxx,const Model* cyy,const Model* czz,const Model* cxy,const Model* cyz, \
    const Model* cxz,const Model* vpx,const Model* vpz,const Model* vsz,const Model* vpn,const Field2<Field>* wc, \
    Field2<Field>* wp,std::uint32_t key,stencil::NumericDiagnostics* diagnostics=nullptr
#define FLETCHER_INTEGER_TENSOR_V4_ARGUMENTS bord,dt,sx,sy,sz,dxx,dyy,dzz,dxy,dxz,dyz,cxx,cyy,czz,cxy,cyz,cxz,vpx,vpz,vsz, \
    vpn,wc,wp,diagnostics
template<class Field,class Model,bool CRT=false,bool DP4A=false>
__global__ void __launch_bounds__(IntegerLayoutV4::threads,1) kernel_propagate_integer_tensor_v4(FLETCHER_INTEGER_TENSOR_V4_PARAMETERS) {
    propagate_integer_tensor_v4<4,Field,Model,CRT,DP4A>(FLETCHER_INTEGER_TENSOR_V4_ARGUMENTS);
}
template<class Field,class Model,bool CRT=false,bool DP4A=false>
__global__ void __launch_bounds__(IntegerLayoutV4::threads,1) kernel_propagate_integer_tensor_v5(FLETCHER_INTEGER_TENSOR_V4_PARAMETERS) {
    propagate_integer_tensor_v4<5,Field,Model,CRT,DP4A>(FLETCHER_INTEGER_TENSOR_V4_ARGUMENTS);
}
#undef FLETCHER_INTEGER_TENSOR_V4_ARGUMENTS
#undef FLETCHER_INTEGER_TENSOR_V4_PARAMETERS
} // namespace fletcher_tensor::v2
