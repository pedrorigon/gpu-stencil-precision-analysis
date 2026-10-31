// Instrumentos de tempo.
// - HostClock: relógio monotônico do host (std::chrono::steady_clock), para janelas que incluem
//   trabalho de host e sincronizações (tempo total, alocação, liberação).
// - EventPair: par de cudaEvent_t no stream padrão, para duração de operações na GPU
//   (cópias e região de kernels). Resolução documentada pela CUDA: ~0,5 us.
#pragma once

#include <chrono>
#include <cuda_runtime.h>

#include "cuda_check.hpp"

namespace stencil {

struct HostClock {
    using clock = std::chrono::steady_clock;
    static clock::time_point now() { return clock::now(); }
    static double seconds(clock::time_point a, clock::time_point b) {
        return std::chrono::duration<double>(b - a).count();
    }
};

class EventPair {
public:
    EventPair() {
        CUDA_CHECK(cudaEventCreate(&start_));
        CUDA_CHECK(cudaEventCreate(&stop_));
    }
    ~EventPair() {
        cudaEventDestroy(start_);
        cudaEventDestroy(stop_);
    }
    EventPair(const EventPair&) = delete;
    EventPair& operator=(const EventPair&) = delete;

    void record_start(cudaStream_t s = 0) { CUDA_CHECK(cudaEventRecord(start_, s)); }
    void record_stop(cudaStream_t s = 0) { CUDA_CHECK(cudaEventRecord(stop_, s)); }
    // Bloqueia até o evento final e devolve a duração em segundos.
    double seconds() {
        CUDA_CHECK(cudaEventSynchronize(stop_));
        float ms = 0.0f;
        CUDA_CHECK(cudaEventElapsedTime(&ms, start_, stop_));
        return static_cast<double>(ms) * 1e-3;
    }

private:
    cudaEvent_t start_{};
    cudaEvent_t stop_{};
};

}  // namespace stencil
