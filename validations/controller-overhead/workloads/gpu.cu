// GPU classes. long: UNITS launches of one compute-bound kernel; launch: UNITS batches of 10000 tiny kernels;
// h2d: UNITS synchronous copies of 256 MiB from pageable host memory. CUDA events time the device work.
#include <cuda_runtime.h>
#include <cstring>
#include "common.h"

#define CHECK(call) do { cudaError_t status = (call); if (status != cudaSuccess) { \
    fprintf(stderr, "%s: %s\n", #call, cudaGetErrorString(status)); return 1; } } while (0)

__global__ void compute(float *data, int steps) {
    int index = blockIdx.x * blockDim.x + threadIdx.x;
    float value = data[index];
    for (int step = 0; step < steps; ++step)
        value = value * 0.9999999f + 0.0000001f;
    data[index] = value;
}

__global__ void tiny(float *data) {
    data[threadIdx.x] += 1.0f;
}

int main(int argc, char **argv) {
    long units = parse_units(argc, argv);
    if (argc < 4 || (strcmp(argv[3], "long") && strcmp(argv[3], "launch") && strcmp(argv[3], "h2d"))) {
        fprintf(stderr, "usage: %s UNITS RESULT_JSON long|launch|h2d\n", argv[0]);
        return 2;
    }
    const size_t threads = 1 << 20, bytes = 256u << 20;
    float *device = nullptr;
    CHECK(cudaMalloc(&device, strcmp(argv[3], "h2d") ? threads * sizeof(float) : bytes));
    CHECK(cudaMemset(device, 0, strcmp(argv[3], "h2d") ? threads * sizeof(float) : bytes));
    char *host = nullptr;
    if (!strcmp(argv[3], "h2d")) {
        host = static_cast<char *>(malloc(bytes));
        if (!host) { fprintf(stderr, "gpu: out of host memory\n"); return 1; }
        memset(host, 1, bytes);
    }
    cudaEvent_t first, last;
    CHECK(cudaEventCreate(&first));
    CHECK(cudaEventCreate(&last));
    CHECK(cudaDeviceSynchronize());
    double start = monotonic_s();
    CHECK(cudaEventRecord(first));
    for (long unit = 0; unit < units; ++unit) {
        if (!strcmp(argv[3], "long")) {
            compute<<<threads / 256, 256>>>(device, 20000);
        } else if (!strcmp(argv[3], "launch")) {
            for (int launch = 0; launch < 10000; ++launch)
                tiny<<<1, 32>>>(device);
        } else {
            CHECK(cudaMemcpy(device, host, bytes, cudaMemcpyHostToDevice));
        }
    }
    CHECK(cudaEventRecord(last));
    CHECK(cudaEventSynchronize(last));
    CHECK(cudaGetLastError());
    double elapsed = monotonic_s() - start;
    float device_ms = 0.0f;
    CHECK(cudaEventElapsedTime(&device_ms, first, last));
    float sample = 0.0f;
    CHECK(cudaMemcpy(&sample, device, sizeof sample, cudaMemcpyDeviceToHost));
    write_result(argv[2], argv[3], units, elapsed, device_ms / 1000.0, sample);
    free(host);
    CHECK(cudaFree(device));
    return 0;
}
