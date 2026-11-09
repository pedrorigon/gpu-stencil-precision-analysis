// hotspot3d: HotSpot3D (Rodinia 3.1, opt1) com estratégias de precisão (armazenamento, cálculo e
// acumulação independentes; DEC-004) e instrumentação.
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
//   h2d_s, d2h_s         cudaEvent em torno das cópias (memória de host fixada por padrão; paginável, como
//                        no original, com --host-memory pageable; DEC-023).
//   kernel_region_s      cudaEvent em torno do laço de `steps` lançamentos (tempo decorrido na GPU).
//   kernel_region_host_s host, do primeiro lançamento até a sincronização após o último (comparável ao
//                        "Time" impresso pelo original, que usa gettimeofday).
//   kernel_sum_s         soma das durações por passo (apenas com --per-step-events; acrescenta eventos).
//   warmup_load_s        aquecimento por tempo (--warmup-ms), fora de time_total_s; warmup_load_launches.
//   wall_process_s       do início de main() até a escrita de result.json.
//
// Memória (DEC-027): no dispositivo, os 3 arrays (app_device_bytes) e cudaMemGetInfo antes e depois da alocação;
// no host, os buffers das cópias (host_buffer_bytes; fixados: host_pinned_bytes) e o pico residente do processo
// (host_rss_peak_bytes). min_bytes_per_update: tráfego mínimo de memória global por célula e passo (T lido, P
// lido, T escrito, cada um uma vez), base da banda efetiva calculada na análise.
#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <type_traits>
#include <sys/stat.h>
#include <unistd.h>
#include <utility>
#include <vector>

#include "build_info.hpp"
#include "cuda_check.hpp"
#include "device_info.hpp"
#include "float_compare.hpp"
#include "git_info.hpp"
#include "host_memory.hpp"
#include "host_parallel.hpp"
#include "hotspot3d_cpu.hpp"
#include "hotspot3d_kernel.cuh"
#include "hotspot3d_model.hpp"
#include "hotspot3d_precision.cuh"
#include "json_writer.hpp"
#include "nvml_sampler.hpp"
#include "nvml_summary.hpp"
#include "timing.hpp"

namespace {

using hotspot3d::Fmt;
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
    std::string host_memory = "pinned";
    double dt_scale = 1.0;
    double storage_headroom = 0.25;
    double nvml_interval_ms = 20.0;
    bool per_step_events = false;
    bool cpu_check = false;
    bool allow_unstable = false;
    std::string run_id;
    std::string rodinia_text_out;
    std::vector<std::string> argv;
};

// Estratégias de precisão (DEC-004): formato de armazenamento S, de cálculo C e de acumulação A. FP8 é só
// armazenamento (com escala); as GPUs Ada e Hopper não têm FP4 (DEC-005). As estendidas (DEC-028) têm o armazenamento
// dado por um codec, cálculo em FP32 na forma de incremento e arredondamento ao mais próximo ("d") ou estocástico ("dsr").
struct Strategy {
    const char* id;
    Fmt s, c, a;
    const char* description;
    const char* storage = nullptr;       // estendidas: nome do armazenamento
    const char* rounding = "nearest";    // nearest ou stochastic
    const char* form = "absolute";       // absolute ou delta
};
constexpr Strategy STRATEGIES[] = {
    {"fp64", Fmt::F64, Fmt::F64, Fmt::F64, "FP64 nativo em armazenamento, cálculo e acumulação (referência)"},
    {"fp32", Fmt::F32, Fmt::F32, Fmt::F32, "FP32 em armazenamento, cálculo e acumulação (como o original)"},
    {"fp16s", Fmt::F16, Fmt::F32, Fmt::F32, "armazenamento FP16; cálculo e acumulação FP32"},
    {"bf16s", Fmt::BF16, Fmt::F32, Fmt::F32, "armazenamento BF16; cálculo e acumulação FP32"},
    {"fp16", Fmt::F16, Fmt::F16, Fmt::F16, "FP16 em armazenamento, cálculo e acumulação"},
    {"fp16a32", Fmt::F16, Fmt::F16, Fmt::F32, "armazenamento e cálculo FP16; acumulação FP32"},
    {"bf16", Fmt::BF16, Fmt::BF16, Fmt::BF16, "BF16 em armazenamento, cálculo e acumulação"},
    {"bf16a32", Fmt::BF16, Fmt::BF16, Fmt::F32, "armazenamento e cálculo BF16; acumulação FP32"},
    {"fp8e4m3s", Fmt::E4M3, Fmt::F32, Fmt::F32, "armazenamento FP8 E4M3 com escala; cálculo e acumulação FP32"},
    {"fp8e5m2s", Fmt::E5M2, Fmt::F32, Fmt::F32, "armazenamento FP8 E5M2 com escala; cálculo e acumulação FP32"},
#define HS3D_EXT(ID, NAME, ROUND) {ID, Fmt::F32, Fmt::F32, Fmt::F32, NAME " na forma de incremento (DEC-028)", NAME, ROUND, "delta"}
    HS3D_EXT("fp32d", "fp32", "nearest"), HS3D_EXT("fp32dsr", "fp32", "stochastic"),
    HS3D_EXT("fp16d", "fp16", "nearest"), HS3D_EXT("fp16dsr", "fp16", "stochastic"),
    HS3D_EXT("bf16d", "bf16", "nearest"), HS3D_EXT("bf16dsr", "bf16", "stochastic"),
    HS3D_EXT("fp8e4m3d", "fp8-e4m3", "nearest"), HS3D_EXT("fp8e4m3dsr", "fp8-e4m3", "stochastic"),
    HS3D_EXT("fp8e5m2d", "fp8-e5m2", "nearest"), HS3D_EXT("fp8e5m2dsr", "fp8-e5m2", "stochastic"),
    HS3D_EXT("fp7e3m3d", "fp7-e3m3", "nearest"), HS3D_EXT("fp7e3m3dsr", "fp7-e3m3", "stochastic"),
    HS3D_EXT("fp6e2m3d", "fp6-e2m3", "nearest"), HS3D_EXT("fp6e2m3dsr", "fp6-e2m3", "stochastic"),
    HS3D_EXT("fp6e3m2d", "fp6-e3m2", "nearest"), HS3D_EXT("fp6e3m2dsr", "fp6-e3m2", "stochastic"),
    HS3D_EXT("fp5e2m2d", "fp5-e2m2", "nearest"), HS3D_EXT("fp5e2m2dsr", "fp5-e2m2", "stochastic"),
    HS3D_EXT("fp5e3m1d", "fp5-e3m1", "nearest"), HS3D_EXT("fp5e3m1dsr", "fp5-e3m1", "stochastic"),
    HS3D_EXT("fp4e2m1d", "fp4-e2m1", "nearest"), HS3D_EXT("fp4e2m1dsr", "fp4-e2m1", "stochastic"),
    HS3D_EXT("q32d", "q32", "nearest"),
    HS3D_EXT("q16d", "q16", "nearest"), HS3D_EXT("q16dsr", "q16", "stochastic"),
    HS3D_EXT("q12dsr", "q12", "stochastic"),
    HS3D_EXT("q8d", "q8", "nearest"), HS3D_EXT("q8dsr", "q8", "stochastic"),
    HS3D_EXT("q6dsr", "q6", "stochastic"), HS3D_EXT("q5dsr", "q5", "stochastic"), HS3D_EXT("q4dsr", "q4", "stochastic"),
#undef HS3D_EXT
    {"oz64", Fmt::F32, Fmt::F32, Fmt::F32, "FP64 emulado: esquema de Ozaki com fatias em FP32, sem instrução FP64 (DEC-028)",
     "fp64", "nearest", "absolute"},
};

const Strategy* find_strategy(const std::string& id) {
    for (const auto& s : STRATEGIES)
        if (id == s.id) return &s;
    return nullptr;
}

void usage() {
    std::fprintf(stderr,
        "uso: hotspot3d --precision ESTRATÉGIA --nx N --ny N --nz N --steps S --output-dir DIR [opções]\n"
        "  ESTRATÉGIA: fp64 fp32 fp16s bf16s fp16 fp16a32 bf16 bf16a32 fp8e4m3s fp8e5m2s; estendidas (DEC-028): fp32d[sr]\n"
        "              fp16d[sr] bf16d[sr] fp8e4m3d[sr] fp8e5m2d[sr] fp7e3m3d[sr] fp6e2m3d[sr] fp6e3m2d[sr] fp5e2m2d[sr]\n"
        "              fp5e3m1d[sr] fp4e2m1d[sr] q32d q16d[sr] q12dsr q8d[sr] q6dsr q5dsr q4dsr oz64\n"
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
        "  --host-memory pinned|pageable       memória de host das cópias (padrão pinned; DEC-023)\n"
        "  --storage-headroom H                FP8: maior desvio inicial ocupa H do maior finito (padrão 0,25)\n"
        "  --dt-scale K                        multiplica o passo de tempo (estimativa do erro de discretização; DEC-024)\n"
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
        else if (k == "--host-memory") ok = val(o.host_memory);
        else if (k == "--storage-headroom") ok = as_double(o.storage_headroom);
        else if (k == "--dt-scale") ok = as_double(o.dt_scale);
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
    if (!find_strategy(o.precision)) err = "--precision: estratégia desconhecida (ver --help)";
    else if (o.host_memory != "pinned" && o.host_memory != "pageable") err = "--host-memory deve ser pinned ou pageable";
    else if (!(o.storage_headroom > 0 && o.storage_headroom <= 1)) err = "--storage-headroom deve estar em (0, 1]";
    else if (!(o.dt_scale > 0 && o.dt_scale <= 1)) err = "--dt-scale deve estar em (0, 1] (passo menor que o do modelo)";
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
    else if ((o.precision == "fp32" || o.precision == "fp64") && static_cast<long long>(o.nx) * o.ny * o.nz >= (1ll << 31))
        err = "nx*ny*nz deve ser < 2^31 em fp32 e fp64 (índices int do kernel original)";
    else if (static_cast<long long>(o.nx) * o.ny * o.nz >= (1ll << 40)) err = "nx*ny*nz deve ser < 2^40";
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

bool write_bytes(const std::string& path, const void* data, std::size_t bytes) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (!f) return false;
    const bool ok = std::fwrite(data, 1, bytes, f) == bytes;
    return (std::fclose(f) == 0) && ok;
}

// Array de estado no formato de armazenamento + descritor (stencil_state/1). Em FP8 o descritor traz a escala
// e o deslocamento: valor = armazenado / scale + offset.
template <Fmt S>
bool write_state(const std::string& base, const hotspot3d::HostBits<S>* v, std::size_t n,
                 const stencil::ScaleCodec& cod, const Options& o, int step) {
    if (!write_bytes(base + ".bin", v, n * sizeof(hotspot3d::HostBits<S>))) return false;
    JsonWriter w;
    w.begin_object();
    w.kv("schema", "stencil_state/1");
    w.kv("dtype", stencil::fmt_info(S).id);
    if (hotspot3d::is_scaled(S)) {
        w.kv("scale", static_cast<double>(cod.scale));
        w.kv("offset", static_cast<double>(cod.offset));
        w.kv("encoding", "valor = armazenado / scale + offset");
    }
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

// Estratégias estendidas: o estado decodificado em FP64 (temperatura), comparável com a referência sem tipos novos.
bool write_state_f64(const std::string& base, const std::vector<double>& v, const Options& o, int step) {
    if (!write_bytes(base + ".bin", v.data(), v.size() * sizeof(double))) return false;
    JsonWriter w;
    w.begin_object();
    w.kv("schema", "stencil_state/1");
    w.kv("dtype", "f64");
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

// Formato de writeoutput (3D.cu:61-80): "%d\t%g\n" na ordem do arquivo de entrada (valores decodificados).
template <Fmt S>
bool write_rodinia_text(const std::string& path, const hotspot3d::HostBits<S>* v, const stencil::ScaleCodec& cod,
                        int nx, int ny, int nz) {
    std::FILE* fp = std::fopen(path.c_str(), "w");
    if (!fp) return false;
    int index = 0;
    for (int i = 0; i < ny; i++)
        for (int j = 0; j < nx; j++)
            for (int k = 0; k < nz; k++)
                std::fprintf(fp, "%d\t%g\n", index++,
                             hotspot3d::decode<S>(v[static_cast<std::size_t>(i) * nx + j + static_cast<std::size_t>(k) * nx * ny], cod));
    return std::fclose(fp) == 0;
}

struct StateStats { double min = INFINITY, max = -INFINITY, sum = 0, mean = 0; long long nonfinite = 0, saturated = 0; };

// Resumo do estado, com blocos fixos (o resultado não depende do número de CPUs).
template <class Decode, class Saturated>
StateStats state_stats(std::size_t n, Decode decode_at, Saturated saturated_at) {
    StateStats blocks[64];
    stencil::parallel_blocks(n, [&](std::size_t b0, std::size_t b1, std::size_t idx) {
        StateStats s;
        stencil::NeumaierSum acc;
        for (std::size_t i = b0; i < b1; ++i) {
            if (saturated_at(i)) ++s.saturated;
            const double d = decode_at(i);
            if (!std::isfinite(d)) { ++s.nonfinite; continue; }
            s.min = std::min(s.min, d);
            s.max = std::max(s.max, d);
            acc.add(d);
        }
        s.sum = acc.value();
        blocks[idx] = s;
    });
    StateStats s;
    stencil::NeumaierSum acc;
    for (const auto& b : blocks) {
        s.min = std::min(s.min, b.min);
        s.max = std::max(s.max, b.max);
        s.nonfinite += b.nonfinite;
        s.saturated += b.saturated;
        acc.add(b.sum);
    }
    s.sum = acc.value();
    const long long finite = static_cast<long long>(n) - s.nonfinite;
    s.mean = finite > 0 ? s.sum / static_cast<double>(finite) : NAN;
    return s;
}

// Buffer de host das cópias: fixado (cudaMallocHost) ou paginável, sempre alocado fora da região medida.
template <typename T>
class HostBuffer {
public:
    HostBuffer(std::size_t n, bool pinned) : n_(n), pinned_(pinned) {
        if (pinned) CUDA_CHECK(cudaMallocHost(&p_, n * sizeof(T)));
        else { v_.resize(n); p_ = v_.data(); }
    }
    ~HostBuffer() { if (pinned_ && p_) cudaFreeHost(p_); }
    HostBuffer(const HostBuffer&) = delete;
    HostBuffer& operator=(const HostBuffer&) = delete;
    T* data() { return p_; }
    const T* data() const { return p_; }
    T& operator[](std::size_t i) { return p_[i]; }

private:
    std::size_t n_;
    bool pinned_;
    T* p_ = nullptr;
    std::vector<T> v_;
};

template <class Cod> struct CodecUnit { using U = typename Cod::U; static constexpr bool kOzaki = Cod::kOzaki; };
template <> struct CodecUnit<void> { using U = unsigned char; static constexpr bool kOzaki = false; };

template <Fmt S, Fmt C, Fmt A, class Cod = void>
int run(const Options& o, const Strategy& strat, HostClock::clock::time_point t_proc0) {
    using namespace hotspot3d;
    constexpr bool CODEC = !std::is_void<Cod>::value;  // estratégias estendidas (DEC-028)
    constexpr bool OZAKI = CodecUnit<Cod>::kOzaki;
    // Estratégias uniformes nativas usam o kernel e a referência CPU validados (idênticos ao original em FP32).
    constexpr bool UNIFORM = !CODEC && (S == C && C == A && is_native(S));
    constexpr bool SCALED = !CODEC && is_scaled(S);
    using DS = std::conditional_t<CODEC, typename CodecUnit<Cod>::U, DevT<S>>;
    using HB = std::conditional_t<CODEC, typename CodecUnit<Cod>::U, HostBits<S>>;
    // Precisão da entrada antes do armazenamento e do cálculo dos coeficientes (nas estendidas, no host: FP64).
    using Src = std::conditional_t<CODEC || S == Fmt::F64, double, float>;
    using PT = std::conditional_t<CODEC || C == Fmt::F64, double, float>;
    static_assert(sizeof(DS) == sizeof(HB), "armazenamento do host e do dispositivo com tamanhos diferentes");
    const int nx = o.nx, ny = o.ny, nz = o.nz, steps = o.steps;
    const std::size_t n = static_cast<std::size_t>(nx) * ny * nz;
    const std::size_t bytes = sizeof(DS) * n;
    const bool validate = o.mode == "validate";
    const bool pinned = o.host_memory == "pinned";

    if (!make_dir(o.output_dir)) fail(o, "io_error", "não foi possível criar " + o.output_dir, EXIT_IO);

    // Parâmetros do modelo (mesmas fórmulas do original) e estabilidade do esquema explícito:
    // com cc >= 0 todos os pesos são não negativos e somam 1 - ct < 1 (atualização monótona). Em cálculo FP16/BF16
    // os coeficientes vêm do cálculo em FP32 arredondado para C (alguns intermediários sairiam da faixa do FP16).
    const Params<PT> P = compute_params<PT>(nx, ny, nz, o.dt_scale);
    const bool stable = static_cast<double>(P.cc) >= 0.0;
    if (!stable && !o.allow_unstable)
        fail(o, "precondition_failed", "cc = " + std::to_string(static_cast<double>(P.cc)) +
                 " < 0: esquema explícito não monótono para esta malha (use --allow-unstable para forçar)",
             EXIT_PRECONDITION);
    struct { DevT<C> sdc, ce, cw, cn, cs, ct, cb, cc; } kc{};
    MixedCoeffs K{};
    DeltaCoeffs dc{};
    OzakiCoeffs oz{};
    CodecRange trange, prange;  // estendidas: T = offset + armazenado * lsb, definidos a partir da entrada
    if constexpr (!UNIFORM && !CODEC) {
        kc = {from_f32<C>(P.stepDivCap), from_f32<C>(P.ce), from_f32<C>(P.cw), from_f32<C>(P.cn),
              from_f32<C>(P.cs), from_f32<C>(P.ct), from_f32<C>(P.cb), from_f32<C>(P.cc)};
        K = {rnd(C, P.stepDivCap), rnd(C, P.ce), rnd(C, P.cw), rnd(C, P.cn), rnd(C, P.cs),
             rnd(C, P.ct), rnd(C, P.cb), rnd(C, P.cc), rnd(C, AMB_TEMP)};
    }
    stencil::ScaleCodec tcod, pcod;  // identidade, exceto em FP8 (definidos a partir da entrada)

    // Contexto CUDA (fora da região medida).
    const auto tc0 = HostClock::now();
    CUDA_CHECK(cudaSetDevice(o.device));
    CUDA_CHECK(cudaFree(nullptr));
    const auto tc1 = HostClock::now();

    stencil::NvmlSampler nvml(t_proc0);
    const bool nvml_requested = o.nvml_interval_ms > 0;
    if (nvml_requested) nvml.init(o.device);

    auto launch = [&](dim3 g, dim3 b, DS* pp, DS* in, DS* out, int lnx, int lny, int lnz, int step) {
        if constexpr (OZAKI)
            hotspot_ozaki_kernel<<<g, b>>>(pp, in, out, lnx, lny, lnz, oz);
        else if constexpr (CODEC)
            hotspot_delta_kernel<Cod><<<g, b>>>(pp, in, out, lnx, lny, lnz, dc,
                                                Cod::kStochastic ? stencil::mix32(static_cast<std::uint32_t>(step) + 1u) : 0u);
        else if constexpr (UNIFORM)
            hotspot_opt1_kernel<DS><<<g, b>>>(pp, in, out, P.stepDivCap, lnx, lny, lnz, P.ce, P.cw, P.cn, P.cs, P.ct,
                                              P.cb, P.cc);
        else
            hotspot_mixed_kernel<S, C, A><<<g, b>>>(pp, in, out, kc.sdc, lnx, lny, lnz, kc.ce, kc.cw, kc.cn, kc.cs,
                                                    kc.ct, kc.cb, kc.cc, tcod, pcod);
    };

    // Carrega o módulo (lazy loading) e aquece o caminho de lançamento numa malha mínima separada,
    // sem tocar nos dados do problema medido.
    const auto tw0 = HostClock::now();
    cudaFuncAttributes attr{};
    if constexpr (OZAKI) CUDA_CHECK(cudaFuncGetAttributes(&attr, hotspot_ozaki_kernel));
    else if constexpr (CODEC) CUDA_CHECK(cudaFuncGetAttributes(&attr, hotspot_delta_kernel<Cod>));
    else if constexpr (UNIFORM) CUDA_CHECK(cudaFuncGetAttributes(&attr, hotspot_opt1_kernel<DS>));
    else CUDA_CHECK(cudaFuncGetAttributes(&attr, hotspot_mixed_kernel<S, C, A>));
    if (o.warmup_launches > 0) {
        const int wn = o.block_x * o.block_y * 2;
        DS *wp = nullptr, *wa = nullptr, *wb = nullptr;
        CUDA_CHECK(cudaMalloc(&wp, sizeof(DS) * wn));
        CUDA_CHECK(cudaMalloc(&wa, sizeof(DS) * wn));
        CUDA_CHECK(cudaMalloc(&wb, sizeof(DS) * wn));
        CUDA_CHECK(cudaMemset(wp, 0, sizeof(DS) * wn));
        CUDA_CHECK(cudaMemset(wa, 0, sizeof(DS) * wn));
        for (int i = 0; i < o.warmup_launches; ++i) {
            launch(1, dim3(o.block_x, o.block_y, 1), wp, wa, wb, o.block_x, o.block_y, 2, 0);
            std::swap(wa, wb);
        }
        CUDA_CHECK(cudaGetLastError());
        CUDA_CHECK(cudaDeviceSynchronize());
        CUDA_CHECK(cudaFree(wp));
        CUDA_CHECK(cudaFree(wa));
        CUDA_CHECK(cudaFree(wb));
    }
    const auto tw1 = HostClock::now();

    // Recusa antes de preparar a entrada: nas malhas maiores, a preparação levaria segundos à toa (DEC-028).
    std::size_t free0 = 0, total0 = 0;
    CUDA_CHECK(cudaMemGetInfo(&free0, &total0));
    if (3 * bytes > free0)
        fail(o, "resource_unavailable", "memória livre insuficiente na GPU: necessários " + std::to_string(3 * bytes) +
                 " bytes, livres " + std::to_string(free0), EXIT_RESOURCE);

    // Entrada: gerada ou lida em Src (double para FP64, float nos demais, como o "%f" do original) e codificada
    // no formato de armazenamento. Em FP8, escala e deslocamento vêm do intervalo da entrada de cada campo.
    // A entrada sintética é gerada célula a célula, sem arrays intermediários: cabe em malhas de bilhões de células.
    const auto ti0 = HostClock::now();
    std::vector<Src> tsrc, psrc;
    std::string err;
    const bool synthetic = o.input == "synthetic";
    if (o.input == "rodinia") {
        tsrc.resize(n);
        psrc.resize(n);
        if (!read_rodinia(o.power_file, psrc, nx, ny, nz, err) || !read_rodinia(o.temp_file, tsrc, nx, ny, nz, err))
            fail(o, "io_error", err, EXIT_IO);
    }
    const std::uint64_t tkey = field_key(o.seed, Field::Temperature), pkey = field_key(o.seed, Field::Power);
    auto t_at = [&](std::size_t i) -> Src {
        if (synthetic) return static_cast<Src>(320.0 + 20.0 * uniform01_keyed(tkey, i));
        return o.input == "uniform" ? static_cast<Src>(o.t0_value) : tsrc[i];
    };
    auto p_at = [&](std::size_t i) -> Src {
        if (synthetic) return static_cast<Src>(uniform01_keyed(pkey, i));
        return o.input == "uniform" ? static_cast<Src>(o.power_value) : psrc[i];
    };
    if constexpr (SCALED || CODEC) {
        struct Bounds { double tlo = INFINITY, thi = -INFINITY, plo = INFINITY, phi = -INFINITY; } blocks[64], b;
        if constexpr (CODEC) {
            // Entrada sintética: limites conhecidos do gerador (T em [320, 340), P em [0, 1)), sem varrer bilhões de células.
            if (synthetic) b = {320.0, 340.0, 0.0, 1.0};
        }
        if (!(CODEC && synthetic)) {
            stencil::parallel_blocks(n, [&](std::size_t i0, std::size_t i1, std::size_t idx) {
                Bounds& r = blocks[idx];
                for (std::size_t i = i0; i < i1; ++i) {
                    const double t = t_at(i), q = p_at(i);
                    r.tlo = std::min(r.tlo, t);
                    r.thi = std::max(r.thi, t);
                    r.plo = std::min(r.plo, q);
                    r.phi = std::max(r.phi, q);
                }
            });
            for (const auto& r : blocks) {
                b.tlo = std::min(b.tlo, r.tlo);
                b.thi = std::max(b.thi, r.thi);
                b.plo = std::min(b.plo, r.plo);
                b.phi = std::max(b.phi, r.phi);
            }
        }
        if constexpr (SCALED) {
            const double fmax = minifloat(S).max_finite();
            tcod = stencil::make_scale_codec(b.tlo, b.thi, fmax, o.storage_headroom);
            pcod = stencil::make_scale_codec(b.plo, b.phi, fmax, o.storage_headroom);
        } else if constexpr (OZAKI) {
            oz = ozaki_coeffs(P.cc, P.cw, P.ce, P.cs, P.cn, P.cb, P.ct, P.stepDivCap, AMB_TEMP);
        } else {
            // Região invariante da atualização com cc >= 0: combinação convexa dos vizinhos e do ponto de equilíbrio local.
            const double t_lo = std::min(b.tlo, AMB_TEMP + P.stepDivCap * b.plo / P.ct);
            const double t_hi = std::max(b.thi, AMB_TEMP + P.stepDivCap * b.phi / P.ct);
            const double slack = 1e-9 * (t_hi - t_lo);
            trange = Cod::make_range(t_lo - slack, t_hi + slack);
            prange = Cod::make_range(b.plo, b.phi);
            dc = {static_cast<float>(P.ce), static_cast<float>(P.cw), static_cast<float>(P.cn), static_cast<float>(P.cs),
                  static_cast<float>(P.ct), static_cast<float>(P.cb),
                  static_cast<float>(P.stepDivCap * prange.lsb / trange.lsb),
                  static_cast<float>(P.stepDivCap * prange.offset / trange.lsb),
                  static_cast<float>((AMB_TEMP - trange.offset) / trange.lsb)};
        }
    }
    HostBuffer<HB> temp(n, pinned), power(n, pinned), result(n, pinned);
    stencil::parallel_blocks(n, [&](std::size_t i0, std::size_t i1, std::size_t) {
        for (std::size_t i = i0; i < i1; ++i) {
            if constexpr (CODEC) {
                // Com arredondamento estocástico, também a entrada: mesmo sorteio em qualquer divisão em blocos.
                const std::uint32_t rt = Cod::kStochastic ? stencil::rounding_bits(static_cast<long long>(i), 0x5bd1e995u) : 0u;
                const std::uint32_t rp = Cod::kStochastic ? stencil::rounding_bits(static_cast<long long>(i), 0x1b873593u) : 0u;
                temp[i] = Cod::to_units((static_cast<double>(t_at(i)) - trange.offset) / trange.lsb, rt);
                power[i] = Cod::to_units((static_cast<double>(p_at(i)) - prange.offset) / prange.lsb, rp);
            } else {
                temp[i] = fast_encode<S>(t_at(i), tcod);
                power[i] = fast_encode<S>(p_at(i), pcod);
            }
        }
    });
    std::vector<Src>().swap(tsrc);
    std::vector<Src>().swap(psrc);
    const auto ti1 = HostClock::now();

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
    std::vector<HB> ckbuf;

    stencil::EventPair ev_h2d, ev_kernels, ev_d2h;
    DS *p_d = nullptr, *tIn_d = nullptr, *tOut_d = nullptr;
    std::size_t free_after_alloc = 0;

    // [DEC-020] Aquecimento por tempo: o próprio kernel, em buffers descartáveis do tamanho do problema, até
    // completar warmup_ms, para a região medida começar no regime de clock de carga sustentada (sem clocks
    // fixos, o boost eleva o clock só após ~0,2 s de carga). Os buffers são liberados antes da região medida.
    double warmup_load_s = 0.0;
    long long warmup_load_launches = 0;
    if (o.warmup_ms > 0) {
        DS *sp = nullptr, *sa = nullptr, *sb = nullptr;
        for (DS** d : {&sp, &sa, &sb})
            if (cudaMalloc(d, bytes) != cudaSuccess)
                fail(o, "resource_unavailable", "cudaMalloc falhou com " + std::to_string(bytes) + " bytes por array", EXIT_RESOURCE);
        CUDA_CHECK(cudaMemset(sp, 0, bytes));
        CUDA_CHECK(cudaMemset(sa, 0, bytes));
        const auto tl0 = HostClock::now();
        int batch = 1;
        while (HostClock::seconds(tl0, HostClock::now()) * 1e3 < o.warmup_ms) {
            const auto tb0 = HostClock::now();
            for (int i = 0; i < batch; ++i) {
                launch(grid, block, sp, sa, sb, nx, ny, nz, i);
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
    for (DS** d : {&p_d, &tIn_d, &tOut_d})
        if (cudaMalloc(d, bytes) != cudaSuccess)
            fail(o, "resource_unavailable", "cudaMalloc falhou com " + std::to_string(bytes) + " bytes por array", EXIT_RESOURCE);
    const auto t_alloc = HostClock::now();
    ev_h2d.record_start();
    CUDA_CHECK(cudaMemcpy(tIn_d, temp.data(), bytes, cudaMemcpyHostToDevice));
    CUDA_CHECK(cudaMemcpy(p_d, power.data(), bytes, cudaMemcpyHostToDevice));
    ev_h2d.record_stop();
    if constexpr (OZAKI) CUDA_CHECK(cudaFuncSetCacheConfig(hotspot_ozaki_kernel, cudaFuncCachePreferL1));
    else if constexpr (CODEC) CUDA_CHECK(cudaFuncSetCacheConfig(hotspot_delta_kernel<Cod>, cudaFuncCachePreferL1));
    else if constexpr (UNIFORM) CUDA_CHECK(cudaFuncSetCacheConfig(hotspot_opt1_kernel<DS>, cudaFuncCachePreferL1));  // opt1.cu:79
    else CUDA_CHECK(cudaFuncSetCacheConfig(hotspot_mixed_kernel<S, C, A>, cudaFuncCachePreferL1));

    // Estendidas: estado em FP64 (temperatura), para comparar com a referência sem tipos novos.
    auto decoded_f64 = [&](const HB* v) {
        std::vector<double> d;
        if constexpr (CODEC) {
            d.resize(n);
            stencil::parallel_blocks(n, [&](std::size_t i0, std::size_t i1, std::size_t) {
                for (std::size_t i = i0; i < i1; ++i) d[i] = trange.offset + Cod::from_units(v[i]) * trange.lsb;
            });
        }
        return d;
    };
    auto save_state = [&](const std::string& base, const HB* v, int step) {
        if constexpr (CODEC) return write_state_f64(base, decoded_f64(v), o, step);
        else return write_state<S>(base, v, n, tcod, o, step);
    };
    auto checkpoint = [&](int step) {  // apenas no modo validate (perturba os tempos)
        ckbuf.resize(n);
        CUDA_CHECK(cudaMemcpy(ckbuf.data(), tIn_d, bytes, cudaMemcpyDeviceToHost));
        char name[64];
        std::snprintf(name, sizeof name, "/step_%08d", step);
        if (!save_state(ckdir + name, ckbuf.data(), step)) fail(o, "io_error", "falha ao gravar checkpoint", EXIT_IO);
        checkpoint_steps.push_back(step);
    };
    if (validate && o.checkpoint_every > 0) checkpoint(0);

    const auto tk0 = HostClock::now();
    ev_kernels.record_start();
    if (o.per_step_events) CUDA_CHECK(cudaEventRecord(step_ev[0]));
    for (int s = 0; s < steps; ++s) {
        launch(grid, block, p_d, tIn_d, tOut_d, nx, ny, nz, s);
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
    const StateStats st = [&] {
        if constexpr (CODEC)
            return state_stats(n, [&](std::size_t i) { return trange.offset + Cod::from_units(result[i]) * trange.lsb; },
                               [&](std::size_t i) { return Cod::saturated(result[i]); });
        else
            return state_stats(n, [&](std::size_t i) { return decode<S>(result[i], tcod); },
                               [&](std::size_t i) { return saturated<S>(result[i]); });
    }();
    if (o.save_final && !save_state(o.output_dir + "/final_state", result.data(), steps))
        fail(o, "io_error", "falha ao gravar final_state", EXIT_IO);
    if constexpr (!CODEC) {
        // Entradas exatamente como armazenadas (verificações independentes, ex. balanço global).
        if (o.save_inputs && (!write_state<S>(o.output_dir + "/initial_state", temp.data(), n, tcod, o, 0) ||
                              !write_state<S>(o.output_dir + "/input_power", power.data(), n, pcod, o, 0)))
            fail(o, "io_error", "falha ao gravar entradas", EXIT_IO);
        if (!o.rodinia_text_out.empty() && !write_rodinia_text<S>(o.rodinia_text_out, result.data(), tcod, nx, ny, nz))
            fail(o, "io_error", "falha ao gravar " + o.rodinia_text_out, EXIT_IO);
    } else if (o.save_inputs || !o.rodinia_text_out.empty()) {
        fail(o, "usage_error", "--save-inputs e --write-rodinia-text não existem nas estratégias estendidas", EXIT_USAGE);
    }

    // Referência CPU opcional: mesma entrada armazenada, mesma ordem de operações.
    long long cpu_mismatch = -1;
    double cpu_max_abs = NAN;
    unsigned long long cpu_max_ulp = 0;
    double cpu_s = NAN;
    if (o.cpu_check) {
        const auto tcpu0 = HostClock::now();
        std::vector<HB> cpu_state(temp.data(), temp.data() + n), scratch(n);
        if constexpr (OZAKI) cpu_reference_ozaki(power.data(), cpu_state.data(), scratch.data(), nx, ny, nz, steps, oz);
        else if constexpr (CODEC) cpu_reference_delta<Cod>(power.data(), cpu_state.data(), scratch.data(), nx, ny, nz, steps, dc);
        else if constexpr (UNIFORM) cpu_reference<DS>(power.data(), cpu_state.data(), scratch.data(), nx, ny, nz, steps, P);
        else cpu_reference_mixed<S, C, A>(power.data(), cpu_state.data(), scratch.data(), nx, ny, nz, steps, K, tcod, pcod);
        cpu_s = HostClock::seconds(tcpu0, HostClock::now());
        cpu_mismatch = 0;
        cpu_max_abs = 0;
        for (std::size_t i = 0; i < n; ++i) {
            if (std::memcmp(&cpu_state[i], &result[i], sizeof(HB)) != 0) ++cpu_mismatch;
            if constexpr (CODEC) {
                cpu_max_abs = std::max(cpu_max_abs, std::fabs(Cod::from_units(cpu_state[i]) - Cod::from_units(result[i])) * trange.lsb);
            } else {
                cpu_max_abs = std::max(cpu_max_abs, std::fabs(decode<S>(cpu_state[i], tcod) - decode<S>(result[i], tcod)));
                cpu_max_ulp = std::max<unsigned long long>(cpu_max_ulp, ulp_bits<S>(cpu_state[i], result[i]));
            }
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
    w.kv("precision", strat.id);
    w.kv("precision_description", strat.description);
    w.kv("precision_storage", strat.storage ? strat.storage : stencil::fmt_info(S).name);
    w.kv("precision_compute", OZAKI ? "fp32-ozaki" : stencil::fmt_info(C).name);
    w.kv("precision_accumulation", OZAKI ? "int64" : stencil::fmt_info(A).name);
    w.kv("rounding", strat.rounding);
    w.kv("update_form", strat.form);
    w.kv("fp64_kind", OZAKI ? "emulated" : (!CODEC && (S == Fmt::F64 || C == Fmt::F64 || A == Fmt::F64)) ? "native" : "n/a");
    w.kv("coefficients_computed_in", std::is_same<PT, double>::value ? "fp64" : "fp32");
    w.kv("kernel", OZAKI ? "hotspot_ozaki_kernel" : CODEC ? "hotspot_delta_kernel" : UNIFORM ? "hotspot_opt1_kernel" : "hotspot_mixed_kernel");
    w.kv("storage_scaled", SCALED || (CODEC && !OZAKI && (trange.offset != 0.0 || trange.lsb != 1.0)));
    if (CODEC && !OZAKI) {
        w.begin_object("storage_codec");
        w.kv("temperature_lsb", trange.lsb);
        w.kv("temperature_offset", trange.offset);
        w.kv("power_lsb", prange.lsb);
        w.kv("power_offset", prange.offset);
        w.end_object();
    }
    if (SCALED) {
        w.kv("storage_headroom", o.storage_headroom);
        w.begin_object("storage_codec");
        w.kv("temperature_scale", static_cast<double>(tcod.scale));
        w.kv("temperature_offset", static_cast<double>(tcod.offset));
        w.kv("power_scale", static_cast<double>(pcod.scale));
        w.kv("power_offset", static_cast<double>(pcod.offset));
        w.end_object();
    }
    w.kv("host_memory", o.host_memory);
    w.kv("dt_scale", o.dt_scale);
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
    if (!UNIFORM && !CODEC) {  // valores efetivamente usados pelo kernel, no formato de cálculo
        w.begin_object("in_compute_format");
        w.kv("stepDivCap", K.sdc);
        w.kv("ce", K.ce);
        w.kv("cn", K.cn);
        w.kv("ct", K.ct);
        w.kv("cc", K.cc);
        w.kv("amb_temp", K.amb);
        w.end_object();
    }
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
    w.kv("storage_bytes_per_cell", static_cast<unsigned long long>(sizeof(DS)));
    w.kv("min_bytes_per_update", static_cast<unsigned long long>(3 * sizeof(DS)));
    w.kv("host_buffer_bytes", static_cast<unsigned long long>(3 * n * sizeof(HB)));
    w.kv("host_pinned_bytes", static_cast<unsigned long long>(pinned ? 3 * n * sizeof(HB) : 0));
    w.kv("host_rss_peak_bytes", stencil::host_rss().peak_bytes);
    w.kv("cuda_free_before_alloc_bytes", static_cast<unsigned long long>(free0));
    w.kv("cuda_free_after_alloc_bytes", static_cast<unsigned long long>(free_after_alloc));
    w.kv("cuda_total_bytes", static_cast<unsigned long long>(total0));
    w.end_object();

    stencil::write_nvml_summary(w, nvml, nvml_requested, std::chrono::duration<double>(t0 - t_proc0).count(),
                                std::chrono::duration<double>(t1 - t_proc0).count());

    stencil::write_host_usage(w);

    w.begin_object("output");
    w.kv("final_state_file", o.save_final ? "final_state.bin" : "");
    w.kv("dtype", CODEC ? "f64" : stencil::fmt_info(S).id);
    w.kv("min", st.min);
    w.kv("max", st.max);
    w.kv("mean", st.mean);
    w.kv("sum", st.sum);
    w.kv("nonfinite_count", st.nonfinite);
    w.kv("saturated_count", st.saturated);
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
    const Strategy& st = *find_strategy(o.precision);
#define HOTSPOT3D_RUN(ID, S, C, A) \
    if (o.precision == ID) return run<Fmt::S, Fmt::C, Fmt::A>(o, st, t_proc0);
    HOTSPOT3D_RUN("fp64", F64, F64, F64)
    HOTSPOT3D_RUN("fp32", F32, F32, F32)
    HOTSPOT3D_RUN("fp16s", F16, F32, F32)
    HOTSPOT3D_RUN("bf16s", BF16, F32, F32)
    HOTSPOT3D_RUN("fp16", F16, F16, F16)
    HOTSPOT3D_RUN("fp16a32", F16, F16, F32)
    HOTSPOT3D_RUN("bf16", BF16, BF16, BF16)
    HOTSPOT3D_RUN("bf16a32", BF16, BF16, F32)
    HOTSPOT3D_RUN("fp8e4m3s", E4M3, F32, F32)
    HOTSPOT3D_RUN("fp8e5m2s", E5M2, F32, F32)
#undef HOTSPOT3D_RUN
    using namespace hotspot3d;
    using stencil::LayoutBF16;
    using stencil::LayoutE4M3;
    using stencil::LayoutE5M2;
    using stencil::LayoutF16;
#define HOTSPOT3D_EXT(ID, ...) \
    if (o.precision == ID) return run<Fmt::F32, Fmt::F32, Fmt::F32, __VA_ARGS__>(o, st, t_proc0);
    HOTSPOT3D_EXT("fp32d", F32DeltaCodec<false>)
    HOTSPOT3D_EXT("fp32dsr", F32DeltaCodec<true>)
    HOTSPOT3D_EXT("fp16d", HwFpCodec<LayoutF16, false>)
    HOTSPOT3D_EXT("fp16dsr", HwFpCodec<LayoutF16, true>)
    HOTSPOT3D_EXT("bf16d", HwFpCodec<LayoutBF16, false>)
    HOTSPOT3D_EXT("bf16dsr", HwFpCodec<LayoutBF16, true>)
    HOTSPOT3D_EXT("fp8e4m3d", HwFpCodec<LayoutE4M3, false>)
    HOTSPOT3D_EXT("fp8e4m3dsr", HwFpCodec<LayoutE4M3, true>)
    HOTSPOT3D_EXT("fp8e5m2d", HwFpCodec<LayoutE5M2, false>)
    HOTSPOT3D_EXT("fp8e5m2dsr", HwFpCodec<LayoutE5M2, true>)
    HOTSPOT3D_EXT("fp7e3m3d", SoftFpCodec<3, 3, false>)
    HOTSPOT3D_EXT("fp7e3m3dsr", SoftFpCodec<3, 3, true>)
    HOTSPOT3D_EXT("fp6e2m3d", SoftFpCodec<2, 3, false>)
    HOTSPOT3D_EXT("fp6e2m3dsr", SoftFpCodec<2, 3, true>)
    HOTSPOT3D_EXT("fp6e3m2d", SoftFpCodec<3, 2, false>)
    HOTSPOT3D_EXT("fp6e3m2dsr", SoftFpCodec<3, 2, true>)
    HOTSPOT3D_EXT("fp5e2m2d", SoftFpCodec<2, 2, false>)
    HOTSPOT3D_EXT("fp5e2m2dsr", SoftFpCodec<2, 2, true>)
    HOTSPOT3D_EXT("fp5e3m1d", SoftFpCodec<3, 1, false>)
    HOTSPOT3D_EXT("fp5e3m1dsr", SoftFpCodec<3, 1, true>)
    HOTSPOT3D_EXT("fp4e2m1d", SoftFpCodec<2, 1, false>)
    HOTSPOT3D_EXT("fp4e2m1dsr", SoftFpCodec<2, 1, true>)
    HOTSPOT3D_EXT("q32d", FixedCodec<32, false>)
    HOTSPOT3D_EXT("q16d", FixedCodec<16, false>)
    HOTSPOT3D_EXT("q16dsr", FixedCodec<16, true>)
    HOTSPOT3D_EXT("q12dsr", FixedCodec<12, true>)
    HOTSPOT3D_EXT("q8d", FixedCodec<8, false>)
    HOTSPOT3D_EXT("q8dsr", FixedCodec<8, true>)
    HOTSPOT3D_EXT("q6dsr", FixedCodec<6, true>)
    HOTSPOT3D_EXT("q5dsr", FixedCodec<5, true>)
    HOTSPOT3D_EXT("q4dsr", FixedCodec<4, true>)
    HOTSPOT3D_EXT("oz64", OzakiCodec)
#undef HOTSPOT3D_EXT
    return EXIT_USAGE;
}
