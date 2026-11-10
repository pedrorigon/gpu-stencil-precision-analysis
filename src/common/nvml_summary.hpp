// Resumo das amostras NVML restrito à região medida [a, b] (segundos desde o início do processo), gravado na
// seção "nvml" de result.json; as amostras completas ficam em nvml_samples.csv (DEC-008).
#pragma once

#include <sys/resource.h>

#include <algorithm>
#include <cmath>

#include "float_compare.hpp"
#include "json_writer.hpp"
#include "nvml_sampler.hpp"

namespace stencil {

inline void write_nvml_summary(JsonWriter& w, const NvmlSampler& nvml, bool requested, double a, double b) {
    w.begin_object("nvml");
    w.kv("requested", requested);
    // Janela do resumo, nas mesmas unidades de t_s de nvml_samples.csv (segundos desde o início do processo).
    w.kv("region_start_s", a);
    w.kv("region_end_s", b);
    w.kv("available", nvml.available());
    if (requested && !nvml.available()) w.kv("reason", nvml.unavailable_reason());
    if (nvml.available()) {
        long long mem_max = -1, proc_max = -1, reasons = 0, power_max = -1;
        int temp_max = -1, temp_min = 1 << 30, sm_min = 1 << 30, sm_max = -1, util_max = -1, procs_max = -1;
        double util_sum = 0, cost_max = 0;
        // Métricas derivadas das mesmas amostras: nenhuma chamada a mais à NVML dentro da região medida.
        double power_sum = 0, temp_sum = 0, util_mem_sum = 0, energy_integrated_mj = 0, prev_t = -1, prev_power = -1;
        long long n_power = 0, n_temp = 0, n_util_mem = 0, n_instant = 0, instant_max = -1;
        double instant_sum = 0;
        int util_mem_max = -1, mem_clock_min = 1 << 30, mem_clock_max = -1;
        NeumaierSum cost_sum;
        long long in_window = 0;
        for (const auto& s : nvml.samples()) {
            cost_sum.add(s.cost_s);
            cost_max = std::max(cost_max, s.cost_s);
            mem_max = std::max(mem_max, s.mem_used_bytes);
            proc_max = std::max(proc_max, s.proc_mem_bytes);
            if (s.t_s < a || s.t_s > b) continue;
            ++in_window;
            procs_max = std::max(procs_max, s.n_compute_procs);
            if (s.temp_c >= 0) { temp_max = std::max(temp_max, s.temp_c); temp_min = std::min(temp_min, s.temp_c); }
            if (s.sm_clock_mhz >= 0) { sm_max = std::max(sm_max, s.sm_clock_mhz); sm_min = std::min(sm_min, s.sm_clock_mhz); }
            if (s.util_gpu_pct >= 0) { util_max = std::max(util_max, s.util_gpu_pct); util_sum += s.util_gpu_pct; }
            if (s.clock_event_reasons >= 0) reasons |= s.clock_event_reasons;
            power_max = std::max(power_max, s.power_mw);
            if (s.temp_c >= 0) { temp_sum += s.temp_c; ++n_temp; }
            if (s.util_mem_pct >= 0) { util_mem_sum += s.util_mem_pct; util_mem_max = std::max(util_mem_max, s.util_mem_pct); ++n_util_mem; }
            if (s.mem_clock_mhz >= 0) { mem_clock_min = std::min(mem_clock_min, s.mem_clock_mhz); mem_clock_max = std::max(mem_clock_max, s.mem_clock_mhz); }
            if (s.power_instant_mw >= 0) {
                instant_max = std::max(instant_max, s.power_instant_mw);
                instant_sum += static_cast<double>(s.power_instant_mw);
                ++n_instant;
            }
            if (s.power_mw >= 0) {
                power_sum += static_cast<double>(s.power_mw);
                ++n_power;
                if (prev_power >= 0) energy_integrated_mj += 0.5 * (prev_power + static_cast<double>(s.power_mw)) * (s.t_s - prev_t);  // trapézios
                prev_power = static_cast<double>(s.power_mw);
                prev_t = s.t_s;
            }
        }
        const auto& all = nvml.samples();
        w.kv("n_samples", static_cast<long long>(all.size()));
        w.kv("n_samples_in_region", in_window);
        w.kv("sample_cost_mean_s", all.empty() ? NAN : cost_sum.value() / static_cast<double>(all.size()));
        w.kv("sample_cost_max_s", cost_max);
        if (!all.empty()) w.kv("mem_used_first_sample_bytes", all.front().mem_used_bytes);
        w.kv("mem_used_peak_bytes", mem_max);
        // Contador da NVML na janela da amostragem, para conferir a integral da potência.
        w.kv("energy_counter_window_mj", nvml.energy_window_mj());
        w.kv("energy_window_s", nvml.energy_window_s());
        // Contador lido nos limites do bloco de repetições (DEC-041): a energia da região medida, inclusive as
        // restaurações entre repetições. null sem suporte ao contador.
        if (nvml.region_marked()) {
            if (nvml.energy_region_mj() >= 0) w.kv("energy_region_mj", nvml.energy_region_mj());
            else w.kv_null("energy_region_mj");
            w.kv("energy_region_s", nvml.energy_region_s());
            w.kv("energy_region_start_s", nvml.region_start_t_s());
            w.kv("energy_region_end_s", nvml.region_stop_t_s());
            w.kv("energy_region_marks_cost_s", nvml.region_marks_cost_s());
        }
        w.kv("proc_mem_peak_bytes", proc_max);  // -1: não disponível neste driver/ambiente
        if (in_window > 0) {
            // > 1: outro processo de computação usou a GPU durante a região medida (contaminação).
            w.kv("compute_procs_max_in_region", procs_max);
            w.kv("util_gpu_mean_pct", util_sum / static_cast<double>(in_window));
            w.kv("util_gpu_max_pct", util_max);
            w.kv("temp_min_c", temp_min);
            w.kv("temp_max_c", temp_max);
            w.kv("sm_clock_min_mhz", sm_min);
            w.kv("sm_clock_max_mhz", sm_max);
            w.kv("power_max_mw", power_max);
            w.kv("power_mean_mw", n_power > 0 ? power_sum / static_cast<double>(n_power) : NAN);
            // Integral da potência amostrada na região. A leitura de potência é filtrada pelo driver: a integral vale para regiões longas.
            w.kv("energy_integrated_region_mj", energy_integrated_mj);
            w.kv("util_mem_mean_pct", n_util_mem > 0 ? util_mem_sum / static_cast<double>(n_util_mem) : NAN);
            w.kv("util_mem_max_pct", util_mem_max);
            w.kv("temp_mean_c", n_temp > 0 ? temp_sum / static_cast<double>(n_temp) : NAN);
            w.kv("mem_clock_min_mhz", mem_clock_max >= 0 ? mem_clock_min : -1);
            w.kv("mem_clock_max_mhz", mem_clock_max);
            w.kv("clock_event_reasons_union", reasons);
            // Potência instantânea (NVML_FI_DEV_POWER_INSTANT), sem a média de 1 s de power_mw; -1 sem suporte.
            w.kv("power_instant_max_mw", instant_max);
            w.kv("power_instant_mean_mw", n_instant > 0 ? instant_sum / static_cast<double>(n_instant) : NAN);
        }
    }
    w.end_object();
}

// Uso de CPU e eventos do sistema pelo processo inteiro, lido uma vez ao final (getrusage): sem custo na região medida.
inline void write_host_usage(JsonWriter& w) {
    w.begin_object("host_usage");
    rusage u{};
    if (getrusage(RUSAGE_SELF, &u) == 0) {
        w.kv("user_s", static_cast<double>(u.ru_utime.tv_sec) + 1e-6 * static_cast<double>(u.ru_utime.tv_usec));
        w.kv("sys_s", static_cast<double>(u.ru_stime.tv_sec) + 1e-6 * static_cast<double>(u.ru_stime.tv_usec));
        w.kv("minor_faults", static_cast<long long>(u.ru_minflt));
        w.kv("major_faults", static_cast<long long>(u.ru_majflt));
        w.kv("voluntary_ctx_switches", static_cast<long long>(u.ru_nvcsw));
        w.kv("involuntary_ctx_switches", static_cast<long long>(u.ru_nivcsw));
    }
    w.end_object();
}

}  // namespace stencil
