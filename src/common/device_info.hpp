// Descoberta dinâmica do dispositivo CUDA (nada específico de uma GPU é codificado).
#pragma once

#include <cstdio>
#include <cstdlib>
#include <string>
#include <cuda_runtime.h>

#include "cuda_check.hpp"
#include "json_writer.hpp"

namespace stencil {

inline std::string format_uuid(const cudaUUID_t& u) {
    const auto* b = reinterpret_cast<const unsigned char*>(u.bytes);
    char buf[64];
    std::snprintf(buf, sizeof buf,
                  "GPU-%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x", b[0], b[1], b[2],
                  b[3], b[4], b[5], b[6], b[7], b[8], b[9], b[10], b[11], b[12], b[13], b[14], b[15]);
    return buf;
}

inline int device_attribute(cudaDeviceAttr attr, int device) {
    int v = -1;
    if (cudaDeviceGetAttribute(&v, attr, device) != cudaSuccess) v = -1;
    return v;
}

inline void write_cuda_device_json(JsonWriter& w, const char* key, int device) {
    cudaDeviceProp prop{};
    CUDA_CHECK(cudaGetDeviceProperties(&prop, device));
    char pci[32] = {0};
    CUDA_CHECK(cudaDeviceGetPCIBusId(pci, sizeof pci, device));
    int runtime = 0, driver = 0;
    CUDA_CHECK(cudaRuntimeGetVersion(&runtime));
    CUDA_CHECK(cudaDriverGetVersion(&driver));
    const char* visible = std::getenv("CUDA_VISIBLE_DEVICES");

    w.begin_object(key);
    w.kv("cuda_device_index", device);
    w.kv("cuda_visible_devices", visible ? visible : "");
    w.kv("name", prop.name);
    w.kv("uuid", format_uuid(prop.uuid));
    w.kv("pci_bus_id", pci);
    w.kv("compute_capability", std::to_string(prop.major) + "." + std::to_string(prop.minor));
    w.kv("multiprocessor_count", prop.multiProcessorCount);
    w.kv("total_global_mem_bytes", static_cast<unsigned long long>(prop.totalGlobalMem));
    w.kv("l2_cache_bytes", prop.l2CacheSize);
    w.kv("shared_mem_per_block_bytes", static_cast<unsigned long long>(prop.sharedMemPerBlock));
    w.kv("regs_per_block", prop.regsPerBlock);
    w.kv("warp_size", prop.warpSize);
    w.kv("max_threads_per_block", prop.maxThreadsPerBlock);
    w.kv("memory_bus_width_bits", device_attribute(cudaDevAttrGlobalMemoryBusWidth, device));
    w.kv("single_to_double_perf_ratio", device_attribute(cudaDevAttrSingleToDoublePrecisionPerfRatio, device));
    w.kv("ecc_enabled", device_attribute(cudaDevAttrEccEnabled, device) == 1);
    w.kv("integrated", device_attribute(cudaDevAttrIntegrated, device) == 1);
    w.kv("compute_mode", device_attribute(cudaDevAttrComputeMode, device));
    w.kv("kernel_exec_timeout_enabled", device_attribute(cudaDevAttrKernelExecTimeout, device) == 1);
    w.kv("cuda_runtime_version", runtime);
    w.kv("cuda_driver_version", driver);
    w.end_object();
}

}  // namespace stencil
