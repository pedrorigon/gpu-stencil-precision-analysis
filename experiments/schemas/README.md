# Dicionário de dados da coleta (Fase 1)

Unidades: tempo em **segundos**, memória em **bytes**, temperatura em °C, clocks em MHz, potência em mW.
Valores ausentes ficam vazios no CSV (`NA` no R); nunca são preenchidos com estimativas.

## `result.json` (um por execução; esquema `hotspot3d_result/1`)
Gerado pelo próprio programa (`src/hotspot3d/hotspot3d_main.cu`). Seções:

| Seção | Conteúdo |
|---|---|
| `status`, `exit_code` | `ok`; ou `io_error` (4), `resource_unavailable` (5), `precondition_failed` (6). Erro CUDA sai com código 3 sem JSON |
| `config` | modo, precisões de armazenamento/cálculo/acumulação, malha, passos, `cells`, `cell_updates = cells × steps`, entrada, bloco/grade, aquecimento, intervalo NVML; `timing_comparable=false` no modo validate |
| `params` | coeficientes do modelo **como armazenados** no tipo de precisão (%.17g) e `cc_nonnegative` |
| `device` | descoberta CUDA: nome, UUID, PCI, CC, SMs, memória, L2, razão FP32/FP64, ECC, versões de driver/runtime |
| `nvml_device` | estado NVML: driver, persistência, display ativo, modo de computação, limite de potência, clocks máximos |
| `build` | commit Git e estado sujo no build, compilador, flags, arquiteturas, FMA, registradores/thread do kernel |
| `timing` | janelas definidas abaixo |
| `memory` | `app_device_bytes` (3 arrays) e `cudaMemGetInfo` antes/depois da alocação |
| `nvml` | resumo das amostras (detalhe em `nvml_samples.csv`) |
| `output` | min, max, média, soma e não finitos do estado final; passos dos checkpoints |
| `cpu_check` | (opcional) comparação com a referência CPU |

### Janelas de tempo (`timing`, DEC-007)
| Campo | Instrumento | Intervalo |
|---|---|---|
| `time_total_s` | `steady_clock` (host) | alocação → H2D → laço de kernels → D2H → liberação. **Exclui** criação de contexto, aquecimento, preparação da entrada e gravação de saídas |
| `alloc_s`, `free_s` | host | partes de `time_total_s` |
| `h2d_s`, `d2h_s` | `cudaEvent` | cópias com memória paginável (como no original); bytes em `h2d_bytes`/`d2h_bytes` |
| `kernel_region_s` | `cudaEvent` | do primeiro ao último lançamento dos `steps` kernels (tempo decorrido na GPU) |
| `kernel_region_host_s` | host | laço de lançamentos + sincronização (comparável ao “Time” do original) |
| `kernel_sum_s`, `per_step_s` | `cudaEvent` por passo | só com `--per-step-events`, que acrescenta eventos ao laço |
| `context_init_s`, `warmup_s`, `input_prep_s` | host | fora de `time_total_s`, registrados para auditoria |
| `warmup_load_s`, `warmup_load_launches` | host | aquecimento por tempo (`config.warmup_ms`, DEC-020): o próprio kernel em buffers descartáveis do tamanho do problema, antes de `time_total_s` |

A soma das partes **não** é igual a `time_total_s` por construção (há sincronizações e chamadas de API entre elas).

## `nvml_samples.csv`
Uma linha por amostra da thread NVML (padrão a cada 20 ms): `t_s` (desde o início do processo), `cost_s`
(custo das chamadas NVML da amostra), `mem_used_bytes` (dispositivo inteiro), `proc_mem_bytes` (este
processo; −1 se indisponível), `n_compute_procs` (>1 indica concorrência), utilização (%), temperatura,
clocks SM/memória, potência, `clock_event_reasons` (bitmask NVML). Utilização NVML é a fração de tempo com
algum kernel ativo no período interno do driver, **não** ocupação de SM.

## `accuracy.json` (`stencil_compare/1`, DEC-010)
Candidato × referência FP64 do mesmo workload. `relative_l2_error = ‖c−r‖₂/‖r‖₂` (somas compensadas em
double; `null` se ‖r‖₂ = 0), `max_abs_error` e sua posição `(x,y,z)`, `rmse`, `mean_abs_error`. ULP no formato
do candidato, com a referência arredondada para esse formato (round-to-nearest-even): `ulp_max`, `ulp_mean`,
`ulp_p50/p95/p99` (exatos até 4095 ulp; acima, limite inferior do balde log2 e `ulp_percentiles_exact=false`),
histograma. Não finitos contados à parte e excluídos das normas.

## `runs.csv` (uma linha por tentativa)
- Colunas do desenho (`run_order`, `design_row`, `application`, `precision`, `workload_id`, `replicate`, `seed`).
- Execução: `attempt`, `run_id`, `status`, `contaminated`, `exit_code`, `timed_out`, `start_utc`, `end_utc`,
  `runner_wall_s`, `concurrent_apps_before/after`, `concurrent_app_names`, `concurrency_wait_s`,
  `start_temp_c` e `temp_wait_s` (temperatura da GPU antes da execução e espera opcional, DEC-021),
  `cpu_affinity` (CPUs em que o processo foi fixado).
- Resultado achatado de `result.json`: colunas sem prefixo (config e timing), `mem_*`, `nvml_*`, `gpu_*`,
  `build_*`, `output_*`; acurácia `acc_*`; hashes `final_state_sha256`, `reference_sha256`.

**Binários (DEC-015):** estados finais, referências e checkpoints (`*.bin`) não são versionados e, com a
configuração padrão (`keep_state_max_bytes = 0`), nem são mantidos após a coleta: a acurácia é calculada antes
da remoção e fica o SHA-256 (`final_state.bin.sha256`; coluna `final_state_kept = False`). Como os estados são
reproduzíveis bit a bit no mesmo binário e GPU, o hash permite verificar uma reexecução.

**Tentativa contaminada:** outro processo de computação apareceu na GPU antes, durante (`nvml_compute_procs_max_in_region > 1`)
ou logo após a execução. É preservada e a linha do desenho é reexecutada até `max_attempts`. Processos
**gráficos** não entram nessa verificação; o diagnóstico abaixo mede seu efeito.

**Controles de hardware (DEC-021):** `environment/controls_{start,end}_<sessão>.json` guardam a saída de
`environment/hpc_controls.sh status` (governor, boost, frequências, estados ociosos, persistence mode, modo de
computação, clocks, processos na GPU); as diferenças em relação a `controls.expect` da plataforma ficam em
`campaign.json` (`sessions[].controls_start/controls_end`). O inventário também traz `affinity.txt` (máscara de
afinidade herdada), `hpc_controls.txt` e `xrandr.txt`.

**Retomada (`--resume`):** exige desenho, workloads e plataforma idênticos aos de `inputs/` (SHA-256); cada
sessão é registrada em `campaign.json` (`sessions`, com seleção e argumentos). Tentativas sem linha em `runs.csv`
(interrompidas) são preservadas e a numeração continua (`_a2`, ...).

## `warmup.csv`
Aquecimento no início de **cada sessão** (fora do desenho), com a configuração da primeira linha pendente:
`session`, `warmup`, `workload_id`, `precision`, `exit_code`, `start_utc`, `end_utc`, `runner_wall_s`; diretórios
`warmup/s<sessão>_<k>/`.

## Evolução do erro (`experiments/runner/accuracy_evolution.py`)
`data/raw/accuracy_<workload>_<host>_<UTC>Z/`: `campaign.json`, inventário, `fp64/` e `<precisão>/` (stdout,
`result.json`, `accuracy_<passo>.json`), `accuracy_evolution.csv` (uma linha por precisão × passo sincronizado,
com as métricas de `stencil_compare`) e `checkpoints.sha256` (os checkpoints binários são apagados após a
comparação). Execução única por precisão: os estados são determinísticos.

## Diagnóstico de interferência (`experiments/runner/interference_check.py`)
`data/raw/interference_<host>_<UTC>Z/`: `campaign.json`, inventário e `controls_{start,end}.json` (inclui
`xrandr.txt` e os processos gráficos, tipo G, em `nvidia-smi-q.txt`), `runs.csv` (`order`, `repetition`,
`precision`, `warmup_ms`, `nvml_interval_ms`, `steps`, `run_id`, `run_dir`, `exit_code`, `timed_out`, `start_utc`,
`end_utc`, `runner_wall_s`, `start_temp_c`, `cpu_affinity`, `concurrent_apps_before/after`, `contaminated`) e
`runs/<ordem>_<precisão>_w<aquecimento>_nvml<ms>_r<rep>/` (diagnósticos anteriores à DEC-020 não têm `w`) com
`result.json`, cuja `timing.per_step_s` traz a duração de cada passo (um evento CUDA por passo). Picos e regime
de clock são calculados na Fase 2 (`analysis/hotspot3d_pilot.Rmd`, parâmetro `interference`).
