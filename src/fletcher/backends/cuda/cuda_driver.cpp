#include "cuda_driver.hpp"
#include "model_setup.hpp"
#include "kernels/kernel_extract_output.hpp"
#include "kernels/kernel_insert_source.hpp"
#include "kernels/kernel_propagate.hpp"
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
    const cudaError_t err = (call);                                           \
    if (err != cudaSuccess) {                                                 \
        fprintf(stderr, "CUDA ERROR: %s at %s:%d\n",                          \
                cudaGetErrorString(err), __FILE__, __LINE__);                 \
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

// Tipo do valor gravado no estado final.
template<class T> struct StateFileT { using type = T; };
template<class C> struct StateFileT<fletcher_field::ScaledField<C>> { using type = float; };
template<> struct StateFileT<fletcher_field::DW32> { using type = double; };
template<class T> using StateFile = typename StateFileT<T>::type;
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

CudaDriver::CudaDriver(int argc, char** argv){}

void CudaDriver::initialize(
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

    const size_t n = (size_t)sx * sy * sz;
    if (n > (size_t)INT_MAX) {
        fprintf(stderr, "Grid of %zu points exceeds the 32-bit indexing of the kernel\n", n);
        exit(1);
    }

    // [ADAPTAÇÃO, DEC-028] Recusa antes de construir o modelo, que levaria dezenas de segundos nas malhas maiores.
    const double need = 10.0 * n * sizeof(Model) + 2.0 * n * sizeof(Field2<Field>) + (double)n * sizeof(float);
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
    const HostModel model = medium_ ? buildHostModel(sx, sy, sz, nx, ny, nz, bord, absorb, *medium_)
                                    : buildHostModel(sx, sy, sz, nx, ny, nz, bord, absorb);
    Model** const model_dev[10] = {&dev_ch1dxx, &dev_ch1dyy, &dev_ch1dzz, &dev_ch1dxy, &dev_ch1dyz, &dev_ch1dxz,
                                   &dev_v2px, &dev_v2pz, &dev_v2sz, &dev_v2pn};
    const std::vector<float>* const model_host[10] = {&model.ch1dxx, &model.ch1dyy, &model.ch1dzz, &model.ch1dxy,
                                                      &model.ch1dyz, &model.ch1dxz, &model.v2px, &model.v2pz,
                                                      &model.v2sz, &model.v2pn};
    std::vector<Model> converted[10];  // conversão para Model fora da janela de cópia
    const Model* model_src[10];
    for (int k = 0; k < 10; ++k) model_src[k] = asModel(*model_host[k], converted[k]);
    times_.model_build_s = since(tm0);

    const size_t model_bytes = n * sizeof(Model);
    const size_t field_bytes = n * sizeof(Field2<Field>);
    const auto ta0 = Clock::now();
    for (Model** d : model_dev) CUDA_ALLOC(cudaMalloc(d, model_bytes));
    CUDA_ALLOC(cudaMalloc(&dev_wc, field_bytes));
    CUDA_ALLOC(cudaMalloc(&dev_wp, field_bytes));
    CUDA_ALLOC(cudaMalloc(&dev_out, n * sizeof(float)));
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
    CUDA_CALL(cudaDeviceSynchronize());
}

void CudaDriver::insertSource(int index, float value)
{
    kernel_insert_source<Field, Compute><<<1, 1>>>(static_cast<Compute>(value), index, dev_wc);
    CUDA_CALL(cudaGetLastError());
    CUDA_CALL(cudaDeviceSynchronize());
}

void CudaDriver::propagate()
{
    launchPropagate(dev_wc, dev_wp);
    CUDA_CALL(cudaGetLastError());        // launch error
    CUDA_CALL(cudaDeviceSynchronize());   // asynchronous execution error

    std::swap(dev_wp, dev_wc);
}

void CudaDriver::launchPropagate(const Field2<Field>* wc, Field2<Field>* wp)
{
    const Compute hx = static_cast<Compute>(dx);
    const Compute hy = static_cast<Compute>(dy);
    const Compute hz = static_cast<Compute>(dz);
    const Compute dxxinv = Compute(1) / (hx * hx);
    const Compute dyyinv = Compute(1) / (hy * hy);
    const Compute dzzinv = Compute(1) / (hz * hz);
    const Compute dxyinv = Compute(1) / (hx * hy);
    const Compute dxzinv = Compute(1) / (hx * hz);
    const Compute dyzinv = Compute(1) / (hy * hz);

    const int strideX = 1;
    const int strideY = sx;
    const int strideZ = sx * sy;

    const dim3 threadsPerBlock(block_x, block_y);
    const dim3 numBlocks((sx + block_x - 1) / block_x,
                         (sy + block_y - 1) / block_y);
    const size_t tile_bytes = (size_t)(block_x + 2 * STENCIL_R) * (block_y + 2 * STENCIL_R)
                            * sizeof(Field2<Tile>);

    kernel_propagate<Field, Tile, Compute, Model, Precision::stochastic><<<numBlocks, threadsPerBlock, tile_bytes>>>(
        bord, static_cast<Compute>(dt),
        sx, sy, sz,
        strideX, strideY, strideZ,
        dxxinv, dyyinv, dzzinv,
        dxyinv, dxzinv, dyzinv,
        dev_ch1dxx, dev_ch1dyy, dev_ch1dzz, dev_ch1dxy, dev_ch1dyz, dev_ch1dxz,
        dev_v2px, dev_v2pz, dev_v2sz, dev_v2pn,
        wc, wp, Precision::stochastic ? stencil::mix32(++step_) : 0u);
}

void CudaDriver::updateHost()
{
    const int n = sx * sy * sz;
    const int threads = 256;
    kernel_extract_output<Field><<<(n + threads - 1) / threads, threads>>>(n, dev_wc, dev_out);
    CUDA_CALL(cudaGetLastError());
    // Synchronous: returns once the extraction and the copy have completed.
    CUDA_CALL(cudaMemcpy(host_out, dev_out, (size_t)n * sizeof(float), cudaMemcpyDeviceToHost));
}

float* CudaDriver::getData(){
    return host_out;
}

void CudaDriver::finalize(){
    const auto tf0 = Clock::now();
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
    CUDA_CALL(cudaFree(dev_out));
    CUDA_CALL(cudaFreeHost(host_out));
    CUDA_CALL(cudaDeviceSynchronize());
    times_.free_s = since(tf0);
}

// [ADAPTAÇÃO, DEC-020] Aquecimento por tempo: o próprio kernel de propagação, com o modelo já carregado, sobre os
// próprios campos (zerados em initialize; sem fonte, a propagação de campos nulos continua nula), em lotes de até
// ~20 ms, para a região medida começar no regime de carga sustentada. Ao fim os campos são zerados de novo: a região
// parte do mesmo estado inicial. Sem buffers extras, o pico de memória é o da execução (com dois campos à parte, o
// FP64 de 344^3 não cabia nos 8 GB da RTX 3070; DIFF-22).
void CudaDriver::warmup(double ms, double& seconds, long long& launches)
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
        }
        CUDA_CALL(cudaGetLastError());
        CUDA_CALL(cudaDeviceSynchronize());
        launches += batch;
        if (since(tb) < 0.02) batch *= 2;
    }
    seconds = since(t0);
    CUDA_CALL(cudaMemset(dev_wc, 0, bytes));
    CUDA_CALL(cudaMemset(dev_wp, 0, bytes));
    CUDA_CALL(cudaDeviceSynchronize());
    step_ = 0;  // o sorteio da região medida não depende de quantos lançamentos o aquecimento fez
}

void CudaDriver::beginRegion()
{
    if (!region_start_) {
        CUDA_CALL(cudaEventCreate(&region_start_));
        CUDA_CALL(cudaEventCreate(&region_stop_));
    }
    CUDA_CALL(cudaEventRecord(region_start_));
}

double CudaDriver::endRegion()
{
    CUDA_CALL(cudaEventRecord(region_stop_));
    return elapsed(region_start_, region_stop_);
}

// Estado final (p, q) copiado do dispositivo; grava a componente p no tipo nativo do campo (DEC-019).
double CudaDriver::saveFinalState(const std::string& path)
{
    const size_t n = (size_t)sx * sy * sz;
    std::vector<Field2<Field>> host(n);
    cudaEvent_t e0, e1;
    CUDA_CALL(cudaEventCreate(&e0));
    CUDA_CALL(cudaEventCreate(&e1));
    CUDA_CALL(cudaEventRecord(e0));
    CUDA_CALL(cudaMemcpy(host.data(), dev_wc, n * sizeof(Field2<Field>), cudaMemcpyDeviceToHost));
    CUDA_CALL(cudaEventRecord(e1));
    const double s = elapsed(e0, e1);
    CUDA_CALL(cudaEventDestroy(e0));
    CUDA_CALL(cudaEventDestroy(e1));
    if (!path.empty()) {
        // Tipos da lowbit_field.hpp: gravados decodificados (FP32; FP64 no par de FP32), comparáveis com a referência.
        std::vector<StateFile<Field>> p(n);
        for (size_t i = 0; i < n; ++i) p[i] = stateValue<StateFile<Field>>(host[i].x);
        FILE* f = std::fopen(path.c_str(), "wb");
        if (!f || std::fwrite(p.data(), sizeof(StateFile<Field>), n, f) != n || std::fclose(f) != 0) {
            std::fprintf(stderr, "falha ao gravar %s\n", path.c_str());
            std::exit(4);
        }
    }
    return s;
}

// [ADAPTAÇÃO, DEC-029] Planos xy, xz e yz pelo ponto pedido e volume interior a cada `stride` pontos, nesta ordem e no
// tipo do estado final. Só copia e lê: o estado da simulação não muda (conferido em test_fletcher_modes).
void CudaDriver::saveFieldSample(const std::string& path, const FieldSampleSpec& s)
{
    const size_t n = (size_t)sx * sy * sz;
    std::vector<Field2<Field>> host(n);
    CUDA_CALL(cudaMemcpy(host.data(), dev_wc, n * sizeof(Field2<Field>), cudaMemcpyDeviceToHost));
    using V = StateFile<Field>;
    const auto at = [&](const int x, const int y, const int z) {
        return stateValue<V>(host[((size_t)z * sy + y) * sx + x].x);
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

double CudaDriver::readPoint(long long index)
{
    Field v;
    CUDA_CALL(cudaMemcpy(&v, &dev_wc[index].x, sizeof(Field), cudaMemcpyDeviceToHost));
    return static_cast<double>(static_cast<float>(v));
}

template<class T> constexpr const char* dtypeOf();
template<> constexpr const char* dtypeOf<float>() { return "f32"; }
template<> constexpr const char* dtypeOf<double>() { return "f64"; }
template<> constexpr const char* dtypeOf<__half>() { return "f16"; }
template<> constexpr const char* dtypeOf<__nv_bfloat16>() { return "bf16"; }
template<> constexpr const char* dtypeOf<__nv_fp8_e4m3>() { return "e4m3"; }
template<> constexpr const char* dtypeOf<__nv_fp8_e5m2>() { return "e5m2"; }

DriverInfo CudaDriver::info() const
{
    DriverInfo d;
    d.precision = Precision::id;
    d.field = Precision::names[0];
    d.tile = Precision::names[1];
    d.compute = Precision::names[2];
    d.model = Precision::names[3];
    d.field_dtype = dtypeOf<StateFile<Field>>();
    d.field_value_bytes = sizeof(Field);
    const double n = (double)sx * sy * sz;
    d.device_bytes = 10.0 * n * sizeof(Model) + 2.0 * n * sizeof(Field2<Field>) + n * sizeof(float);
    d.host_pinned_bytes = n * sizeof(float);
    d.host_model_bytes = 10.0 * n * (sizeof(float) + (std::is_same<Model, float>::value ? 0 : sizeof(Model)));
    // kernel_propagate, por ponto atualizado: lê wc (p, q), os 10 coeficientes e wp (p, q); escreve wp (p, q).
    d.min_bytes_per_update = 3.0 * sizeof(Field2<Field>) + 10.0 * sizeof(Model);
    cudaFuncAttributes attr{};
    if (cudaFuncGetAttributes(&attr, kernel_propagate<Field, Tile, Compute, Model, Precision::stochastic>) == cudaSuccess) {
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
