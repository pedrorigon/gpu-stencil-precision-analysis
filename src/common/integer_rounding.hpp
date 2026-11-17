#pragma once
// [ADAPTAÇÃO] Quantização Q56 e quociente reconstruído do kernel inteiro com menos instruções (versão 5 do tci8fp64;
// DEC-048). No perfil por instrução do tci8fp64v3 (ncu nos passos 11 e 301 da c248, tupi1 e tupi2, 16 e 17/11/2026), só
// duas partes crescem com o campo de ondas: quotient_rn, de 13,7 para 198,8 instruções por ponto, e quantize56, de 58,0
// para 114,3. Com valor zero as duas saem cedo; com os outros, quotient_rn faz a divisão longa de sig·2^64 por 840 ou
// 5040 em 8 passos de 16 bits, e quantize56 se divide entre o deslocamento à esquerda e o arredondamento, dois caminhos
// que divergem no warp. As funções abaixo dão os mesmos bits por outro caminho:
// - try_quantize56: o arredondamento ao par mais próximo de M·2^-s como (M + 2^(s-1) - 1 + bit s de M) >> s, um
//   caminho só;
// - try_scaled_quotient: o arredondamento de m a 53 bits com deslocamentos de 32 bits, o quociente pela parte ímpar do
//   divisor (105 ou 315; a potência de 2 vai para o expoente) pelo número mágico de Granlund e Montgomery ("Division by
//   invariant integers using multiplication", PLDI 1994, teorema 4.2) e o arredondamento do quociente sem empate.
// Cada uma devolve false fora do domínio em que a conta vale, e quem chama usa a função da versão 1
// (integer_tensor.cuh).
// tests/numerical/integer_rounding_check.cpp confere as duas no host contra as expressões de referência, e
// tests/numerical/integer_tensor_check.cu, na GPU, contra as funções da versão 1.
#include <cstdint>
#include <cstring>

#if defined(__CUDACC__)
#define STENCIL_INTEGER_HD __host__ __device__
#else
#define STENCIL_INTEGER_HD
#endif

namespace stencil::integer_tensor {
namespace rounding_detail {
STENCIL_INTEGER_HD inline double from_bits(std::uint64_t bits) {
#if defined(__CUDA_ARCH__)
    return __longlong_as_double(static_cast<long long>(bits));
#else
    double value;std::memcpy(&value,&bits,sizeof value);return value;
#endif
}
// Os 64 bits altos de a·b.
STENCIL_INTEGER_HD inline std::uint64_t mul_high(std::uint64_t a,std::uint64_t b) {
#if defined(__CUDA_ARCH__)
    return __umul64hi(a,b);
#else
    return static_cast<std::uint64_t>((static_cast<unsigned __int128>(a)*b)>>64);
#endif
}
// O número de bits de v (0 para v = 0).
STENCIL_INTEGER_HD inline int bit_length(unsigned v) {
#if defined(__CUDA_ARCH__)
    return 32-__clz(static_cast<int>(v));
#else
    return v?32-__builtin_clz(v):0;
#endif
}
// max(x, 0).
STENCIL_INTEGER_HD inline int positive_part(int x) {
#if defined(__CUDA_ARCH__)
    return max(x,0);
#else
    return x>0?x:0;
#endif
}
// Os 32 bits baixos de (hi:lo) >> s, para 0 <= s <= 31.
STENCIL_INTEGER_HD inline unsigned shift_right_pair(unsigned lo,unsigned hi,int s) {
#if defined(__CUDA_ARCH__)
    return __funnelshift_r(lo,hi,s);
#else
    return static_cast<unsigned>(((static_cast<std::uint64_t>(hi)<<32)|lo)>>s);
#endif
}
// Os s bits baixos de v no alto da palavra (v << (32 - s)), e 0 para s = 0; 0 <= s <= 32.
STENCIL_INTEGER_HD inline unsigned low_bits_on_top(unsigned v,int s) {
#if defined(__CUDA_ARCH__)
    return __funnelshift_lc(0u,v,32-s);
#else
    return s?v<<(32-s):0u;
#endif
}
STENCIL_INTEGER_HD constexpr int odd_part(int d){while(!(d&1))d>>=1;return d;}
STENCIL_INTEGER_HD constexpr int two_power(int d){int k=0;while(!(d&1)){d>>=1;++k;}return k;}
STENCIL_INTEGER_HD constexpr int ceil_log2(int d){int l=0;while((1<<l)<d)++l;return l;}
// ceil(2^(63+l)/d), l = ceil(log2 d), por divisão longa bit a bit; cabe em 64 bits porque 2^(l-1) < d.
STENCIL_INTEGER_HD constexpr std::uint64_t division_magic(int d) {
    std::uint64_t q=0,r=1;
    for(int i=0;i<63+ceil_log2(d);++i){r<<=1;q<<=1;if(r>=static_cast<std::uint64_t>(d)){r-=static_cast<std::uint64_t>(d);q|=1;}}
    return q+(r!=0);
}
} // namespace rounding_detail

// quantize56(): q = RNE(m·2^-shift), com m o significando de 53 bits e shift = exponent + 1019 - max(eb, 1). O
// domínio é shift >= -2, o dos kernels (o expoente da linha vem do maior campo de expoente dela); fora dele, e para
// infinito e NaN, devolve false. Com M = m·2^3 < 2^56 e s = min(shift + 3, 57), em [1, 57]: RNE(M·2^-s) = (M +
// 2^(s-1) - 1 + bit s de M) >> s, com 2^(s-1) - 1 = (2^63 - 1) >> (64 - s); s = 57 dá 0, como qualquer shift >= 55.
STENCIL_INTEGER_HD inline bool try_quantize56(std::uint64_t bits,int exponent,std::int64_t& q) {
    const int eb=static_cast<int>(bits>>52)&0x7ff;
    const int shift=exponent+1019-(eb>1?eb:1);
    if(eb==2047 || shift<-2)return false;
    const unsigned top=(static_cast<unsigned>(bits>>32)&0xfffffu)|(eb?0x100000u:0u);  // com o bit implícito
    const std::uint64_t M=((static_cast<std::uint64_t>(top)<<32)|static_cast<unsigned>(bits))<<3;
    const int s=shift<54?shift+3:57;
    const std::uint64_t r=(M+(0x7fffffffffffffffULL>>(64-s))+((M>>s)&1))>>s;
    q=bits>>63?-static_cast<std::int64_t>(r):static_cast<std::int64_t>(r);
    return true;
}

// scaled_quotient(): RN(RN53(m)·2^(exponent - 56)/Divisor) com o sinal de neg, para m = hi·2^64 + lo, 0 < m < 2^84,
// e RN53(m)·2^(exponent - 56) = sig·2^E com E em [-1000, 900] (o domínio do caminho inteiro de quotient_rn, em que o
// produto e o quociente são normais); senão devolve false. m = 0 fica com quem chama. Passos, com L o número de bits de
// m:
// (1) sig = RN53(m)/2^s, s = max(L - 53, 0) <= 31: os bits que saem estão todos na palavra baixa;
// (2) A = sig·2^j em [2^62, 2^63], j = s + 63 - L, e H = floor(A·magic/2^64), com floor(H/2^(l-1)) = floor(A/d) para
//     todo A <= 2^63 (o teorema vale até 2^63 - 1; A = 2^63 é conferido em integer_rounding_check.cpp);
// (3) H está em [2^61, 2^63) e mant = floor(H/2^T + 1/2), T = 9 + b, b = 1 se H >= 2^62, em [2^52, 2^53]: é o quociente
//     A/d arredondado a 53 bits, sem empate possível (d ímpar e A com ao menos 10 zeros no fim, mais que T - l). mant =
//     2^53 leva o vai-um ao expoente na soma com o campo do expoente.
template<int Divisor> STENCIL_INTEGER_HD inline bool try_scaled_quotient(std::uint64_t hi,std::uint64_t lo,bool neg,
                                                                       int exponent,double& out) {
    namespace R=rounding_detail;
    constexpr int d=R::odd_part(Divisor),k=R::two_power(Divisor),l=R::ceil_log2(d);
    constexpr std::uint64_t magic=R::division_magic(d);
    static_assert(d>1 && l<=9,"o passo (3) pede T = 9 + b >= l: divisor ímpar entre 3 e 511");
    const unsigned w2=static_cast<unsigned>(hi),w1=static_cast<unsigned>(lo>>32),w0=static_cast<unsigned>(lo);
    const unsigned top=w2?w2:w1?w1:w0;  // a palavra mais alta não nula; um só cálculo de comprimento, sem desvio
    const int L=(w2?64:w1?32:0)+R::bit_length(top);
    const int E=L-109+exponent;
    if((hi>>20) || static_cast<unsigned>(E+1000)>1900u)return false;
    const int s=R::positive_part(L-53);
    const unsigned r1=R::shift_right_pair(w1,w2,s),r0=R::shift_right_pair(w0,w1,s);
    const bool up=R::low_bits_on_top(w0,s)>0x80000000u-(r0&1u);  // acima da metade, ou na metade com r0 ímpar
    const std::uint64_t sig=((static_cast<std::uint64_t>(r1)<<32)|r0)+up;
    const std::uint64_t H=R::mul_high(sig<<(s+63-L),magic);
    const unsigned b=static_cast<unsigned>(H>>62);
    const std::uint64_t mant=(H+(0x100u<<b))>>(9+b);
    // A palavra alta do double: o campo do expoente menos 1, mais a de mant, cujo bit 20 (o implícito) completa o
    // campo.
    const unsigned field=static_cast<unsigned>(static_cast<int>(b)+E-l-k+1074);
    const unsigned high=((field<<20)+static_cast<unsigned>(mant>>32))|(neg?0x80000000u:0u);
    out=R::from_bits((static_cast<std::uint64_t>(high)<<32)|static_cast<unsigned>(mant));
    return true;
}
} // namespace stencil::integer_tensor
