// hotspot3d: HotSpot3D (Rodinia 3.1, opt1) com precisão selecionável e instrumentação.
// Derivado de cuda/hotspot3D/3D.cu e opt1.cu (University of Virginia; ver third_party/README.md).
//
// Contrato de execução (docs/05, DEC-007):
//   entrada: opções de linha de comando (ver usage());
//   saída:   <output-dir>/result.json (configuração, parâmetros, dispositivo, build, tempos, memória,
//            NVML, estatísticas do estado final), final_state.bin(+.json), nvml_samples.csv e, no modo
//            validate, checkpoints/step_XXXXXXXX.bin;
//   status:  0 ok; 2 uso inválido; 3 erro CUDA; 4 erro de E/S; 5 recurso indisponível; 6 pré-condição.
//
// Janelas de tempo (todas em segundos):
//   time_total_s         host, steady_clock: alocação + H2D + laço de kernels + D2H + liberação.
//                        Exclui criação de contexto, aquecimento, preparação da entrada e escrita de saída.
//   alloc_s, free_s      host, partes de time_total_s.
//   h2d_s, d2h_s         cudaEvent em torno das cópias (memória paginável, como no original).
//   kernel_region_s      cudaEvent em torno do laço de `steps` lançamentos (tempo decorrido na GPU).
//   kernel_region_host_s host, do primeiro lançamento até a sincronização após o último (comparável ao
//                        "Time" impresso pelo original, que usa gettimeofday).
//   kernel_sum_s         soma das durações por passo (apenas com --per-step-events; acrescenta eventos).
//   warmup_load_s        aquecimento por tempo (--warmup-ms), fora de time_total_s; warmup_load_launches.
//   wall_process_s       do início de main() até a escrita de result.json.
#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <sys/stat.h>
#include <unistd.h>
#include <utility>
#include <vector>

#include "build_info.hpp"
#include "cuda_check.hpp"
#include "device_info.hpp"
#include "float_compare.hpp"
#include "git_info.hpp"
#include "hotspot3d_cpu.hpp"
#include "hotspot3d_kernel.cuh"
#include "hotspot3d_model.hpp"
#include "json_writer.hpp"
#include "nvml_sampler.hpp"
#include "timing.hpp"

namespace {

using stencil::HostClock;
using stencil::JsonWriter;

enum Exit { EXIT_OK = 0, EXIT_USAGE = 2, EXIT_IO = 4, EXIT_RESOURCE = 5, EXIT_PRECONDITION = 6 };

struct Options {
    std::string precision;
    int nx = -1, ny = -1, nz = -1, steps = -1;
    std::string input = "synthetic";
    std::uint64_t seed = 1;
    std::string temp_file, power_file;
    double t0_value = NAN, power_value = NAN;
    std::string mode = "benchmark";
    int checkpoint_every = 0;
    std::string output_dir;
    bool save_final = true;
    bool save_inputs = false;
    int device = 0;
    int block_x = 64, block_y = 4;  // opt1.cu:81
    int warmup_launches = 3;
    double warmup_ms = 0.0;
    double nvml_interval_ms = 20.0;
    bool per_step_events = false;
    bool cpu_check = false;
    bool allow_unstable = false;
    std::string run_id;
    std::string rodinia_text_out;
    std::vector<std::string> argv;
};

void usage() {
    std::fprintf(stderr,
        "uso: hotspot3d --precision fp32|fp64 --nx N --ny N --nz N --steps S --output-dir DIR [opções]\n"
        "  --input synthetic|rodinia|uniform   (padrão synthetic)\n"
        "  --seed S                            semente do gerador sintético (padrão 1)\n"
        "  --temp-file F --power-file F        arquivos texto do Rodinia (--input rodinia)\n"
        "  --t0 V --power-value V              campos uniformes (--input uniform)\n"
        "  --mode benchmark|validate           (padrão benchmark)\n"
        "  --checkpoint-every K                validate: salva o estado a cada K passos\n"
        "  --no-save-final                     não grava final_state.bin\n"
        "  --save-inputs                       grava initial_state.bin e input_power.bin (como armazenados)\n"
        "  --device D                          índice CUDA (padrão 0)\n"
        "  --block-x BX --block-y BY           bloco de threads (padrão 64x4, como o original)\n"
        "  --warmup-launches W                 lançamentos de aquecimento fora da região medida (padrão 3)\n"
        "  --warmup-ms MS                      aquecimento por tempo com o próprio kernel antes da região medida (DEC-020)\n"
        "  --nvml-interval-ms M                período de amostragem NVML; 0 desliga (padrão 20)\n"
        "  --per-step-events                   eventos CUDA por passo (kernel_sum_s)\n"
        "  --cpu-check                         compara com a referência CPU (apenas malhas pequenas)\n"
        "  --allow-unstable                    permite cc < 0 (esquema explícito não monótono)\n"
        "  --run-id ID                         identificador registrado em result.json\n"
        "  --write-rodinia-text F              grava o estado final no formato texto do original\n");
}

bool parse_options(int argc, char** argv, Options& o) {
    for (int i = 0; i < argc; ++i) o.argv.emplace_back(argv[i]);
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        auto val = [&](std::string& out) {
            if (i + 1 >= argc) { std::fprintf(stderr, "falta valor para %s\n", k.c_str()); return false; }
            out = argv[++i];
            return true;
        };
        std::string v;
        auto as_int = [&](int& out) {
            if (!val(v)) return false;
            char* end = nullptr;
            long x = std::strtol(v.c_str(), &end, 10);
            if (*end || x < INT32_MIN || x > INT32_MAX) { std::fprintf(stderr, "inteiro inválido em %s\n", k.c_str()); return false; }
            out = static_cast<int>(x);
            return true;
        };
        auto as_double = [&](double& out) {
            if (!val(v)) return false;
            char* end = nullptr;
            out = std::strtod(v.c_str(), &end);
            if (*end) { std::fprintf(stderr, "número inválido em %s\n", k.c_str()); return false; }
            return true;
        };
        bool ok = true;
        if (k == "--precision") ok = val(o.precision);
        else if (k == "--nx") ok = as_int(o.nx);
        else if (k == "--ny") ok = as_int(o.ny);
        else if (k == "--nz") ok = as_int(o.nz);
        else if (k == "--steps") ok = as_int(o.steps);
        else if (k == "--input") ok = val(o.input);
        else if (k == "--seed") { ok = val(v); if (ok) o.seed = std::strtoull(v.c_str(), nullptr, 10); }
        else if (k == "--temp-file") ok = val(o.temp_file);
        else if (k == "--power-file") ok = val(o.power_file);
        else if (k == "--t0") ok = as_double(o.t0_value);
        else if (k == "--power-value") ok = as_double(o.power_value);
        else if (k == "--mode") ok = val(o.mode);
        else if (k == "--checkpoint-every") ok = as_int(o.checkpoint_every);
        else if (k == "--output-dir") ok = val(o.output_dir);
        else if (k == "--no-save-final") o.save_final = false;
        else if (k == "--save-inputs") o.save_inputs = true;
        else if (k == "--device") ok = as_int(o.device);
        else if (k == "--block-x") ok = as_int(o.block_x);
        else if (k == "--block-y") ok = as_int(o.block_y);
        else if (k == "--warmup-launches") ok = as_int(o.warmup_launches);
        else if (k == "--warmup-ms") ok = as_double(o.warmup_ms);
        else if (k == "--nvml-interval-ms") ok = as_double(o.nvml_interval_ms);
        else if (k == "--per-step-events") o.per_step_events = true;
        else if (k == "--cpu-check") o.cpu_check = true;
        else if (k == "--allow-unstable") o.allow_unstable = true;
        else if (k == "--run-id") ok = val(o.run_id);
        else if (k == "--write-rodinia-text") ok = val(o.rodinia_text_out);
        else if (k == "--help" || k == "-h") { usage(); std::exit(EXIT_OK); }
        else { std::fprintf(stderr, "opção desconhecida: %s\n", k.c_str()); ok = false; }
        if (!ok) return false;
    }
    std::string err;
    if (o.precision != "fp32" && o.precision != "fp64") err = "--precision deve ser fp32 ou fp64";
    else if (o.nx < 1 || o.ny < 1) err = "--nx e --ny devem ser >= 1";
    else if (o.nz < 2) err = "--nz deve ser >= 2 (o kernel original lê/escreve a camada z+1; nz=1 acessa fora do array)";
    else if (o.steps < 0) err = "--steps deve ser >= 0";
    else if (o.output_dir.empty()) err = "--output-dir é obrigatório";
    else if (o.mode != "benchmark" && o.mode != "validate") err = "--mode deve ser benchmark ou validate";
    else if (o.checkpoint_every < 0 || (o.checkpoint_every > 0 && o.mode != "validate")) err = "--checkpoint-every exige --mode validate";
    else if (o.input != "synthetic" && o.input != "rodinia" && o.input != "uniform") err = "--input inválido";
    else if (o.input == "rodinia" && (o.temp_file.empty() || o.power_file.empty())) err = "--input rodinia exige --temp-file e --power-file";
    else if (o.input == "uniform" && (std::isnan(o.t0_value) || std::isnan(o.power_value))) err = "--input uniform exige --t0 e --power-value";
    else if (o.block_x < 1 || o.block_y < 1 || o.block_x * o.block_y > 1024) err = "bloco inválido (1..1024 threads)";
    else if (static_cast<long long>(o.nx) * o.ny * o.nz >= (1ll << 31)) err = "nx*ny*nz deve ser < 2^31 (índices int do kernel original)";
    else if (o.warmup_launches < 0 || o.warmup_ms < 0 || o.nvml_interval_ms < 0) err = "valores negativos inválidos";
    if (!err.empty()) { std::fprintf(stderr, "%s\n", err.c_str()); return false; }
    return true;
}

bool make_dir(const std::string& path) {
    std::string partial;
    for (std::size_t pos = 0; pos != std::string::npos;) {
        pos = path.find('/', pos + 1);
        partial = path.substr(0, pos);
        if (!partial.empty() && mkdir(partial.c_str(), 0775) != 0 && errno != EEXIST) return false;
    }
    return true;
}

[[noreturn]] void fail(const Options& o, const char* status, const std::string& msg, int code) {
    std::fprintf(stderr, "%s: %s\n", status, msg.c_str());
    if (!o.output_dir.empty() && make_dir(o.output_dir)) {
        JsonWriter w;
        w.begin_object();
        w.kv("schema", "hotspot3d_result/1");
        w.kv("run_id", o.run_id);
        w.kv("status", status);
        w.kv("message", msg);
        w.kv("exit_code", code);
        w.end_object();
        w.write_file(o.output_dir + "/result.json");
    }
    std::exit(code);
}

template <typename T> struct TypeName;
template <> struct TypeName<float> { static constexpr const char* dtype = "f32"; static constexpr const char* name = "fp32"; };
template <> struct TypeName<double> { static constexpr const char* dtype = "f64"; static constexpr const char* name = "fp64"; };

template <typename T> T parse_value(const char* s, char** end);
template <> float parse_value<float>(const char* s, char** end) { return std::strtof(s, end); }   // = sscanf "%f" (3D.cu:51)
template <> double parse_value<double>(const char* s, char** end) { return std::strtod(s, end); }

// Leitura no formato do original (3D.cu:34-58): linhas (y), colunas (x), camadas (z, mais rápida no
// arquivo); índice x + y*nx + z*nx*ny. O original não aborta em erro de leitura; aqui é erro fatal.
template <typename T>
bool read_rodinia(const std::string& path, std::vector<T>& v, int nx, int ny, int nz, std::string& err) {
    std::FILE* fp = std::fopen(path.c_str(), "r");
    if (!fp) { err = "não foi possível abrir " + path; return false; }
    char str[256];
    for (int i = 0; i < ny; i++)
        for (int j = 0; j < nx; j++)
            for (int k = 0; k < nz; k++) {
                if (!std::fgets(str, sizeof str, fp)) { err = "linhas insuficientes em " + path; std::fclose(fp); return false; }
                char* end = nullptr;
                const T val = parse_value<T>(str, &end);
                if (end == str) { err = "formato inválido em " + path; std::fclose(fp); return false; }
                v[static_cast<std::size_t>(i) * nx + j + static_cast<std::size_t>(k) * nx * ny] = val;
            }
    std::fclose(fp);
    return true;
}

template <typename T>
bool write_raw(const std::string& path, const std::vector<T>& v) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (!f) return false;
    const bool ok = std::fwrite(v.data(), sizeof(T), v.size(), f) == v.size();
    return (std::fclose(f) == 0) && ok;
}

template <typename T>
bool write_state(const std::string& base, const std::vector<T>& v, const Options& o, int step) {
    if (!write_raw(base + ".bin", v)) return false;
    JsonWriter w;
    w.begin_object();
    w.kv("schema", "stencil_state/1");
    w.kv("dtype", TypeName<T>::dtype);
    w.kv("endianness", "little");
    w.kv("layout", "C-order [z][y][x], x mais rápido: index = x + y*nx + z*nx*ny");
    w.kv("nx", o.nx);
    w.kv("ny", o.ny);
    w.kv("nz", o.nz);
    w.kv("step", step);
    w.kv("run_id", o.run_id);
    w.end_object();
    return w.write_file(base + ".json");
}

// Formato de writeoutput (3D.cu:61-80): "%d\t%g\n" na ordem do arquivo de entrada.
template <typename T>
bool write_rodinia_text(const std::string& path, const std::vector<T>& v, int nx, int ny, int nz) {
    std::FILE* fp = std::fopen(path.c_str(), "w");
    if (!fp) return false;
    int index = 0;
    for (int i = 0; i < ny; i++)
        for (int j = 0; j < nx; j++)
            for (int k = 0; k < nz; k++)
                std::fprintf(fp, "%d\t%g\n", index++, static_cast<double>(v[static_cast<std::size_t>(i) * nx + j + static_cast<std::size_t>(k) * nx * ny]));
    return std::fclose(fp) == 0;
}

struct StateStats { double min = INFINITY, max = -INFINITY, sum = 0, mean = 0; long long nonfinite = 0; };

template <typename T>
StateStats state_stats(const std::vector<T>& v) {
    StateStats s;
    stencil::NeumaierSum acc;
    for (T x : v) {
        const double d = static_cast<double>(x);
        if (!std::isfinite(d)) { ++s.nonfinite; continue; }
        s.min = std::min(s.min, d);
        s.max = std::max(s.max, d);
        acc.add(d);
    }
    s.sum = acc.value();
    const long long finite = static_cast<long long>(v.size()) - s.nonfinite;
    s.mean = finite > 0 ? s.sum / static_cast<double>(finite) : NAN;
    return s;
}

template <typename T>
int run(const Options& o, HostClock::clock::time_point t_proc0) {
    using namespace hotspot3d;
    const int nx = o.nx, ny = o.ny, nz = o.nz, steps = o.steps;
    const std::size_t n = static_cast<std::size_t>(nx) * ny * nz;
    const std::size_t bytes = sizeof(T) * n;
    const bool validate = o.mode == "validate";

    if (!make_dir(o.output_dir)) fail(o, "io_error", "não foi possível criar " + o.output_dir, EXIT_IO);

    // Parâmetros do modelo (mesmas fórmulas do original) e estabilidade do esquema explícito:
    // com cc >= 0 todos os pesos são não negativos e somam 1 - ct < 1 (atualização monótona).
    const Params<T> P = compute_params<T>(nx, ny, nz);
    const bool stable = static_cast<double>(P.cc) >= 0.0;
    if (!stable && !o.allow_unstable)
        fail(o, "precondition_failed", "cc = " + std::to_string(static_cast<double>(P.cc)) +
                 " < 0: esquema explícito não monótono para esta malha (use --allow-unstable para forçar)",
             EXIT_PRECONDITION);

    // Contexto CUDA (fora da região medida).
    const auto tc0 = HostClock::now();
    CUDA_CHECK(cudaSetDevice(o.device));
    CUDA_CHECK(cudaFree(nullptr));
    const auto tc1 = HostClock::now();

    stencil::NvmlSampler nvml(t_proc0);
    const bool nvml_requested = o.nvml_interval_ms > 0;
    if (nvml_requested) nvml.init(o.device);

    // Carrega o módulo (lazy loading) e aquece o caminho de lançamento numa malha mínima separada,
    // sem tocar nos dados do problema medido.
    const auto tw0 = HostClock::now();
    cudaFuncAttributes attr{};
    CUDA_CHECK(cudaFuncGetAttributes(&attr, hotspot_opt1_kernel<T>));
    if (o.warmup_launches > 0) {
        const int wn = o.block_x * o.block_y * 2;
        T *wp = nullptr, *wa = nullptr, *wb = nullptr;
        CUDA_CHECK(cudaMalloc(&wp, sizeof(T) * wn));
        CUDA_CHECK(cudaMalloc(&wa, sizeof(T) * wn));
        CUDA_CHECK(cudaMalloc(&wb, sizeof(T) * wn));
        CUDA_CHECK(cudaMemset(wp, 0, sizeof(T) * wn));
        CUDA_CHECK(cudaMemset(wa, 0, sizeof(T) * wn));
        for (int i = 0; i < o.warmup_launches; ++i) {
            hotspot_opt1_kernel<T><<<1, dim3(o.block_x, o.block_y, 1)>>>(wp, wa, wb, P.stepDivCap, o.block_x, o.block_y, 2,
                                                                        P.ce, P.cw, P.cn, P.cs, P.ct, P.cb, P.cc);
            std::swap(wa, wb);
        }
        CUDA_CHECK(cudaGetLastError());
        CUDA_CHECK(cudaDeviceSynchronize());
        CUDA_CHECK(cudaFree(wp));
        CUDA_CHECK(cudaFree(wa));
        CUDA_CHECK(cudaFree(wb));
    }
    const auto tw1 = HostClock::now();

    // Entrada no host, já no tipo de armazenamento T.
    const auto ti0 = HostClock::now();
    std::vector<T> temp(n), power(n), result(n);
    std::string err;
    if (o.input == "synthetic") {
        for (std::size_t i = 0; i < n; ++i) {
            temp[i] = static_cast<T>(synthetic_temperature(o.seed, i));
            power[i] = static_cast<T>(synthetic_power(o.seed, i));
        }
    } else if (o.input == "uniform") {
        std::fill(temp.begin(), temp.end(), static_cast<T>(o.t0_value));
        std::fill(power.begin(), power.end(), static_cast<T>(o.power_value));
    } else if (!read_rodinia(o.power_file, power, nx, ny, nz, err) || !read_rodinia(o.temp_file, temp, nx, ny, nz, err)) {
        fail(o, "io_error", err, EXIT_IO);
    }
    const auto ti1 = HostClock::now();

    std::size_t free0 = 0, total0 = 0;
    CUDA_CHECK(cudaMemGetInfo(&free0, &total0));
    if (3 * bytes > free0)
        fail(o, "resource_unavailable", "memória livre insuficiente na GPU: necessários " + std::to_string(3 * bytes) +
                 " bytes, livres " + std::to_string(free0), EXIT_RESOURCE);

    const dim3 block(o.block_x, o.block_y, 1);
    const dim3 grid((nx + o.block_x - 1) / o.block_x, (ny + o.block_y - 1) / o.block_y, 1);  // [ADAPTAÇÃO 2]
    std::vector<cudaEvent_t> step_ev;
    if (o.per_step_events) {
        step_ev.resize(static_cast<std::size_t>(steps) + 1);
        for (auto& e : step_ev) CUDA_CHECK(cudaEventCreate(&e));
    }
    std::vector<int> checkpoint_steps;
    const std::string ckdir = o.output_dir + "/checkpoints";
    if (validate && o.checkpoint_every > 0 && !make_dir(ckdir)) fail(o, "io_error", "não foi possível criar " + ckdir, EXIT_IO);
    std::vector<T> ckbuf;

    stencil::EventPair ev_h2d, ev_kernels, ev_d2h;
    T *p_d = nullptr, *tIn_d = nullptr, *tOut_d = nullptr;
    std::size_t free_after_alloc = 0;

    // [DEC-020] Aquecimento por tempo: o próprio kernel, em buffers descartáveis do tamanho do problema, até
    // completar warmup_ms, para a região medida começar no regime de clock de carga sustentada (sem clocks
    // fixos, o boost eleva o clock só após ~0,2 s de carga). Os buffers são liberados antes da região medida.
    double warmup_load_s = 0.0;
    long long warmup_load_launches = 0;
    if (o.warmup_ms > 0) {
        T *sp = nullptr, *sa = nullptr, *sb = nullptr;
        CUDA_CHECK(cudaMalloc(&sp, bytes));
        CUDA_CHECK(cudaMalloc(&sa, bytes));
        CUDA_CHECK(cudaMalloc(&sb, bytes));
        CUDA_CHECK(cudaMemset(sp, 0, bytes));
        CUDA_CHECK(cudaMemset(sa, 0, bytes));
        const auto tl0 = HostClock::now();
        int batch = 1;
        while (HostClock::seconds(tl0, HostClock::now()) * 1e3 < o.warmup_ms) {
            const auto tb0 = HostClock::now();
            for (int i = 0; i < batch; ++i) {
                hotspot_opt1_kernel<T><<<grid, block>>>(sp, sa, sb, P.stepDivCap, nx, ny, nz, P.ce, P.cw, P.cn, P.cs,
                                                        P.ct, P.cb, P.cc);
                std::swap(sa, sb);
            }
            CUDA_CHECK(cudaGetLastError());
            CUDA_CHECK(cudaDeviceSynchronize());
            warmup_load_launches += batch;
            if (HostClock::seconds(tb0, HostClock::now()) < 0.02) batch *= 2;  // lotes de até ~20 ms
        }
        warmup_load_s = HostClock::seconds(tl0, HostClock::now());
        CUDA_CHECK(cudaFree(sp));
        CUDA_CHECK(cudaFree(sa));
        CUDA_CHECK(cudaFree(sb));
    }

    CUDA_CHECK(cudaDeviceSynchronize());
    if (nvml.available()) nvml.start(o.nvml_interval_ms * 1e-3);

    // ---------------- região medida (time_total_s) ----------------
    const auto t0 = HostClock::now();
    CUDA_CHECK(cudaMalloc(&p_d, bytes));
    CUDA_CHECK(cudaMalloc(&tIn_d, bytes));
    CUDA_CHECK(cudaMalloc(&tOut_d, bytes));
    const auto t_alloc = HostClock::now();
    ev_h2d.record_start();
    CUDA_CHECK(cudaMemcpy(tIn_d, temp.data(), bytes, cudaMemcpyHostToDevice));
    CUDA_CHECK(cudaMemcpy(p_d, power.data(), bytes, cudaMemcpyHostToDevice));
    ev_h2d.record_stop();
    CUDA_CHECK(cudaFuncSetCacheConfig(hotspot_opt1_kernel<T>, cudaFuncCachePreferL1));  // opt1.cu:79

    auto checkpoint = [&](int step) {  // apenas no modo validate (perturba os tempos)
        ckbuf.resize(n);
        CUDA_CHECK(cudaMemcpy(ckbuf.data(), tIn_d, bytes, cudaMemcpyDeviceToHost));
        char name[64];
        std::snprintf(name, sizeof name, "/step_%08d", step);
        if (!write_state(ckdir + name, ckbuf, o, step)) fail(o, "io_error", "falha ao gravar checkpoint", EXIT_IO);
        checkpoint_steps.push_back(step);
    };
    if (validate && o.checkpoint_every > 0) checkpoint(0);

    const auto tk0 = HostClock::now();
    ev_kernels.record_start();
    if (o.per_step_events) CUDA_CHECK(cudaEventRecord(step_ev[0]));
    for (int s = 0; s < steps; ++s) {
        hotspot_opt1_kernel<T><<<grid, block>>>(p_d, tIn_d, tOut_d, P.stepDivCap, nx, ny, nz, P.ce, P.cw, P.cn, P.cs,
                                                P.ct, P.cb, P.cc);
        if (o.per_step_events) CUDA_CHECK(cudaEventRecord(step_ev[s + 1]));
        std::swap(tIn_d, tOut_d);
        if (validate) {
            CUDA_CHECK(cudaGetLastError());
            if (o.checkpoint_every > 0 && ((s + 1) % o.checkpoint_every == 0 || s + 1 == steps)) checkpoint(s + 1);
        }
    }
    ev_kernels.record_stop();
    CUDA_CHECK(cudaGetLastError());
    const double kernel_region_s = ev_kernels.seconds();  // sincroniza com o fim do último kernel
    const auto tk1 = HostClock::now();

    // [CORREÇÃO DEC-003] Após a troca de ponteiros, o último estado calculado está em tIn_d.
    // O original copia tOut_d (opt1.cu:96), que contém o estado do passo anterior.
    ev_d2h.record_start();
    CUDA_CHECK(cudaMemcpy(result.data(), tIn_d, bytes, cudaMemcpyDeviceToHost));
    ev_d2h.record_stop();
    const double d2h_s = ev_d2h.seconds();
    const auto t_d2h = HostClock::now();
    {
        std::size_t total_unused = 0;
        CUDA_CHECK(cudaMemGetInfo(&free_after_alloc, &total_unused));
    }
    const auto t_free0 = HostClock::now();
    CUDA_CHECK(cudaFree(p_d));
    CUDA_CHECK(cudaFree(tIn_d));
    CUDA_CHECK(cudaFree(tOut_d));
    const auto t1 = HostClock::now();
    // ---------------- fim da região medida ----------------
    nvml.stop();

    const double h2d_s = ev_h2d.seconds();
    double kernel_sum_s = NAN;
    std::vector<double> per_step;
    if (o.per_step_events) {
        stencil::NeumaierSum acc;
        for (int s = 0; s < steps; ++s) {
            float ms = 0;
            CUDA_CHECK(cudaEventElapsedTime(&ms, step_ev[s], step_ev[s + 1]));
            per_step.push_back(ms * 1e-3);
            acc.add(ms * 1e-3);
        }
        kernel_sum_s = acc.value();
        for (auto& e : step_ev) cudaEventDestroy(e);
    }

    // ---------------- pós-processamento (fora das janelas medidas) ----------------
    const StateStats st = state_stats(result);
    if (o.save_final && !write_state(o.output_dir + "/final_state", result, o, steps))
        fail(o, "io_error", "falha ao gravar final_state", EXIT_IO);
    // Entradas exatamente como armazenadas em T (verificações independentes, ex. balanço global).
    if (o.save_inputs && (!write_state(o.output_dir + "/initial_state", temp, o, 0) ||
                          !write_state(o.output_dir + "/input_power", power, o, 0)))
        fail(o, "io_error", "falha ao gravar entradas", EXIT_IO);
    if (!o.rodinia_text_out.empty() && !write_rodinia_text(o.rodinia_text_out, result, nx, ny, nz))
        fail(o, "io_error", "falha ao gravar " + o.rodinia_text_out, EXIT_IO);

    // Referência CPU opcional: mesma entrada em T, mesma ordem de operações.
    long long cpu_mismatch = -1;
    double cpu_max_abs = NAN;
    unsigned long long cpu_max_ulp = 0;
    double cpu_s = NAN;
    if (o.cpu_check) {
        const auto tcpu0 = HostClock::now();
        std::vector<T> cpu_state(temp), scratch(n);
        cpu_reference<T>(power.data(), cpu_state.data(), scratch.data(), nx, ny, nz, steps, P);
        cpu_s = HostClock::seconds(tcpu0, HostClock::now());
        cpu_mismatch = 0;
        cpu_max_abs = 0;
        for (std::size_t i = 0; i < n; ++i) {
            if (!stencil::same_bits(cpu_state[i], result[i])) ++cpu_mismatch;
            cpu_max_abs = std::max(cpu_max_abs, std::fabs(static_cast<double>(cpu_state[i]) - static_cast<double>(result[i])));
            cpu_max_ulp = std::max<unsigned long long>(cpu_max_ulp, stencil::ulp_distance(cpu_state[i], result[i]));
        }
    }

    if (nvml.available() && !nvml.write_samples_csv(o.output_dir + "/nvml_samples.csv"))
        fail(o, "io_error", "falha ao gravar nvml_samples.csv", EXIT_IO);

    // ---------------- registro ----------------
    JsonWriter w;
    w.begin_object();
    w.kv("schema", "hotspot3d_result/1");
    w.kv("run_id", o.run_id);
    w.kv("status", "ok");
    w.kv("exit_code", 0);
    w.kv("application", "hotspot3d");
    w.kv("variant", "rodinia3.1-opt1-adapted");
    w.begin_array("argv");
    for (const auto& a : o.argv) w.value(a);
    w.end_array();

    w.begin_object("config");
    w.kv("mode", o.mode);
    w.kv("timing_comparable", !validate);  // validate copia checkpoints dentro do laço
    w.kv("precision", TypeName<T>::name);
    w.kv("precision_storage", TypeName<T>::name);
    w.kv("precision_compute", TypeName<T>::name);
    w.kv("precision_accumulation", TypeName<T>::name);
    w.kv("fp64_kind", std::is_same<T, double>::value ? "native" : "n/a");
    w.kv("nx", nx);
    w.kv("ny", ny);
    w.kv("nz", nz);
    w.kv("steps", steps);
    w.kv("cells", static_cast<unsigned long long>(n));
    w.kv("cell_updates", static_cast<unsigned long long>(n) * static_cast<unsigned long long>(steps));
    w.kv("input", o.input);
    if (o.input == "synthetic") w.kv("seed", static_cast<unsigned long long>(o.seed));
    if (o.input == "rodinia") { w.kv("temp_file", o.temp_file); w.kv("power_file", o.power_file); }
    if (o.input == "uniform") { w.kv("t0", o.t0_value); w.kv("power_value", o.power_value); }
    w.begin_array("block");
    w.value(static_cast<long long>(o.block_x));
    w.value(static_cast<long long>(o.block_y));
    w.value(1ll);
    w.end_array();
    w.begin_array("grid");
    w.value(static_cast<long long>(grid.x));
    w.value(static_cast<long long>(grid.y));
    w.value(1ll);
    w.end_array();
    w.kv("warmup_launches", o.warmup_launches);
    w.kv("warmup_ms", o.warmup_ms);
    w.kv("per_step_events", o.per_step_events);
    w.kv("checkpoint_every", o.checkpoint_every);
    w.kv("nvml_interval_ms", o.nvml_interval_ms);
    w.end_object();

    w.begin_object("params");
    w.kv("dx", static_cast<double>(P.dx));
    w.kv("dy", static_cast<double>(P.dy));
    w.kv("dz", static_cast<double>(P.dz));
    w.kv("Cap", static_cast<double>(P.Cap));
    w.kv("Rx", static_cast<double>(P.Rx));
    w.kv("Ry", static_cast<double>(P.Ry));
    w.kv("Rz", static_cast<double>(P.Rz));
    w.kv("dt", static_cast<double>(P.dt));
    w.kv("stepDivCap", static_cast<double>(P.stepDivCap));
    w.kv("ce", static_cast<double>(P.ce));
    w.kv("cn", static_cast<double>(P.cn));
    w.kv("ct", static_cast<double>(P.ct));
    w.kv("cc", static_cast<double>(P.cc));
    w.kv("amb_temp", AMB_TEMP);
    w.kv("cc_nonnegative", stable);
    w.end_object();

    stencil::write_cuda_device_json(w, "device", o.device);
    nvml.write_static_json(w, "nvml_device");

    w.begin_object("build");
    w.kv("git_commit", STENCIL_GIT_COMMIT);
    w.kv("git_dirty", STENCIL_GIT_DIRTY != 0);
    w.kv("build_type", STENCIL_BUILD_TYPE);
    w.kv("cuda_architectures", STENCIL_CUDA_ARCHITECTURES);
    w.kv("cuda_compiler", STENCIL_CUDA_COMPILER);
    w.kv("cxx_compiler", STENCIL_CXX_COMPILER);
    w.kv("cuda_flags", STENCIL_CUDA_FLAGS);
    w.kv("fmad", STENCIL_FMAD != 0);
    w.kv("kernel_num_regs", attr.numRegs);
    w.kv("kernel_local_bytes", static_cast<unsigned long long>(attr.localSizeBytes));
    w.kv("kernel_binary_version", attr.binaryVersion);
    w.kv("kernel_ptx_version", attr.ptxVersion);
    w.end_object();

    w.begin_object("timing");
    w.kv("time_total_s", HostClock::seconds(t0, t1));
    w.kv("alloc_s", HostClock::seconds(t0, t_alloc));
    w.kv("h2d_s", h2d_s);
    w.kv("kernel_region_s", kernel_region_s);
    w.kv("kernel_region_host_s", HostClock::seconds(tk0, tk1));
    if (o.per_step_events) w.kv("kernel_sum_s", kernel_sum_s);
    else w.kv_null("kernel_sum_s");
    w.kv("d2h_s", d2h_s);
    w.kv("free_s", HostClock::seconds(t_free0, t1));
    w.kv("post_d2h_host_s", HostClock::seconds(t_d2h, t_free0));
    w.kv("context_init_s", HostClock::seconds(tc0, tc1));
    w.kv("warmup_s", HostClock::seconds(tw0, tw1));
    w.kv("warmup_load_s", warmup_load_s);
    w.kv("warmup_load_launches", warmup_load_launches);
    w.kv("input_prep_s", HostClock::seconds(ti0, ti1));
    if (o.cpu_check) w.kv("cpu_reference_s", cpu_s);
    w.kv("h2d_bytes", static_cast<unsigned long long>(2 * bytes));
    w.kv("d2h_bytes", static_cast<unsigned long long>(bytes));
    w.kv("kernel_launches", steps);
    if (o.per_step_events) {
        w.begin_array("per_step_s");
        for (double d : per_step) w.value(d);
        w.end_array();
    }
    w.end_object();

    w.begin_object("memory");
    w.kv("app_device_bytes", static_cast<unsigned long long>(3 * bytes));
    w.kv("cuda_free_before_alloc_bytes", static_cast<unsigned long long>(free0));
    w.kv("cuda_free_after_alloc_bytes", static_cast<unsigned long long>(free_after_alloc));
    w.kv("cuda_total_bytes", static_cast<unsigned long long>(total0));
    w.end_object();

    w.begin_object("nvml");
    w.kv("requested", nvml_requested);
    w.kv("available", nvml.available());
    if (nvml_requested && !nvml.available()) w.kv("reason", nvml.unavailable_reason());
    if (nvml.available()) {
        // Resumo restrito à região medida [t0, t1]; amostras completas em nvml_samples.csv.
        const double a = std::chrono::duration<double>(t0 - t_proc0).count();
        const double b = std::chrono::duration<double>(t1 - t_proc0).count();
        long long mem_max = -1, proc_max = -1, reasons = 0, power_max = -1;
        int temp_max = -1, temp_min = 1 << 30, sm_min = 1 << 30, sm_max = -1, util_max = -1, procs_max = -1;
        double util_sum = 0, cost_max = 0;
        stencil::NeumaierSum cost_sum;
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
        }
        const auto& all = nvml.samples();
        w.kv("n_samples", static_cast<long long>(all.size()));
        w.kv("n_samples_in_region", in_window);
        w.kv("sample_cost_mean_s", all.empty() ? NAN : cost_sum.value() / static_cast<double>(all.size()));
        w.kv("sample_cost_max_s", cost_max);
        if (!all.empty()) w.kv("mem_used_first_sample_bytes", all.front().mem_used_bytes);
        w.kv("mem_used_peak_bytes", mem_max);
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
            w.kv("clock_event_reasons_union", reasons);
        }
    }
    w.end_object();

    w.begin_object("output");
    w.kv("final_state_file", o.save_final ? "final_state.bin" : "");
    w.kv("dtype", TypeName<T>::dtype);
    w.kv("min", st.min);
    w.kv("max", st.max);
    w.kv("mean", st.mean);
    w.kv("sum", st.sum);
    w.kv("nonfinite_count", st.nonfinite);
    w.begin_array("checkpoint_steps");
    for (int s : checkpoint_steps) w.value(static_cast<long long>(s));
    w.end_array();
    w.end_object();

    if (o.cpu_check) {
        w.begin_object("cpu_check");
        w.kv("mismatch_count", cpu_mismatch);
        w.kv("bitwise_equal", cpu_mismatch == 0);
        w.kv("max_abs_diff", cpu_max_abs);
        w.kv("max_ulp_diff", cpu_max_ulp);
        w.end_object();
    }
    w.kv("wall_process_s", HostClock::seconds(t_proc0, HostClock::now()));
    w.end_object();
    if (!w.write_file(o.output_dir + "/result.json")) fail(o, "io_error", "falha ao gravar result.json", EXIT_IO);
    return EXIT_OK;
}

}  // namespace

int main(int argc, char** argv) {
    const auto t_proc0 = HostClock::now();
    Options o;
    if (!parse_options(argc, argv, o)) {
        usage();
        return EXIT_USAGE;
    }
    return o.precision == "fp64" ? run<double>(o, t_proc0) : run<float>(o, t_proc0);
}
