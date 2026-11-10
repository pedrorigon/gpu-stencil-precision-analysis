// Monitor NVML amostrado em thread própria.
// - Carrega libnvidia-ml.so.1 via dlopen: o programa roda (e registra "indisponível") onde NVML não existir.
// - Associa o dispositivo CUDA ao NVML pelo PCI bus id (robusto a CUDA_VISIBLE_DEVICES).
// - Cada amostra registra o próprio custo (tempo gasto nas chamadas NVML), para avaliar o efeito de sonda.
// Limitações (ver docs/05): utilização NVML é fração de tempo com kernel ativo no período interno do
// driver (1/6 s a 1 s conforme o produto), não ocupação de SM; picos de memória mais curtos que o
// intervalo de amostragem podem não ser capturados.
#pragma once

#include <atomic>
#include <chrono>
#include <string>
#include <thread>
#include <vector>

#include "json_writer.hpp"

namespace stencil {

struct NvmlSample {
    double t_s = 0;                  // segundos desde a origem de tempo do processo (steady_clock)
    double cost_s = 0;               // duração das chamadas NVML desta amostra
    long long mem_used_bytes = -1;   // memória usada no dispositivo (todos os processos)
    long long proc_mem_bytes = -1;   // memória usada por este processo (-1 = indisponível)
    int n_compute_procs = -1;        // processos de computação no dispositivo (inclui este); >1 = concorrência
    int util_gpu_pct = -1;
    int util_mem_pct = -1;
    int temp_c = -1;
    int sm_clock_mhz = -1;
    int mem_clock_mhz = -1;
    long long power_mw = -1;
    long long clock_event_reasons = -1;  // bitmask nvmlClocksEventReasons
    // Potência instantânea (campo NVML_FI_DEV_POWER_INSTANT); power_mw é a média de 1 s nas GPUs Ampere e posteriores.
    long long power_instant_mw = -1;
};

class NvmlSampler {
public:
    explicit NvmlSampler(std::chrono::steady_clock::time_point origin) : origin_(origin) {}
    ~NvmlSampler();
    NvmlSampler(const NvmlSampler&) = delete;
    NvmlSampler& operator=(const NvmlSampler&) = delete;

    // Inicializa NVML para o dispositivo CUDA indicado; devolve false (com motivo) se indisponível.
    bool init(int cuda_device);
    bool available() const { return available_; }
    const std::string& unavailable_reason() const { return reason_; }

    NvmlSample sample_now();
    void start(double interval_s);  // inicia a thread de amostragem
    void stop();                    // encerra a thread (idempotente)
    const std::vector<NvmlSample>& samples() const { return samples_; }
    // Contador de energia da NVML entre start() e stop(), lido só nesses dois pontos, fora da região medida: a leitura leva mais
    // de 1 ms, com picos de dezenas de ms, e na amostragem ela atrasava alocações e cópias (DEC-031). -1 = sem suporte.
    long long energy_window_mj() const { return energy_start_mj_ >= 0 && energy_stop_mj_ >= 0 ? energy_stop_mj_ - energy_start_mj_ : -1; }
    double energy_window_s() const { return energy_stop_t_s_ - energy_start_t_s_; }
    double interval_s() const { return interval_s_; }

    // Contador de energia nos limites do bloco de repetições (DEC-041): lido na thread principal, com a GPU ociosa, logo
    // antes do primeiro lançamento e logo depois da sincronização do último, fora de todas as janelas de tempo. O tempo
    // de cada marca é o ponto médio da chamada. A energia inclui as restaurações entre repetições (cópias curtas).
    void mark_region_begin();
    void mark_region_end();
    bool region_marked() const { return region_marked_; }
    long long energy_region_mj() const { return region_start_mj_ >= 0 && region_stop_mj_ >= 0 ? region_stop_mj_ - region_start_mj_ : -1; }
    double energy_region_s() const { return region_stop_t_s_ - region_start_t_s_; }
    double region_start_t_s() const { return region_start_t_s_; }
    double region_stop_t_s() const { return region_stop_t_s_; }
    double region_marks_cost_s() const { return region_marks_cost_s_; }  // duração das duas leituras

    // Informações estáticas/estado do dispositivo segundo NVML (driver, limites, modos, clocks).
    void write_static_json(JsonWriter& w, const char* key);
    bool write_samples_csv(const std::string& path) const;

private:
    std::chrono::steady_clock::time_point origin_;
    bool available_ = false;
    std::string reason_;
    void* lib_ = nullptr;
    void* device_ = nullptr;  // nvmlDevice_t
    std::vector<NvmlSample> samples_;
    std::thread thread_;
    std::atomic<bool> running_{false};
    double interval_s_ = 0;
    long long energy_start_mj_ = -1, energy_stop_mj_ = -1;
    double energy_start_t_s_ = 0, energy_stop_t_s_ = 0;
    long long region_start_mj_ = -1, region_stop_mj_ = -1;
    double region_start_t_s_ = 0, region_stop_t_s_ = 0, region_marks_cost_s_ = 0;
    bool region_marked_ = false;
    long long read_energy_mj();
    long long read_energy_mj_at(double& t_mid_s);
    struct Api;
    Api* api_ = nullptr;
};

}  // namespace stencil
