#pragma once

// Floating-point types of the device-side solver. Every kernel and device buffer
// takes its types from the active policy, so a precision experiment is a new
// policy struct plus a change to the `Precision` alias.
//
//   Field   - wave field (pc,qc)/(pp,qp) in global memory
//   Tile    - the XY plane staged in shared memory. Tile = Field keeps the tile
//             small and converts each neighbour as it is read; Tile = Compute
//             converts each element once, when the tile is filled.
//   Compute - stencil and right-hand-side arithmetic, including the Z register window
//   Model   - per-point model coefficients (ch1d*, v2*)
//
// Fp32 is the control: it reproduces fletcher-baseline kernel_type 11 bit for bit.
//
// [ADAPTAÇÃO, DEC-004] Políticas adicionais, escolhidas na compilação por -DFLETCHER_PRECISION=<nome>
// (um binário por política; o CMake do projeto constrói todas). FP16 não aparece em Compute nem em Model:
// v2px = vpz^2 (1 + 2 eps) ~ 1,3e7 excede o maior finito do FP16 (65504), e usá-lo exigiria reescrever a física
// em variáveis adimensionais. FP8 não é aplicado ao campo de onda: ele parte de zero e varia muitas ordens de
// grandeza no domínio, o que exigiria escala dinâmica a cada passo (mudança de algoritmo).
// [ADAPTAÇÃO, DEC-028] Políticas estendidas: FP8 sem escala no campo (mede a limitação acima, em vez de supô-la),
// modelo em BF16 com cálculo em FP32 (o modelo ocupa a maior parte da memória) e arredondamento estocástico na escrita
// do campo (`stochastic`).
#if defined(__CUDACC__)
  #include <cuda_bf16.h>
  #include <cuda_fp16.h>
  #include <cuda_fp8.h>
  #include <type_traits>
  #include "lowbit_field.hpp"
  #include "fixed_point.hpp"
  #include "emulated_float.hpp"
  #include "rounded_arith.hpp"
  #include "tensor_mma.cuh"
#elif defined(__HIPCC__)
  #include <hip/hip_bf16.h>
  #include <hip/hip_fp16.h>
#endif

struct ConventionalPolicy {
    static constexpr bool difference=false, nondimensional=false;
    static constexpr bool wide_temporal=false;
    static constexpr bool tensor=false,tensor_scalar=false;
    static constexpr bool block_scaled=false;
    static constexpr bool tensor_integer=false,integer_crt=false,integer_dp4a=false;
    static constexpr bool logical_runtime=false;  // formatos lógicos (E, M) escolhidos na execução (A1, C2)
    static constexpr bool incremental=false;  // leapfrog na forma incremental, estado p e incremento u (C1)
    static constexpr bool tensor_v2=false;  // kernels de kernel_propagate_tensor_v2.hpp (DEC-048)
    static constexpr int tensor_float_version=2;  // com tensor_v2: o kernel de ponto flutuante (2 a 10; DEC-048)
    static constexpr int tensor_integer_version=2;  // com tensor_v2: o kernel inteiro (2 a 5; DEC-048)
    static constexpr int tensor_tile=8;
    static constexpr int minimum_cc=0,tensor_parts=1;
    static constexpr int tensor_products=9;  // [Etapa 3] produtos da expansão BF16 (3, 6 ou 9) com tensor_parts = 3
    static constexpr bool tensor_scalar_quantized=false;  // [Etapa 3] aritmética da MMA em CUDA Cores (tensor_scalar)
#if defined(__CUDACC__)
    static constexpr stencil::tensor::Kind tensor_kind=stencil::tensor::Kind::F16;
#endif
    static constexpr const char* backend="cuda_scalar";
};
struct Fp32 : ConventionalPolicy {
    using Field   = float;
    using Tile    = float;
    using Compute = float;
    using Model   = float;
    static constexpr const char* id = "fp32";
    static constexpr const char* names[4] = {"fp32", "fp32", "fp32", "fp32"};  // field, tile, compute, model
    static constexpr bool stochastic = false;
};

struct Fp64 : ConventionalPolicy {
    using Field   = double;
    using Tile    = double;
    using Compute = double;
    using Model   = double;
    static constexpr const char* id = "fp64";
    static constexpr const char* names[4] = {"fp64", "fp64", "fp64", "fp64"};
    static constexpr bool stochastic = false;
};

#if defined(__CUDACC__)
// Armazenamento do campo em 16 bits; o plano em memória compartilhada, o cálculo e o modelo em FP32.
struct Fp16s : ConventionalPolicy {
    using Field   = __half;
    using Tile    = float;
    using Compute = float;
    using Model   = float;
    static constexpr const char* id = "fp16s";
    static constexpr const char* names[4] = {"fp16", "fp32", "fp32", "fp32"};
    static constexpr bool stochastic = false;
};

struct Bf16s : ConventionalPolicy {
    using Field   = __nv_bfloat16;
    using Tile    = float;
    using Compute = float;
    using Model   = float;
    static constexpr const char* id = "bf16s";
    static constexpr const char* names[4] = {"bf16", "fp32", "fp32", "fp32"};
    static constexpr bool stochastic = false;
};

// BF16 em armazenamento, plano, cálculo e modelo (faixa dinâmica do FP32, 8 bits de significando).
struct Bf16 : ConventionalPolicy {
    using Field   = __nv_bfloat16;
    using Tile    = __nv_bfloat16;
    using Compute = __nv_bfloat16;
    using Model   = __nv_bfloat16;
    static constexpr const char* id = "bf16";
    static constexpr const char* names[4] = {"bf16", "bf16", "bf16", "bf16"};
    static constexpr bool stochastic = false;
    static constexpr bool difference=true;
};
struct Bf16legacy:Bf16 {static constexpr const char* id="bf16legacy";static constexpr bool difference=false;};

// Estendidas (DEC-028): plano, cálculo e acumulação em FP32 em todas.
template <class FieldT, class ModelT, bool SR>
struct ExtendedPolicy : ConventionalPolicy {
    using Field   = FieldT;
    using Tile    = float;
    using Compute = float;
    using Model   = ModelT;
    static constexpr bool stochastic = SR;
};
struct Fp8e4m3s : ExtendedPolicy<__nv_fp8_e4m3, float, false> {
    static constexpr const char* id = "fp8e4m3s";
    static constexpr const char* names[4] = {"fp8-e4m3", "fp32", "fp32", "fp32"};
};
struct Fp8e5m2s : ExtendedPolicy<__nv_fp8_e5m2, float, false> {
    static constexpr const char* id = "fp8e5m2s";
    static constexpr const char* names[4] = {"fp8-e5m2", "fp32", "fp32", "fp32"};
};
struct Fp32mbf16 : ExtendedPolicy<float, __nv_bfloat16, false> {
    static constexpr const char* id = "fp32mbf16";
    static constexpr const char* names[4] = {"fp32", "fp32", "fp32", "bf16"};
};
struct Fp16smbf16 : ExtendedPolicy<__half, __nv_bfloat16, false> {
    static constexpr const char* id = "fp16smbf16";
    static constexpr const char* names[4] = {"fp16", "fp32", "fp32", "bf16"};
};
struct Bf16smbf16 : ExtendedPolicy<__nv_bfloat16, __nv_bfloat16, false> {
    static constexpr const char* id = "bf16smbf16";
    static constexpr const char* names[4] = {"bf16", "fp32", "fp32", "bf16"};
};
struct Fp16ssr : ExtendedPolicy<__half, float, true> {
    static constexpr const char* id = "fp16ssr";
    static constexpr const char* names[4] = {"fp16", "fp32", "fp32", "fp32"};
};
struct Bf16ssr : ExtendedPolicy<__nv_bfloat16, float, true> {
    static constexpr const char* id = "bf16ssr";
    static constexpr const char* names[4] = {"bf16", "fp32", "fp32", "fp32"};
};

// Formatos de 4 a 8 bits e ponto fixo com escala estática (lowbit_field.hpp); sufixo z: com escala; sr: estocástico.
#define FLETCHER_LOWBIT(NAME, ID, STORAGE, SR, ...)                                  \
    struct NAME : ExtendedPolicy<fletcher_field::ScaledField<__VA_ARGS__>, float, SR> { \
        static constexpr const char* id = ID;                                        \
        static constexpr const char* names[4] = {STORAGE, "fp32", "fp32", "fp32"};   \
    };
using FF_E4M3 = fletcher_field::NativeFp8<__nv_fp8_e4m3, stencil::LayoutE4M3>;
using FF_E5M2 = fletcher_field::NativeFp8<__nv_fp8_e5m2, stencil::LayoutE5M2>;
FLETCHER_LOWBIT(Fp8e4m3z, "fp8e4m3z", "fp8-e4m3", false, FF_E4M3)
FLETCHER_LOWBIT(Fp8e4m3zsr, "fp8e4m3zsr", "fp8-e4m3", true, FF_E4M3)
FLETCHER_LOWBIT(Fp8e5m2z, "fp8e5m2z", "fp8-e5m2", false, FF_E5M2)
FLETCHER_LOWBIT(Fp8e5m2zsr, "fp8e5m2zsr", "fp8-e5m2", true, FF_E5M2)
FLETCHER_LOWBIT(Fp7e3m3z, "fp7e3m3z", "fp7-e3m3", false, fletcher_field::SoftFp<3, 3>)
FLETCHER_LOWBIT(Fp7e3m3zsr, "fp7e3m3zsr", "fp7-e3m3", true, fletcher_field::SoftFp<3, 3>)
FLETCHER_LOWBIT(Fp6e2m3z, "fp6e2m3z", "fp6-e2m3", false, fletcher_field::SoftFp<2, 3>)
FLETCHER_LOWBIT(Fp6e2m3zsr, "fp6e2m3zsr", "fp6-e2m3", true, fletcher_field::SoftFp<2, 3>)
FLETCHER_LOWBIT(Fp6e3m2z, "fp6e3m2z", "fp6-e3m2", false, fletcher_field::SoftFp<3, 2>)
FLETCHER_LOWBIT(Fp6e3m2zsr, "fp6e3m2zsr", "fp6-e3m2", true, fletcher_field::SoftFp<3, 2>)
FLETCHER_LOWBIT(Fp5e2m2z, "fp5e2m2z", "fp5-e2m2", false, fletcher_field::SoftFp<2, 2>)
FLETCHER_LOWBIT(Fp5e2m2zsr, "fp5e2m2zsr", "fp5-e2m2", true, fletcher_field::SoftFp<2, 2>)
FLETCHER_LOWBIT(Fp5e3m1z, "fp5e3m1z", "fp5-e3m1", false, fletcher_field::SoftFp<3, 1>)
FLETCHER_LOWBIT(Fp5e3m1zsr, "fp5e3m1zsr", "fp5-e3m1", true, fletcher_field::SoftFp<3, 1>)
FLETCHER_LOWBIT(Fp4e2m1z, "fp4e2m1z", "fp4-e2m1", false, fletcher_field::SoftFp<2, 1>)
FLETCHER_LOWBIT(Fp4e2m1zsr, "fp4e2m1zsr", "fp4-e2m1", true, fletcher_field::SoftFp<2, 1>)
FLETCHER_LOWBIT(Q32, "q32", "q32", false, fletcher_field::Fixed<32>)
FLETCHER_LOWBIT(Q16, "q16", "q16", false, fletcher_field::Fixed<16>)
FLETCHER_LOWBIT(Q16sr, "q16sr", "q16", true, fletcher_field::Fixed<16>)
FLETCHER_LOWBIT(Q12sr, "q12sr", "q12", true, fletcher_field::Fixed<12>)
FLETCHER_LOWBIT(Q8, "q8", "q8", false, fletcher_field::Fixed<8>)
FLETCHER_LOWBIT(Q8sr, "q8sr", "q8", true, fletcher_field::Fixed<8>)
FLETCHER_LOWBIT(Q6sr, "q6sr", "q6", true, fletcher_field::Fixed<6>)
FLETCHER_LOWBIT(Q5sr, "q5sr", "q5", true, fletcher_field::Fixed<5>)
FLETCHER_LOWBIT(Q4sr, "q4sr", "q4", true, fletcher_field::Fixed<4>)
#undef FLETCHER_LOWBIT

// [A1, C2] Formatos lógicos (E, M) escolhidos na execução (--state-format, --state-rounding, --model-format): o estado
// fica guardado em FP32 e é arredondado ao formato em cada escrita e na inserção da fonte; os coeficientes do meio são
// arredondados no host, antes do envio. Plano, cálculo e acumulação em FP32. Sem as opções, Exmy é o Fp32 e Exmynd é o
// Fp32nd, bit a bit (mesmos kernels e mesmas opções de compilação).
struct Exmy : ConventionalPolicy {
    using Field   = float;
    using Tile    = float;
    using Compute = float;
    using Model   = float;
    static constexpr const char* id = "exmy";
    static constexpr const char* names[4] = {"fp32", "fp32", "fp32", "fp32"};
    static constexpr bool stochastic = false, logical_runtime = true;
};
struct Exmynd : Exmy {
    static constexpr const char* id = "exmynd";
    static constexpr const char* names[4] = {"fp32", "fp32", "fp32", "fp32-dt2"};
    static constexpr bool difference = true, nondimensional = true;
};

// [C1] Leapfrog na forma incremental (kernel_propagate_incremental.hpp): o estado p e o incremento de meio passo
// u = p^n - p^{n-1} em buffers próprios, cada um com o seu formato lógico (--state-format e --increment-format, com
// --state-rounding e --increment-rounding). Plano, cálculo e acumulação em FP32, como o Exmy; sem as opções, é o
// leapfrog incremental em FP32. Fp64i é a mesma forma em FP64, para conferir a equivalência com o Fp64 original.
struct Exmyi : Exmy {
    static constexpr const char* id = "exmyi";
    static constexpr bool incremental = true;
};
struct Fp64i : Fp64 {
    static constexpr const char* id = "fp64i";
    static constexpr bool incremental = true;
};

// FP64 emulado por pares de FP32, sem instrução FP64 no kernel (estado em 8 bytes, como o FP64 nativo).
struct Dw32 : ConventionalPolicy {
    using Field   = fletcher_field::DW32;
    using Tile    = fletcher_field::DW32;
    using Compute = fletcher_field::DW32;
    using Model   = float;
    static constexpr const char* id = "dw32";
    static constexpr const char* names[4] = {"dw32", "dw32", "dw32", "fp32"};
    static constexpr bool stochastic = false;
};

// DEC-034: arithmetic policies, independently selectable from storage-only controls.
template<class F,class C,class M,bool ND=false> struct DifferencePolicy:ConventionalPolicy {
    using Field=F;using Tile=C;using Compute=C;using Model=M;
    static constexpr bool difference=true, nondimensional=ND, stochastic=false;
};
#define FLETCHER_COMPUTE(NAME,ID,F,C,M,ND,FS,CS,MS) \
    struct NAME:DifferencePolicy<F,C,M,ND> { \
      static constexpr const char* id=ID; \
      static constexpr const char* names[4]={FS,CS,CS,MS}; \
    };
FLETCHER_COMPUTE(Fp32diff,"fp32diff",float,float,float,false,"fp32","fp32","fp32")
FLETCHER_COMPUTE(Fp64diff,"fp64diff",double,double,double,false,"fp64","fp64","fp64")
FLETCHER_COMPUTE(Bf16diff,"bf16diff",__nv_bfloat16,__nv_bfloat16,__nv_bfloat16,false,"bf16","bf16","bf16")
FLETCHER_COMPUTE(Fp32nd,"fp32nd",float,float,float,true,"fp32","fp32","fp32-dt2")
FLETCHER_COMPUTE(Fp16nd,"fp16nd",__half,__half,__half,true,"fp16","fp16","fp16-dt2")
FLETCHER_COMPUTE(Bf16nd,"bf16nd",__nv_bfloat16,__nv_bfloat16,__nv_bfloat16,true,"bf16","bf16","bf16-dt2")
FLETCHER_COMPUTE(I16q12,"i16q12",stencil::I16Q12,stencil::I32Q24,stencil::I32Q24,true,"i16q12","i32q24","i32q24-dt2")
FLETCHER_COMPUTE(I32q24,"i32q24",stencil::I32Q24,stencil::I32Q24,stencil::I32Q24,true,"i32q24","i32q24","i32q24-dt2")
using E4C=stencil::EmulatedFloat<stencil::LayoutE4M3>;
using E5C=stencil::EmulatedFloat<stencil::LayoutE5M2>;
using E6C=stencil::EmulatedFloat<stencil::FpLayout<3,2,stencil::FpSpecials::None>>;
using E4B=stencil::EmulatedFloat<stencil::FpLayout<2,1,stencil::FpSpecials::None>>;
FLETCHER_COMPUTE(Emue4m3,"emue4m3",E4C,E4C,E4C,true,"logical-e4m3","logical-e4m3","logical-e4m3")
FLETCHER_COMPUTE(Emue5m2,"emue5m2",E5C,E5C,E5C,true,"logical-e5m2","logical-e5m2","logical-e5m2")
FLETCHER_COMPUTE(Emufp6,"emufp6",E6C,E6C,E6C,true,"logical-e3m2","logical-e3m2","logical-e3m2")
FLETCHER_COMPUTE(Emufp4,"emufp4",E4B,E4B,E4B,true,"logical-e2m1","logical-e2m1","logical-e2m1")
// [Etapa 3] Aritmética emulada corretamente arredondada em formatos (E, M) de 16 a 28 bits e posit(16,1): toda operação
// arredondada ao formato (rounded_arith.hpp), com o estado no contêiner do formato e a forma adimensional do fp16nd.
// E5M10 e E8M7 são controles do emulador (o FP16 e o BF16 adimensionais). Nos formatos de 16 bits, o campo e os
// coeficientes ficam no código de 16 bits (PackedFloat, Posit16) e o ladrilho e os registradores no valor exato em
// float (RoundedFloat, Posit16Value): o código é desempacotado uma vez por leitura global, e não a cada operação.
template<int E,int M> using RFl=stencil::RoundedFloat<stencil::FpLayout<E,M,stencil::FpSpecials::Ieee>>;
template<int E,int M> using PFl=stencil::PackedFloat<stencil::FpLayout<E,M,stencil::FpSpecials::Ieee>>;
using RFe5m10=RFl<5,10>;using RFe8m7=RFl<8,7>;using RFe6m9=RFl<6,9>;using RFe8m10=RFl<8,10>;
using RFe8m13=RFl<8,13>;using RFe8m16=RFl<8,16>;using RFe8m19=RFl<8,19>;
using PFe5m10=PFl<5,10>;using PFe8m7=PFl<8,7>;using PFe6m9=PFl<6,9>;
FLETCHER_COMPUTE(Emue5m10,"emue5m10",PFe5m10,RFe5m10,PFe5m10,true,"logical-e5m10","logical-e5m10","logical-e5m10")
FLETCHER_COMPUTE(Emue8m7,"emue8m7",PFe8m7,RFe8m7,PFe8m7,true,"logical-e8m7","logical-e8m7","logical-e8m7")
FLETCHER_COMPUTE(Emue6m9,"emue6m9",PFe6m9,RFe6m9,PFe6m9,true,"logical-e6m9","logical-e6m9","logical-e6m9")
FLETCHER_COMPUTE(Emue8m10,"emue8m10",RFe8m10,RFe8m10,RFe8m10,true,"logical-e8m10","logical-e8m10","logical-e8m10")
FLETCHER_COMPUTE(Emue8m13,"emue8m13",RFe8m13,RFe8m13,RFe8m13,true,"logical-e8m13","logical-e8m13","logical-e8m13")
FLETCHER_COMPUTE(Emue8m16,"emue8m16",RFe8m16,RFe8m16,RFe8m16,true,"logical-e8m16","logical-e8m16","logical-e8m16")
FLETCHER_COMPUTE(Emue8m19,"emue8m19",RFe8m19,RFe8m19,RFe8m19,true,"logical-e8m19","logical-e8m19","logical-e8m19")
FLETCHER_COMPUTE(Emup16,"emup16",stencil::Posit16,stencil::Posit16Value,stencil::Posit16,true,"posit16es1","posit16es1","posit16es1")
#undef FLETCHER_COMPUTE
// [Etapa 3] Estado FP32 e tendência em 16 bits (Klöwer et al., 2022): o plano XY e a janela em Z guardam o campo em 16
// bits para o estêncil e o lado direito, como no fp16nd; a soma do leapfrog usa os níveis de tempo em FP32, lidos do
// próprio campo (kernel_propagate, ramo WideState).
struct Fp16t32:DifferencePolicy<float,__half,__half,true> {
    static constexpr const char* id="fp16t32";static constexpr bool wide_temporal=true;
    static constexpr const char* names[4]={"fp32","fp16","fp16","fp16-dt2"};
};
struct Bf16t32:DifferencePolicy<float,__nv_bfloat16,__nv_bfloat16,true> {
    static constexpr const char* id="bf16t32";static constexpr bool wide_temporal=true;
    static constexpr const char* names[4]={"fp32","bf16","bf16","bf16-dt2"};
};
// [Etapa 3] FP16 adimensional com integração temporal compensada: estado em dois FP16 (alto + resto, HalfPair), estêncil e
// lado direito em FP16 sobre a parte alta, soma do leapfrog em FP32 sobre alto + resto (Klöwer, Düben e Palmer, 2020).
struct Fp16ndk:DifferencePolicy<fletcher_field::HalfPair,__half,__half,true> {
    static constexpr const char* id="fp16ndk";static constexpr bool wide_temporal=true;
    static constexpr const char* names[4]={"fp16+fp16-residual","fp16","fp16","fp16-dt2"};
};
struct Fp16ndsr:Fp16nd {
    static constexpr const char* id="fp16ndsr";static constexpr bool stochastic=true,wide_temporal=true;
};
struct I16q12sr:I16q12 { static constexpr const char* id="i16q12sr";static constexpr bool stochastic=true; };
template<class F,stencil::tensor::Kind K,bool Scalar=false> struct TensorPolicy:ConventionalPolicy {
    using Field=F;using Tile=float;using Compute=float;using Model=float;
    static constexpr bool tensor=true,tensor_scalar=Scalar,stochastic=false;
    static constexpr stencil::tensor::Kind tensor_kind=K;
    static constexpr int minimum_cc=(K==stencil::tensor::Kind::E4M3||K==stencil::tensor::Kind::E5M2)?89:80;
};
#define FLETCHER_TENSOR(NAME,ID,F,K,SCALAR,FS,CS) \
struct NAME:TensorPolicy<F,stencil::tensor::Kind::K,SCALAR> { \
static constexpr const char* id=ID;static constexpr const char* names[4]={FS,"fp32",CS,"fp32"};};
FLETCHER_TENSOR(Tc16,"tc16",__half,F16,false,"fp16","tensor_fp16_fp32")
FLETCHER_TENSOR(Tcbf16,"tcbf16",__nv_bfloat16,BF16,false,"bf16","tensor_bf16_fp32")
FLETCHER_TENSOR(Tce4m3,"tce4m3",fletcher_field::ScaledField<FF_E4M3>,E4M3,false,"fp8-e4m3","tensor_e4m3_fp32")
FLETCHER_TENSOR(Tce5m2,"tce5m2",fletcher_field::ScaledField<FF_E5M2>,E5M2,false,"fp8-e5m2","tensor_e5m2_fp32")
FLETCHER_TENSOR(Tc32control,"tc32control",float,F16,true,"fp32","fp32")
FLETCHER_TENSOR(Tctf32,"tctf32",float,TF32,false,"fp32","tensor_tf32_fp32")  // [Etapa 3]
FLETCHER_TENSOR(Tc16h,"tc16h",__half,F16H,false,"fp16","tensor_fp16_fp16acc")  // [Etapa 3] acumulação FP16 na MMA
// [Etapa 3] A aritmética do tc16 e do tcbf16 (operandos em 16 bits, produto exato, soma FP32) em CUDA Cores, na mesma
// organização em ladrilhos: separa o efeito da unidade (Tensor Cores) do efeito da aritmética.
struct Tcs16:TensorPolicy<__half,stencil::tensor::Kind::F16,true> {
    static constexpr const char* id="tcs16";static constexpr bool tensor_scalar_quantized=true;
    static constexpr const char* names[4]={"fp16","fp32","fp16_operands_fp32_fma","fp32"};
};
struct Tcsbf16:TensorPolicy<__nv_bfloat16,stencil::tensor::Kind::BF16,true> {
    static constexpr const char* id="tcsbf16";static constexpr bool tensor_scalar_quantized=true;
    static constexpr const char* names[4]={"bf16","fp32","bf16_operands_fp32_fma","fp32"};
};
#undef FLETCHER_TENSOR
// [Etapa 3] 3×TF32: dados e pesos em parte alta e baixa em TF32, três produtos por par (Ootomo e Yokota, 2022).
struct Tctf32x3:TensorPolicy<float,stencil::tensor::Kind::TF32> {
 static constexpr const char* id="tctf32x3";static constexpr const char* names[4]={"fp32","fp32","tf32_2_components_3_mma","fp32"};static constexpr int tensor_parts=2;
};
struct Tcbf16x9:TensorPolicy<float,stencil::tensor::Kind::BF16> {
 static constexpr const char* id="tcbf16x9";static constexpr const char* names[4]={"fp32","fp32","bf16_3_components_9_mma","fp32"};static constexpr int tensor_parts=3;
};
// [Etapa 3] BF16×3 e BF16×6 (Henry, Tang e Heinecke, 2019): os produtos entre componentes i e j com i + j <= 1 ou <= 2.
struct Tcbf16x3:Tcbf16x9 {
 static constexpr const char* id="tcbf16x3";static constexpr const char* names[4]={"fp32","fp32","bf16_3_components_3_mma","fp32"};static constexpr int tensor_products=3;
};
struct Tcbf16x6:Tcbf16x9 {
 static constexpr const char* id="tcbf16x6";static constexpr const char* names[4]={"fp32","fp32","bf16_3_components_6_mma","fp32"};static constexpr int tensor_products=6;
};
struct Bfp16tc16:Tc16 {static constexpr const char* id="bfp16tc16";static constexpr bool block_scaled=true;};
struct Bfp8tc16:TensorPolicy<__nv_fp8_e4m3,stencil::tensor::Kind::F16> {
    static constexpr const char* id="bfp8tc16";static constexpr bool block_scaled=true;
    static constexpr const char* names[4]={"bfp8-e4m3","fp32","tensor_fp16_fp32","fp32"};
};
struct Bfp8tce4m3:TensorPolicy<__nv_fp8_e4m3,stencil::tensor::Kind::E4M3> {
    static constexpr const char* id="bfp8tce4m3";static constexpr bool block_scaled=true;
    static constexpr const char* names[4]={"bfp8-e4m3","fp32","tensor_e4m3_fp32","fp32"};
};
template<bool CRT,bool DP> struct IntegerTensorPolicy:ConventionalPolicy {
    using Field=double;using Tile=double;using Compute=double;using Model=double;
    static constexpr bool tensor=true,tensor_integer=true,integer_crt=CRT,integer_dp4a=DP,stochastic=false;
    static constexpr int tensor_tile=6,minimum_cc=80;
};
struct Tci8fp64:IntegerTensorPolicy<false,false> {
    static constexpr const char* id="tci8fp64";static constexpr const char* names[4]={"fp64","fp64","int8_mma_fp64_reconstruction","fp64"};
};
struct Tci8crt:IntegerTensorPolicy<true,false> {
    static constexpr const char* id="tci8crt";static constexpr const char* names[4]={"fp64","fp64","int8_mma_crt_fp64_reconstruction","fp64"};
};
// DEC-048: a mesma aritmética de Tc16 e de Tci8fp64, com a memória compartilhada reorganizada (kernel_propagate_tensor_v2.hpp).
struct Tc16v2:Tc16 {static constexpr const char* id="tc16v2";static constexpr bool tensor_v2=true;};
struct Tci8fp64v2:Tci8fp64 {static constexpr const char* id="tci8fp64v2";static constexpr bool tensor_v2=true;};
// DEC-048: a versão 2 de Tci8fp64 com as leituras do ponto antes do ladrilho, as varreduras independentes na mesma
// fase e as varreduras largas só com as linhas lidas depois; os mesmos bits.
struct Tci8fp64v3:Tci8fp64v2 {static constexpr const char* id="tci8fp64v3";static constexpr int tensor_integer_version=3;};
// DEC-048: a versão 3 de Tci8fp64 com os temporários compactos (4 barreiras); os mesmos bits.
struct Tci8fp64v4:Tci8fp64v3 {static constexpr const char* id="tci8fp64v4";static constexpr int tensor_integer_version=4;};
// DEC-048: a versão 4 de Tci8fp64 com a quantização e o quociente de integer_rounding.hpp; os mesmos bits.
struct Tci8fp64v5:Tci8fp64v4 {static constexpr const char* id="tci8fp64v5";static constexpr int tensor_integer_version=5;};
// DEC-048: a versão 2 de Tc16 com a divisão sem o zero, as leituras do ponto antes do ladrilho e a carga dele
// desenrolada; os mesmos bits.
struct Tc16v3:Tc16v2 {static constexpr const char* id="tc16v3";static constexpr int tensor_float_version=3;};
// DEC-048: a versão 3 com as varreduras independentes na mesma fase (6 barreiras, eram 9); os mesmos bits.
struct Tc16v4:Tc16v3 {static constexpr const char* id="tc16v4";static constexpr int tensor_float_version=4;};
// DEC-048: a versão 4 sem as linhas das varreduras largas que nenhum termo cruzado lê; os mesmos bits.
struct Tc16v5:Tc16v4 {static constexpr const char* id="tc16v5";static constexpr int tensor_float_version=5;};
// DEC-048: a versão 5 com o quociente pelo momento sem divisão nem desvio e a carga do ladrilho em leituras de 16
// bytes; os mesmos bits.
struct Tc16v6:Tc16v5 {static constexpr const char* id="tc16v6";static constexpr int tensor_float_version=6;};
// DEC-048: a versão 6 com o mínimo de um bloco por SM no __launch_bounds__ (sem derramamento de registradores).
struct Tc16v7:Tc16v6 {static constexpr const char* id="tc16v7";static constexpr int tensor_float_version=7;};
// DEC-048: a versão 7 com dois blocos por SM (ladrilho de entrada em FP16 e temporário compacto); os mesmos bits.
struct Tc16v8:Tc16v7 {static constexpr const char* id="tc16v8";static constexpr int tensor_float_version=8;};
// DEC-048: a versão 8 com os coeficientes, o modelo e o campo anterior lidos onde são usados; os mesmos bits.
struct Tc16v9:Tc16v8 {static constexpr const char* id="tc16v9";static constexpr int tensor_float_version=9;};
// DEC-048: a versão 9 com a carga do ladrilho em pares de pontos; os mesmos bits.
struct Tc16v10:Tc16v9 {static constexpr const char* id="tc16v10";static constexpr int tensor_float_version=10;};
struct Dp4afp64:IntegerTensorPolicy<false,true> {
    static constexpr int minimum_cc=61;
    static constexpr const char* id="dp4afp64";static constexpr const char* names[4]={"fp64","fp64","int8_dp4a_fp64_reconstruction","fp64"};
};
#endif

#ifndef FLETCHER_PRECISION
#define FLETCHER_PRECISION Fp32
#endif
using Precision = FLETCHER_PRECISION;
