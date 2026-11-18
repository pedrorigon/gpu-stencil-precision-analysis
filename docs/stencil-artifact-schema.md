# Dicionário de dados da coleta (Fase 1)

This page describes native stencil data and the historical DEC-041 collection envelopes. Those envelopes and commands remain available at `c216ebc`. Active campaigns publish them where applicable inside verified session receipts. See the [ReproHPC execution contract](reprohpc-integration.md) for the current plan and consolidation commands.

Unidades: tempo em **segundos**, memória em **bytes**, temperatura em °C, clocks em MHz, potência em mW.
Valores ausentes ficam vazios no CSV (`NA` no R); nunca são preenchidos com estimativas.

## `result.json` (um por execução; esquema `hotspot3d_result/1`)
Gerado pelo próprio programa (`src/hotspot3d/hotspot3d_main.cu`). Seções:

| Seção | Conteúdo |
|---|---|
| `status`, `exit_code` | `ok`; ou `io_error` (4), `resource_unavailable` (5), `precondition_failed` (6). Erro CUDA sai com código 3 sem JSON |
| `config` | modo, estratégia (`precision`, `precision_description`) e formatos de armazenamento/cálculo/acumulação (DEC-004), `kernel` (original ou misto), `coefficients_computed_in`, FP8: `storage_scaled`, `storage_codec` (escala e deslocamento de temperatura e potência) e `storage_headroom`; `host_memory` (DEC-023), `dt_scale` (DEC-024), malha, passos, `cells`, `cell_updates = cells × steps` (DEC-025), entrada, bloco/grade, aquecimento, intervalo NVML; `timing_comparable=false` no modo validate |
| `params` | coeficientes do modelo **como armazenados** no tipo de precisão (%.17g), `in_compute_format` (arredondados para o formato de cálculo) e `cc_nonnegative` |
| `device` | descoberta CUDA: nome, UUID, PCI, CC, SMs, memória, L2, razão FP32/FP64, ECC, versões de driver/runtime |
| `nvml_device` | estado NVML: driver, persistência, display ativo, modo de computação, limite de potência, clocks máximos |
| `build` | commit Git e estado sujo no build, compilador, flags, arquiteturas, FMA, registradores/thread do kernel |
| `timing` | janelas definidas abaixo |
| `memory` | `app_device_bytes` (3 arrays), `storage_bytes_per_cell`, `cudaMemGetInfo` antes/depois da alocação; `min_bytes_per_update` (tráfego mínimo de memória global por célula e passo: 3 × armazenamento); no host, `host_buffer_bytes` (buffers das cópias), `host_pinned_bytes` (fixados; 0 com memória paginável) e `host_rss_peak_bytes` (pico residente do processo) — DEC-027 |
| `nvml` | resumo das amostras (detalhe em `nvml_samples.csv`), inclusive a energia na região pela integral da potência (`energy_integrated_region_mj`), o contador de energia da NVML na janela da amostragem (`energy_counter_window_mj`, `energy_window_s`), potência média, utilização da memória, clock de memória e temperatura média |
| `host_usage` | uso de CPU e eventos do sistema pelo processo inteiro (`getrusage`, lido ao final): CPU de usuário e de sistema, faltas de página, trocas de contexto |
| `output` | `dtype` do estado gravado, min, max, média, soma, não finitos e, em FP8, `saturated_count` do estado final (decodificado); passos dos checkpoints |
| `cpu_check` | (opcional) comparação com a referência CPU |

### Janelas de tempo (`timing`, DEC-007)
| Campo | Instrumento | Intervalo |
|---|---|---|
| `time_total_s` | `steady_clock` (host) | alocação → H2D → laço de kernels → D2H → liberação. **Exclui** criação de contexto, aquecimento, preparação da entrada e gravação de saídas |
| `alloc_s`, `free_s` | host | partes de `time_total_s` |
| `h2d_s`, `d2h_s` | `cudaEvent` | cópias com memória fixada (padrão) ou paginável, como no original (`config.host_memory`, DEC-023); bytes em `h2d_bytes`/`d2h_bytes` |
| `kernel_region_s` | `cudaEvent` | do primeiro ao último lançamento dos `steps` kernels (tempo decorrido na GPU) |
| `kernel_region_host_s` | host | laço de lançamentos + sincronização (comparável ao “Time” do original) |
| `kernel_sum_s`, `per_step_s` | `cudaEvent` por passo | só com `--per-step-events`, que acrescenta eventos ao laço |
| `context_init_s`, `warmup_s`, `input_prep_s` | host | fora de `time_total_s`, registrados para auditoria |
| `warmup_load_s`, `warmup_load_launches` | host | aquecimento por tempo (`config.warmup_ms`, DEC-020): o próprio kernel em buffers descartáveis do tamanho do problema, antes de `time_total_s` |

A soma das partes **não** é igual a `time_total_s` por construção (há sincronizações e chamadas de API entre elas).

## `final_state.json` (descritor `stencil_state/1`, ao lado de cada `final_state.bin` e checkpoint)
`dtype` (`f64`, `f32`, `f16`, `bf16`, `e4m3`, `e5m2`), `endianness`, `layout` (C-order [z][y][x], x mais rápido),
`nx`, `ny`, `nz` (no Fletcher, a malha completa sx, sy, sz), `step`, `run_id`; em FP8, `scale`, `offset` e
`encoding` (valor = armazenado / scale + offset). No Fletcher, `interior_border` = bord + absorb, as células de cada
face fora do domínio físico (opcional; ausente nos estados anteriores à DEC-046). O runner lê o formato, a codificação
e a borda daqui para a acurácia.

## `result.json` do Fletcher (esquema `fletcher_result/1`, modo instrumentado; DEC-019)
Mesmas seções e nomes do HotSpot3D quando o significado é o mesmo. Diferenças:
- `config`: política (`precision`) e tipos `precision_storage` (campos de onda), `precision_tile` (ladrilho na
  memória compartilhada), `precision_compute` (= `precision_accumulation`) e `precision_model` (coeficientes por
  ponto); `nx/ny/nz` (domínio), `absorb`, `bord`, `sx/sy/sz` (malha completa), `updated_points_per_step` e
  `cell_updates` = (sx − 2·bord)(sy − 2·bord)(sz − 2·bord) × passos (DEC-025), `dx/dy/dz`, `dt`, `tmax`,
  `source_index`, `medium` (vp, ε, δ, θ, φ), `block`, `write_data`.
- `timing`: `model_build_s` (construção do modelo no host, fora do total), `alloc_s`, `h2d_s` (eventos),
  `kernel_region_s` (eventos em torno do laço de tempo do original: inserção da fonte e propagação, 2 lançamentos
  por passo, com as sincronizações do original), `kernel_region_host_s`, `propagate_host_sum_s` (soma do tempo de
  host de cada `propagate()`, análogo ao `t_propagate` do original), `d2h_s` (estado final p), `free_s`,
  `time_total_s` = alocação + H2D + região (host) + D2H + liberação (o aquecimento precisa do modelo alocado, por
  isso as janelas são somadas), `warmup_load_s`, `kernel_launches`.
- `build`: registradores e memória local (spill) do kernel de propagação; `fmad` = padrão do nvcc.
- `memory`: `app_device_bytes` (10 coeficientes, campos p e q, buffer de saída), `min_bytes_per_update` (6 × campo
  + 10 × modelo), `host_pinned_bytes` (buffer fixado dos instantâneos, n × 4 B), `host_model_bytes` (modelo no
  host, liberado após o envio) e `host_rss_peak_bytes` (DEC-027).
- Cópias periódicas do instantâneo (só com `WRITE_DATA=1` ou `--snapshot-copies`, que reproduz o laço original;
  `config.snapshot_copies`): `timing.snapshot_count`, `snapshot_d2h_s` (relógio do host: extração + cópia
  síncrona) e `snapshot_d2h_bytes` (n × 4 por cópia), dentro da região medida; `kernel_launches` as inclui.
- `output`: estatísticas de p (decodificado) e `receivers_file`.
- `receivers.csv` (só `--mode validate` com `--receivers`): `step`, `t_s` e p em cada ponto pedido, a cada passo.

## Sessão isolada local (`environment/isolated_session.sh`, DEC-021)
`data/raw/session_<host>_<UTC>Z/`: `session.json` (controles aplicados, CPUs de medição e as demais, SMT,
irqbalance, ambiente gráfico, trava de clock observada, código da campanha e diretórios criados), `session.log`,
`controls_before.txt`/`controls_after.txt` (`hpc_controls.sh status`), arquivos de estado e afinidades de
interrupção anteriores, `platform.json` da sessão (copiada para cada campanha) e as sondas `clock_probe/` e
`clock_verify_<n>/` (`experiments/runner/clock_probe.py`: `probe.csv` por execução — clock SM mínimo e máximo nas
amostras da região após o primeiro segundo, amostras usadas, motivos de limitação, temperatura, potência —,
`supported_clocks.csv` e `result.json` com a trava sugerida ou a verificação).

## `nvml_samples.csv`
Uma linha por amostra da thread NVML (padrão a cada 20 ms): `t_s` (desde o início do processo; a janela do resumo
em `result.json` é `nvml.region_start_s`–`region_end_s`, na mesma escala), `cost_s`
(custo das chamadas NVML da amostra), `mem_used_bytes` (dispositivo inteiro), `proc_mem_bytes` (este
processo; −1 se indisponível), `n_compute_procs` (>1 indica concorrência), utilização (%), temperatura,
clocks SM/memória, potência, `clock_event_reasons` (bitmask NVML). Utilização NVML é a fração de tempo com
algum kernel ativo no período interno do driver, **não** ocupação de SM.

## `accuracy.json` (`stencil_compare/1`, DEC-010)
Candidato × referência FP64 do mesmo workload, em valores decodificados (formato, escala e deslocamento de cada
lado vêm do descritor do estado). `relative_l2_error = ‖c−r‖₂/‖r‖₂` (somas compensadas em double; `null` se
‖r‖₂ = 0), `max_abs_error` e sua posição `(x,y,z)`, `rmse`, `mean_abs_error`, `reference_max_abs`,
`max_abs_error_rel_reference_max` (erro máximo / maior |referência|) e `max_abs_error_rel_running_plane_max` (o
critério de `compare_fp.py` do Fletcher: erro relativo ao maior |referência| acumulado por plano z; DEC-024). Com a
borda do descritor (`--interior-border`), também `interior_border`, `n_compared_interior` e
`max_abs_error_rel_running_plane_max_interior`, o mesmo critério só no domínio físico, que decide a aceitação do
Fletcher (DEC-046). ULP no
formato de armazenamento do candidato, com a referência codificada como ele (arredondamento ao par; mesma escala,
deslocamento e saturação): `ulp_max`, `ulp_mean`, `ulp_p50/p95/p99` (exatos até 4095 ulp; acima, limite inferior
do balde log2 e `ulp_percentiles_exact=false`), `ulp_zero_count`, histograma. Não finitos contados à parte e
excluídos das normas.

## `runs.csv` (uma linha por tentativa)
- Colunas do desenho (`run_order`, `design_row`, `application`, `precision`, `workload_id`, `replicate`, `seed`).
- Execução: `attempt`, `run_id`, `status`, `contaminated`, `exit_code`, `timed_out`, `start_utc`, `end_utc`,
  `runner_wall_s`, `concurrent_apps_before/after`, `concurrent_app_names`, `concurrency_wait_s`,
  `start_temp_c` e `temp_wait_s` (temperatura da GPU antes da execução e espera opcional, DEC-021),
  `cpu_affinity` (CPUs em que o processo foi fixado).
- Resultado achatado de `result.json`: colunas sem prefixo (config e timing), `mem_*`, `nvml_*`, `gpu_*`,
  `build_*`, `output_*`; acurácia `acc_*` (`acc_error` quando não pôde ser calculada); hashes
  `final_state_sha256`, `reference_sha256`; `sm_clock_as_expected` (clock SM da região igual a
  `controls.expect_sm_clock_mhz`; vazio sem trava; DEC-021). Do dispositivo, para o pico teórico de banda:
  `gpu_memory_bus_width_bits`, `gpu_l2_cache_bytes`, `gpu_multiprocessor_count` e, da NVML,
  `gpu_nvml_max_mem_clock_mhz`/`gpu_nvml_max_sm_clock_mhz`.

**`campaign.json`:** desenho, plataforma, `binary_sha256` (por aplicação:estratégia), `workloads_sha256` (por
catálogo), `git` (commit, alterações não registradas) e `build_git` (commit e estado do build), `environment`
(SHA-256 de `flake.nix`/`flake.lock`, revisão do nixpkgs, `IN_NIX_SHELL`, `STENCIL_ENV_TAG`, `STENCIL_IMAGE`,
contêiner; DEC-026), dispositivo, afinidade, ambiente fixo e `sessions` (com controles e estado da árvore).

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

**Sob o ReproHPC (DEC-060):** quando a plataforma traz `controls.reprohpc_record`, cada ensaio é uma campanha
de uma linha, e o worker é dono da sessão. O ensaio não copia `inputs/`, `binaries/` nem `sources.tar.gz`:
`campaign.json` guarda `inputs_sha256`, `binary_sha256` e `strategy_registry_sha256`, com
`frozen_binaries` e `source_archive` nulos. Os binários publicados uma vez por sessão (artefatos preparados) e a
revisão da fonte registrada pelo ReproHPC sustentam a proveniência.

## Desenho v2 (DEC-041): layout, repetições, energia, checksum, validade e evolução do erro

**Layout.** Cada execução grava em `results/raw/<commit7>-<experimento>-<nó>-<UTC>/` (`common.raw_id`; experimento =
`experiment` do `.meta.json` do desenho, como `factorial-full`, ou o nome da ferramenta: `interference`,
`error-limits`, `clock-probe`, `investigation`, `session`), imutável depois que a execução termina; a retomada continua
a pasta mais recente do mesmo commit, experimento e nó (`common.find_raw`). O que a análise produz vai para
`results/processed/<id>/`, com `inputs.json` (origens e SHA-256): uma análise de vários nós tem identificador sem nó
(`<commit7>-consolidation-<UTC>`, `<commit7>-factorial-analysis-<UTC>`). As campanhas anteriores ficam em `data/raw`.

**`result.json`, campos novos (as duas aplicações).**

| Campo | Significado |
|---|---|
| `config.min_region_s`, `config.max_repetitions` | `--min-region-s`: a simulação inteira se repete, do mesmo estado inicial, até a soma dos tempos de kernel chegar a esse valor (teto `--max-repetitions`) |
| `timing.repetitions`, `kernel_region_repetitions_s` | número de repetições e o tempo de kernel (eventos CUDA) de cada uma |
| `timing.kernel_region_s` | a **primeira** repetição: a mesma medição de antes do DEC-041 |
| `timing.kernel_time_per_sim_s`, `_min_s`, `_max_s` | mediana, mínimo e máximo das repetições: a métrica primária da análise (docs/09) |
| `timing.kernel_region_total_s` | soma das repetições: a região conferida contra `min_region_s` (motivo `region_short` abaixo de 95%) |
| `timing.region_wall_s` | a região inteira no relógio do host, com as repetições e as restaurações do estado inicial |
| `timing.repetition_restore_s`, `repetitions_extra_host_s`, `repetitions_capped` | tempo das restaurações (fora dos eventos), duração das repetições extras e se o teto foi atingido antes da região mínima |
| `timing.time_total_s` | continua sendo **uma** simulação: no HotSpot3D, a região do host menos as repetições extras e as leituras do contador de energia (`time_total_excluded_s`); no Fletcher, a soma das janelas da primeira repetição |
| `nvml.energy_region_mj`, `energy_region_s` | contador de energia da NVML lido logo antes do primeiro lançamento e logo depois da sincronização do último, fora de todas as janelas de tempo; `null` sem suporte. Inclui as restaurações entre repetições. Energia por simulação ≈ `energy_region_mj / repetitions`; a duração mínima confiável vem do experimento M1 |
| `nvml.power_instant_max_mw`, `power_instant_mean_mw` | potência instantânea (`NVML_FI_DEV_POWER_INSTANT`), ao lado da média de 1 s de `power_mw`; −1 sem suporte. Coluna `power_instant_mw` em `nvml_samples.csv` |
| `output.final_checksum` | 16 dígitos hexadecimais: soma, módulo 2^64, de splitmix64 de cada palavra de 8 bytes com a sua posição, sobre os bits do estado final (no Fletcher, p e q e as escalas por bloco), no host, sobre a cópia que a medição já faz (`src/common/repetitions.hpp`) |
| `output.post_sample_every`, `post_final_checksum`, `post_checksum_equal` | `--post-sample-every K`: depois da região medida e do NVML, uma simulação extra, sem medição, grava amostras do campo a cada K passos em `states/` (e `states_q/` com `--save-q`), as mesmas do modo validate com `--state-every K`; `post_checksum_equal` confere que ela termina no estado medido |

**`runs.csv`, colunas novas do executor v2.** `valid` (`True`, `False` ou vazio = desconhecido; a regra única de
`applications/shared/stencil/rowstate.py`), `invalid_reasons` (`status`, `contaminated`, `concurrency_unknown`, `no_samples`,
`sm_clock`, `mem_clock`, `power_limit`, `region_short`, separados por `;`), `retry_reason`, `failure_detail` (o status
original de uma falha ou, quando o executor nem lançou o programa, `launch_error: <erro do sistema>`; DEC-046);
`status` na taxonomia do desenho v2 (`ok`, `failed`, `timeout`, `failed_final`, `censored`,
`resource_unavailable`, `domain_unsupported`); `repetitions`, `kernel_time_per_sim_s` (`_min_s`, `_max_s`),
`kernel_region_total_s`, `region_wall_s`, `repetitions_capped`, `final_checksum`, `energy_region_mj`,
`energy_region_s`, `power_instant_max_mw`; acurácia dos campos p e q (`acc_*`, `acc_q_*`, com `acc_n_compared` e
`acc_nonfinite_reference`), `acc_criterion_metric` e `acc_criterion_pass` (critério da aplicação); nas linhas de
acurácia, `acc_checksum_match` (a simulação das amostras terminou no estado medido), `evolution_status` (`ok`,
`reference_missing`, `manifest_mismatch`, `compare_error`) e `evolution_rows`; `session`, `slurm_job_id`, `run_until`.

**`runs/<…>/evolution.csv`** (linhas de acurácia): identificação da linha (`run_order`, `replicate`, `application`,
`precision`, `workload_id`, `rounding_seed`), `field` (`temperature`; `p` ou `q`), `step`, `time_s` e as métricas do
`stencil_compare` da amostra contra a amostra da referência FP64 no mesmo passo (planos completos e volume a cada
`stride` pontos, em sequência: as métricas valem para esse conjunto). As amostras são removidas depois da comparação;
ficam `states/manifest.json` e `states.sha256`. Amostras a cada 1/10 dos passos (`accuracy_evolution.fraction` do
desenho), stride = ⌈maior dimensão / 32⌉; a referência FP64 (modo validate) usa os mesmos.

**`sentinels.csv`**: a execução sentinela fixa do desenho (`sentinel`), no início (`tag = start`) e no fim (`end`) de
cada sessão, fora do desenho: `session`, `tag`, `application`, `workload_id`, `precision`, `status`,
`failure_detail` (como em `runs.csv`), `valid`, `invalid_reasons` (a mesma regra), `contaminated`, as colunas de tempo
e NVML de `runs.csv` e `run_dir`. O binário da sentinela entra nos binários congelados da campanha (`binaries/`),
mesmo quando nenhuma linha selecionada é da aplicação dela (DEC-046).

**Consolidação** (`shards.py consolidate`): `runs_all.csv` (união das colunas, com `node`, `campaign` e
`final_attempt`), `evolution_all.csv`, `sentinels_all.csv`, `validation_all.csv`, `consolidation.json` (manifestos
conferidos, ausentes listados) e `inputs.json`. O contrato que a análise exige está em
`analysis/factorial/contrato_colunas.csv`.

**Investigação** (`run_investigation.py`, DEC-041): `investigation.csv` (uma linha por linha do desenho: modo,
papel, gatilhos, status, pasta, critério, erro, evolução, lançamentos perfilados) e, por linha, os recibos em
`investigation/`, `profiles/` e `validation/temporal_limits/`; nada é medição de desempenho.

## `warmup.csv`
Aquecimento no início de **cada sessão** (fora do desenho), com a configuração da primeira linha pendente:
`session`, `warmup`, `workload_id`, `precision`, `exit_code`, `start_utc`, `end_utc`, `runner_wall_s`; diretórios
`warmup/s<sessão>_<k>/`.

## Evolução do erro (`applications/shared/stencil/accuracy_evolution.py`)
`data/raw/accuracy_<workload>_<host>_<UTC>Z/`: `campaign.json`, inventário, `fp64/` e `<precisão>/` (stdout,
`result.json`, `accuracy_<passo>.json`), `accuracy_evolution.csv` (uma linha por precisão × passo sincronizado,
com as métricas de `stencil_compare`) e `checkpoints.sha256` (os checkpoints binários são apagados após a
comparação). Execução única por precisão: os estados são determinísticos.

## Limites de erro (`applications/shared/stencil/error_limits.py`, DEC-024)
`data/raw/error_limits_<host>_<UTC>Z/`: `campaign.json` (workloads, esquemas: ordem temporal teórica, escala de
amplitude por divisão de dt, tolerância da aplicação e a métrica a que se aplica), inventário, `<workload>/dt_div{1,2,4}/`
(execuções FP64 em modo validate) e `comparison_<k>_<k+1>.json`, `states.sha256` e `error_limits.csv`: uma linha por
par de níveis consecutivos (`level_coarse`, `dt_coarse`, `steps_coarse`, `dt_fine`, `steps_fine`,
`reference_scale`) com as métricas de `stencil_compare` (candidato: nível mais grosso; referência: o mais fino,
dividido pela escala). Ordem observada e extrapolação de Richardson: Fase 2 (`analysis/precision_tradeoff.Rmd`).

## Tráfego dos kernels (`applications/shared/stencil/kernel_profile.py`, DEC-027)
`data/raw/kernel_profile_<host>_<UTC>Z/`: `campaign.json` (métricas, kernels, lançamentos ignorados e medidos,
versão do ncu, binários, identidade do ambiente), inventário, `<workload>/<estratégia>/` (saída do ncu, `app/`
com o `result.json` da execução perfilada, `ncu_raw.csv`, SHA-256 do relatório binário `.ncu-rep`, que não é
versionado) e `kernel_profile.csv`: uma linha por lançamento medido (`status = ok`) ou por tentativa sem medição
(`counter_permission_denied`, `timeout`, `ncu_error_<código>`), com `updated_points_per_launch`,
`min_bytes_per_update` e as métricas do ncu em unidades base (`kernel_profile_units.json`).

## Diagnóstico de interferência (`experiments/runner/interference_check.py`)
`data/raw/interference_<host>_<UTC>Z/`: `campaign.json`, inventário e `controls_{start,end}.json` (inclui
`xrandr.txt` e os processos gráficos, tipo G, em `nvidia-smi-q.txt`), `runs.csv` (`order`, `repetition`,
`precision`, `warmup_ms`, `nvml_interval_ms`, `steps`, `run_id`, `run_dir`, `exit_code`, `timed_out`, `start_utc`,
`end_utc`, `runner_wall_s`, `start_temp_c`, `cpu_affinity`, `concurrent_apps_before/after`, `contaminated`) e
`runs/<ordem>_<precisão>_w<aquecimento>_nvml<ms>_r<rep>/` (diagnósticos anteriores à DEC-020 não têm `w`) com
`result.json`, cuja `timing.per_step_s` traz a duração de cada passo (um evento CUDA por passo). Picos e regime
de clock são calculados na Fase 2 (`analysis/hotspot3d_pilot.Rmd`, parâmetro `interference`).
