// Memória do processo no host (DEC-027): residente atual (VmRSS) e pico (VmHWM) de /proc/self/status, em bytes.
// Inclui tudo o que o processo mantém residente: buffers da aplicação (fixados ou não), bibliotecas e as
// estruturas do driver CUDA. Fora do Linux, ou sem /proc, os campos ficam -1 (não disponível).
#pragma once

#include <cstdio>

namespace stencil {

struct HostRss {
    long long current_bytes = -1;
    long long peak_bytes = -1;
};

inline HostRss host_rss() {
    HostRss r;
    std::FILE* f = std::fopen("/proc/self/status", "r");
    if (!f) return r;
    char line[256];
    while (std::fgets(line, sizeof line, f)) {
        long long kb = 0;
        if (std::sscanf(line, "VmRSS: %lld kB", &kb) == 1) r.current_bytes = kb * 1024;
        else if (std::sscanf(line, "VmHWM: %lld kB", &kb) == 1) r.peak_bytes = kb * 1024;
    }
    std::fclose(f);
    return r;
}

}  // namespace stencil
