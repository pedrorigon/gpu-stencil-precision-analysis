// Teste de try_quantize56 e try_scaled_quotient (applications/common/integer_rounding.hpp; DEC-048, versão 5 do tci8fp64) no
// host, contra as expressões que as funções da versão 1 (integer_tensor.cuh) calculam. Compilado sem contração de
// multiplicação e soma (-ffp-contract=off), como os kernels de Tensor Core (-fmad=false).
// - quantização: todos os campos de expoente (0 a 2046), shift de -8 a 70, mantissas sorteadas e os padrões em volta de
//   cada posição de arredondamento, os dois sinais; dentro do domínio (shift >= -2), contra nearbyintl(ldexpl(valor,
//   56 - expoente)) e contra a transcrição de quantize56; fora dele, e para infinito e NaN, false;
// - quociente: m de 1 a 128 bits, com empates e vai-um no arredondamento a 53 bits, expoentes de -1200 a 1199, os dois
//   sinais e os dois divisores, contra ldexp(double(m), e - 56)/D, a expressão de reference_quotient; todos os m de 1 a
//   2^20; as bordas do domínio (L = 84 e 85, E = -1000, -1001, 900 e 901); o número mágico pela condição de Granlund e
//   Montgomery e em A = 2^63, o dividendo de sig = 2^53; os auxiliares nas pontas dos seus domínios.
//   integer_rounding_check [CASOS]    (padrão: 2^24 quocientes sorteados)
#include "integer_rounding.hpp"
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>
#include <limits>

namespace {
using u64=std::uint64_t;using i64=std::int64_t;using u128=unsigned __int128;
namespace I=stencil::integer_tensor;

u64 bits(double x){u64 b;std::memcpy(&b,&x,sizeof b);return b;}
double from_bits(u64 b){double x;std::memcpy(&x,&b,sizeof x);return x;}
u64 state=0x2026111700000005ULL;  // semente fixa: os mesmos casos em toda execução
u64 next(){u64 z=(state+=0x9e3779b97f4a7c15ULL);z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;z=(z^(z>>27))*0x94d049bb133111ebULL;return z^(z>>31);}

struct Count {
    const char* name;long checked=0,failed=0;
    void check(bool ok,const char* what,long long a=0,long long b=0) {
        ++checked;
        if(!ok && failed++<5)std::printf("%s: %s (%lld, %lld)\n",name,what,a,b);
    }
};

// quantize56() de integer_tensor.cuh, transcrito para o host (com o caso de infinito e NaN fora: lá ele para o kernel).
i64 quantize56_v1(double value,int exponent) {
    const u64 b=bits(value),mag=b&0x7fffffffffffffffULL;
    const int eb=int(mag>>52);
    const u64 m=(mag&0xfffffffffffffULL)|(eb?1ULL<<52:0);
    const int shift=exponent+1023-4-(eb?eb:1);
    u64 q;
    if(shift<=0)q=m<<(-shift);
    else if(shift>=64)q=0;
    else {q=m>>shift;const u64 r=m&((1ULL<<shift)-1),half=1ULL<<(shift-1);q+=(r>half||(r==half&&(q&1)));}
    return b>>63?-static_cast<i64>(q):static_cast<i64>(q);
}
// A fração (52 bits) com o padrão rep em volta da posição de arredondamento shift.
u64 fraction(int rep,int shift) {
    u64 f=next()&0xfffffffffffffULL;
    const bool inside=shift>=1 && shift<=52;
    const u64 low=inside?(1ULL<<shift)-1:0,half=inside?1ULL<<(shift-1):0;
    switch(rep) {
        case 1:if(inside)f=(f&~low)|half;break;      // empate
        case 2:if(inside)f=(f&~low)|(half-1);break;  // logo abaixo
        case 3:if(inside)f=(f&~low)|(half+1);break;  // logo acima
        case 4:if(inside)f=(f&~low)|half|(1ULL<<shift);break;  // empate com o bit de cima ímpar
        case 5:f=0xfffffffffffffULL;break;
        case 6:f=0;break;
        default:break;
    }
    return f&0xfffffffffffffULL;
}
void quantization(Count& c) {
    for(int eb=0;eb<2047;++eb)
    for(int shift=-8;shift<=70;++shift)
    for(int rep=0;rep<8;++rep)
    for(int sign=0;sign<2;++sign) {
        const u64 b=(static_cast<u64>(sign)<<63)|(static_cast<u64>(eb)<<52)|fraction(rep,shift);
        const int exponent=shift-1019+(eb>1?eb:1);
        i64 q=0;
        const bool ok=I::try_quantize56(b,exponent,q);
        if(shift<-2){c.check(!ok,"fora do domínio aceito",eb,shift);continue;}
        if(!ok){c.check(false,"dentro do domínio recusado",eb,shift);continue;}
        const double value=from_bits(b);
        c.check(q==quantize56_v1(value,exponent),"diferente de quantize56",q,quantize56_v1(value,exponent));
        c.check(static_cast<long double>(q)==nearbyintl(ldexpl(static_cast<long double>(value),56-exponent)),
                "diferente de RNE(valor·2^(56-e))",eb,shift);
    }
    for(const double special:{std::numeric_limits<double>::infinity(),-std::numeric_limits<double>::infinity(),
                              std::numeric_limits<double>::quiet_NaN()}) {
        i64 q=0;c.check(!I::try_quantize56(bits(special),1100,q),"infinito ou NaN aceito");
    }
}

double reference(u128 m,bool neg,int exponent,int divisor) {
    const double v=double(m);  // a conversão de 128 bits arredonda ao par, como to_double
    return std::ldexp(neg?-v:v,exponent-56)/double(divisor);
}
int length(u128 m){int L=0;while(m){m>>=1;++L;}return L;}
// Confere um caso: dentro do domínio, os bits da referência; fora dele, false. Devolve se estava no domínio.
bool quotient_case(Count& c,u128 m,bool neg,int exponent,int divisor) {
    const int E=length(m)-109+exponent;
    const bool inside=(m>>84)==0 && E>=-1000 && E<=900;
    double x=0;
    const bool ok=divisor==840?I::try_scaled_quotient<840>(u64(m>>64),u64(m),neg,exponent,x)
                              :I::try_scaled_quotient<5040>(u64(m>>64),u64(m),neg,exponent,x);
    c.check(ok==inside,"domínio diferente do esperado",length(m),E);
    if(ok && inside)c.check(bits(x)==bits(reference(m,neg,exponent,divisor)),"diferente da referência",length(m),exponent);
    return ok;
}
void quotients(Count& c,long n) {
    for(long i=0;i<n;++i) {
        const u64 a=next(),b=next(),h=next();
        const int len=1+int(a%128);
        u128 m=(static_cast<u128>(h)<<64)|b;
        if(len<128)m&=(static_cast<u128>(1)<<len)-1;
        m|=static_cast<u128>(1)<<(len-1);
        if(len>54) {
            const int s=len-53;
            if((a>>8)%5==0)m=(m>>s<<s)|(static_cast<u128>(1)<<(s-1));  // empate no arredondamento a 53 bits
            if((a>>12)%7==0)m|=((static_cast<u128>(1)<<(53+s))-1)&~((static_cast<u128>(1)<<(s-1))-1);  // vai-um até 2^L
        }
        quotient_case(c,m,(a>>50)&1,int((a>>20)%2400)-1200,(a>>40)&1?840:5040);
    }
    for(u64 m=1;m<=(1ULL<<20);++m)
        for(const int exponent:{-30,0,57,400})quotient_case(c,m,m&1,exponent,m&2?840:5040);
}
void borders(Count& c) {
    // L = 84 (o maior m aceito) e 85; E nas duas pontas da faixa, por dentro e por fora.
    for(const int divisor:{840,5040}) {
        const u128 l84=(static_cast<u128>(1)<<83)|0x123456789ULL,l85=static_cast<u128>(1)<<84;
        c.check(quotient_case(c,l84,false,0,divisor),"L = 84 recusado");
        c.check(!quotient_case(c,l85,false,0,divisor),"L = 85 aceito");
        const u128 m=(static_cast<u128>(1)<<60)|0xabcdefULL;  // L = 61: E = exponent - 48
        c.check(quotient_case(c,m,true,-952,divisor),"E = -1000 recusado");
        c.check(!quotient_case(c,m,true,-953,divisor),"E = -1001 aceito");
        c.check(quotient_case(c,m,false,948,divisor),"E = 900 recusado");
        c.check(!quotient_case(c,m,false,949,divisor),"E = 901 aceito");
        // sig arredondado para 2^53: A = 2^63, fora do teorema e conferido aqui.
        c.check(quotient_case(c,(static_cast<u128>(1)<<54)-1,false,0,divisor),"sig = 2^53 recusado");
    }
}
void magic(Count& c) {
    namespace R=I::rounding_detail;
    for(const int d:{105,315}) {
        const int l=R::ceil_log2(d);
        const u128 product=static_cast<u128>(R::division_magic(d))*static_cast<u128>(d),bound=static_cast<u128>(1)<<(63+l);
        c.check(product>=bound && product<=bound+(static_cast<u128>(1)<<l),"condição de Granlund e Montgomery",d);
        const u64 A=1ULL<<63;  // floor(H/2^(l-1)) = floor(A/d) também em A = 2^63
        c.check((R::mul_high(A,R::division_magic(d))>>(l-1))==A/static_cast<u64>(d),"A = 2^63",d);
    }
    c.check(R::odd_part(840)==105 && R::two_power(840)==3 && R::odd_part(5040)==315 && R::two_power(5040)==4,"divisores");
}
// Os auxiliares nas pontas dos seus domínios (o quociente só os usa com m != 0).
void helpers(Count& c) {
    namespace R=I::rounding_detail;
    c.check(R::bit_length(0)==0 && R::bit_length(1)==1 && R::bit_length(0x80000000u)==32,"bit_length");
    c.check(R::low_bits_on_top(0xffffffffu,0)==0 && R::low_bits_on_top(0x5u,3)==0xa0000000u,"low_bits_on_top");
    c.check(R::shift_right_pair(0x89abcdefu,0x01234567u,0)==0x89abcdefu && R::shift_right_pair(0u,1u,31)==2u,"shift_right_pair");
    c.check(R::positive_part(-3)==0 && R::positive_part(0)==0 && R::positive_part(7)==7,"positive_part");
}
} // namespace

int main(int argc,char** argv) {
    const long n=argc>1?std::atol(argv[1]):1L<<24;
    Count q{"quantização"},d{"quociente"},b{"bordas"},m{"número mágico"},h{"auxiliares"};
    quantization(q);quotients(d,n);borders(b);magic(m);helpers(h);
    long failed=0;
    for(const Count* c:{&q,&d,&b,&m,&h}) {
        std::printf("integer_rounding_check: %s, %ld conferências, %ld falhas\n",c->name,c->checked,c->failed);
        failed+=c->failed;
    }
    return failed?1:0;
}
