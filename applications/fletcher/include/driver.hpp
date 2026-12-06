#pragma once

#include <cmath>
#include <cstddef>
#include <memory>
#include <string>
#include <cstdint>
#include "lowbit_float.hpp"
#include "numeric_contract.hpp"
#include "numeric_diagnostics.hpp"

#define BACKEND "CUDA"

#define SIGMA  0.75      // value of sigma on formula 7 of Fletcher's paper
#define MAX_SIGMA 10.0   // above this value, SIGMA is considered infinite; as so, vsz=0

#define BSIZE_X 32
#define BSIZE_Y 8

struct Medium;

// [ADAPTAÇÃO] Medidas internas do driver para a instrumentação do projeto (modo com --output-dir; DEC-007).
struct DriverTimes {
    double model_build_s = NAN;  // construção do modelo no host (fora de time_total_s)
    double alloc_s = NAN;        // alocações no dispositivo (host)
    double h2d_s = NAN;          // envio do modelo (eventos)
    double h2d_bytes = NAN;
    double free_s = NAN;         // liberação (host)
};

// [A1, C2] Formatos lógicos (E, M) das políticas Exmy e Exmynd: o estado (p, q), arredondado em cada escrita e na
// inserção da fonte, e os coeficientes do meio, arredondados no host antes do envio. Inativos, a política é o FP32.
// [C1] Na política Exmyi, também o incremento de meio passo u = p^n - p^{n-1}, arredondado em cada escrita e na
// inserção da fonte; as outras políticas recusam o incremento.
struct LogicalFormats {
    bool state = false, model = false, increment = false;
    stencil::FpFormat state_format{}, model_format{}, increment_format{};
};

struct DriverInfo {
    stencil::NumericContract contract;
    std::string precision, field, tile, compute, model;  // política de precisão (DEC-004)
    double field_value_bytes = 0;  // bytes de um valor do campo no dispositivo
    std::string field_dtype;                             // dtype do estado final gravado
    double device_bytes = NAN;                           // memória alocada pela aplicação
    double host_pinned_bytes = NAN;                      // memória de host fixada (buffer dos instantâneos)
    double host_model_bytes = NAN;                       // modelo no host (float e, se Model != float, convertido)
    double min_bytes_per_update = NAN;                   // tráfego mínimo de memória global por ponto e passo (DEC-027)
    double scale_metadata_bytes=0;
    int launch_block[3]={-1,-1,1},launch_grid[3]={-1,-1,1};
    int kernel_num_regs = -1;
    long long kernel_local_bytes = -1;                   // spill para memória local
    std::string cuda_compiler;
    bool incremental = false;  // [C1] leapfrog incremental: diagnósticos também do incremento
};

// [ADAPTAÇÃO, DEC-029] Amostra do campo p para figuras e vídeos, só em --mode validate: planos completos pelo ponto
// (px, py, pz) e volume interior a cada `stride` pontos. `first` é o primeiro índice do interior nos três eixos.
struct FieldSampleSpec {
    int first = 0, nx = 0, ny = 0, nz = 0;
    int px = 0, py = 0, pz = 0;
    int stride = 1;
    int component = 0;  // 0=p, 1=q; same layout and coordinates
};

class Driver {
public:
    virtual void initialize(
        const int sx_, const int sy_, const int sz_,
        const float dx_, const float dy_, const float dz_,
        const float dt_,
        const int nx_, const int ny_, const int nz_,
        const int bord_, const int absorb_,
        const int block_x_, const int block_y_
    ) = 0;
    virtual void insertSource(int index, float value) = 0;
    virtual void propagate() = 0;
    virtual void updateHost() = 0;
    virtual void finalize() = 0;
    virtual float* getData() = 0;
    virtual ~Driver() = default;

    // [ADAPTAÇÃO] Instrumentação do projeto. Valores padrão complementam a instrumentação do driver CUDA.
    void setMedium(const Medium* m) { medium_ = m; }
    void setRoundingSeed(std::uint64_t seed) {rounding_seed_=seed;}
    // [A1, C2] Só as políticas com formatos lógicos aceitam formatos ativos; as demais recusam (devolvem false).
    virtual bool setLogicalFormats(const LogicalFormats& f) {return !f.state && !f.model && !f.increment;}
    void enableNumericalDiagnostics(bool enable){diagnostics_enabled_=enable;}
    void setStepSynchronization(bool enable){synchronize_steps_=enable;}
    void enableCudaGraph(bool enable){graph_enabled_=enable;}
    virtual void beginCapture(){}
    virtual void endCapture(){}
    virtual void launchCaptured(){}
    virtual stencil::NumericDiagnostics numericalDiagnostics() const{return {};}
    virtual void warmup(double /*ms*/, double& seconds, long long& launches) { seconds = 0; launches = 0; }
    virtual void beginRegion() {}
    virtual double endRegion() { return NAN; }                                   // segundos entre eventos
    virtual double saveFinalState(const std::string& /*path*/,int /*component*/=0) { return NAN; }
    // [DEC-041] Volta ao estado inicial (campos nulos, escalas iniciais, sorteio do passo 0), para repetir a simulação.
    virtual void resetState() {}
    // [DEC-041] Checksum (repetitions.hpp) dos bits do estado copiado pelo último saveFinalState(…, 0); vazio sem suporte.
    virtual std::string finalChecksum() const { return ""; }
    virtual double readPoint(long long /*index*/) { return NAN; }               // p num ponto (receptores)
    virtual void saveFieldSample(const std::string& /*path*/, const FieldSampleSpec& /*spec*/) {}
    virtual DriverTimes times() const { return {}; }
    virtual DriverInfo info() const { return {}; }

protected:
    std::uint64_t rounding_seed_=0;
    bool diagnostics_enabled_=false;
    bool synchronize_steps_=true;
    bool graph_enabled_=false;
    const Medium* medium_ = nullptr;  // nullptr: meio padrão do original
};

// Implemented by each backend.
std::unique_ptr<Driver> createDriver(int argc, char** argv);
