# Dicionário de dados da coleta (Fase 1)

This page describes native stencil data and the historical DEC-041 collection envelopes. Those envelopes and commands remain available at `c216ebc`. Active campaigns publish them where applicable inside verified session receipts. See the [ReproHPC execution contract](reprohpc-integration.md) for the current plan and consolidation commands.

Unidades: tempo em **segundos**, memória em **bytes**, temperatura em °C, clocks em MHz, potência em mW.
Valores ausentes ficam vazios no CSV (`NA` no R); nunca são preenchidos com estimativas.

## `result.json` (um por execução; esquema `hotspot3d_result/1`)
Gerado pelo próprio programa (`applications/hotspot3d/hotspot3d_main.cu`). Seções:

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

## Proveniência e tabelas de uma tentativa

O caminho do recibo ReproHPC identifica a alocação. Em cada publicação, o plano `plan.csv` e os metadados de preparação em `preparation/001/` ligam a definição e o catálogo à identidade nativa. O diretório `trials/<trial-id>/stencil/` agrega `campaign.json`, `runs.csv`, `MANIFEST.sha256` e os arquivos de cada tentativa em `runs/`. Retentativas do framework permanecem no caminho declarado em `attempt_path`. O manifesto da publicação cobre também os arquivos de preparação, controles, telemetria e logs.

| Entrada | Papel |
|---|---|
| `runs.csv` | Uma linha por tentativa nativa. Inclui estratégia, implementação, semente, validade, tempos, recursos, campos, relógios e motivo de falha |
| `result.json` | Tempos e métricas nativas detalhadas, com configuração numérica e de build |
| `accuracy_p.json`, `accuracy_q.json` ou `accuracy_temperature.json` | Comparação contra FP64 dos campos selecionados pelo protocolo |
| `states/` e `states_q/` | Manifestos de amostragem, passos, coordenadas e SHA-256. Arquivos binários são retidos quando o protocolo solicita |
| `evolution.csv` | Comparação por passo sincronizado contra a referência FP64 |
| `refinement.json` ou `profile.ncu-rep` | Evidência separada do tempo medido para refinamento ou perfil de kernels |

## Tabelas de análise

`reprohpc experiment analyze --analysis diagnostics` produz tentativas, observações, sessões e reconciliação no formato do framework. `factorial-input` acrescenta a identidade nativa e consolida `planned.csv`, `runs_all.csv`, `evolution_all.csv` e `consolidation.json` a partir das mesmas publicações verificadas. As linhas aceitas são selecionadas conforme os critérios do estudo. As demais permanecem disponíveis para auditoria. [Contrato de colunas](../analysis/factorial/columns.csv) · [Plano de análise](09-plano-de-analise.md)
