#include "cuda_driver.hpp"
#include "model_setup.hpp"
#include "kernels/kernel_extract_output.hpp"
#include "kernels/kernel_insert_source.hpp"
#include "fp_format_text.hpp"
#include "kernels/kernel_propagate.hpp"
#include "kernels/kernel_propagate_incremental.hpp"
#include "kernels/kernel_propagate_tensor.hpp"
#include "kernels/kernel_propagate_integer_tensor.hpp"
#include "kernels/kernel_propagate_tensor_v2.hpp"
#include "repetitions.hpp"
#include <chrono>
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <type_traits>
#include <utility>
#include <vector>

// Aborts on any CUDA runtime error. After a kernel launch, call
// CUDA_CALL(cudaGetLastError()) to catch launch failures such as
// "too many resources", then CUDA_CALL(cudaDeviceSynchronize()) for
// asynchronous execution errors. Without both, launch failures pass silently.
#define CUDA_CALL(call) do {                                                  \
    const cudaError_t stencil_cuda_call_status = (call);                                           \
    if (stencil_cuda_call_status != cudaSuccess) {                                                 \
        fprintf(stderr, "CUDA ERROR: %s at %s:%d\n",                          \
                cudaGetErrorString(stencil_cuda_call_status), __FILE__, __LINE__);                 \
        exit(1);                                                              \
    }                                                                         \
} while (0)

// [ADAPTAÇÃO, DEC-028] Alocação grande sem memória: código 5, o mesmo de "não coube" do HotSpot3D.
#define CUDA_ALLOC(call) do {                                                 \
    const cudaError_t err = (call);                                           \
    if (err == cudaErrorMemoryAllocation) {                                   \
        fprintf(stderr, "resource_unavailable: %s at %s:%d\n",                \
                cudaGetErrorString(err), __FILE__, __LINE__);                 \
        exit(5);                                                              \
    }                                                                         \
    CUDA_CALL(err);                                                           \
} while (0)

namespace {
template<class P> auto tensorKernel() {
    if constexpr(P::tensor_v2) {
        if constexpr(P::tensor_integer && P::tensor_integer_version==5)return fletcher_tensor::v2::kernel_propagate_integer_tensor_v5<typename P::Field,typename P::Model,P::integer_crt,P::integer_dp4a>;
        else if constexpr(P::tensor_integer && P::tensor_integer_version==4)return fletcher_tensor::v2::kernel_propagate_integer_tensor_v4<typename P::Field,typename P::Model,P::integer_crt,P::integer_dp4a>;
        else if constexpr(P::tensor_integer && P::tensor_integer_version==3)return fletcher_tensor::v2::kernel_propagate_integer_tensor_v3<typename P::Field,typename P::Model,P::integer_crt,P::integer_dp4a>;
        else if constexpr(P::tensor_integer)return fletcher_tensor::v2::kernel_propagate_integer_tensor_v2<typename P::Field,typename P::Model,P::integer_crt,P::integer_dp4a>;
        else if constexpr(P::tensor_float_version==10)return fletcher_tensor::v2::kernel_propagate_tensor_v10<typename P::Field,typename P::Model,P::tensor_kind,P::tensor_scalar,P::stochastic,P::tensor_parts>;
        else if constexpr(P::tensor_float_version==9)return fletcher_tensor::v2::kernel_propagate_tensor_v9<typename P::Field,typename P::Model,P::tensor_kind,P::tensor_scalar,P::stochastic,P::tensor_parts>;
        else if constexpr(P::tensor_float_version==8)return fletcher_tensor::v2::kernel_propagate_tensor_v8<typename P::Field,typename P::Model,P::tensor_kind,P::tensor_scalar,P::stochastic,P::tensor_parts>;
        else if constexpr(P::tensor_float_version==7)return fletcher_tensor::v2::kernel_propagate_tensor_v7<typename P::Field,typename P::Model,P::tensor_kind,P::tensor_scalar,P::stochastic,P::tensor_parts>;
        else if constexpr(P::tensor_float_version==6)return fletcher_tensor::v2::kernel_propagate_tensor_v6<typename P::Field,typename P::Model,P::tensor_kind,P::tensor_scalar,P::stochastic,P::tensor_parts>;
        else if constexpr(P::tensor_float_version==5)return fletcher_tensor::v2::kernel_propagate_tensor_v5<typename P::Field,typename P::Model,P::tensor_kind,P::tensor_scalar,P::stochastic,P::tensor_parts>;
        else if constexpr(P::tensor_float_version==4)return fletcher_tensor::v2::kernel_propagate_tensor_v4<typename P::Field,typename P::Model,P::tensor_kind,P::tensor_scalar,P::stochastic,P::tensor_parts>;
        else if constexpr(P::tensor_float_version==3)return fletcher_tensor::v2::kernel_propagate_tensor_v3<typename P::Field,typename P::Model,P::tensor_kind,P::tensor_scalar,P::stochastic,P::tensor_parts>;
        else return fletcher_tensor::v2::kernel_propagate_tensor_v2<typename P::Field,typename P::Model,P::tensor_kind,P::tensor_scalar,P::stochastic,P::tensor_parts>;
    } else if constexpr(P::tensor_integer)return fletcher_tensor::kernel_propagate_integer_tensor<typename P::Field,typename P::Model,P::integer_crt,P::integer_dp4a>;
    else return fletcher_tensor::kernel_propagate_tensor<typename P::Field,typename P::Model,P::tensor_kind,P::tensor_scalar,P::stochastic,P::tensor_parts,8,P::tensor_products,P::tensor_scalar_quantized>;
}
// O nome do kernel da família da versão 2, para o contrato numérico (DEC-048).
template<class P> constexpr const char* tensorV2KernelName() {
    constexpr const char* float_kernels[]={"kernel_propagate_tensor_v2","kernel_propagate_tensor_v3","kernel_propagate_tensor_v4",
                                           "kernel_propagate_tensor_v5","kernel_propagate_tensor_v6","kernel_propagate_tensor_v7",
                                           "kernel_propagate_tensor_v8","kernel_propagate_tensor_v9","kernel_propagate_tensor_v10"};
    constexpr const char* integer_kernels[]={"kernel_propagate_integer_tensor_v2","kernel_propagate_integer_tensor_v3",
                                             "kernel_propagate_integer_tensor_v4","kernel_propagate_integer_tensor_v5"};
    return P::tensor_integer?integer_kernels[P::tensor_integer_version-2]:float_kernels[P::tensor_float_version-2];
}
template<class P> constexpr size_t tensorSharedBytes() {
    if constexpr(P::tensor_v2)return P::tensor_integer?(P::tensor_integer_version>=4?fletcher_tensor::v2::IntegerLayoutV4::bytes:
                                                      P::tensor_integer_version==3?fletcher_tensor::v2::IntegerLayoutV3::bytes:
                                                      fletcher_tensor::v2::IntegerLayout::bytes):
        P::tensor_float_version>=8?fletcher_tensor::v2::FloatLayoutV8::bytes:
        P::tensor_float_version>=4?fletcher_tensor::v2::FloatLayoutV4::bytes:fletcher_tensor::v2::FloatLayout::bytes;
    else if constexpr(P::tensor_integer)return fletcher_tensor::IntegerLayout<6>::bytes;else return fletcher_tensor::Layout<8>::bytes;
}
template<class P> constexpr int tensorThreads() {
    if constexpr(P::tensor_v2)return P::tensor_integer?fletcher_tensor::v2::IntegerLayout::threads:fletcher_tensor::v2::FloatLayout::threads;
    else if constexpr(P::tensor_integer)return fletcher_tensor::IntegerLayout<6>::threads;else return fletcher_tensor::Layout<8>::threads;
}

// Host data of a model array in precision M: float goes up as built, any other
// M is converted into `converted` first.
inline const float* asModel(const std::vector<float>& host, std::vector<float>&)
{
    return host.data();
}

// [ADAPTAÇÃO, DEC-028] O meio é homogêneo fora da zona de absorção: repete a última conversão quando o valor se repete
// (mesmo resultado de assign, sem converter bilhões de valores iguais nas malhas grandes).
template<class M>
const M* asModel(const std::vector<float>& host, std::vector<M>& converted)
{
    converted.resize(host.size());
    float last = 0.0f;
    M last_converted = static_cast<M>(last);
    for (size_t i = 0; i < host.size(); ++i) {
        if (host[i] != last) {
            last = host[i];
            last_converted = static_cast<M>(last);
        }
        converted[i] = last_converted;
    }
    return converted.data();
}

// Instâncias escalares de kernel_propagate da política P: a de sempre e, nas políticas com formatos lógicos (A1), a que
// arredonda o estado ao formato escolhido na execução (o sorteio vem do formato, não de P::stochastic).
template<class P> auto plainKernel() {
    return kernel_propagate<typename P::Field,typename P::Tile,typename P::Compute,typename P::Model,P::stochastic,
                            P::difference,P::nondimensional,P::wide_temporal>;
}
template<class P> auto logicalKernel() {
    return kernel_propagate<typename P::Field,typename P::Tile,typename P::Compute,typename P::Model,false,
                            P::difference,P::nondimensional,P::wide_temporal,true>;
}
// [C1] Instâncias do leapfrog incremental: a de sempre e, na política com formatos lógicos, a que arredonda o estado e o
// incremento aos formatos escolhidos na execução. Só as políticas incrementais as instanciam.
template<class P> auto incrementalKernel() {
    static_assert(!P::difference && !P::nondimensional && !P::wide_temporal && !P::tensor && !P::block_scaled,
                  "o leapfrog incremental parte do kernel escalar dimensional");
    return kernel_propagate_incremental<typename P::Field,typename P::Tile,typename P::Compute,typename P::Model,false>;
}
template<class P> auto incrementalLogicalKernel() {
    static_assert(P::logical_runtime, "os formatos lógicos do incremento exigem a política Exmyi");
    return kernel_propagate_incremental<typename P::Field,typename P::Tile,typename P::Compute,typename P::Model,true>;
}

// [C2] Arredonda os coeficientes do meio ao formato lógico do modelo, no lugar, e devolve o primeiro coeficiente não
// nulo no domínio físico que virou 0 (DEC-046), na ordem de lostDomainCoefficient; nullptr se nenhum. `border` = halo +
// camada absorvente, cujas velocidades aleatórias ficam de fora da recusa, como lá.
const char* roundLogicalModel(HostModel& m, const stencil::FpFormat& format, const int sx, const int sy, const int sz,
                              const int border)
{
    const std::pair<const char*, std::vector<float>*> arrays[] = {
        {"ch1dxx", &m.ch1dxx}, {"ch1dyy", &m.ch1dyy}, {"ch1dzz", &m.ch1dzz}, {"ch1dxy", &m.ch1dxy},
        {"ch1dyz", &m.ch1dyz}, {"ch1dxz", &m.ch1dxz}, {"v2px", &m.v2px}, {"v2pz", &m.v2pz},
        {"v2sz", &m.v2sz}, {"v2pn", &m.v2pn}};
    const char* lost = nullptr;
    for (const auto& [name, values] : arrays) {
        for (int z = 0; z < sz; ++z)
            for (int y = 0; y < sy; ++y) {
                const bool inside = z >= border && z < sz - border && y >= border && y < sy - border;
                float* const row = values->data() + (static_cast<size_t>(z) * sy + y) * sx;
                for (int x = 0; x < sx; ++x) {
                    const float v = row[x], r = stencil::fp_round_rt(v, 0u, format);
                    if (!lost && inside && x >= border && x < sx - border && v != 0.0f && r == 0.0f) lost = name;
                    row[x] = r;
                }
            }
    }
    return lost;
}

// Tipo do valor gravado no estado final.
template<class T> struct StateFileT { using type = T; };
template<class C> struct StateFileT<fletcher_field::ScaledField<C>> { using type = float; };
template<> struct StateFileT<fletcher_field::DW32> { using type = double; };
template<class I,int F> struct StateFileT<stencil::FixedPoint<I,F>> {using type=std::conditional_t<(sizeof(I)>2),double,float>;};
template<class L>struct StateFileT<stencil::EmulatedFloat<L>>{using type=float;};
template<class L>struct StateFileT<stencil::RoundedFloat<L>>{using type=float;};  // [Etapa 3]
template<class L>struct StateFileT<stencil::PackedFloat<L>>{using type=float;};
template<>struct StateFileT<stencil::Posit16>{using type=float;};
template<>struct StateFileT<fletcher_field::HalfPair>{using type=float;};
template<class T> using StateFile = typename StateFileT<T>::type;
using OutputState=std::conditional_t<Precision::block_scaled,float,StateFile<Precision::Field>>;
float hostBlockScale(long long i,int component,const std::vector<float2>& scales,int sx,int sy,int sz,int bord) {
    const int s=fletcher_bfp::index(i%sx,(i/sx)%sy,i/(sx*sy),sx,sy,sz,bord);
    return s<0?1.0f:(component?scales[s].y:scales[s].x);
}
template<class To, class From>
To stateValue(const From& v)
{
    if constexpr (std::is_same<To, From>::value) return v;
    else return static_cast<To>(v);
}

using Clock = std::chrono::steady_clock;
double since(Clock::time_point t0) { return std::chrono::duration<double>(Clock::now() - t0).count(); }

double elapsed(cudaEvent_t a, cudaEvent_t b)
{
    CUDA_CALL(cudaEventSynchronize(b));
    float ms = 0;
    CUDA_CALL(cudaEventElapsedTime(&ms, a, b));
    return ms * 1e-3;
}

} // namespace

template<class Policy>
CudaDriverT<Policy>::CudaDriverT(int argc, char** argv){}

template<class Policy>
void CudaDriverT<Policy>::initialize(
    const int sx_, const int sy_, const int sz_,
    const float dx_, const float dy_, const float dz_,
    const float dt_,
    const int nx_, const int ny_, const int nz_,
    const int bord_, const int absorb_,
    const int block_x_, const int block_y_)
{
    sx = sx_;     sy = sy_;    sz = sz_;
    dx = dx_;     dy = dy_;    dz = dz_;
    dt = dt_;
    nx = nx_;     ny = ny_;    nz = nz_;
    bord = bord_; absorb = absorb_;
    block_x = block_x_; block_y = block_y_;
    if constexpr(Precision::tensor) {
        int device=0;CUDA_CALL(cudaGetDevice(&device));cudaDeviceProp p{};CUDA_CALL(cudaGetDeviceProperties(&p,device));
        if(p.major*10+p.minor<Precision::minimum_cc || p.sharedMemPerBlockOptin<tensorSharedBytes<Precision>()) {
            fprintf(stderr,"resource_unavailable: %s requires sm_%d and %zu bytes shared memory per block\n",Precision::id,Precision::minimum_cc,tensorSharedBytes<Precision>());exit(5);
        }
        CUDA_CALL(cudaFuncSetAttribute(tensorKernel<Precision>(),cudaFuncAttributeMaxDynamicSharedMemorySize,int(tensorSharedBytes<Precision>())));
        if constexpr(Precision::tensor_v2 && !Precision::tensor_integer && Precision::tensor_float_version>=8)  // dois blocos por SM (DEC-048)
            CUDA_CALL(cudaFuncSetAttribute(tensorKernel<Precision>(),cudaFuncAttributePreferredSharedMemoryCarveout,int(cudaSharedmemCarveoutMaxShared)));
        // Registers, shared memory and threads of one block must fit in an SM of this GPU, or every launch fails ("too
        // many resources requested for launch"): the occupancy calculator says so before any work, with the numbers.
        int resident=0;
        CUDA_CALL(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&resident,tensorKernel<Precision>(),tensorThreads<Precision>(),tensorSharedBytes<Precision>()));
        if(resident<1) {
            cudaFuncAttributes attributes{};CUDA_CALL(cudaFuncGetAttributes(&attributes,tensorKernel<Precision>()));
            fprintf(stderr,"resource_unavailable: %s needs %d threads per block with %d registers each and %zu bytes of shared memory, more than an SM of this GPU holds\n",
                    Precision::id,tensorThreads<Precision>(),attributes.numRegs,tensorSharedBytes<Precision>());exit(5);
        }
    }

    const size_t n = (size_t)sx * sy * sz;
    if (n > (size_t)INT_MAX) {
        fprintf(stderr, "Grid of %zu points exceeds the 32-bit indexing of the kernel\n", n);
        exit(1);
    }

    // [ADAPTAÇÃO, DEC-028] Recusa antes de construir o modelo, que levaria dezenas de segundos nas malhas maiores.
    const double need = 10.0 * n * sizeof(Model) + (Precision::incremental ? 3.0 : 2.0) * n * sizeof(Field2<Field>)
                      + (double)n * sizeof(float);
    size_t mem_free = 0, mem_total = 0;
    CUDA_CALL(cudaMemGetInfo(&mem_free, &mem_total));
    if (need > (double)mem_free) {
        fprintf(stderr, "resource_unavailable: necessários %.0f bytes, livres %zu\n", need, mem_free);
        exit(5);
    }

    // [ADAPTAÇÃO] Fases medidas separadamente (DEC-007): construção do modelo no host, alocações, envio do modelo
    // (eventos) e zeragem dos campos. Mesmos dados e tipos do original; só a ordem das chamadas muda (o original
    // alocava e copiava cada array em sequência), o que não afeta o resultado numérico.
    const auto tm0 = Clock::now();
    HostModel model = medium_ ? buildHostModel(sx, sy, sz, nx, ny, nz, bord, absorb, *medium_)
                                    : buildHostModel(sx, sy, sz, nx, ny, nz, bord, absorb);
    if constexpr (Precision::nondimensional) nondimensionalize(model, dx, dy, dz, dt);
    // [C2] Coeficientes no formato lógico do modelo, ao mais próximo, depois da adimensionalização (quando houver).
    // [DEC-046] Recusa antes de alocar na GPU se o formato zerar um coeficiente do meio no domínio físico.
    if constexpr (Precision::logical_runtime) {
        if (logical_.model) {
            stencil::FpFormat nearest = logical_.model_format;
            nearest.stochastic = false;
            if (const char* lost = roundLogicalModel(model, nearest, sx, sy, sz, bord + absorb)) {
                fprintf(stderr, "domain_unsupported: o coeficiente %s do meio, não nulo no domínio físico, vira 0 em %s\n",
                        lost, stencil::fp_format_name(logical_.model_format).c_str());
                exit(6);
            }
        }
    }
    Model** const model_dev[10] = {&dev_ch1dxx, &dev_ch1dyy, &dev_ch1dzz, &dev_ch1dxy, &dev_ch1dyz, &dev_ch1dxz,
                                   &dev_v2px, &dev_v2pz, &dev_v2sz, &dev_v2pn};
    const std::vector<float>* const model_host[10] = {&model.ch1dxx, &model.ch1dyy, &model.ch1dzz, &model.ch1dxy,
                                                      &model.ch1dyz, &model.ch1dxz, &model.v2px, &model.v2pz,
                                                      &model.v2sz, &model.v2pn};
    std::vector<Model> converted[10];  // conversão para Model fora da janela de cópia
    const Model* model_src[10];
    for (int k = 0; k < 10; ++k) model_src[k] = asModel(*model_host[k], converted[k]);
    times_.model_build_s = since(tm0);
    // [DEC-046] Recusa antes de alocar na GPU: com um coeficiente do meio zerado, o operador simulado não é o do modelo.
    if (const char* lost = lostDomainCoefficient<Model>(model, sx, sy, sz, bord + absorb)) {
        fprintf(stderr, "domain_unsupported: o coeficiente %s do meio, não nulo no domínio físico, vira 0 em %s\n",
                lost, Precision::names[3]);
        exit(6);
    }

    const size_t model_bytes = n * sizeof(Model);
    const size_t field_bytes = n * sizeof(Field2<Field>);
    const auto ta0 = Clock::now();
    for (Model** d : model_dev) CUDA_ALLOC(cudaMalloc(d, model_bytes));
    CUDA_ALLOC(cudaMalloc(&dev_wc, field_bytes));
    CUDA_ALLOC(cudaMalloc(&dev_wp, field_bytes));
    if constexpr(Precision::incremental) CUDA_ALLOC(cudaMalloc(&dev_wu, field_bytes));  // [C1] u = p^n - p^{n-1}
    if constexpr(Precision::block_scaled) {
        const int ns=fletcher_bfp::count(sx,sy,sz,bord);
        CUDA_ALLOC(cudaMalloc(&scales_wc_,ns*sizeof(float2)));CUDA_ALLOC(cudaMalloc(&scales_wp_,ns*sizeof(float2)));
        fletcher_bfp::initialize<<<(ns+255)/256,256>>>(scales_wc_,scales_wp_,ns);
    }
    CUDA_ALLOC(cudaMalloc(&dev_out, n * sizeof(float)));
    if(diagnostics_enabled_) {
        const stencil::NumericDiagnostics empty{};CUDA_ALLOC(cudaMalloc(&diagnostics_,sizeof empty));
        CUDA_CALL(cudaMemcpy(diagnostics_,&empty,sizeof empty,cudaMemcpyHostToDevice));
    }
    CUDA_CALL(cudaMallocHost(&host_out, n * sizeof(float)));
    times_.alloc_s = since(ta0);

    cudaEvent_t h0, h1;
    CUDA_CALL(cudaEventCreate(&h0));
    CUDA_CALL(cudaEventCreate(&h1));
    CUDA_CALL(cudaEventRecord(h0));
    for (int k = 0; k < 10; ++k)
        CUDA_CALL(cudaMemcpy(*model_dev[k], model_src[k], model_bytes, cudaMemcpyHostToDevice));
    CUDA_CALL(cudaEventRecord(h1));
    times_.h2d_s = elapsed(h0, h1);
    times_.h2d_bytes = 10.0 * static_cast<double>(model_bytes);
    CUDA_CALL(cudaEventDestroy(h0));
    CUDA_CALL(cudaEventDestroy(h1));

    CUDA_CALL(cudaMemset(dev_wc, 0, field_bytes));
    CUDA_CALL(cudaMemset(dev_wp, 0, field_bytes));
    if constexpr(Precision::incremental) CUDA_CALL(cudaMemset(dev_wu, 0, field_bytes));
    CUDA_CALL(cudaDeviceSynchronize());
}

template<class Policy>
void CudaDriverT<Policy>::insertSource(int index, float value)
{
    if constexpr(Precision::block_scaled)fletcher_bfp::insert_source<<<1,128,0,executionStream()>>>(dev_wc,scales_wc_,index,value,sx,sy,sz,bord);
    else if constexpr(Precision::incremental)  // [C1] a fonte entra em p e em u
        kernel_insert_source_incremental<Field, Compute><<<1,1,0,executionStream()>>>(
            static_cast<Compute>(value), index, dev_wc, dev_wu, logical_.state_format, logical_.increment_format,
            logical_.state, logical_.increment);
    else if constexpr(Precision::logical_runtime) {
        if(logical_.state)kernel_insert_source_logical<Field><<<1,1,0,executionStream()>>>(value,index,dev_wc,logical_.state_format);
        else kernel_insert_source<Field, Compute><<<1,1,0,executionStream()>>>(static_cast<Compute>(value), index, dev_wc);
    }
    else if constexpr(Precision::wide_temporal && fletcher_field::is_wide_state<Field>::value)
        // [Etapa 3] Estado FP32 ou em dois FP16: a fonte entra em FP32, sem arredondar o estado ao tipo de cálculo.
        kernel_insert_source<Field, float><<<1,1,0,executionStream()>>>(value, index, dev_wc);
    else kernel_insert_source<Field, Compute><<<1,1,0,executionStream()>>>(static_cast<Compute>(value), index, dev_wc);
    CUDA_CALL(cudaGetLastError());
    if(synchronize_steps_)CUDA_CALL(cudaDeviceSynchronize());
}

template<class Policy>
void CudaDriverT<Policy>::propagate()
{
    launchPropagate(dev_wc, dev_wp);
    CUDA_CALL(cudaGetLastError());        // launch error
    if(synchronize_steps_)CUDA_CALL(cudaDeviceSynchronize());

    std::swap(dev_wp, dev_wc);
    if constexpr(Precision::block_scaled)std::swap(scales_wp_,scales_wc_);
}

template<class Policy>
void CudaDriverT<Policy>::launchPropagate(const Field2<Field>* wc, Field2<Field>* wp)
{
    const Compute hx = static_cast<Compute>(dx);
    const Compute hy = static_cast<Compute>(dy);
    const Compute hz = static_cast<Compute>(dz);
    const double hr=std::min(double(dx),std::min(double(dy),double(dz)));
    const Compute dxxinv = Precision::nondimensional?Compute(hr*hr/(double(dx)*dx)):Compute(1)/(hx*hx);
    const Compute dyyinv = Precision::nondimensional?Compute(hr*hr/(double(dy)*dy)):Compute(1)/(hy*hy);
    const Compute dzzinv = Precision::nondimensional?Compute(hr*hr/(double(dz)*dz)):Compute(1)/(hz*hz);
    const Compute dxyinv = Precision::nondimensional?Compute(hr*hr/(double(dx)*dy)):Compute(1)/(hx*hy);
    const Compute dxzinv = Precision::nondimensional?Compute(hr*hr/(double(dx)*dz)):Compute(1)/(hx*hz);
    const Compute dyzinv = Precision::nondimensional?Compute(hr*hr/(double(dy)*dz)):Compute(1)/(hy*hz);

    const int strideX = 1;
    const int strideY = sx;
    const int strideZ = sx * sy;

    const dim3 threadsPerBlock(block_x, block_y);
    const dim3 numBlocks((sx + block_x - 1) / block_x,
                         (sy + block_y - 1) / block_y);
    const size_t tile_bytes = (size_t)(block_x + 2 * STENCIL_R) * (block_y + 2 * STENCIL_R)
                            * sizeof(Field2<Tile>);

    if constexpr(Precision::tensor) {
        constexpr int b=Precision::tensor_tile;
        const dim3 grid((sx-2*bord+b-1)/b,(sy-2*bord+b-1)/b,(sz-2*bord+b-1)/b);
        if constexpr(Precision::tensor_v2) {
            static_assert(!Precision::block_scaled,"as versões 2 não têm o estado com escala por bloco");
            static_assert(Precision::tensor_float_version==2 || !Precision::tensor_integer,"as versões 3 a 10 são só do kernel de ponto flutuante");
            static_assert(Precision::tensor_integer_version==2 || Precision::tensor_integer,"as versões 3 a 5 do kernel inteiro são só dele");
            if constexpr(Precision::tensor_integer) {
                const auto kernel=tensorKernel<Precision>();  // versões 2 a 5 do kernel inteiro, mesma assinatura
                kernel<<<grid,tensorThreads<Precision>(),tensorSharedBytes<Precision>(),executionStream()>>>(
                    bord,double(dt),sx,sy,sz,double(dxxinv),double(dyyinv),double(dzzinv),double(dxyinv),double(dxzinv),double(dyzinv),
                    dev_ch1dxx,dev_ch1dyy,dev_ch1dzz,dev_ch1dxy,dev_ch1dyz,dev_ch1dxz,dev_v2px,dev_v2pz,dev_v2sz,dev_v2pn,wc,wp,0u,diagnostics_);
            }
            else {
                const auto kernel=tensorKernel<Precision>();  // versões 2 a 10 do kernel de ponto flutuante, mesma assinatura
                kernel<<<grid,tensorThreads<Precision>(),tensorSharedBytes<Precision>(),executionStream()>>>(
                    bord,dt,sx,sy,sz,float(dxxinv),float(dyyinv),float(dzzinv),float(dxyinv),float(dxzinv),float(dyzinv),
                    dev_ch1dxx,dev_ch1dyy,dev_ch1dzz,dev_ch1dxy,dev_ch1dyz,dev_ch1dxz,dev_v2px,dev_v2pz,dev_v2sz,dev_v2pn,
                    wc,wp,Precision::stochastic?stencil::rounding_step_key(step_++,rounding_seed_):0u,diagnostics_);
            }
        } else if constexpr(Precision::tensor_integer)
            fletcher_tensor::kernel_propagate_integer_tensor<Field,Model,Precision::integer_crt,Precision::integer_dp4a><<<grid,tensorThreads<Precision>(),tensorSharedBytes<Precision>(),executionStream()>>>(
                bord,double(dt),sx,sy,sz,double(dxxinv),double(dyyinv),double(dzzinv),double(dxyinv),double(dxzinv),double(dyzinv),
                dev_ch1dxx,dev_ch1dyy,dev_ch1dzz,dev_ch1dxy,dev_ch1dyz,dev_ch1dxz,dev_v2px,dev_v2pz,dev_v2sz,dev_v2pn,wc,wp,0u,diagnostics_);
        else fletcher_tensor::kernel_propagate_tensor<Field,Model,Precision::tensor_kind,Precision::tensor_scalar,Precision::stochastic,Precision::tensor_parts,8,Precision::tensor_products,Precision::tensor_scalar_quantized><<<grid,tensorThreads<Precision>(),tensorSharedBytes<Precision>(),executionStream()>>>(
            bord,dt,sx,sy,sz,float(dxxinv),float(dyyinv),float(dzzinv),float(dxyinv),float(dxzinv),float(dyzinv),
            dev_ch1dxx,dev_ch1dyy,dev_ch1dzz,dev_ch1dxy,dev_ch1dyz,dev_ch1dxz,dev_v2px,dev_v2pz,dev_v2sz,dev_v2pn,
            wc,wp,Precision::stochastic?stencil::rounding_step_key(step_++,rounding_seed_):0u,diagnostics_,scales_wc_,scales_wp_);
    } else {
        const std::uint32_t key = stochasticStep() ? stencil::rounding_step_key(step_++, rounding_seed_) : 0u;
        // Pelo ponteiro do kernel não há argumentos padrão: o formato lógico vai sempre (ignorado sem Logical).
        const auto launch = [&](auto kernel, const stencil::FpFormat format) {
            kernel<<<numBlocks,threadsPerBlock,tile_bytes,executionStream()>>>(
                bord, static_cast<Compute>(dt),
                sx, sy, sz,
                strideX, strideY, strideZ,
                dxxinv, dyyinv, dzzinv,
                dxyinv, dxzinv, dyzinv,
                dev_ch1dxx, dev_ch1dyy, dev_ch1dzz, dev_ch1dxy, dev_ch1dyz, dev_ch1dxz,
                dev_v2px, dev_v2pz, dev_v2sz, dev_v2pn,
                wc, wp, key, diagnostics_, format);
        };
        if constexpr (Precision::incremental) {
            // [C1] wc = p^n, wp recebe p^{n+1} (a troca de propagate continua a mesma) e dev_wu, u, fica no lugar.
            const auto incremental = [&](auto kernel) {
                kernel<<<numBlocks,threadsPerBlock,tile_bytes,executionStream()>>>(
                    bord, static_cast<Compute>(dt),
                    sx, sy, sz,
                    strideX, strideY, strideZ,
                    dxxinv, dyyinv, dzzinv,
                    dxyinv, dxzinv, dyzinv,
                    dev_ch1dxx, dev_ch1dyy, dev_ch1dzz, dev_ch1dxy, dev_ch1dyz, dev_ch1dxz,
                    dev_v2px, dev_v2pz, dev_v2sz, dev_v2pn,
                    wc, wp, dev_wu, key, diagnostics_, logical_.state_format, logical_.increment_format,
                    logical_.state, logical_.increment);
            };
            if constexpr (Precision::logical_runtime) {
                if (logical_.state || logical_.increment) incremental(incrementalLogicalKernel<Precision>());
                else incremental(incrementalKernel<Precision>());
            } else incremental(incrementalKernel<Precision>());
        } else if constexpr (Precision::logical_runtime) {
            if (logical_.state) launch(logicalKernel<Precision>(), logical_.state_format);
            else launch(plainKernel<Precision>(), stencil::FpFormat{});
        } else launch(plainKernel<Precision>(), stencil::FpFormat{});
    }
}

template<class Policy>
bool CudaDriverT<Policy>::setLogicalFormats(const LogicalFormats& f)
{
    if constexpr (Precision::logical_runtime) {
        if ((f.state && !stencil::fp_format_valid(f.state_format)) || (f.model && !stencil::fp_format_valid(f.model_format)) ||
            (f.increment && !stencil::fp_format_valid(f.increment_format)))
            return false;
        if (f.increment && !Precision::incremental) return false;  // [C1] só o leapfrog incremental tem o incremento
        logical_ = f;
        return true;
    } else {
        return !f.state && !f.model && !f.increment;
    }
}

template<class Policy>
void CudaDriverT<Policy>::updateHost()
{
    const int n = sx * sy * sz;
    const int threads = 256;
    kernel_extract_output<Field><<<(n + threads - 1) / threads, threads>>>(n, dev_wc, dev_out);
    CUDA_CALL(cudaGetLastError());
    // Synchronous: returns once the extraction and the copy have completed.
    CUDA_CALL(cudaMemcpy(host_out, dev_out, (size_t)n * sizeof(float), cudaMemcpyDeviceToHost));
    if constexpr(Precision::block_scaled) {
        const auto scales=hostScales();for(int i=0;i<n;++i)host_out[i]*=hostBlockScale(i,0,scales,sx,sy,sz,bord);
    }
}

template<class Policy>
float* CudaDriverT<Policy>::getData(){
    return host_out;
}

template<class Policy>
void CudaDriverT<Policy>::finalize(){
    const auto tf0 = Clock::now();
    if(graph_exec_)CUDA_CALL(cudaGraphExecDestroy(graph_exec_));
    if(graph_)CUDA_CALL(cudaGraphDestroy(graph_));
    if(region_start_){CUDA_CALL(cudaEventDestroy(region_start_));CUDA_CALL(cudaEventDestroy(region_stop_));}
    CUDA_CALL(cudaFree(dev_ch1dxx));
    CUDA_CALL(cudaFree(dev_ch1dyy));
    CUDA_CALL(cudaFree(dev_ch1dzz));
    CUDA_CALL(cudaFree(dev_ch1dxy));
    CUDA_CALL(cudaFree(dev_ch1dyz));
    CUDA_CALL(cudaFree(dev_ch1dxz));
    CUDA_CALL(cudaFree(dev_v2px));
    CUDA_CALL(cudaFree(dev_v2pz));
    CUDA_CALL(cudaFree(dev_v2sz));
    CUDA_CALL(cudaFree(dev_v2pn));
    CUDA_CALL(cudaFree(dev_wc));
    CUDA_CALL(cudaFree(dev_wp));
    if(dev_wu)CUDA_CALL(cudaFree(dev_wu));
    if(scales_wc_) {CUDA_CALL(cudaFree(scales_wc_));CUDA_CALL(cudaFree(scales_wp_));}
    CUDA_CALL(cudaFree(dev_out));
    if(diagnostics_)CUDA_CALL(cudaFree(diagnostics_));
    CUDA_CALL(cudaFreeHost(host_out));
    CUDA_CALL(cudaDeviceSynchronize());
    times_.free_s = since(tf0);
}

// [ADAPTAÇÃO, DEC-020] Aquecimento por tempo: o próprio kernel de propagação, com o modelo já carregado, sobre os
// próprios campos (zerados em initialize; sem fonte, a propagação de campos nulos continua nula), em lotes de até
// ~20 ms, para a região medida começar no regime de carga sustentada. Ao fim os campos são zerados de novo: a região
// parte do mesmo estado inicial. Sem buffers extras, o pico de memória é o da execução (com dois campos à parte, o
// FP64 de 344^3 não cabia nos 8 GB da RTX 3070; DIFF-22).
template<class Policy>
void CudaDriverT<Policy>::warmup(double ms, double& seconds, long long& launches)
{
    seconds = 0;
    launches = 0;
    if (ms <= 0) return;
    const size_t bytes = (size_t)sx * sy * sz * sizeof(Field2<Field>);
    Field2<Field> *a = dev_wc, *b = dev_wp;
    const auto t0 = Clock::now();
    long long batch = 1;
    while (since(t0) * 1e3 < ms) {
        const auto tb = Clock::now();
        for (long long i = 0; i < batch; ++i) {
            launchPropagate(a, b);
            std::swap(a, b);
            if constexpr(Precision::block_scaled)std::swap(scales_wc_,scales_wp_);
        }
        CUDA_CALL(cudaGetLastError());
        CUDA_CALL(cudaDeviceSynchronize());
        launches += batch;
        if (since(tb) < 0.02) batch *= 2;
    }
    seconds = since(t0);
    resetState();
}

// Estado inicial da simulação: campos nulos, escalas por bloco iniciais e o sorteio do passo 0. Usado ao fim do
// aquecimento e entre as repetições da região medida (DEC-041), sempre fora dos eventos de tempo.
template<class Policy>
void CudaDriverT<Policy>::resetState()
{
    const size_t bytes = (size_t)sx * sy * sz * sizeof(Field2<Field>);
    CUDA_CALL(cudaMemset(dev_wc, 0, bytes));
    CUDA_CALL(cudaMemset(dev_wp, 0, bytes));
    if constexpr(Precision::incremental) CUDA_CALL(cudaMemset(dev_wu, 0, bytes));
    if constexpr(Precision::block_scaled){const int ns=fletcher_bfp::count(sx,sy,sz,bord);fletcher_bfp::initialize<<<(ns+255)/256,256>>>(scales_wc_,scales_wp_,ns);}
    CUDA_CALL(cudaGetLastError());
    CUDA_CALL(cudaDeviceSynchronize());
    step_ = 0;  // o sorteio da região medida não depende de quantos lançamentos o aquecimento fez
    if(diagnostics_){const stencil::NumericDiagnostics empty{};CUDA_CALL(cudaMemcpy(diagnostics_,&empty,sizeof empty,cudaMemcpyHostToDevice));}
}

template<class Policy>
void CudaDriverT<Policy>::beginRegion()
{
    if (!region_start_) {
        CUDA_CALL(cudaEventCreate(&region_start_));
        CUDA_CALL(cudaEventCreate(&region_stop_));
    }
    CUDA_CALL(cudaEventRecord(region_start_,executionStream()));
}

template<class Policy>
double CudaDriverT<Policy>::endRegion()
{
    CUDA_CALL(cudaEventRecord(region_stop_,executionStream()));
    return elapsed(region_start_, region_stop_);
}

// Estado final (p, q) copiado do dispositivo; grava a componente p no tipo nativo do campo (DEC-019).
template<class Policy>
double CudaDriverT<Policy>::saveFinalState(const std::string& path,int component)
{
    const size_t n = (size_t)sx * sy * sz;
    std::vector<Field2<Field>> host(n);
    cudaEvent_t e0, e1;
    CUDA_CALL(cudaEventCreate(&e0));
    CUDA_CALL(cudaEventCreate(&e1));
    CUDA_CALL(cudaEventRecord(e0));
    CUDA_CALL(cudaMemcpy(host.data(), dev_wc, n * sizeof(Field2<Field>), cudaMemcpyDeviceToHost));
    const auto scales=hostScales();
    CUDA_CALL(cudaEventRecord(e1));
    const double s = elapsed(e0, e1);
    CUDA_CALL(cudaEventDestroy(e0));
    CUDA_CALL(cudaEventDestroy(e1));
    if (component == 0) {  // bits de p e q (e das escalas por bloco), fora da janela de tempo da cópia
        std::uint64_t c = stencil::state_checksum(host.data(), n * sizeof(Field2<Field>));
        if constexpr(Precision::block_scaled) c = stencil::combine_checksums(c, stencil::state_checksum(scales.data(), scales.size() * sizeof(float2)));
        if constexpr(Precision::incremental) {  // [C1] o incremento u também é estado da simulação
            std::vector<Field2<Field>> u(n);
            CUDA_CALL(cudaMemcpy(u.data(), dev_wu, n * sizeof(Field2<Field>), cudaMemcpyDeviceToHost));
            c = stencil::combine_checksums(c, stencil::state_checksum(u.data(), n * sizeof(Field2<Field>)));
        }
        final_checksum_ = stencil::checksum_hex(c);
    }
    if (!path.empty()) {
        // Tipos da lowbit_field.hpp: gravados decodificados (FP32; FP64 no par de FP32), comparáveis com a referência.
        std::vector<OutputState> p(n);
        for(size_t i=0;i<n;++i) {
            p[i]=stateValue<OutputState>(component?host[i].y:host[i].x);
            if constexpr(Precision::block_scaled)p[i]*=hostBlockScale(i,component,scales,sx,sy,sz,bord);
        }
        FILE* f = std::fopen(path.c_str(), "wb");
        if (!f || std::fwrite(p.data(), sizeof(OutputState), n, f) != n || std::fclose(f) != 0) {
            std::fprintf(stderr, "falha ao gravar %s\n", path.c_str());
            std::exit(4);
        }
    }
    return s;
}

// [ADAPTAÇÃO, DEC-029] Planos xy, xz e yz pelo ponto pedido e volume interior a cada `stride` pontos, nesta ordem e no
// tipo do estado final. Só copia e lê: o estado da simulação não muda (conferido em test_fletcher_modes).
template<class Policy>
void CudaDriverT<Policy>::saveFieldSample(const std::string& path, const FieldSampleSpec& s)
{
    const size_t n = (size_t)sx * sy * sz;
    std::vector<Field2<Field>> host(n);
    CUDA_CALL(cudaMemcpy(host.data(), dev_wc, n * sizeof(Field2<Field>), cudaMemcpyDeviceToHost));
    const auto scales=hostScales();
    using V = OutputState;
    const auto at = [&](const int x, const int y, const int z) {
        const auto v=host[((size_t)z * sy + y) * sx + x];
        V d=stateValue<V>(s.component?v.y:v.x);
        if constexpr(Precision::block_scaled)d*=hostBlockScale(((long long)z*sy+y)*sx+x,s.component,scales,sx,sy,sz,bord);
        return d;
    };
    const size_t mx = (s.nx + s.stride - 1) / s.stride, my = (s.ny + s.stride - 1) / s.stride, mz = (s.nz + s.stride - 1) / s.stride;
    std::vector<V> out;
    out.reserve((size_t)s.nx * s.ny + (size_t)s.nx * s.nz + (size_t)s.ny * s.nz + mx * my * mz);
    for (int y = 0; y < s.ny; ++y)
        for (int x = 0; x < s.nx; ++x) out.push_back(at(s.first + x, s.first + y, s.pz));
    for (int z = 0; z < s.nz; ++z)
        for (int x = 0; x < s.nx; ++x) out.push_back(at(s.first + x, s.py, s.first + z));
    for (int z = 0; z < s.nz; ++z)
        for (int y = 0; y < s.ny; ++y) out.push_back(at(s.px, s.first + y, s.first + z));
    for (int z = 0; z < s.nz; z += s.stride)
        for (int y = 0; y < s.ny; y += s.stride)
            for (int x = 0; x < s.nx; x += s.stride) out.push_back(at(s.first + x, s.first + y, s.first + z));
    FILE* f = std::fopen(path.c_str(), "wb");
    if (!f || std::fwrite(out.data(), sizeof(V), out.size(), f) != out.size() || std::fclose(f) != 0) {
        std::fprintf(stderr, "falha ao gravar %s\n", path.c_str());
        std::exit(4);
    }
}

template<class Policy>
double CudaDriverT<Policy>::readPoint(long long index)
{
    Field v;
    CUDA_CALL(cudaMemcpy(&v, &dev_wc[index].x, sizeof(Field), cudaMemcpyDeviceToHost));
    if constexpr(Precision::block_scaled) {
        float2 scale;const int s=fletcher_bfp::index(index%sx,(index/sx)%sy,index/(sx*sy),sx,sy,sz,bord);
        if(s<0)return float(v);
        CUDA_CALL(cudaMemcpy(&scale,scales_wc_+s,sizeof scale,cudaMemcpyDeviceToHost));return double(float(v)*scale.x);
    } else return static_cast<double>(stateValue<OutputState>(v));
}

template<class T> constexpr const char* dtypeOf();
template<> constexpr const char* dtypeOf<float>() { return "f32"; }
template<> constexpr const char* dtypeOf<double>() { return "f64"; }
template<> constexpr const char* dtypeOf<__half>() { return "f16"; }
template<> constexpr const char* dtypeOf<__nv_bfloat16>() { return "bf16"; }
template<> constexpr const char* dtypeOf<__nv_fp8_e4m3>() { return "e4m3"; }
template<> constexpr const char* dtypeOf<__nv_fp8_e5m2>() { return "e5m2"; }

template<class Policy>
DriverInfo CudaDriverT<Policy>::info() const
{
    DriverInfo d;
    d.precision = Precision::id;
    d.field = Precision::names[0];
    d.tile = Precision::names[1];
    d.compute = Precision::names[2];
    d.model = Precision::names[3];
    d.field_dtype = dtypeOf<OutputState>();
    d.field_value_bytes = sizeof(Field);
    d.contract.logical=d.compute=="dw32"?"paired_fp32_approx48":d.compute;
    d.launch_block[0]=Precision::tensor?tensorThreads<Precision>():block_x;d.launch_block[1]=Precision::tensor?1:block_y;
    d.launch_grid[0]=Precision::tensor?(sx-2*bord+Precision::tensor_tile-1)/Precision::tensor_tile:(sx+block_x-1)/block_x;
    d.launch_grid[1]=Precision::tensor?(sy-2*bord+Precision::tensor_tile-1)/Precision::tensor_tile:(sy+block_y-1)/block_y;
    d.launch_grid[2]=Precision::tensor?(sz-2*bord+Precision::tensor_tile-1)/Precision::tensor_tile:1;
    d.contract.storage=d.field;d.contract.storage_bits=8*sizeof(Field);
    d.contract.operands=d.compute=="dw32"?"fp32_components":d.compute;
    d.contract.product=stencil::is_fixed<Compute>::value?"int64_wide":d.compute=="dw32"?"fp32_fma_residual":d.compute;
    d.contract.accumulation=d.compute;d.contract.model=d.model;
    d.contract.backend=stencil::is_fixed<Compute>::value?"cuda_integer":d.compute=="dw32"?"cuda_expansion":Precision::backend;
#ifdef FLETCHER_NATIVE_SIMD
    d.contract.backend="cuda_simd";
#endif
    if constexpr(stencil::is_emulated<Compute>::value)d.contract.backend="logical_low_precision_emulation_on_fp32";
    if constexpr(stencil::is_rounded_arith<Compute>::value)d.contract.backend="logical_format_emulation_on_fp32_correctly_rounded";
    d.contract.kernel=Precision::incremental?"kernel_propagate_incremental":Precision::difference?"kernel_propagate_difference":"kernel_propagate";
    d.incremental=Precision::incremental;
    d.contract.rounding=Precision::stochastic?"rn_arithmetic; stochastic_u32_state_store":"nearest";
    d.contract.model_transform=Precision::nondimensional?"velocity_squared_times_(dt/h_ref)_squared; inverse_spacing_times_h_ref_squared":"identity";
    if constexpr(Precision::nondimensional)d.contract.setup="host_fp32_model; fp64_nondimensionalization";
    d.contract.storage_only=std::is_same<Compute,float>::value && !std::is_same<Field,float>::value;
    d.contract.quantization=d.contract.storage_only?"state_store":"each_arithmetic_operation_and_state_store";
    if constexpr(Precision::wide_temporal && fletcher_field::is_wide_state<Field>::value) {
        // [Etapa 3] Estado FP32 ou em dois FP16 (compensado) e tendência em 16 bits.
        constexpr bool pair=!std::is_same<Field,float>::value;
        d.contract.accumulation=std::string(d.compute)+(pair?"_spatial_and_rhs; fp32_compensated_temporal_sum":"_spatial_and_rhs; fp32_temporal_sum");
        d.contract.quantization=pair?"16bit_tile_and_tendency_operations; fp32_temporal_sum; two_fp16_state_store":"16bit_tile_and_tendency_operations; fp32_temporal_sum_and_state_store";
        d.contract.storage_only=false;
    } else if constexpr(Precision::wide_temporal) {
        d.contract.accumulation="fp16_spatial_and_rhs; fp32_temporal_sum";
        d.contract.quantization="each_fp16_spatial_operation; fp32_temporal_sum; stochastic_fp16_state_store";
    }
    if (d.compute=="dw32")d.contract.domain="fp32_exponent_range; approximate_48_significant_bits";
    if constexpr(Precision::tensor) {
        d.contract.backend=Precision::tensor_scalar?"cuda_scalar_tensor_layout":"cuda_tensor_mma";
        if constexpr(Precision::tensor_scalar_quantized) d.contract.backend="cuda_scalar_tensor_layout_mma_arithmetic";
        d.contract.tensor=!Precision::tensor_scalar;d.contract.minimum_cc=Precision::minimum_cc;
        d.contract.operands=Precision::tensor_scalar_quantized?(Precision::tensor_kind==stencil::tensor::Kind::F16?"fp16_operands_exact_product_fp32_fma":"bf16_operands_exact_product_fp32_fma"):
            Precision::tensor_kind==stencil::tensor::Kind::F16H?"fp16_fp16_accumulation":
            Precision::tensor_kind==stencil::tensor::Kind::TF32?(Precision::tensor_parts==2?"tf32_2_components_3_mma":"tf32"):
            Precision::tensor_parts==3?(Precision::tensor_products==3?"bf16_3_components_3_mma":Precision::tensor_products==6?"bf16_3_components_6_mma":"bf16_3_components_9_mma"):Precision::tensor_scalar?"fp32":Precision::tensor_kind==stencil::tensor::Kind::F16?"fp16":Precision::tensor_kind==stencil::tensor::Kind::BF16?"bf16":Precision::tensor_kind==stencil::tensor::Kind::E4M3?"fp8-e4m3":"fp8-e5m2";
        d.contract.product=Precision::tensor_scalar_quantized?"exact_low_precision_product":Precision::tensor_scalar?"fp32":"exact_low_precision_product";d.contract.accumulation=Precision::tensor_kind==stencil::tensor::Kind::F16H?"fp16_mma; fp32_epilogue":"fp32";d.contract.storage_only=false;
        d.contract.kernel="kernel_propagate_tensor";d.contract.quantization=Precision::tensor_scalar?"fp32_operations_and_state_store":"MMA_operands_and_state_store; fp32_epilogue";
        d.contract.model_transform="centered_derivatives; power_of_two_line_scaling; DC_and_leading_moment_correction";
        if constexpr(Precision::tensor_integer) {
            d.contract.backend=Precision::integer_dp4a?"cuda_dp4a":"cuda_tensor_mma_int8";
            d.contract.tensor=!Precision::integer_dp4a;d.contract.operands="int8_signed_components";d.contract.product="int32_exact";
            d.contract.accumulation=Precision::integer_crt?"int32_modular; uint128_CRT; fp64_reconstruction_and_epilogue":"int32_partial; int128_exact; fp64_reconstruction_and_epilogue";
            d.contract.kernel="kernel_propagate_integer_tensor";d.contract.quantization=Precision::integer_crt?"Q56_normalized_input_residues":"8_balanced_radix128_input_slices";
            d.contract.model_transform="exact_rational_FD_weights; IEEE_significand_integer_preparation";
            d.contract.domain="finite_normalized_derivatives; FP64_reconstruction_is_native_not_emulated";
        }
        if constexpr(Precision::tensor_v2)
            d.contract.kernel=tensorV2KernelName<Precision>();
    }
    if constexpr(Precision::logical_runtime) {
        // [A1, C2] Formatos lógicos guardados em FP32 (storage_bits_per_value continua 32): a redução é só de
        // representação, no estado (cada escrita e a fonte) e nos coeficientes (no host); o cálculo continua FP32.
        if (logical_.state) {
            d.field="logical-"+stencil::fp_format_name(logical_.state_format);d.contract.storage=d.field;
        }
        if (logical_.model) {
            d.model="logical-"+stencil::fp_format_name(logical_.model_format)+(Precision::nondimensional?"-dt2":"");
            d.contract.model=d.model;
            d.contract.setup+="; host_nearest_rounding_to_"+stencil::fp_format_name(logical_.model_format);
        }
        if (logical_.state || logical_.model || logical_.increment) {
            // Pontos de quantização na ordem estado, incremento (C1) e modelo; sem o incremento, as cadeias do A1/C2.
            std::string points;
            const auto add = [&](const bool on, const char* name) { if (on) points += (points.empty() ? "" : "; ") + std::string(name); };
            add(logical_.state, "state_store");
            add(logical_.increment, "increment_store");
            add(logical_.model, "model_setup");
            d.contract.backend="logical_format_emulation_on_fp32";d.contract.storage_only=true;
            d.contract.quantization=points;
            d.contract.domain="satfinite_logical_formats";
        }
        {
            std::string stochastic;
            if (logical_.state && logical_.state_format.stochastic) stochastic = "stochastic_u32_state_store";
            if (logical_.increment && logical_.increment_format.stochastic)
                stochastic += (stochastic.empty() ? "" : "; ") + std::string("stochastic_u32_increment_store");
            if (!stochastic.empty()) d.contract.rounding = "rn_arithmetic; " + stochastic;
        }
    }
    const double n = (double)sx * sy * sz;
    d.device_bytes = 10.0 * n * sizeof(Model) + (Precision::incremental ? 3.0 : 2.0) * n * sizeof(Field2<Field>) + n * sizeof(float);
    d.host_pinned_bytes = n * sizeof(float);
    d.host_model_bytes = 10.0 * n * (sizeof(float) + (std::is_same<Model, float>::value ? 0 : sizeof(Model)));
    // kernel_propagate, por ponto atualizado: lê wc (p, q), os 10 coeficientes e wp (p, q); escreve wp (p, q).
    d.min_bytes_per_update = 3.0 * sizeof(Field2<Field>) + 10.0 * sizeof(Model);
    // [C1] kernel_propagate_incremental: lê p^n e u, escreve p^{n+1} e u.
    if constexpr(Precision::incremental) d.min_bytes_per_update = 4.0 * sizeof(Field2<Field>) + 10.0 * sizeof(Model);
    if constexpr(Precision::block_scaled) {
        d.scale_metadata_bytes=2.0*fletcher_bfp::count(sx,sy,sz,bord)*sizeof(float2);d.device_bytes+=d.scale_metadata_bytes;
        d.contract.storage="block_scaled_"+d.field;d.contract.quantization="block_8x8x8_power_of_two_state_scales; MMA_operands; fp32_epilogue";
        d.min_bytes_per_update+=3.0*sizeof(float2)/512;
    }
    cudaFuncAttributes attr{};
    const auto attr_error=[&](){
        if constexpr(Precision::tensor)return cudaFuncGetAttributes(&attr,tensorKernel<Precision>());
        else if constexpr(Precision::incremental) {
            if constexpr(Precision::logical_runtime)
                if(logical_.state||logical_.increment)return cudaFuncGetAttributes(&attr,incrementalLogicalKernel<Precision>());
            return cudaFuncGetAttributes(&attr,incrementalKernel<Precision>());
        }
        else if constexpr(Precision::logical_runtime){if(logical_.state)return cudaFuncGetAttributes(&attr,logicalKernel<Precision>());}
        return cudaFuncGetAttributes(&attr,plainKernel<Precision>());}();
    if (attr_error == cudaSuccess) {
        d.kernel_num_regs = attr.numRegs;
        d.kernel_local_bytes = (long long)attr.localSizeBytes;
    }
    d.cuda_compiler = "nvcc " + std::to_string(__CUDACC_VER_MAJOR__) + "." + std::to_string(__CUDACC_VER_MINOR__) +
                      "." + std::to_string(__CUDACC_VER_BUILD__);
    return d;
}

std::unique_ptr<Driver> createDriver(int argc, char** argv) {
    return std::make_unique<CudaDriver>(argc, argv);
}
template<class Policy>
stencil::NumericDiagnostics CudaDriverT<Policy>::numericalDiagnostics() const {
    stencil::NumericDiagnostics d{};if(diagnostics_)CUDA_CALL(cudaMemcpy(&d,diagnostics_,sizeof d,cudaMemcpyDeviceToHost));return d;
}
template<class Policy>
std::vector<float2> CudaDriverT<Policy>::hostScales() const {
    std::vector<float2> s;
    if constexpr(Precision::block_scaled){s.resize(fletcher_bfp::count(sx,sy,sz,bord));CUDA_CALL(cudaMemcpy(s.data(),scales_wc_,s.size()*sizeof(float2),cudaMemcpyDeviceToHost));}
    return s;
}

template<class Policy>
void CudaDriverT<Policy>::beginCapture(){CUDA_CALL(cudaStreamBeginCapture(executionStream(),cudaStreamCaptureModeGlobal));}
template<class Policy>
void CudaDriverT<Policy>::endCapture(){CUDA_CALL(cudaStreamEndCapture(executionStream(),&graph_));CUDA_CALL(cudaGraphInstantiate(&graph_exec_,graph_,nullptr,nullptr,0));}
template<class Policy>
void CudaDriverT<Policy>::launchCaptured(){CUDA_CALL(cudaGraphLaunch(graph_exec_,executionStream()));}
