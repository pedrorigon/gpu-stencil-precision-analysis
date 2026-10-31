// Verificação de erros CUDA: qualquer falha encerra o processo com código != 0 e mensagem em stderr,
// para que o runner registre a execução como falha (nunca como resultado válido).
#pragma once

#include <cstdio>
#include <cstdlib>
#include <cuda_runtime.h>

#define CUDA_CHECK(call)                                                                   \
    do {                                                                                   \
        cudaError_t err_ = (call);                                                         \
        if (err_ != cudaSuccess) {                                                         \
            std::fprintf(stderr, "CUDA error %s (%d) at %s:%d: %s\n", cudaGetErrorName(err_), \
                         static_cast<int>(err_), __FILE__, __LINE__, cudaGetErrorString(err_)); \
            std::exit(3);                                                                  \
        }                                                                                  \
    } while (0)
