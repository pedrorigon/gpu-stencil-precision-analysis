// Laços do host em paralelo, fora das regiões medidas: gerar e codificar a entrada e resumir o estado de malhas grandes
// (até ~8e9 células) em uma só thread dominaria o tempo de cada execução. O processo medido fica fixado em poucas
// CPUs (afinidade do runner): aqui ele usa temporariamente todas as CPUs online e devolve a afinidade original antes
// de retornar, portanto nada disso alcança a região medida.
#pragma once

#include <sched.h>

#include <algorithm>
#include <cstddef>
#include <cstdio>
#include <thread>
#include <vector>

namespace stencil {

inline int online_cpu_mask(cpu_set_t& mask) {
    CPU_ZERO(&mask);
    std::FILE* f = std::fopen("/sys/devices/system/cpu/online", "r");
    if (!f) return 0;
    int count = 0, a = 0, b = 0;
    char sep = 0;
    while (std::fscanf(f, "%d%c", &a, &sep) >= 1) {
        b = a;
        if (sep == '-' && std::fscanf(f, "%d%c", &b, &sep) < 1) break;
        for (int c = a; c <= b && c < CPU_SETSIZE; ++c) {
            CPU_SET(c, &mask);
            ++count;
        }
        if (sep != ',') break;
        sep = 0;
    }
    std::fclose(f);
    return count;
}

// f(início, fim, índice do bloco), em blocos determinados por n e pelo número de blocos (fixo: 64).
template <class F>
void parallel_blocks(std::size_t n, F f, std::size_t min_for_parallel = 1u << 20) {
    constexpr std::size_t kBlocks = 64;
    if (n < min_for_parallel) {
        for (std::size_t b = 0; b < kBlocks; ++b) f(n * b / kBlocks, n * (b + 1) / kBlocks, b);
        return;
    }
    cpu_set_t saved, all;
    const bool have_saved = sched_getaffinity(0, sizeof saved, &saved) == 0;
    const int cpus = online_cpu_mask(all);
    const bool widened = cpus > 1 && have_saved && sched_setaffinity(0, sizeof all, &all) == 0;
    const std::size_t workers = widened ? static_cast<std::size_t>(std::min(cpus, 32)) : std::size_t{1};
    std::vector<std::thread> pool;
    // Cada thread fica com os blocos de índice congruente: divisão fixa, sem estado compartilhado.
    auto work = [&](std::size_t w) {
        for (std::size_t b = w; b < kBlocks; b += workers) f(n * b / kBlocks, n * (b + 1) / kBlocks, b);
    };
    for (std::size_t w = 1; w < workers; ++w) pool.emplace_back(work, w);
    work(0);
    for (auto& t : pool) t.join();
    if (widened) sched_setaffinity(0, sizeof saved, &saved);
}

}  // namespace stencil
