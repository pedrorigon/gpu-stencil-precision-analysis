#pragma once

// [ADAPTAÇÃO] Modo instrumentado do projeto gpu-stencil-precision-analysis (DEC-019): ativado por opções
// nomeadas depois dos argumentos posicionais do original; sem elas o programa se comporta como o original.
//
//   --output-dir DIR         ativa o modo: result.json, final_state.bin(+.json), nvml_samples.csv, receivers.csv
//   --run-id ID              identificador registrado em result.json
//   --device D               índice CUDA (padrão 0)
//   --mode benchmark|validate  validate permite receptores e marca os tempos como não comparáveis
//   --nvml-interval-ms M     amostragem NVML; 0 desliga (padrão 20)
//   --warmup-ms W            aquecimento por tempo antes da região medida (DEC-020; padrão 0)
//   --no-save-final          não grava final_state.bin
//   --snapshot-copies        copia o instantâneo para o host a cada 0,01 s simulado, como o laço original faz
//                            mesmo com WRITE_DATA=0 (sem esta opção, só com WRITE_DATA=1; DEC-019)
//   --medium vp,eps,delta,theta,phi   meio homogêneo (padrão: o do original; ângulos em radianos)
//   --receivers x,y,z[;x,y,z...]      grava p nesses pontos a cada passo (validate; índices da malha completa)
//   --state-every K          a cada K passos, grava em states/ os planos pela fonte e o volume interior (validate; DEC-029)
//   --state-stride S         volume de states/ a cada S pontos (padrão 1)

#include <chrono>
#include <string>
#include <cstdint>

#include "utils.hpp"

struct RunOptions {
    std::string output_dir, run_id, mode = "benchmark", medium, receivers;
    int device = 0;
    int state_every = 0, state_stride = 1;
    double nvml_interval_ms = 20.0, warmup_ms = 0.0;
    bool save_final = true;
    bool snapshot_copies = false;
    bool save_q = false;
    bool diagnostics = false;
    bool cuda_graph = false;
    std::uint64_t rounding_seed=0;
    unsigned boundary_seed=1;
    bool instrumented() const { return !output_dir.empty(); }
};

// Lê a opção em argv[i] (e seu valor, avançando i). Devolve false e imprime o erro se inválida.
bool parseOption(int argc, char** argv, int& i, RunOptions& o);

// Cria o diretório de saída e passa a trabalhar nele (os arquivos do modo instrumentado são relativos a ele).
void enterOutputDir(const RunOptions& o);

void runInstrumented(const RunOptions& o, std::chrono::steady_clock::time_point t_proc0,
                     int st, int iSource, float dtOutput,
                     int nx, int ny, int nz, int sx, int sy, int sz,
                     float dx, float dy, float dz, float dt, float tmax,
                     int bord, int absorb, SlicePtr sPtr,
                     int argc, char** argv, int block_x, int block_y, int write_data);
