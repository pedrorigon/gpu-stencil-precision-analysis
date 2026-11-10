#include "nvml_sampler.hpp"

#include <cuda_runtime.h>
#include <dlfcn.h>
#include <nvml.h>
#include <unistd.h>

#include <cstdio>

namespace stencil {

struct NvmlSampler::Api {
    decltype(&nvmlInit_v2) init = nullptr;
    decltype(&nvmlShutdown) shutdown = nullptr;
    decltype(&nvmlErrorString) error_string = nullptr;
    decltype(&nvmlDeviceGetHandleByPciBusId_v2) handle_by_pci = nullptr;
    decltype(&nvmlDeviceGetMemoryInfo) memory_info = nullptr;
    decltype(&nvmlDeviceGetUtilizationRates) utilization = nullptr;
    decltype(&nvmlDeviceGetTemperature) temperature = nullptr;
    decltype(&nvmlDeviceGetClockInfo) clock_info = nullptr;
    decltype(&nvmlDeviceGetMaxClockInfo) max_clock_info = nullptr;
    decltype(&nvmlDeviceGetPowerUsage) power_usage = nullptr;
    decltype(&nvmlDeviceGetTotalEnergyConsumption) total_energy = nullptr;
    decltype(&nvmlDeviceGetEnforcedPowerLimit) power_limit = nullptr;
    decltype(&nvmlDeviceGetCurrentClocksEventReasons) event_reasons = nullptr;
    decltype(&nvmlDeviceGetComputeRunningProcesses_v3) compute_procs = nullptr;
    decltype(&nvmlSystemGetDriverVersion) driver_version = nullptr;
    decltype(&nvmlSystemGetNVMLVersion) nvml_version = nullptr;
    decltype(&nvmlDeviceGetName) name = nullptr;
    decltype(&nvmlDeviceGetUUID) uuid = nullptr;
    decltype(&nvmlDeviceGetPersistenceMode) persistence = nullptr;
    decltype(&nvmlDeviceGetComputeMode) compute_mode = nullptr;
    decltype(&nvmlDeviceGetDisplayActive) display_active = nullptr;
    decltype(&nvmlDeviceGetPerformanceState) pstate = nullptr;
    decltype(&nvmlDeviceGetEccMode) ecc_mode = nullptr;
    decltype(&nvmlDeviceGetFieldValues) field_values = nullptr;
};

template <typename F>
static void load(void* lib, F& fn, const char* sym) {
    fn = reinterpret_cast<F>(dlsym(lib, sym));
}

NvmlSampler::~NvmlSampler() {
    stop();
    if (api_ && api_->shutdown && available_) api_->shutdown();
    delete api_;
    if (lib_) dlclose(lib_);
}

bool NvmlSampler::init(int cuda_device) {
    lib_ = dlopen("libnvidia-ml.so.1", RTLD_NOW | RTLD_LOCAL);
    if (!lib_) {
        reason_ = std::string("dlopen libnvidia-ml.so.1 falhou: ") + dlerror();
        return false;
    }
    api_ = new Api;
    load(lib_, api_->init, "nvmlInit_v2");
    load(lib_, api_->shutdown, "nvmlShutdown");
    load(lib_, api_->error_string, "nvmlErrorString");
    load(lib_, api_->handle_by_pci, "nvmlDeviceGetHandleByPciBusId_v2");
    load(lib_, api_->memory_info, "nvmlDeviceGetMemoryInfo");
    load(lib_, api_->utilization, "nvmlDeviceGetUtilizationRates");
    load(lib_, api_->temperature, "nvmlDeviceGetTemperature");
    load(lib_, api_->clock_info, "nvmlDeviceGetClockInfo");
    load(lib_, api_->max_clock_info, "nvmlDeviceGetMaxClockInfo");
    load(lib_, api_->power_usage, "nvmlDeviceGetPowerUsage");
    load(lib_, api_->total_energy, "nvmlDeviceGetTotalEnergyConsumption");
    load(lib_, api_->power_limit, "nvmlDeviceGetEnforcedPowerLimit");
    load(lib_, api_->event_reasons, "nvmlDeviceGetCurrentClocksEventReasons");
    if (!api_->event_reasons)  // drivers antigos expõem apenas o nome anterior, com a mesma assinatura
        load(lib_, api_->event_reasons, "nvmlDeviceGetCurrentClocksThrottleReasons");
    load(lib_, api_->compute_procs, "nvmlDeviceGetComputeRunningProcesses_v3");
    load(lib_, api_->driver_version, "nvmlSystemGetDriverVersion");
    load(lib_, api_->nvml_version, "nvmlSystemGetNVMLVersion");
    load(lib_, api_->name, "nvmlDeviceGetName");
    load(lib_, api_->uuid, "nvmlDeviceGetUUID");
    load(lib_, api_->persistence, "nvmlDeviceGetPersistenceMode");
    load(lib_, api_->compute_mode, "nvmlDeviceGetComputeMode");
    load(lib_, api_->display_active, "nvmlDeviceGetDisplayActive");
    load(lib_, api_->pstate, "nvmlDeviceGetPerformanceState");
    load(lib_, api_->ecc_mode, "nvmlDeviceGetEccMode");
    load(lib_, api_->field_values, "nvmlDeviceGetFieldValues");
    if (!api_->init || !api_->handle_by_pci || !api_->memory_info) {
        reason_ = "símbolos NVML essenciais ausentes";
        return false;
    }
    nvmlReturn_t r = api_->init();
    if (r != NVML_SUCCESS) {
        reason_ = "nvmlInit_v2 falhou: código " + std::to_string(static_cast<int>(r));
        return false;
    }
    char pci[32] = {0};
    if (cudaDeviceGetPCIBusId(pci, sizeof pci, cuda_device) != cudaSuccess) {
        reason_ = "cudaDeviceGetPCIBusId falhou";
        api_->shutdown();
        return false;
    }
    nvmlDevice_t dev{};
    r = api_->handle_by_pci(pci, &dev);
    if (r != NVML_SUCCESS) {
        reason_ = std::string("nvmlDeviceGetHandleByPciBusId_v2(") + pci + ") falhou: código " +
                  std::to_string(static_cast<int>(r));
        api_->shutdown();
        return false;
    }
    device_ = dev;
    available_ = true;
    return true;
}

NvmlSample NvmlSampler::sample_now() {
    NvmlSample s;
    auto t0 = std::chrono::steady_clock::now();
    s.t_s = std::chrono::duration<double>(t0 - origin_).count();
    if (!available_) return s;
    auto dev = static_cast<nvmlDevice_t>(device_);
    nvmlMemory_t mem{};
    if (api_->memory_info(dev, &mem) == NVML_SUCCESS) s.mem_used_bytes = static_cast<long long>(mem.used);
    nvmlUtilization_t u{};
    if (api_->utilization && api_->utilization(dev, &u) == NVML_SUCCESS) {
        s.util_gpu_pct = static_cast<int>(u.gpu);
        s.util_mem_pct = static_cast<int>(u.memory);
    }
    unsigned int v = 0;
    if (api_->temperature && api_->temperature(dev, NVML_TEMPERATURE_GPU, &v) == NVML_SUCCESS) s.temp_c = static_cast<int>(v);
    if (api_->clock_info && api_->clock_info(dev, NVML_CLOCK_SM, &v) == NVML_SUCCESS) s.sm_clock_mhz = static_cast<int>(v);
    if (api_->clock_info && api_->clock_info(dev, NVML_CLOCK_MEM, &v) == NVML_SUCCESS) s.mem_clock_mhz = static_cast<int>(v);
    if (api_->power_usage && api_->power_usage(dev, &v) == NVML_SUCCESS) s.power_mw = static_cast<long long>(v);
    unsigned long long reasons = 0;
    if (api_->event_reasons && api_->event_reasons(dev, &reasons) == NVML_SUCCESS)
        s.clock_event_reasons = static_cast<long long>(reasons);
#ifdef NVML_FI_DEV_POWER_INSTANT
    if (api_->field_values) {
        nvmlFieldValue_t f{};
        f.fieldId = NVML_FI_DEV_POWER_INSTANT;
        if (api_->field_values(dev, 1, &f) == NVML_SUCCESS && f.nvmlReturn == NVML_SUCCESS) {
            switch (f.valueType) {
                case NVML_VALUE_TYPE_UNSIGNED_INT: s.power_instant_mw = static_cast<long long>(f.value.uiVal); break;
                case NVML_VALUE_TYPE_UNSIGNED_LONG: s.power_instant_mw = static_cast<long long>(f.value.ulVal); break;
                case NVML_VALUE_TYPE_UNSIGNED_LONG_LONG: s.power_instant_mw = static_cast<long long>(f.value.ullVal); break;
                case NVML_VALUE_TYPE_SIGNED_LONG_LONG: s.power_instant_mw = static_cast<long long>(f.value.sllVal); break;
                case NVML_VALUE_TYPE_SIGNED_INT: s.power_instant_mw = static_cast<long long>(f.value.siVal); break;
                case NVML_VALUE_TYPE_DOUBLE: s.power_instant_mw = static_cast<long long>(f.value.dVal); break;
                default: break;
            }
        }
    }
#endif
    if (api_->compute_procs) {
        nvmlProcessInfo_t procs[64];
        unsigned int n = 64;
        if (api_->compute_procs(dev, &n, procs) == NVML_SUCCESS) {
            s.n_compute_procs = static_cast<int>(n);
            const unsigned int me = static_cast<unsigned int>(getpid());
            for (unsigned int i = 0; i < n; ++i)
                if (procs[i].pid == me && procs[i].usedGpuMemory != NVML_VALUE_NOT_AVAILABLE)
                    s.proc_mem_bytes = static_cast<long long>(procs[i].usedGpuMemory);
        }
    }
    s.cost_s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    return s;
}

long long NvmlSampler::read_energy_mj() {
    unsigned long long energy = 0;
    if (available_ && api_->total_energy && api_->total_energy(static_cast<nvmlDevice_t>(device_), &energy) == NVML_SUCCESS)
        return static_cast<long long>(energy);
    return -1;
}

long long NvmlSampler::read_energy_mj_at(double& t_mid_s) {
    const auto a = std::chrono::steady_clock::now();
    const long long e = read_energy_mj();
    const auto b = std::chrono::steady_clock::now();
    t_mid_s = std::chrono::duration<double>(a - origin_).count() + 0.5 * std::chrono::duration<double>(b - a).count();
    region_marks_cost_s_ += std::chrono::duration<double>(b - a).count();
    return e;
}

void NvmlSampler::mark_region_begin() {
    if (!available_) return;
    region_marks_cost_s_ = 0;
    region_start_mj_ = read_energy_mj_at(region_start_t_s_);
    region_stop_mj_ = -1;
    region_marked_ = false;
}

void NvmlSampler::mark_region_end() {
    if (!available_) return;
    region_stop_mj_ = read_energy_mj_at(region_stop_t_s_);
    region_marked_ = true;
}

void NvmlSampler::start(double interval_s) {
    if (!available_ || running_) return;
    interval_s_ = interval_s;
    energy_start_mj_ = read_energy_mj();
    energy_start_t_s_ = std::chrono::duration<double>(std::chrono::steady_clock::now() - origin_).count();
    running_ = true;
    thread_ = std::thread([this] {
        auto next = std::chrono::steady_clock::now();
        const auto step = std::chrono::duration_cast<std::chrono::steady_clock::duration>(
            std::chrono::duration<double>(interval_s_));
        while (running_.load(std::memory_order_relaxed)) {
            samples_.push_back(sample_now());
            next += step;
            std::this_thread::sleep_until(next);
        }
    });
}

void NvmlSampler::stop() {
    if (!running_) return;
    running_ = false;
    if (thread_.joinable()) thread_.join();
    samples_.push_back(sample_now());  // amostra final após o término da região
    energy_stop_mj_ = read_energy_mj();
    energy_stop_t_s_ = std::chrono::duration<double>(std::chrono::steady_clock::now() - origin_).count();
}

void NvmlSampler::write_static_json(JsonWriter& w, const char* key) {
    w.begin_object(key);
    w.kv("available", available_);
    if (!available_) {
        w.kv("reason", reason_);
        w.end_object();
        return;
    }
    auto dev = static_cast<nvmlDevice_t>(device_);
    char buf[256];
    if (api_->driver_version && api_->driver_version(buf, sizeof buf) == NVML_SUCCESS) w.kv("driver_version", buf);
    if (api_->nvml_version && api_->nvml_version(buf, sizeof buf) == NVML_SUCCESS) w.kv("nvml_version", buf);
    if (api_->name && api_->name(dev, buf, sizeof buf) == NVML_SUCCESS) w.kv("name", buf);
    if (api_->uuid && api_->uuid(dev, buf, sizeof buf) == NVML_SUCCESS) w.kv("uuid", buf);
    nvmlEnableState_t st{};
    if (api_->persistence && api_->persistence(dev, &st) == NVML_SUCCESS) w.kv("persistence_mode", st == NVML_FEATURE_ENABLED);
    if (api_->display_active && api_->display_active(dev, &st) == NVML_SUCCESS) w.kv("display_active", st == NVML_FEATURE_ENABLED);
    nvmlComputeMode_t cm{};
    if (api_->compute_mode && api_->compute_mode(dev, &cm) == NVML_SUCCESS) w.kv("compute_mode", static_cast<int>(cm));
    nvmlEnableState_t ecc_cur{}, ecc_pend{};
    if (api_->ecc_mode && api_->ecc_mode(dev, &ecc_cur, &ecc_pend) == NVML_SUCCESS)
        w.kv("ecc_enabled", ecc_cur == NVML_FEATURE_ENABLED);
    else
        w.kv_null("ecc_enabled");
    unsigned int v = 0;
    if (api_->power_limit && api_->power_limit(dev, &v) == NVML_SUCCESS) w.kv("enforced_power_limit_mw", v);
    if (api_->max_clock_info && api_->max_clock_info(dev, NVML_CLOCK_SM, &v) == NVML_SUCCESS) w.kv("max_sm_clock_mhz", v);
    if (api_->max_clock_info && api_->max_clock_info(dev, NVML_CLOCK_MEM, &v) == NVML_SUCCESS) w.kv("max_mem_clock_mhz", v);
    nvmlPstates_t ps{};
    if (api_->pstate && api_->pstate(dev, &ps) == NVML_SUCCESS) w.kv("pstate_at_snapshot", static_cast<int>(ps));
    nvmlMemory_t mem{};
    if (api_->memory_info(dev, &mem) == NVML_SUCCESS) {
        w.kv("memory_total_bytes", static_cast<unsigned long long>(mem.total));
        w.kv("memory_used_bytes_at_snapshot", static_cast<unsigned long long>(mem.used));
    }
    w.end_object();
}

bool NvmlSampler::write_samples_csv(const std::string& path) const {
    std::FILE* f = std::fopen(path.c_str(), "w");
    if (!f) return false;
    std::fprintf(f, "t_s,cost_s,mem_used_bytes,proc_mem_bytes,n_compute_procs,util_gpu_pct,util_mem_pct,temp_c,"
                    "sm_clock_mhz,mem_clock_mhz,power_mw,clock_event_reasons,power_instant_mw\n");
    for (const auto& s : samples_)
        std::fprintf(f, "%.9f,%.9f,%lld,%lld,%d,%d,%d,%d,%d,%d,%lld,%lld,%lld\n", s.t_s, s.cost_s, s.mem_used_bytes,
                     s.proc_mem_bytes, s.n_compute_procs, s.util_gpu_pct, s.util_mem_pct, s.temp_c, s.sm_clock_mhz,
                     s.mem_clock_mhz, s.power_mw, s.clock_event_reasons, s.power_instant_mw);
    return std::fclose(f) == 0;
}

}  // namespace stencil
