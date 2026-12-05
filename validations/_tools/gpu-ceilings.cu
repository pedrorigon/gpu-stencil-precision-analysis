// G2 (DEC-080) · Measured ceilings of one GPU: DRAM and L2 bandwidth (copy and triad) and FP32/FP64 FMA throughput.
// Diagnostic only. Each figure is the best rate over a small grid of launch shapes and repeated timed launches, so it
// estimates what a well-formed kernel sustains under the clock regime the job applies. Loads and stores use the .cg
// cache operators: the L2 figures are not inflated by L1 hits, and the DRAM figures use buffers 14x the L2 size.
// Prints one JSON document on stdout.
#include <cuda_runtime.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#define CHECK(call)                                                                                    \
    do {                                                                                               \
        cudaError_t status_ = (call);                                                                  \
        if (status_ != cudaSuccess) {                                                                  \
            std::fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, cudaGetErrorString(status_));     \
            std::exit(1);                                                                              \
        }                                                                                              \
    } while (0)

// Ping-pong copy: even passes write b from a, odd passes a from b. A thread keeps the same indices in every pass, so
// no pass reads another thread's pending store, and the alternation keeps every store live.
__global__ void copy_passes(float4* a, float4* b, size_t n, int passes) {
    const size_t stride = static_cast<size_t>(gridDim.x) * blockDim.x;
    for (int pass = 0; pass < passes; ++pass) {
        const float4* src = (pass & 1) ? b : a;
        float4* dst = (pass & 1) ? a : b;
        for (size_t i = static_cast<size_t>(blockIdx.x) * blockDim.x + threadIdx.x; i < n; i += stride)
            __stcg(dst + i, __ldcg(src + i));
    }
}

// Triad with the same alternation: two loads and one store per element.
__global__ void triad_passes(float4* a, float4* b, const float4* c, size_t n, int passes, float k) {
    const size_t stride = static_cast<size_t>(gridDim.x) * blockDim.x;
    for (int pass = 0; pass < passes; ++pass) {
        const float4* src = (pass & 1) ? b : a;
        float4* dst = (pass & 1) ? a : b;
        for (size_t i = static_cast<size_t>(blockIdx.x) * blockDim.x + threadIdx.x; i < n; i += stride) {
            const float4 x = __ldcg(src + i), y = __ldcg(c + i);
            __stcg(dst + i, make_float4(x.x + k * y.x, x.y + k * y.y, x.z + k * y.z, x.w + k * y.w));
        }
    }
}

// Sixteen independent FMA chains per thread; the never-true store keeps the chains live.
template <typename T>
__global__ void fma_chains(T* sink, int iterations, T multiplier, T addend) {
    T v[16];
#pragma unroll
    for (int j = 0; j < 16; ++j) v[j] = static_cast<T>(threadIdx.x + j) * static_cast<T>(1e-3);
    for (int i = 0; i < iterations; ++i) {
#pragma unroll
        for (int j = 0; j < 16; ++j) v[j] = fma(v[j], multiplier, addend);
    }
    T sum = 0;
#pragma unroll
    for (int j = 0; j < 16; ++j) sum += v[j];
    if (sum == static_cast<T>(-1.25)) sink[static_cast<size_t>(blockIdx.x) * blockDim.x + threadIdx.x] = sum;
}

struct Best {
    double rate = 0, seconds = 0, quantity = 0;
    int grid = 0, block = 0;
};

template <typename Launch>
Best best_of(const std::vector<int>& grids, const std::vector<int>& blocks, int repeats, double quantity,
             Launch launch) {
    cudaEvent_t start, stop;
    CHECK(cudaEventCreate(&start));
    CHECK(cudaEventCreate(&stop));
    Best best;
    for (int block : blocks) {
        for (int grid : grids) {
            launch(grid, block);  // warm-up launch for this shape
            CHECK(cudaGetLastError());
            CHECK(cudaDeviceSynchronize());
            for (int r = 0; r < repeats; ++r) {
                CHECK(cudaEventRecord(start));
                launch(grid, block);
                CHECK(cudaEventRecord(stop));
                CHECK(cudaEventSynchronize(stop));
                CHECK(cudaGetLastError());
                float ms = 0;
                CHECK(cudaEventElapsedTime(&ms, start, stop));
                const double seconds = ms / 1e3, rate = quantity / seconds;
                if (rate > best.rate) best = {rate, seconds, quantity, grid, block};
            }
        }
    }
    CHECK(cudaEventDestroy(start));
    CHECK(cudaEventDestroy(stop));
    return best;
}

static void emit(const char* name, const char* unit, const Best& b, double working_set_bytes, int passes, bool last) {
    std::printf("    {\"name\": \"%s\", \"rate\": %.6e, \"unit\": \"%s\", \"seconds\": %.6e, \"quantity\": %.6e, "
                "\"grid\": %d, \"block\": %d, \"working_set_bytes\": %.0f, \"passes\": %d}%s\n",
                name, b.rate, unit, b.seconds, b.quantity, b.grid, b.block, working_set_bytes, passes, last ? "" : ",");
}

int main() {
    int device = 0;
    CHECK(cudaSetDevice(device));
    cudaDeviceProp prop{};
    CHECK(cudaGetDeviceProperties(&prop, device));
    const int sms = prop.multiProcessorCount;
    const size_t l2 = static_cast<size_t>(prop.l2CacheSize);
    const std::vector<int> grids = {sms * 2, sms * 4, sms * 8, sms * 16};
    const std::vector<int> blocks = {128, 256, 512};

    // DRAM: three 1 GiB buffers (14x the 72 MiB L2 of the RTX 4090, 10.7x the 96 MiB L2 of the L40S).
    const size_t dram_bytes = size_t{1} << 30, dram_n = dram_bytes / sizeof(float4);
    // L2: copy over two buffers of L2/8 each and triad over three, so the working set stays within L2/4 and 3L2/8.
    const size_t l2_bytes = (l2 / 8) / sizeof(float4) * sizeof(float4), l2_n = l2_bytes / sizeof(float4);
    float4 *a = nullptr, *b = nullptr, *c = nullptr;
    CHECK(cudaMalloc(&a, dram_bytes));
    CHECK(cudaMalloc(&b, dram_bytes));
    CHECK(cudaMalloc(&c, dram_bytes));
    CHECK(cudaMemset(a, 0, dram_bytes));
    CHECK(cudaMemset(b, 0, dram_bytes));
    CHECK(cudaMemset(c, 0, dram_bytes));

    const Best dram_copy = best_of(grids, blocks, 10, 2.0 * dram_bytes,
                                   [&](int g, int t) { copy_passes<<<g, t>>>(a, b, dram_n, 1); });
    const Best dram_triad = best_of(grids, blocks, 10, 3.0 * dram_bytes,
                                    [&](int g, int t) { triad_passes<<<g, t>>>(a, b, c, dram_n, 1, 0.5f); });
    const int l2_passes = 200;
    const Best l2_copy = best_of(grids, blocks, 10, 2.0 * l2_bytes * l2_passes,
                                 [&](int g, int t) { copy_passes<<<g, t>>>(a, b, l2_n, l2_passes); });
    const Best l2_triad = best_of(grids, blocks, 10, 3.0 * l2_bytes * l2_passes,
                                  [&](int g, int t) { triad_passes<<<g, t>>>(a, b, c, l2_n, l2_passes, 0.5f); });

    float* sink32 = nullptr;
    double* sink64 = nullptr;
    const size_t max_threads = static_cast<size_t>(grids.back()) * blocks.back();
    CHECK(cudaMalloc(&sink32, max_threads * sizeof(float)));
    CHECK(cudaMalloc(&sink64, max_threads * sizeof(double)));
    const int it32 = 8192, it64 = 512;
    auto flops = [](int grid, int block, int iterations) { return 2.0 * 16 * iterations * double(grid) * block; };
    Best fp32{}, fp64{};
    for (int block : blocks) {
        for (int grid : grids) {
            const Best one = best_of({grid}, {block}, 5, flops(grid, block, it32), [&](int g, int t) {
                fma_chains<float><<<g, t>>>(sink32, it32, 0.999999f, 1e-7f);
            });
            if (one.rate > fp32.rate) fp32 = one;
            const Best two = best_of({grid}, {block}, 5, flops(grid, block, it64), [&](int g, int t) {
                fma_chains<double><<<g, t>>>(sink64, it64, 0.999999, 1e-7);
            });
            if (two.rate > fp64.rate) fp64 = two;
        }
    }

    int driver = 0, runtime = 0;
    CHECK(cudaDriverGetVersion(&driver));
    CHECK(cudaRuntimeGetVersion(&runtime));
    std::printf("{\n  \"schema\": \"gpu-ceilings/1\",\n  \"device\": \"%s\",\n  \"compute_capability\": \"%d.%d\",\n"
                "  \"multiprocessors\": %d,\n  \"l2_cache_bytes\": %zu,\n  \"memory_bus_width_bits\": %d,\n"
                "  \"cuda_driver\": %d,\n  \"cuda_runtime\": %d,\n  \"results\": [\n",
                prop.name, prop.major, prop.minor, sms, l2, prop.memoryBusWidth, driver, runtime);
    emit("dram_copy", "B/s", dram_copy, 2.0 * dram_bytes, 1, false);
    emit("dram_triad", "B/s", dram_triad, 3.0 * dram_bytes, 1, false);
    emit("l2_copy", "B/s", l2_copy, 2.0 * l2_bytes, l2_passes, false);
    emit("l2_triad", "B/s", l2_triad, 3.0 * l2_bytes, l2_passes, false);
    emit("fp32_fma", "FLOP/s", fp32, 0, it32, false);
    emit("fp64_fma", "FLOP/s", fp64, 0, it64, true);
    std::printf("  ]\n}\n");
    CHECK(cudaFree(a));
    CHECK(cudaFree(b));
    CHECK(cudaFree(c));
    CHECK(cudaFree(sink32));
    CHECK(cudaFree(sink64));
    return 0;
}
