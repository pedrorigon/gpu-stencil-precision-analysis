// [ADAPTAÇÃO] Modo instrumentado do projeto (ver instrumented.hpp). Laço de tempo do original (insertSource +
// propagate por passo, com as mesmas sincronizações), com uma diferença: o original copia o instantâneo para o
// host a cada dtOutput (0,01 s simulado) mesmo com WRITE_DATA=0, e aqui essa cópia só ocorre com WRITE_DATA=1
// ou --snapshot-copies (que reproduz o original). Sem ela, a região medida corresponde ao t_propagate do original
// (base do seu GSamples/s), não ao t_loop_total (DEC-019). Acrescenta janelas de tempo por eventos CUDA,
// amostragem NVML, aquecimento por tempo, estado final no tipo nativo, memória do host (DEC-027) e result.json no
// padrão do HotSpot3D adaptado (docs/stencil-artifact-schema.md). Instantâneos .rsf só com WRITE_DATA=1.
#include "instrumented.hpp"

#include <cuda_runtime.h>
#include <sys/stat.h>
#include <unistd.h>

#include <algorithm>
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <vector>

#include "device_info.hpp"
#include "fp_format_text.hpp"
#include "driver.hpp"
#include "host_memory.hpp"
#include "json_writer.hpp"
#include "minifloat.hpp"
#include "model_setup.hpp"
#include "nvml_sampler.hpp"
#include "nvml_summary.hpp"
#include "repetitions.hpp"
#include "source.hpp"
#include "timing.hpp"

#if __has_include("git_info.hpp")
  #include "git_info.hpp"
#else
  #define STENCIL_GIT_COMMIT ""
  #define STENCIL_GIT_DIRTY 0
#endif

#ifndef STENCIL_FMAD
  #define STENCIL_FMAD 1
#endif

using stencil::HostClock;
using stencil::JsonWriter;

namespace {

bool make_dir(const std::string& path) {
    std::string partial;
    for (std::size_t pos = 0; pos != std::string::npos;) {
        pos = path.find('/', pos + 1);
        partial = path.substr(0, pos);
        if (!partial.empty() && mkdir(partial.c_str(), 0775) != 0 && errno != EEXIST) return false;
    }
    return true;
}

std::vector<double> split_numbers(const std::string& s, char sep) {
    std::vector<double> v;
    std::size_t start = 0;
    while (start <= s.size()) {
        const std::size_t end = s.find(sep, start);
        const std::string tok = s.substr(start, end == std::string::npos ? std::string::npos : end - start);
        char* stop = nullptr;
        v.push_back(std::strtod(tok.c_str(), &stop));
        if (tok.empty() || *stop) return {};
        if (end == std::string::npos) break;
        start = end + 1;
    }
    return v;
}

struct Stats { double min = INFINITY, max = -INFINITY, sum = 0, max_abs = 0; long long nonfinite = 0; };

// Estatísticas do estado gravado (p no tipo nativo), decodificado em double.
Stats state_stats(const std::string& path, const std::string& dtype, std::size_t n) {
    Stats s;
    stencil::Fmt f;
    if (!stencil::parse_fmt(dtype, f)) return s;
    const int esize = stencil::fmt_info(f).bytes;
    std::vector<unsigned char> raw(n * esize);
    std::FILE* fp = std::fopen(path.c_str(), "rb");
    if (!fp || std::fread(raw.data(), esize, n, fp) != n) { if (fp) std::fclose(fp); return s; }
    std::fclose(fp);
    std::unique_ptr<stencil::MiniFloat> mf;
    if (stencil::is_minifloat(f)) mf = std::make_unique<stencil::MiniFloat>(f);
    stencil::NeumaierSum acc;
    for (std::size_t i = 0; i < n; ++i) {
        double d;
        if (f == stencil::Fmt::F64) std::memcpy(&d, &raw[i * 8], 8);
        else if (f == stencil::Fmt::F32) { float x; std::memcpy(&x, &raw[i * 4], 4); d = x; }
        else { std::uint32_t b = 0; std::memcpy(&b, &raw[i * esize], esize); d = mf->decode(b); }
        if (!std::isfinite(d)) { ++s.nonfinite; continue; }
        s.min = std::min(s.min, d);
        s.max = std::max(s.max, d);
        s.max_abs = std::max(s.max_abs, std::fabs(d));
        acc.add(d);
    }
    s.sum = acc.value();
    return s;
}

[[noreturn]] void fail(const RunOptions& o, const char* status, const std::string& msg, int code) {
    std::fprintf(stderr, "%s: %s\n", status, msg.c_str());
    JsonWriter w;
    w.begin_object();
    w.kv("schema", "fletcher_result/1");
    w.kv("run_id", o.run_id);
    w.kv("status", status);
    w.kv("message", msg);
    w.kv("exit_code", code);
    w.end_object();
    w.write_file("result.json");
    std::exit(code);
}

}  // namespace

bool parseOption(int argc, char** argv, int& i, RunOptions& o) {
    const std::string k = argv[i];
    auto val = [&](std::string& out) {
        if (i + 1 >= argc) { std::fprintf(stderr, "falta valor para %s\n", k.c_str()); return false; }
        out = argv[++i];
        return true;
    };
    auto num = [&](double& out) {
        std::string v;
        if (!val(v)) return false;
        char* end = nullptr;
        out = std::strtod(v.c_str(), &end);
        if (end == v.c_str() || *end || !std::isfinite(out)) { std::fprintf(stderr, "número inválido em %s\n", k.c_str()); return false; }
        return true;
    };
    double d = 0;
    if (k == "--output-dir") return val(o.output_dir);
    if (k == "--run-id") return val(o.run_id);
    if (k == "--mode") return val(o.mode) && (o.mode == "benchmark" || o.mode == "validate");
    if (k == "--medium") return val(o.medium) && split_numbers(o.medium, ',').size() == 5;
    if (k == "--receivers") return val(o.receivers);
    if (k == "--no-save-final") { o.save_final = false; return true; }
    if (k == "--snapshot-copies") { o.snapshot_copies = true; return true; }
    if (k == "--save-q") {o.save_q=true;return true;}
    if (k == "--diagnostics") {o.diagnostics=true;return true;}
    if(k=="--cuda-graph"){o.cuda_graph=true;return true;}
    if(k=="--rounding-seed") {
        std::string v;if(!val(v)||v.empty()||v[0]=='-')return false;
        char* end=nullptr;errno=0;o.rounding_seed=std::strtoull(v.c_str(),&end,10);return !errno&&end!=v.c_str()&&!*end;
    }
    if (k == "--state-format" || k == "--model-format" || k == "--increment-format") {
        std::string v;
        stencil::FpFormat f{};
        if (!val(v) || !stencil::parse_fp_format(v, f)) {
            std::fprintf(stderr, "formato lógico inválido em %s: use eXmY, eXmY-fn ou eXmY-finite (2 ≤ X ≤ 8, 1 ≤ Y ≤ 23)\n",
                         k.c_str());
            return false;
        }
        (k == "--state-format" ? o.state_format : k == "--model-format" ? o.model_format : o.increment_format) = v;
        return true;
    }
    if (k == "--state-rounding") {
        std::string v;
        o.state_rounding_given = true;
        return val(v) && stencil::parse_fp_rounding(v, o.state_stochastic);
    }
    if (k == "--increment-rounding") {
        std::string v;
        o.increment_rounding_given = true;
        return val(v) && stencil::parse_fp_rounding(v, o.increment_stochastic);
    }
    if (k == "--boundary-seed") {if(!num(d)||d<0||d>4294967295.0||d!=std::floor(d))return false;o.boundary_seed=static_cast<unsigned>(d);return true;}
    if (k == "--device") { if (!num(d)) return false; o.device = static_cast<int>(d); return true; }
    if (k == "--nvml-interval-ms") return num(o.nvml_interval_ms) && o.nvml_interval_ms >= 0;
    if (k == "--warmup-ms") return num(o.warmup_ms) && o.warmup_ms >= 0;
    if (k == "--state-every") { if (!num(d) || d < 1 || d>2147483647 || d!=std::floor(d)) return false; o.state_every = static_cast<int>(d); return true; }
    if (k == "--state-stride") { if (!num(d) || d < 1 || d>2147483647 || d!=std::floor(d)) return false; o.state_stride = static_cast<int>(d); return true; }
    if (k == "--min-region-s") return num(o.min_region_s) && o.min_region_s >= 0;
    if (k == "--post-sample-every") { if (!num(d) || d < 1 || d>2147483647 || d!=std::floor(d)) return false; o.post_sample_every = static_cast<int>(d); return true; }
    if (k == "--max-repetitions") { if (!num(d) || d < 1 || d>2147483647 || d!=std::floor(d)) return false; o.max_repetitions = static_cast<int>(d); return true; }
    std::fprintf(stderr, "opção desconhecida ou inválida: %s\n", k.c_str());
    return false;
}

void enterOutputDir(const RunOptions& o) {
    if (!make_dir(o.output_dir) || chdir(o.output_dir.c_str()) != 0) {
        std::fprintf(stderr, "io_error: não foi possível usar %s\n", o.output_dir.c_str());
        std::exit(4);
    }
}

void runInstrumented(const RunOptions& o, std::chrono::steady_clock::time_point t_proc0,
                     int st, int iSource, float dtOutput,
                     int nx, int ny, int nz, int sx, int sy, int sz,
                     float dx, float dy, float dz, float dt, float tmax,
                     int bord, int absorb, SlicePtr sPtr,
                     int argc, char** argv, int block_x, int block_y, int write_data) {
    const bool validate = o.mode == "validate";
    Medium medium;  // padrão: o meio do original
    if (!o.medium.empty()) {
        const auto m = split_numbers(o.medium, ',');
        medium.vpz = static_cast<float>(m[0]);
        medium.epsilon = static_cast<float>(m[1]);
        medium.delta = static_cast<float>(m[2]);
        medium.theta = static_cast<float>(m[3]);
        medium.phi = static_cast<float>(m[4]);
    }
    std::vector<long long> receivers;
    std::vector<std::string> receiver_names;
    if (!o.receivers.empty()) {
        if (!validate) fail(o, "usage_error", "--receivers exige --mode validate", 2);
        std::size_t start = 0;
        while (start < o.receivers.size()) {
            const std::size_t end = o.receivers.find(';', start);
            const auto xyz = split_numbers(o.receivers.substr(start, end == std::string::npos ? std::string::npos : end - start), ',');
            if (xyz.size() != 3 || xyz[0] < 0 || xyz[0] >= sx || xyz[1] < 0 || xyz[1] >= sy || xyz[2] < 0 || xyz[2] >= sz)
                fail(o, "usage_error", "receptor inválido em --receivers", 2);
            receivers.push_back((static_cast<long long>(xyz[2]) * sy + static_cast<long long>(xyz[1])) * sx +
                                static_cast<long long>(xyz[0]));
            receiver_names.push_back("p_" + std::to_string(static_cast<int>(xyz[0])) + "_" +
                                     std::to_string(static_cast<int>(xyz[1])) + "_" + std::to_string(static_cast<int>(xyz[2])));
            if (end == std::string::npos) break;
            start = end + 1;
        }
    }

    if (o.state_every > 0 && !validate) fail(o, "usage_error", "--state-every exige --mode validate", 2);
    if (o.post_sample_every > 0 && validate) fail(o, "usage_error", "--post-sample-every exige --mode benchmark (no validate, --state-every)", 2);
    if(o.diagnostics&&!validate)fail(o,"usage_error","--diagnostics exige --mode validate",2);
    if(o.cuda_graph&&(!receivers.empty()||o.state_every>0||write_data||o.snapshot_copies))fail(o,"usage_error","--cuda-graph exige execução sem receptores ou instantâneos dentro do laço",2);
    if(o.min_region_s>0&&(validate||!receivers.empty()||write_data||o.snapshot_copies))fail(o,"usage_error","--min-region-s exige --mode benchmark, sem receptores nem instantâneos",2);
    const int sample_every = validate ? o.state_every : o.post_sample_every;
    if (sample_every > 0 && !make_dir("states")) fail(o, "io_error", "falha ao criar states/", 4);
    if (sample_every>0 && o.save_q && !make_dir("states_q")) fail(o,"io_error","falha ao criar states_q/",4);
    FieldSampleSpec sample;
    sample.first = bord + absorb;
    sample.nx = nx; sample.ny = ny; sample.nz = nz;
    sample.px = iSource % sx;
    sample.py = (iSource / sx) % sy;
    sample.pz = iSource / (sx * sy);
    sample.stride = o.state_stride;
    std::vector<int> state_steps;

    // Contexto CUDA (fora das janelas medidas).
    const auto tc0 = HostClock::now();
    if (cudaSetDevice(o.device) != cudaSuccess || cudaFree(nullptr) != cudaSuccess)
        fail(o, "cuda_error", "não foi possível iniciar o dispositivo", 3);
    const auto tc1 = HostClock::now();
    stencil::NvmlSampler nvml(t_proc0);
    const bool nvml_requested = o.nvml_interval_ms > 0;
    if (nvml_requested) nvml.init(o.device);

    std::unique_ptr<Driver> driver = createDriver(argc, argv);
    driver->setMedium(&medium);
    driver->setRoundingSeed(o.rounding_seed);
    LogicalFormats logical;
    logical.state = !o.state_format.empty();
    logical.model = !o.model_format.empty();
    logical.increment = !o.increment_format.empty();
    if (logical.state) stencil::parse_fp_format(o.state_format, logical.state_format);
    if (logical.model) stencil::parse_fp_format(o.model_format, logical.model_format);
    if (logical.increment) stencil::parse_fp_format(o.increment_format, logical.increment_format);
    logical.state_format.stochastic = o.state_stochastic;
    logical.increment_format.stochastic = o.increment_stochastic;
    if ((o.state_rounding_given && !logical.state) || (o.increment_rounding_given && !logical.increment) ||
        !driver->setLogicalFormats(logical)) {
        std::fprintf(stderr, "invalid_argument: --state-format, --state-rounding e --model-format exigem uma política "
                             "com formatos lógicos (exmy, exmynd, exmyi), --increment-format e --increment-rounding, "
                             "a política exmyi, e cada --*-rounding exige o --*-format correspondente\n");
        std::exit(2);
    }
    driver->enableNumericalDiagnostics(o.diagnostics);
    driver->setStepSynchronization(!o.cuda_graph&&(validate || !receivers.empty() || write_data || o.snapshot_copies));
    driver->enableCudaGraph(o.cuda_graph);
    std::srand(o.boundary_seed);
    std::size_t free0 = 0, total0 = 0, free1 = 0, total1 = 0;
    cudaMemGetInfo(&free0, &total0);
    driver->initialize(sx, sy, sz, dx, dy, dz, dt, nx, ny, nz, bord, absorb, block_x, block_y);
    cudaMemGetInfo(&free1, &total1);
    double warmup_s = 0;
    long long warmup_launches = 0;
    driver->warmup(o.warmup_ms, warmup_s, warmup_launches);

    std::vector<double> rec_values;  // passo-major: [passo][receptor]
    if (nvml.available()) nvml.start(o.nvml_interval_ms * 1e-3);

    // ---------------- região medida: laço de tempo do original ----------------
    float tSim = 0.0;
    int nOut = 1;
    float tOut = nOut * dtOutput;
    double t_propagate = 0.0;  // como no original: tempo de host de propagate() (lançamento + sincronização)
    double t_snapshot = 0.0;   // tempo de host das cópias do instantâneo (extração + D2H síncrona)
    long long snapshots = 0;
    if (nvml.available() && !o.cuda_graph) nvml.mark_region_begin();  // com grafo, depois da captura
    auto tk0 = HostClock::now();
    const auto graph_t0=tk0;double graph_setup_s=0;
    if(o.cuda_graph)driver->beginCapture();else driver->beginRegion();
    for (int it = 1; it <= st; it++) {
        const float src_value = Source(dt, it - 1);
        driver->insertSource(iSource, src_value);
        const auto tp0 = HostClock::now();
        driver->propagate();
        t_propagate += HostClock::seconds(tp0, HostClock::now());
        tSim = it * dt;
        for (long long idx : receivers) rec_values.push_back(driver->readPoint(idx));
        if (o.state_every > 0 && (it % o.state_every == 0 || it==st)) {
            char name[64];
            std::snprintf(name, sizeof name, "states/step_%08d.bin", it);
            driver->saveFieldSample(name, sample);
            if(o.save_q) {
                FieldSampleSpec qs=sample;qs.component=1;
                std::snprintf(name,sizeof name,"states_q/step_%08d.bin",it);
                driver->saveFieldSample(name,qs);
            }
            state_steps.push_back(it);
        }
        if (tSim >= tOut) {  // instantâneo a cada dtOutput, como no original (cópia: ver o cabeçalho)
            if (write_data || o.snapshot_copies) {
                const auto ts0 = HostClock::now();
                driver->updateHost();
                t_snapshot += HostClock::seconds(ts0, HostClock::now());
                ++snapshots;
                if (write_data) DumpSliceFile_Nofor(sx, sy, sz, driver->getData(), sPtr);
            }
            tOut = (++nOut) * dtOutput;
        }
    }
    if(o.cuda_graph){driver->endCapture();graph_setup_s=HostClock::seconds(graph_t0,HostClock::now());if(nvml.available())nvml.mark_region_begin();tk0=HostClock::now();driver->beginRegion();driver->launchCaptured();t_propagate=NAN;}
    const double kernel_region_s = driver->endRegion();
    const auto tk1 = HostClock::now();

    // [DEC-041] Repetições extras: o mesmo estado inicial (resetState, fora dos eventos) e os mesmos passos.
    stencil::Repetitions reps;
    reps.min_region_s = o.min_region_s;
    reps.max_repetitions = o.max_repetitions;
    reps.add_kernel_time(kernel_region_s);
    while (reps.want_more(st)) {
        const auto tr0 = HostClock::now();
        driver->resetState();
        reps.restore_s += HostClock::seconds(tr0, HostClock::now());
        driver->beginRegion();
        if (o.cuda_graph) driver->launchCaptured();
        else for (int it = 1; it <= st; it++) {
            driver->insertSource(iSource, Source(dt, it - 1));
            driver->propagate();
        }
        reps.add_kernel_time(driver->endRegion());
    }
    const auto tk_end = HostClock::now();
    reps.extra_host_s = HostClock::seconds(tk1, tk_end);
    if (nvml.available()) nvml.mark_region_end();
    nvml.stop();  // antes das cópias e da simulação das amostras: a janela do contador termina com a região
    // ---------------- fim da região medida ----------------

    const DriverInfo info = driver->info();
    double d2h_s = driver->saveFinalState(o.save_final ? "final_state.bin" : "");
    if(o.save_final && o.save_q)d2h_s+=driver->saveFinalState("final_state_q.bin",1);
    const auto diagnostic_stats=driver->numericalDiagnostics();
    const std::string driver_checksum = driver->finalChecksum();
    // [DEC-041] Linhas de acurácia: simulação extra, sem medição, do mesmo estado inicial e com os mesmos passos, com
    // amostras do campo a cada K passos (as da referência FP64 vêm do modo validate, com o mesmo K e o mesmo stride).
    std::string post_checksum;
    if (o.post_sample_every > 0) {
        driver->resetState();
        for (int it = 1; it <= st; it++) {
            driver->insertSource(iSource, Source(dt, it - 1));
            driver->propagate();
            if (it % o.post_sample_every == 0 || it == st) {
                char name[64];
                std::snprintf(name, sizeof name, "states/step_%08d.bin", it);
                driver->saveFieldSample(name, sample);
                if (o.save_q) {
                    FieldSampleSpec qs = sample;
                    qs.component = 1;
                    std::snprintf(name, sizeof name, "states_q/step_%08d.bin", it);
                    driver->saveFieldSample(name, qs);
                }
                state_steps.push_back(it);
            }
        }
        driver->saveFinalState("", 0);  // só a cópia e o checksum
        post_checksum = driver->finalChecksum();
    }
    driver->finalize();
    const DriverTimes tm = driver->times();
    const std::size_t n = static_cast<std::size_t>(sx) * sy * sz;
    const long long updated = static_cast<long long>(sx - 2 * bord) * (sy - 2 * bord) * (sz - 2 * bord);

    if (o.save_final) for(int component=0;component<(o.save_q?2:1);++component) {
        JsonWriter d;
        d.begin_object();
        d.kv("schema", "stencil_state/1");
        d.kv("field",component?"q":"p");
        d.kv("dtype", info.field_dtype);
        d.kv("numerical_contract_version",stencil::kNumericContractVersion);
        d.kv("endianness", "little");
        d.kv("layout", "C-order [z][y][x] da malha completa (sx, sy, sz), x mais rápido");
        d.kv("nx", sx);
        d.kv("ny", sy);
        d.kv("nz", sz);
        // Células de cada face fora do domínio físico (halo e camada absorvente): o critério de aceitação do
        // Fletcher é avaliado sem elas (stencil_compare --interior-border, DEC-046).
        d.kv("interior_border", bord + absorb);
        d.kv("step", st);
        d.kv("run_id", o.run_id);
        d.end_object();
        if (!d.write_file(component?"final_state_q.json":"final_state.json")) fail(o, "io_error", "falha ao gravar final_state.json", 4);
    }
    if (sample_every > 0) for(int component=0;component<(o.save_q?2:1);++component) {
        JsonWriter d;
        d.begin_object();
        d.kv("schema", "fletcher_field_samples/1");
        d.kv("dtype", info.field_dtype);
        d.kv("field", component?"q":"p");
        d.kv("numerical_contract_version",stencil::kNumericContractVersion);
        d.kv("endianness", "little");
        d.kv("layout", "xy[ny][nx], xz[nz][nx], yz[nz][ny], volume[mz][my][mx], nesta ordem, no interior da malha");
        d.kv("nx", nx);
        d.kv("ny", ny);
        d.kv("nz", nz);
        d.kv("stride", o.state_stride);
        d.kv("mx", (nx + o.state_stride - 1) / o.state_stride);
        d.kv("my", (ny + o.state_stride - 1) / o.state_stride);
        d.kv("mz", (nz + o.state_stride - 1) / o.state_stride);
        d.kv("source_x", sample.px - sample.first);
        d.kv("source_y", sample.py - sample.first);
        d.kv("source_z", sample.pz - sample.first);
        d.kv("dx", static_cast<double>(dx));
        d.kv("dy", static_cast<double>(dy));
        d.kv("dz", static_cast<double>(dz));
        d.kv("dt", static_cast<double>(dt));
        d.kv("every", sample_every);
        d.kv("sampled_in", validate ? "validate_loop" : "post_region_untimed_simulation");
        d.begin_array("steps");
        for (const int s : state_steps) d.value(static_cast<long long>(s));
        d.end_array();
        d.end_object();
        if (!d.write_file(component?"states_q/manifest.json":"states/manifest.json")) fail(o, "io_error", "falha ao gravar manifest.json", 4);
    }
    const Stats stat = o.save_final ? state_stats("final_state.bin", info.field_dtype, n) : Stats{};
    if (!receivers.empty()) {
        std::FILE* f = std::fopen("receivers.csv", "w");
        if (!f) fail(o, "io_error", "falha ao gravar receivers.csv", 4);
        std::fprintf(f, "step,t_s");
        for (const auto& r : receiver_names) std::fprintf(f, ",%s", r.c_str());
        std::fprintf(f, "\n");
        for (int it = 1; it <= st; ++it) {
            std::fprintf(f, "%d,%.9g", it, it * static_cast<double>(dt));
            for (std::size_t k = 0; k < receivers.size(); ++k)
                std::fprintf(f, ",%.17g", rec_values[(it - 1) * receivers.size() + k]);
            std::fprintf(f, "\n");
        }
        std::fclose(f);
    }
    if (nvml.available() && !nvml.write_samples_csv("nvml_samples.csv")) fail(o, "io_error", "falha ao gravar nvml_samples.csv", 4);

    JsonWriter w;
    w.begin_object();
    w.kv("schema", "fletcher_result/1");
    w.kv("run_id", o.run_id);
    w.kv("status", "ok");
    w.kv("exit_code", 0);
    w.kv("application", "fletcher");
    if(o.diagnostics)stencil::write_diagnostics(w,diagnostic_stats,true,nullptr,info.incremental);
    w.kv("variant", "fletcher-default-adapted");
    w.begin_array("argv");
    for (int i = 0; i < argc; ++i) w.value(std::string(argv[i]));
    w.end_array();

    w.begin_object("config");
    w.kv("mode", o.mode);
    w.kv("timing_comparable", !validate && !write_data && receivers.empty());
    w.kv("precision", info.precision);
    w.kv("precision_storage", info.field);
    w.kv("precision_tile", info.tile);
    w.kv("precision_compute", info.compute);
    w.kv("precision_accumulation", info.contract.accumulation);
    w.kv("precision_model", info.model);
    if (logical.state || logical.model || logical.increment) {
        // [A1, C2] Formatos lógicos; os bits físicos continuam os do FP32 (storage_bits_per_value).
        w.begin_object("logical_formats");
        if (logical.state) {
            w.kv("state", stencil::fp_format_name(logical.state_format));
            w.kv("state_bits", 1 + logical.state_format.e + logical.state_format.m);
            w.kv("state_rounding", logical.state_format.stochastic ? "stochastic" : "nearest");
        } else {
            w.kv_null("state");
        }
        if (logical.model) {
            w.kv("model", stencil::fp_format_name(logical.model_format));
            w.kv("model_bits", 1 + logical.model_format.e + logical.model_format.m);
            w.kv("model_rounding", "nearest");
        } else {
            w.kv_null("model");
        }
        if (info.incremental) {  // [C1] incremento de meio passo da política exmyi
            if (logical.increment) {
                w.kv("increment", stencil::fp_format_name(logical.increment_format));
                w.kv("increment_bits", 1 + logical.increment_format.e + logical.increment_format.m);
                w.kv("increment_rounding", logical.increment_format.stochastic ? "stochastic" : "nearest");
            } else {
                w.kv_null("increment");
            }
        }
        w.end_object();
    }
    stencil::write_numeric_contract(w,info.contract);
    w.kv("rounding_seed",static_cast<unsigned long long>(o.rounding_seed));
    w.kv("boundary_seed",static_cast<unsigned long long>(o.boundary_seed));
    w.kv("fp64_kind", info.compute == "fp64" ? "native" : info.compute=="dw32"?"emulated":info.contract.accumulation.find("fp64")!=std::string::npos?"hybrid_native_reconstruction":"n/a");
    w.kv("nx", nx);
    w.kv("ny", ny);
    w.kv("nz", nz);
    w.kv("absorb", absorb);
    w.kv("bord", bord);
    w.kv("sx", sx);
    w.kv("sy", sy);
    w.kv("sz", sz);
    w.kv("steps", st);
    w.kv("cells", static_cast<unsigned long long>(n));
    w.kv("updated_points_per_step", updated);
    // Amostra harmonizada (DEC-025): ponto atualizado pelo kernel de passo de tempo, por passo.
    w.kv("cell_updates", static_cast<unsigned long long>(updated) * static_cast<unsigned long long>(st));
    w.kv("dx", static_cast<double>(dx));
    w.kv("dy", static_cast<double>(dy));
    w.kv("dz", static_cast<double>(dz));
    w.kv("dt", static_cast<double>(dt));
    w.kv("tmax", static_cast<double>(tmax));
    w.kv("source_index", iSource);
    w.begin_object("medium");
    w.kv("vpz", static_cast<double>(medium.vpz));
    w.kv("epsilon", static_cast<double>(medium.epsilon));
    w.kv("delta", static_cast<double>(medium.delta));
    w.kv("theta", static_cast<double>(medium.theta));
    w.kv("phi", static_cast<double>(medium.phi));
    w.end_object();
    w.begin_array("block");
    w.value(static_cast<long long>(info.launch_block[0]));
    w.value(static_cast<long long>(info.launch_block[1]));
    w.value(static_cast<long long>(info.launch_block[2]));
    w.end_array();
    w.begin_array("grid");for(int v:info.launch_grid)w.value(static_cast<long long>(v));w.end_array();
    w.begin_array("requested_block");w.value(static_cast<long long>(block_x));w.value(static_cast<long long>(block_y));
    w.end_array();
    w.kv("write_data", write_data != 0);
    w.kv("snapshot_copies", o.snapshot_copies);
    w.kv("state_every", o.state_every);
    w.kv("state_stride", o.state_stride);
    w.kv("cuda_graph",o.cuda_graph);
    w.kv("warmup_ms", o.warmup_ms);
    w.kv("nvml_interval_ms", o.nvml_interval_ms);
    w.kv("min_region_s", o.min_region_s);
    w.kv("max_repetitions", o.max_repetitions);
    w.end_object();

    stencil::write_cuda_device_json(w, "device", o.device);
    nvml.write_static_json(w, "nvml_device");

    w.begin_object("build");
    w.kv("git_commit", STENCIL_GIT_COMMIT);
    w.kv("git_dirty", STENCIL_GIT_DIRTY != 0);
    w.kv("cuda_compiler", info.cuda_compiler);
    w.kv("fmad", STENCIL_FMAD != 0);  // padrão do nvcc (--fmad=true), como no original; o dw32 compila sem contração
    w.kv("kernel_num_regs", info.kernel_num_regs);
    w.kv("kernel_local_bytes", info.kernel_local_bytes);
    w.end_object();

    w.begin_object("timing");
    w.kv("graph_setup_s",graph_setup_s);
    // Soma das janelas medidas (o aquecimento precisa do modelo já alocado, por isso não há um intervalo único).
    w.kv("time_total_s", tm.alloc_s + tm.h2d_s + graph_setup_s + HostClock::seconds(tk0, tk1) + d2h_s + tm.free_s);
    w.kv("time_total_excluding_graph_setup_s",tm.alloc_s+tm.h2d_s+HostClock::seconds(tk0,tk1)+d2h_s+tm.free_s);
    w.kv("model_build_s", tm.model_build_s);
    w.kv("alloc_s", tm.alloc_s);
    w.kv("h2d_s", tm.h2d_s);
    w.kv("kernel_region_s", kernel_region_s);
    w.kv("kernel_region_host_s", HostClock::seconds(tk0, tk1));
    w.kv_null("kernel_sum_s");
    w.kv("d2h_s", d2h_s);
    w.kv("free_s", tm.free_s);
    w.kv("context_init_s", HostClock::seconds(tc0, tc1));
    w.kv("warmup_load_s", warmup_s);
    w.kv("warmup_load_launches", warmup_launches);
    w.kv("propagate_host_sum_s", t_propagate);
    // Primeira repetição em kernel_region_s e time_total_s; a região inteira, com as repetições, em region_wall_s.
    w.kv("region_wall_s", HostClock::seconds(tk0, tk_end));
    reps.write_json(w);
    w.kv("h2d_bytes", tm.h2d_bytes);
    w.kv("d2h_bytes", (static_cast<double>(n) * 2.0 * info.field_value_bytes+info.scale_metadata_bytes/2)*(o.save_q&&o.save_final?2:1));
    w.kv("kernel_launches", 2LL * st + snapshots);
    w.kv("host_gpu_work_launches",o.cuda_graph?1LL:2LL*st+snapshots);
    // Cópias do instantâneo para o host dentro da região (WRITE_DATA=1 ou --snapshot-copies): extração de p num
    // buffer float na GPU + D2H síncrona para memória fixada, n × 4 bytes cada.
    w.kv("snapshot_count", snapshots);
    w.kv("snapshot_d2h_s", t_snapshot);
    w.kv("snapshot_d2h_bytes", static_cast<double>(snapshots) * static_cast<double>(n) * 4.0);
    w.end_object();

    w.begin_object("memory");
    w.kv("app_device_bytes", info.device_bytes);
    w.kv("scale_metadata_bytes",info.scale_metadata_bytes);
    w.kv("min_bytes_per_update", info.min_bytes_per_update);
    w.kv("host_model_bytes", info.host_model_bytes);
    w.kv("host_pinned_bytes", info.host_pinned_bytes);
    w.kv("host_rss_peak_bytes", stencil::host_rss().peak_bytes);
    w.kv("cuda_free_before_alloc_bytes", static_cast<unsigned long long>(free0));
    w.kv("cuda_free_after_alloc_bytes", static_cast<unsigned long long>(free1));
    w.kv("cuda_total_bytes", static_cast<unsigned long long>(total0));
    w.end_object();

    stencil::write_nvml_summary(w, nvml, nvml_requested, std::chrono::duration<double>(tk0 - t_proc0).count(),
                                std::chrono::duration<double>(tk_end - t_proc0).count());

    stencil::write_host_usage(w);

    w.begin_object("output");
    w.kv("final_state_file", o.save_final ? "final_state.bin" : "");
    // [DEC-041] Bits de p e q (e das escalas por bloco) no fim da última repetição.
    w.kv("final_checksum", driver_checksum);
    w.kv("checksum_algorithm", stencil::kChecksumAlgorithm);
    w.kv("post_sample_every", o.post_sample_every);
    if (o.post_sample_every > 0) {
        w.kv("post_final_checksum", post_checksum);
        w.kv("post_checksum_equal", !post_checksum.empty() && post_checksum == driver_checksum);
    }
    w.kv("dtype", info.field_dtype);
    w.kv("field", "p");
    w.kv("min", stat.min);
    w.kv("max", stat.max);
    w.kv("max_abs", stat.max_abs);
    w.kv("sum", stat.sum);
    w.kv("mean", o.save_final && n > static_cast<std::size_t>(stat.nonfinite)
                     ? stat.sum / static_cast<double>(n - static_cast<std::size_t>(stat.nonfinite)) : NAN);
    w.kv("nonfinite_count", stat.nonfinite);
    w.kv("receivers_file", receivers.empty() ? "" : "receivers.csv");
    if(o.save_q && o.save_final) {
        const Stats q=state_stats("final_state_q.bin",info.field_dtype,n);
        w.begin_object("q");w.kv("field","q");w.kv("dtype",info.field_dtype);w.kv("final_state_file","final_state_q.bin");
        w.kv("min",q.min);w.kv("max",q.max);w.kv("max_abs",q.max_abs);w.kv("nonfinite_count",q.nonfinite);w.end_object();
    }
    w.end_object();
    w.kv("wall_process_s", HostClock::seconds(t_proc0, HostClock::now()));
    w.end_object();
    if (!w.write_file("result.json")) fail(o, "io_error", "falha ao gravar result.json", 4);
}
