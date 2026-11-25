#include "cuda_driver.hpp"
#include "model_setup.hpp"
#include "kernels/kernel_extract_output.hpp"
#include "kernels/kernel_insert_source.hpp"
#include "kernels/kernel_propagate.hpp"
#include <climits>
#include <cstdio>
#include <cstdlib>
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

namespace {

// Host data of a model array in precision M: float goes up as built, any other
// M is converted into `converted` first.
inline const float* asModel(const std::vector<float>& host, std::vector<float>&)
{
    return host.data();
}

template<class M>
const M* asModel(const std::vector<float>& host, std::vector<M>& converted)
{
    converted.assign(host.begin(), host.end());
    return converted.data();
}

template<class M>
M* uploadModel(const std::vector<float>& host)
{
    std::vector<M> converted;
    const M* const src = asModel(host, converted);
    const size_t bytes = host.size() * sizeof(M);
    M* dev = nullptr;
    CUDA_CALL(cudaMalloc(&dev, bytes));
    CUDA_CALL(cudaMemcpy(dev, src, bytes, cudaMemcpyHostToDevice));
    return dev;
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

    {
        const HostModel model = buildHostModel(sx, sy, sz, nx, ny, nz, bord, absorb);
        dev_ch1dxx = uploadModel<Model>(model.ch1dxx);
        dev_ch1dyy = uploadModel<Model>(model.ch1dyy);
        dev_ch1dzz = uploadModel<Model>(model.ch1dzz);
        dev_ch1dxy = uploadModel<Model>(model.ch1dxy);
        dev_ch1dyz = uploadModel<Model>(model.ch1dyz);
        dev_ch1dxz = uploadModel<Model>(model.ch1dxz);
        dev_v2px   = uploadModel<Model>(model.v2px);
        dev_v2pz   = uploadModel<Model>(model.v2pz);
        dev_v2sz   = uploadModel<Model>(model.v2sz);
        dev_v2pn   = uploadModel<Model>(model.v2pn);
    }

    const size_t field_bytes = n * sizeof(Field2<Field>);
    CUDA_CALL(cudaMalloc(&dev_wc, field_bytes));
    CUDA_CALL(cudaMalloc(&dev_wp, field_bytes));
    CUDA_CALL(cudaMemset(dev_wc, 0, field_bytes));
    CUDA_CALL(cudaMemset(dev_wp, 0, field_bytes));

    CUDA_CALL(cudaMalloc(&dev_out, n * sizeof(float)));
    CUDA_CALL(cudaMallocHost(&host_out, n * sizeof(float)));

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

    kernel_propagate<Field, Tile, Compute, Model><<<numBlocks, threadsPerBlock, tile_bytes>>>(
        bord, static_cast<Compute>(dt),
        sx, sy, sz,
        strideX, strideY, strideZ,
        dxxinv, dyyinv, dzzinv,
        dxyinv, dxzinv, dyzinv,
        dev_ch1dxx, dev_ch1dyy, dev_ch1dzz, dev_ch1dxy, dev_ch1dyz, dev_ch1dxz,
        dev_v2px, dev_v2pz, dev_v2sz, dev_v2pn,
        dev_wc, dev_wp);

    CUDA_CALL(cudaGetLastError());        // launch error
    CUDA_CALL(cudaDeviceSynchronize());   // asynchronous execution error

    std::swap(dev_wp, dev_wc);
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
}

std::unique_ptr<Driver> createDriver(int argc, char** argv) {
    return std::make_unique<CudaDriver>(argc, argv);
}
