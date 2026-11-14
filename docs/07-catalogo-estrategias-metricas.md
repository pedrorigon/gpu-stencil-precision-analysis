# 07 — Catálogo das estratégias de precisão e das métricas

> Gerado por `analysis/strategy_catalog.py` a partir do que os programas registraram em execuções reais no tupi5
> (RTX 4090). Não editar à mão. Decisões em `docs/06` (DEC-004, DEC-028, DEC-029).

**Total:** 42 estratégias no HotSpot3D e 38 no Fletcher, ou 80 combinações.

Convenções dos nomes: `d` = forma de incremento (HotSpot3D), `z` = escala estática (Fletcher), `s` = só o armazenamento
reduzido, `sr` = arredondamento estocástico, `q` = ponto fixo, `mbf16` = modelo em BF16. Em todas, o FP64 é a referência
computacional, não a verdade física. Armazenar em FP8 não é calcular em FP8: as colunas separam as duas coisas.

## HotSpot3D

| Id | Armazenamento | Cálculo | Acumulação | Arredondamento | Forma | Com escala | B/célula | FP64 |
|---|---|---|---|---|---|---|---:|---|
| `fp64` | fp64 | fp64 | fp64 | ao mais próximo | absoluta | não | 8 | nativo |
| `fp32` | fp32 | fp32 | fp32 | ao mais próximo | absoluta | não | 4 | — |
| `fp16s` | fp16 | fp32 | fp32 | ao mais próximo | absoluta | não | 2 | — |
| `bf16s` | bf16 | fp32 | fp32 | ao mais próximo | absoluta | não | 2 | — |
| `fp16` | fp16 | fp16 | fp16 | ao mais próximo | absoluta | não | 2 | — |
| `fp16a32` | fp16 | fp16 | fp32 | ao mais próximo | absoluta | não | 2 | — |
| `bf16` | bf16 | bf16 | bf16 | ao mais próximo | absoluta | não | 2 | — |
| `bf16a32` | bf16 | bf16 | fp32 | ao mais próximo | absoluta | não | 2 | — |
| `fp8e4m3s` | fp8-e4m3 | fp32 | fp32 | ao mais próximo | absoluta | sim | 1 | — |
| `fp8e5m2s` | fp8-e5m2 | fp32 | fp32 | ao mais próximo | absoluta | sim | 1 | — |
| `fp32d` | fp32 | fp32 | fp32 | ao mais próximo | incremento | não | 4 | — |
| `fp32dsr` | fp32 | fp32 | fp32 | estocástico | incremento | não | 4 | — |
| `fp16d` | fp16 | fp32 | fp32 | ao mais próximo | incremento | sim | 2 | — |
| `fp16dsr` | fp16 | fp32 | fp32 | estocástico | incremento | sim | 2 | — |
| `bf16d` | bf16 | fp32 | fp32 | ao mais próximo | incremento | sim | 2 | — |
| `bf16dsr` | bf16 | fp32 | fp32 | estocástico | incremento | sim | 2 | — |
| `fp8e4m3d` | fp8-e4m3 | fp32 | fp32 | ao mais próximo | incremento | sim | 1 | — |
| `fp8e4m3dsr` | fp8-e4m3 | fp32 | fp32 | estocástico | incremento | sim | 1 | — |
| `fp8e5m2d` | fp8-e5m2 | fp32 | fp32 | ao mais próximo | incremento | sim | 1 | — |
| `fp8e5m2dsr` | fp8-e5m2 | fp32 | fp32 | estocástico | incremento | sim | 1 | — |
| `fp7e3m3d` | fp7-e3m3 | fp32 | fp32 | ao mais próximo | incremento | sim | 1 | — |
| `fp7e3m3dsr` | fp7-e3m3 | fp32 | fp32 | estocástico | incremento | sim | 1 | — |
| `fp6e2m3d` | fp6-e2m3 | fp32 | fp32 | ao mais próximo | incremento | sim | 1 | — |
| `fp6e2m3dsr` | fp6-e2m3 | fp32 | fp32 | estocástico | incremento | sim | 1 | — |
| `fp6e3m2d` | fp6-e3m2 | fp32 | fp32 | ao mais próximo | incremento | sim | 1 | — |
| `fp6e3m2dsr` | fp6-e3m2 | fp32 | fp32 | estocástico | incremento | sim | 1 | — |
| `fp5e2m2d` | fp5-e2m2 | fp32 | fp32 | ao mais próximo | incremento | sim | 1 | — |
| `fp5e2m2dsr` | fp5-e2m2 | fp32 | fp32 | estocástico | incremento | sim | 1 | — |
| `fp5e3m1d` | fp5-e3m1 | fp32 | fp32 | ao mais próximo | incremento | sim | 1 | — |
| `fp5e3m1dsr` | fp5-e3m1 | fp32 | fp32 | estocástico | incremento | sim | 1 | — |
| `fp4e2m1d` | fp4-e2m1 | fp32 | fp32 | ao mais próximo | incremento | sim | 1 | — |
| `fp4e2m1dsr` | fp4-e2m1 | fp32 | fp32 | estocástico | incremento | sim | 1 | — |
| `q32d` | q32 | fp32 | fp32 | ao mais próximo | incremento | sim | 4 | — |
| `q16d` | q16 | fp32 | fp32 | ao mais próximo | incremento | sim | 2 | — |
| `q16dsr` | q16 | fp32 | fp32 | estocástico | incremento | sim | 2 | — |
| `q12dsr` | q12 | fp32 | fp32 | estocástico | incremento | sim | 2 | — |
| `q8d` | q8 | fp32 | fp32 | ao mais próximo | incremento | sim | 1 | — |
| `q8dsr` | q8 | fp32 | fp32 | estocástico | incremento | sim | 1 | — |
| `q6dsr` | q6 | fp32 | fp32 | estocástico | incremento | sim | 1 | — |
| `q5dsr` | q5 | fp32 | fp32 | estocástico | incremento | sim | 1 | — |
| `q4dsr` | q4 | fp32 | fp32 | estocástico | incremento | sim | 1 | — |
| `oz64` | fp64 | fp32-ozaki | int64 | ao mais próximo | absoluta | não | 8 | emulado |

## Fletcher

| Id | Campo | Tile | Cálculo | Acumulação | Modelo | Arredondamento | B/ponto no dispositivo | FMA contraído | FP64 |
|---|---|---|---|---|---|---|---:|---|---|
| `fp64` | fp64 | fp64 | fp64 | fp64 | fp64 | ao mais próximo | 116 | sim | nativo |
| `fp32` | fp32 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 60 | sim | — |
| `fp16s` | fp16 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 52 | sim | — |
| `bf16s` | bf16 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 52 | sim | — |
| `bf16` | bf16 | bf16 | bf16 | bf16 | bf16 | ao mais próximo | 32 | sim | — |
| `fp8e4m3s` | fp8-e4m3 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 48 | sim | — |
| `fp8e5m2s` | fp8-e5m2 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 48 | sim | — |
| `fp32mbf16` | fp32 | fp32 | fp32 | fp32 | bf16 | ao mais próximo | 40 | sim | — |
| `fp16smbf16` | fp16 | fp32 | fp32 | fp32 | bf16 | ao mais próximo | 32 | sim | — |
| `bf16smbf16` | bf16 | fp32 | fp32 | fp32 | bf16 | ao mais próximo | 32 | sim | — |
| `fp16ssr` | fp16 | fp32 | fp32 | fp32 | fp32 | estocástico | 52 | sim | — |
| `bf16ssr` | bf16 | fp32 | fp32 | fp32 | fp32 | estocástico | 52 | sim | — |
| `fp8e4m3z` | fp8-e4m3 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 48 | sim | — |
| `fp8e4m3zsr` | fp8-e4m3 | fp32 | fp32 | fp32 | fp32 | estocástico | 48 | sim | — |
| `fp8e5m2z` | fp8-e5m2 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 48 | sim | — |
| `fp8e5m2zsr` | fp8-e5m2 | fp32 | fp32 | fp32 | fp32 | estocástico | 48 | sim | — |
| `fp7e3m3z` | fp7-e3m3 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 48 | sim | — |
| `fp7e3m3zsr` | fp7-e3m3 | fp32 | fp32 | fp32 | fp32 | estocástico | 48 | sim | — |
| `fp6e2m3z` | fp6-e2m3 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 48 | sim | — |
| `fp6e2m3zsr` | fp6-e2m3 | fp32 | fp32 | fp32 | fp32 | estocástico | 48 | sim | — |
| `fp6e3m2z` | fp6-e3m2 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 48 | sim | — |
| `fp6e3m2zsr` | fp6-e3m2 | fp32 | fp32 | fp32 | fp32 | estocástico | 48 | sim | — |
| `fp5e2m2z` | fp5-e2m2 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 48 | sim | — |
| `fp5e2m2zsr` | fp5-e2m2 | fp32 | fp32 | fp32 | fp32 | estocástico | 48 | sim | — |
| `fp5e3m1z` | fp5-e3m1 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 48 | sim | — |
| `fp5e3m1zsr` | fp5-e3m1 | fp32 | fp32 | fp32 | fp32 | estocástico | 48 | sim | — |
| `fp4e2m1z` | fp4-e2m1 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 48 | sim | — |
| `fp4e2m1zsr` | fp4-e2m1 | fp32 | fp32 | fp32 | fp32 | estocástico | 48 | sim | — |
| `q32` | q32 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 60 | sim | — |
| `q16` | q16 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 52 | sim | — |
| `q16sr` | q16 | fp32 | fp32 | fp32 | fp32 | estocástico | 52 | sim | — |
| `q12sr` | q12 | fp32 | fp32 | fp32 | fp32 | estocástico | 52 | sim | — |
| `q8` | q8 | fp32 | fp32 | fp32 | fp32 | ao mais próximo | 48 | sim | — |
| `q8sr` | q8 | fp32 | fp32 | fp32 | fp32 | estocástico | 48 | sim | — |
| `q6sr` | q6 | fp32 | fp32 | fp32 | fp32 | estocástico | 48 | sim | — |
| `q5sr` | q5 | fp32 | fp32 | fp32 | fp32 | estocástico | 48 | sim | — |
| `q4sr` | q4 | fp32 | fp32 | fp32 | fp32 | estocástico | 48 | sim | — |
| `dw32` | dw32 | dw32 | dw32 | dw32 | fp32 | ao mais próximo | 76 | não | emulado |

## Métricas registradas em cada execução

`runs.csv` tem 141 colunas, com a tabela detalhada e os dados brutos ao lado de cada execução (`result.json`, `nvml_samples.csv`).

| Grupo | O que responde | Colunas |
|---|---|---|
| Identificação e desenho | como a execução se liga ao desenho experimental | `run_order`, `seed`, `application`, `precision`, `workload_id`, `replicate`, `accuracy`, `expected_fit`, `design_row`, `attempt`, `run_id`, `campaign_id`, `hostname` |
| Situação e interferência | se a execução valeu: outros processos na GPU, temperatura inicial, CPUs e clock | `status`, `contaminated`, `exit_code`, `timed_out`, `start_utc`, `end_utc`, `runner_wall_s`, `concurrent_apps_before`, `concurrent_apps_after`, `concurrent_app_names`, `concurrency_wait_s`, `start_temp_c`, `temp_wait_s`, `cpu_affinity`, `sm_clock_as_expected` |
| Configuração | malha, passos e o que cada precisão faz | `nx`, `ny`, `nz`, `steps`, `cells`, `cell_updates`, `input`, `precision_storage`, `precision_compute`, `precision_accumulation`, `precision_tile`, `precision_model`, `storage_scaled`, `fp64_kind`, `rounding`, `update_form`, `host_memory`, `dt_scale`, `absorb`, `sx`, `sy`, `sz`, `updated_points_per_step`, `snapshot_copies`, `warmup_ms` |
| Tempos | tempo total, kernels, transferências, alocação e preparação (s) | `time_total_s`, `alloc_s`, `h2d_s`, `kernel_region_s`, `kernel_region_host_s`, `kernel_sum_s`, `d2h_s`, `free_s`, `context_init_s`, `warmup_s`, `warmup_load_s`, `warmup_load_launches`, `input_prep_s`, `model_build_s`, `propagate_host_sum_s`, `snapshot_d2h_s` |
| Movimentação de dados | bytes copiados entre host e GPU | `h2d_bytes`, `d2h_bytes`, `snapshot_count`, `snapshot_d2h_bytes` |
| Memória | alocada, por célula, tráfego mínimo, host e dispositivo | `mem_app_device_bytes`, `mem_storage_bytes_per_cell`, `mem_min_bytes_per_update`, `mem_host_buffer_bytes`, `mem_host_model_bytes`, `mem_host_pinned_bytes`, `mem_host_rss_peak_bytes`, `mem_cuda_free_before_alloc_bytes`, `mem_cuda_free_after_alloc_bytes`, `mem_cuda_total_bytes`, `nvml_mem_used_first_sample_bytes`, `nvml_mem_used_peak_bytes`, `nvml_proc_mem_peak_bytes` |
| NVML na região medida | utilização, temperatura, clock, potência e motivos de limitação | `nvml_available`, `nvml_n_samples_in_region`, `nvml_compute_procs_max_in_region`, `nvml_util_gpu_mean_pct`, `nvml_util_gpu_max_pct`, `nvml_temp_min_c`, `nvml_temp_max_c`, `nvml_sm_clock_min_mhz`, `nvml_sm_clock_max_mhz`, `nvml_power_max_mw`, `nvml_clock_event_reasons_union`, `nvml_sample_cost_mean_s` |
| GPU e build | identidade do hardware e do binário | `gpu_name`, `gpu_uuid`, `gpu_compute_capability`, `gpu_cuda_driver_version`, `gpu_cuda_runtime_version`, `gpu_multiprocessor_count`, `gpu_memory_bus_width_bits`, `gpu_l2_cache_bytes`, `gpu_nvml_max_sm_clock_mhz`, `gpu_nvml_max_mem_clock_mhz`, `build_git_commit`, `build_git_dirty`, `build_fmad`, `build_cuda_compiler`, `build_kernel_num_regs`, `build_kernel_local_bytes` |
| Saída | faixa do estado final, valores não finitos e saturados, hash | `run_dir`, `final_state_sha256`, `final_state_kept`, `reference_sha256`, `output_dtype`, `output_min`, `output_max`, `output_mean`, `output_nonfinite_count`, `output_saturated_count` |
| Acurácia em relação ao FP64 | erro L2 relativo, máximo, RMSE, médio, ULP e critérios por plano | `acc_relative_l2_error`, `acc_max_abs_error`, `acc_rmse`, `acc_mean_abs_error`, `acc_reference_max_abs`, `acc_max_abs_error_rel_reference_max`, `acc_max_abs_error_rel_running_plane_max`, `acc_max_abs_error_rel_running_plane_max_interior`, `acc_ulp_max`, `acc_ulp_mean`, `acc_ulp_p50`, `acc_ulp_p95`, `acc_ulp_p99`, `acc_ulp_percentiles_exact`, `acc_ulp_zero_count`, `acc_bitwise_equal`, `acc_nonfinite_candidate`, `acc_error` |

## Métricas derivadas na análise

Calculadas na Fase 2 (`analysis/`), a partir dos dados acima:

- vazão em MSamples/s e GSamples/s (`cell_updates` dividido pelo tempo total e pela região de kernels) e speedup em relação ao FP64;
- banda efetiva: tráfego mínimo × pontos ÷ região de kernels, e fração do pico teórico com o clock de memória observado;
- redução de memória em relação ao FP64, na contagem da aplicação e no pico NVML;
- fração do tempo em cópias, alocação e liberação; banda das cópias em GB/s;
- limites de erro: discretização e `compare_fp`, com o critério global e o por plano (DEC-024);
- dispersão e efeito de ordem: CV por célula, distância entre modos e correlação com o aquecimento;
- distribuição por replicação (histogramas) e erro por ponto em relação ao FP64 (DEC-029);
- erro relativo L2 ao longo da simulação (`propagation_error_by_step.csv`).
