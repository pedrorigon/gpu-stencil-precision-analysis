// Repetições internas da simulação medida e checksum do estado final (DEC-041).
//
// Repetições: com --min-region-s S, o programa repete a simulação inteira (mesmo estado inicial, mesmos passos, mesmas
// chaves do arredondamento estocástico) até a soma dos tempos de kernel chegar a S segundos, para que regiões curtas
// tenham amostras NVML e leitura de energia suficientes. O estado inicial é restaurado entre repetições, fora dos
// eventos de tempo; cada repetição tem o próprio par de eventos. A primeira repetição é exatamente a medição de antes
// (kernel_region_s); a mediana das repetições é kernel_time_per_sim_s.
//
// Checksum: soma, módulo 2^64, de uma mistura (splitmix64) de cada palavra de 8 bytes com a sua posição. A soma é
// associativa e comutativa, então o valor não depende da divisão em blocos nem do número de CPUs; qualquer bit diferente
// muda a parcela da sua palavra. Serve para conferir igualdade bit a bit entre execuções (a medição e a execução de
// acurácia, por exemplo), não como função criptográfica.
#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "host_parallel.hpp"
#include "json_writer.hpp"

namespace stencil {

constexpr const char* kChecksumAlgorithm = "stencil_checksum/1: soma mod 2^64 de splitmix64(palavra ^ splitmix64(posição))";

inline std::uint64_t mix64(std::uint64_t z) {
    z += 0x9E3779B97F4A7C15ULL;
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

inline std::uint64_t state_checksum(const void* data, std::size_t bytes) {
    const auto* p = static_cast<const unsigned char*>(data);
    const std::size_t words = (bytes + 7) / 8;
    std::uint64_t partial[64] = {};
    parallel_blocks(words, [&](std::size_t w0, std::size_t w1, std::size_t b) {
        std::uint64_t s = 0;
        for (std::size_t i = w0; i < w1; ++i) {
            std::uint64_t word = 0;
            std::memcpy(&word, p + 8 * i, std::min<std::size_t>(8, bytes - 8 * i));
            s += mix64(word ^ mix64(i));
        }
        partial[b] = s;
    }, std::size_t{1} << 22);
    std::uint64_t sum = 0;
    for (std::uint64_t s : partial) sum += s;
    return mix64(sum ^ mix64(bytes));
}

// Checksum de vários buffers (por exemplo, o campo e as escalas por bloco): cada um entra com a sua ordem.
inline std::uint64_t combine_checksums(std::uint64_t a, std::uint64_t b) { return mix64(a ^ mix64(b + 0x632BE59BD9B4E019ULL)); }

inline std::string checksum_hex(std::uint64_t c) {
    char s[17];
    std::snprintf(s, sizeof s, "%016llx", static_cast<unsigned long long>(c));
    return s;
}

struct Repetitions {
    double min_region_s = 0;     // 0: uma repetição, como antes
    int max_repetitions = 10000;
    double restore_s = 0;          // restauração do estado inicial entre repetições (host)
    double extra_host_s = 0;       // do fim da primeira repetição ao fim da última (host)

    void add_kernel_time(double seconds) {
        kernel_s.push_back(seconds);
        total_s += seconds;
    }
    double total() const { return total_s; }
    bool want_more(int steps) const {
        if (steps <= 0 || min_region_s <= 0) return false;
        return static_cast<int>(kernel_s.size()) < max_repetitions && total() < min_region_s;
    }
    double quantile_sorted(const std::vector<double>& v, double q) const {
        if (v.empty()) return 0;
        const double pos = q * static_cast<double>(v.size() - 1);
        const std::size_t lo = static_cast<std::size_t>(pos);
        const std::size_t hi = std::min(lo + 1, v.size() - 1);
        return v[lo] + (pos - static_cast<double>(lo)) * (v[hi] - v[lo]);
    }
    void write_json(JsonWriter& w) const {
        std::vector<double> sorted = kernel_s;
        std::sort(sorted.begin(), sorted.end());
        w.kv("repetitions", static_cast<long long>(kernel_s.size()));
        w.kv("repetitions_capped", min_region_s > 0 && static_cast<int>(kernel_s.size()) >= max_repetitions &&
                                       total() < min_region_s);
        w.kv("kernel_region_total_s", total());
        w.kv("kernel_time_per_sim_s", quantile_sorted(sorted, 0.5));
        w.kv("kernel_time_per_sim_min_s", sorted.empty() ? 0.0 : sorted.front());
        w.kv("kernel_time_per_sim_max_s", sorted.empty() ? 0.0 : sorted.back());
        w.kv("repetition_restore_s", restore_s);
        w.kv("repetitions_extra_host_s", extra_host_s);
        w.begin_array("kernel_region_repetitions_s");
        for (double v : kernel_s) w.value(v);
        w.end_array();
    }

private:
    std::vector<double> kernel_s;
    double total_s = 0;
};

}  // namespace stencil
