#!/usr/bin/env Rscript
# Dados sintéticos no formato do contrato (docs/09 §11; analysis/factorial/columns.csv) para testar a análise
# do fatorial sem GPU. Os efeitos são conhecidos e gravados ao lado dos dados:
#   log T = log T_FP64(carga) + nó + efeito(estratégia) + ganho de memória(estratégia) × z(carga) + desvio(estratégia, nó)
#           + bloco + sessão + resíduo,
# com z = 0, 0,5 e 1 da menor para a maior carga (interação estratégia × carga, H3). Fora do modo --clean, o gerador
# acrescenta o que a análise precisa tratar: tentativas inválidas (motivos) e de validade desconhecida seguidas de
# repetição válida, falha final, censura, memória insuficiente, domínio não suportado, atípicos, não finitos e saturação.
# NÃO são medições: servem só aos testes (tests/analysis/test_factorial_analysis.py).
#
# Uso: Rscript tests/analysis/fixtures/simulate_runs.R --output <pasta> [--seed 1] [--blocks 6] [--nodes tupi5,grace1]
#        [--blocks-per-session 2] [--clean] [--region-s 2]
# --region-s fixa a região mínima medida (2 s no protocolo original; 30 s pela DEC-085, com energia elegível). A integral
# da potência difere do contador em até 0,4%, por uma função determinística que não consome números aleatórios.
# Grava runs_all.csv, evolution_all.csv, planned.csv, verdade_razoes.csv e verdade.json.
suppressPackageStartupMessages({
  library(dplyr)
  library(tidyr)
  library(readr)
  library(purrr)
  library(tibble)
  library(jsonlite)
})

SIM_STRATEGIES <- tribble(
  ~application, ~precision, ~precision_storage, ~precision_compute, ~precision_accumulation, ~precision_tile, ~precision_model, ~storage_scaled, ~rounding, ~update_form, ~fp64_kind, ~efeito, ~ganho_memoria, ~erro_base,
  "hotspot3d", "fp64", "fp64", "fp64", "fp64", NA, "fp64", FALSE, "nearest", "absolute", "native", 1.00, 0.00, 0,
  "hotspot3d", "fp32", "fp32", "fp32", "fp32", NA, "fp32", FALSE, "nearest", "absolute", "n/a", 0.55, -0.10, 2e-6,
  "hotspot3d", "fp16s", "fp16", "fp32", "fp32", NA, "fp32", FALSE, "nearest", "absolute", "n/a", 0.50, -0.20, 4e-4,
  "hotspot3d", "bf16s", "bf16", "fp32", "fp32", NA, "fp32", FALSE, "nearest", "absolute", "n/a", 0.50, -0.20, 3e-3,
  "hotspot3d", "fp16", "fp16", "fp16", "fp16", NA, "fp16", FALSE, "nearest", "absolute", "n/a", 0.47, -0.20, 5e-2,
  "hotspot3d", "fp16a32", "fp16", "fp16", "fp32", NA, "fp16", FALSE, "nearest", "absolute", "n/a", 0.49, -0.20, 2e-3,
  "hotspot3d", "fp32d", "fp32", "fp32", "fp32", NA, "fp32", FALSE, "nearest", "delta", "n/a", 0.57, -0.10, 1e-6,
  "hotspot3d", "fp32dsr", "fp32", "fp32", "fp32", NA, "fp32", FALSE, "stochastic", "delta", "n/a", 0.62, -0.10, 8e-7,
  "hotspot3d", "fp16d", "fp16", "fp32", "fp32", NA, "fp32", TRUE, "nearest", "delta", "n/a", 0.52, -0.20, 1e-4,
  "hotspot3d", "fp16dsr", "fp16", "fp32", "fp32", NA, "fp32", TRUE, "stochastic", "delta", "n/a", 0.56, -0.20, 6e-4,
  "fletcher", "fp64", "fp64", "fp64", "fp64", "fp64", "fp64", FALSE, "nearest", NA, "native", 1.00, 0.00, 0,
  "fletcher", "fp32", "fp32", "fp32", "fp32", "fp32", "fp32", FALSE, "nearest", NA, "n/a", 0.52, -0.08, 1e-6,
  "fletcher", "fp16s", "fp16", "fp32", "fp32", "fp32", "fp32", FALSE, "nearest", NA, "n/a", 0.47, -0.15, 5e-3,
  "fletcher", "bf16s", "bf16", "fp32", "fp32", "fp32", "fp32", FALSE, "nearest", NA, "n/a", 0.47, -0.15, 4e-2,
  "fletcher", "bf16", "bf16", "bf16", "bf16", "bf16", "bf16", FALSE, "nearest", NA, "n/a", 0.40, -0.15, 3e-1,
  "fletcher", "fp16ssr", "fp16", "fp32", "fp32", "fp32", "fp32", FALSE, "stochastic", NA, "n/a", 0.50, -0.15, 3e-3,
  "fletcher", "fp8e4m3s", "fp8-e4m3", "fp32", "fp32", "fp32", "fp32", FALSE, "nearest", NA, "n/a", 0.45, -0.22, 5e-1,
  "fletcher", "fp8e4m3z", "fp8-e4m3", "fp32", "fp32", "fp32", "fp32", TRUE, "nearest", NA, "n/a", 0.46, -0.22, 5e-2,
  "fletcher", "fp8e4m3zsr", "fp8-e4m3", "fp32", "fp32", "fp32", "fp32", TRUE, "stochastic", NA, "n/a", 0.49, -0.22, 3e-2,
  "fletcher", "fp32mbf16", "fp32", "fp32", "fp32", "fp32", "bf16", FALSE, "nearest", NA, "n/a", 0.50, -0.08, 2e-4)

SIM_WORKLOADS <- tribble(
  ~application, ~workload_id, ~cells, ~steps, ~tempo_fp64_s, ~z,
  "hotspot3d", "hs3d-512x512x8-s5000", 2097152, 5000, 0.30, 0,
  "hotspot3d", "hs3d-1024x1024x16-s5000", 16777216, 5000, 2.6, 0.5,
  "hotspot3d", "hs3d-1024x1024x64-s5000", 67108864, 5000, 11.0, 1,
  "fletcher", "fl-tti-c120-a16-t0.5", 1728000, 500, 0.12, 0,
  "fletcher", "fl-tti-c248-a16-t0.5", 15252992, 500, 1.1, 0.5,
  "fletcher", "fl-tti-c376-a16-t0.5", 53157376, 500, 4.0, 1)

# Tentativas por tipo de linha do desenho: status, validade e motivo ("sorteado" = sm_clock, contaminated, mem_clock ou
# power_limit, com tempo inflado; "no_samples" = validade desconhecida, também inflada).
ATTEMPT_PLAN <- tribble(
  ~kind, ~attempt, ~n_attempts, ~status, ~valid, ~motivo,
  "normal", 1, 1, "ok", TRUE, "",
  "atipica", 1, 1, "ok", TRUE, "",
  "invalida_e_repete", 1, 2, "ok", FALSE, "sorteado",
  "invalida_e_repete", 2, 2, "ok", TRUE, "",
  "desconhecida_e_repete", 1, 2, "ok", NA, "no_samples",
  "desconhecida_e_repete", 2, 2, "ok", TRUE, "",
  "falha_final", 1, 2, "failed", FALSE, "status",
  "falha_final", 2, 2, "failed_final", FALSE, "status",
  "censurada", 1, 2, "timeout", FALSE, "status",
  "censurada", 2, 2, "censored", FALSE, "status",
  "sem_memoria", 1, 1, "resource_unavailable", FALSE, "status",
  "dominio", 1, 1, "domain_unsupported", FALSE, "status")

SIM_LIMITS <- c(hotspot3d = 0.001, fletcher = 0.1)
SIM_METRIC <- c(hotspot3d = "max_abs_error", fletcher = "max_abs_error_rel_running_plane_max_interior")

seed_rng <- function(seed) set.seed(seed, kind = "Mersenne-Twister", normal.kind = "Inversion", sample.kind = "Rejection")
py_bool <- function(x) ifelse(is.na(x), "", ifelse(x, "True", "False"))
checksum_of <- function(...) vapply(paste(..., sep = "|"), function(s) substr(digest::digest(s, algo = "sha256"), 1, 16), "",
                                    USE.NAMES = FALSE)
# Número em (0, 1) derivado do texto: o ruído SR depende só de (aplicação, estratégia, carga, semente), como num
# programa determinístico para uma semente fixa (mesmo erro e mesmo checksum em todos os nós).
unit_hash <- function(...) {
  h <- vapply(paste(..., sep = "|"), function(s) substr(digest::digest(s, algo = "sha256"), 1, 7), "", USE.NAMES = FALSE)
  (strtoi(h, 16L) + 0.5) / 2^28  # 7 dígitos hexadecimais cabem no inteiro do R
}

# Média verdadeira de log T por nó, aplicação, estratégia e carga (sem efeitos aleatórios) e as razões verdadeiras.
true_means <- function(strategies, workloads, nodes, node_dev) {
  crossing(node = nodes, strategies %>% select(application, precision, efeito, ganho_memoria)) %>%
    inner_join(workloads %>% select(application, workload_id, tempo_fp64_s, z), by = "application") %>%
    left_join(node_dev, by = c("node", "application", "precision")) %>%
    mutate(no_base = log(1 + 0.4 * (match(node, nodes) - 1)),
           log_mu = log(tempo_fp64_s) + no_base + log(efeito) + ganho_memoria * z + desvio)
}

true_ratios <- function(mu, refs = c("fp64", "fp32")) {
  map_dfr(refs, function(ref) {
    r <- mu %>% filter(precision == ref) %>% select(node, application, workload_id, log_ref = log_mu)
    mu %>% filter(precision != ref) %>% inner_join(r, by = c("node", "application", "workload_id")) %>%
      transmute(node, application, workload_id, precision, referencia = ref, razao_verdadeira = exp(log_mu - log_ref))
  }) %>% arrange(node, application, workload_id, referencia, precision)
}

simulate_factorial <- function(seed = 1, blocks = 6, nodes = c("tupi5", "grace1"), blocks_per_session = 2, clean = FALSE,
                               region_s = 2, sigma_block = 0.006, sigma_session = 0.003, sigma_resid = 0.003,
                               strategies = SIM_STRATEGIES, workloads = SIM_WORKLOADS) {
  seed_rng(seed)
  node_dev <- crossing(node = nodes, strategies %>% select(application, precision)) %>%
    mutate(desvio = ifelse(node == nodes[1] | precision %in% c("fp64", "fp32"), 0, round(rnorm(n(), 0, 0.03), 4)))
  mu <- true_means(strategies, workloads, nodes, node_dev)
  block_seed <- setNames(as.character(260723312 + 7919 * seq_len(blocks)), seq_len(blocks))
  big <- workloads %>% group_by(application) %>% slice_max(cells, n = 1) %>% ungroup()
  small <- workloads %>% group_by(application) %>% slice_min(cells, n = 1) %>% ungroup()
  rows <- list()
  for (ni in seq_along(nodes)) {
    nd <- nodes[ni]
    design <- crossing(replicate = seq_len(blocks), strategies %>% select(application, precision, rounding)) %>%
      inner_join(workloads %>% select(application, workload_id), by = "application") %>%
      group_by(replicate) %>% slice_sample(prop = 1) %>% ungroup() %>%
      mutate(run_order = row_number(), session = as.character(ceiling(replicate / blocks_per_session)),
             rounding_seed = block_seed[as.character(replicate)], stochastic = rounding == "stochastic",
             accuracy = replicate == 1 | stochastic)
    n_sess <- max(as.integer(design$session))
    u_block <- rnorm(blocks, 0, sigma_block)
    v_sess <- rnorm(n_sess, 0, sigma_session)
    design <- design %>% left_join(mu %>% filter(node == nd) %>% select(application, precision, workload_id, log_mu),
                                   by = c("application", "precision", "workload_id")) %>%
      mutate(log_t = log_mu + u_block[replicate] + v_sess[as.integer(session)] + rnorm(n(), 0, sigma_resid))
    # Anomalias (fora do modo limpo): sorteadas com o mesmo gerador, depois dos tempos.
    n <- nrow(design)
    design$kind <- "normal"
    if (!clean) {
      u <- runif(n)
      design$kind[u < 0.04] <- "invalida_e_repete"
      design$kind[u >= 0.04 & u < 0.05] <- "desconhecida_e_repete"
      pick <- function(cond) which(cond & design$kind == "normal")[1]
      design$kind[pick(design$application == "hotspot3d" & design$precision == "fp32d" & design$replicate == 2)] <- "falha_final"
      design$kind[pick(design$application == "fletcher" & design$precision == "fp16s" & design$replicate == 3)] <- "censurada"
      if (ni == 2) {
        design$kind[design$application == "hotspot3d" & design$precision == "fp16" &
                      design$workload_id %in% big$workload_id] <- "sem_memoria"
      } else {
        design$kind[design$application == "fletcher" & design$precision == "fp8e4m3zsr" &
                      design$workload_id %in% small$workload_id] <- "dominio"
        out1 <- pick(design$application == "hotspot3d" & design$precision == "bf16s" & design$replicate == 4)
        out2 <- pick(design$application == "fletcher" & design$precision == "fp32" & design$replicate == 5)
        design$kind[c(out1, out2)] <- "atipica"
      }
    }
    # Tentativas de cada linha do desenho, pelo tipo (vetorizado: uma linha por tentativa).
    att <- design %>% inner_join(ATTEMPT_PLAN, by = "kind") %>% arrange(run_order, attempt)
    m <- nrow(att)
    ran <- att$status == "ok"
    draw_reason <- sample(c("sm_clock", "contaminated", "mem_clock", "power_limit"), m, replace = TRUE)
    draw_factor <- runif(m, 1.2, 3)
    spread1 <- abs(rnorm(m, 0, 0.002))
    spread2 <- abs(rnorm(m, 0, 0.002))
    power_w <- 180 + 60 * runif(m)
    temp <- round(32 + 12 * runif(m), 1)
    total_noise <- exp(rnorm(m, 0, 0.01))
    att <- att %>%
      left_join(strategies %>% select(application, precision, precision_storage, precision_compute, precision_accumulation,
                                      precision_tile, precision_model, storage_scaled, fp64_kind, update_form, efeito),
                by = c("application", "precision")) %>%
      left_join(workloads %>% select(application, workload_id, cells, steps), by = c("application", "workload_id")) %>%
      mutate(reason = case_when(motivo == "sorteado" ~ draw_reason, TRUE ~ motivo),
             mult = ifelse(motivo %in% c("sorteado", "no_samples"), draw_factor, 1) * ifelse(kind == "atipica", 1.10, 1),
             tk = ifelse(ran, exp(log_t) * mult, NA_real_),
             reps = ifelse(ran, pmax(1, ceiling(region_s / tk)), NA_real_),
             region = ifelse(ran, reps * tk * (1 + spread1 / 4), NA_real_))
    att$retry <- ifelse(att$attempt > 1, lag(att$reason), "")
    clock <- cumsum(c(0, head(ifelse(ran, att$region, 30) + 5, -1)))
    t0 <- as.POSIXct("2026-11-12 00:00:00", tz = "UTC") + 86400 * (ni - 1)
    rows[[ni]] <- att %>% transmute(
      node = nd, campaign = sprintf("synthetic-%s", nd), application, precision,
      strategy_id = ifelse(precision == "fp8e4m3s", "e4m3-state", precision),
      strategy_label = toupper(precision), implementation_id = precision, kernel_version = "1",
      trial_id = paste0("trial-", run_order), reprohpc_accepted = TRUE, framework_attempt = 1L,
      gpu_lock_mhz = 2445, gpu_memory_lock_mhz = 10501, workload_id, replicate, session,
      job = as.character(900000 + 100 * ni + as.integer(session)), run_order, attempt, final_attempt = attempt == n_attempts,
      status, contaminated = reason %in% "contaminated", valid,
      invalid_reasons = ifelse(valid %in% TRUE, "", reason), retry_reason = ifelse(is.na(retry), "", retry),
      start_utc = format(t0 + clock, "%Y-%m-%dT%H:%M:%SZ", tz = "UTC"), start_temp_c = temp,
      cells, steps, cell_updates = cells * steps, repetitions = reps,
      kernel_time_per_sim_s = tk, kernel_time_per_sim_min_s = tk * exp(-spread1), kernel_time_per_sim_max_s = tk * exp(spread2),
      kernel_region_s = region,
      time_total_s = ifelse(ran, region + 0.4 + cells * 2e-8 * efeito^0.3 * total_noise, NA_real_),
      energy_region_mj = ifelse(ran, power_w * region * 1000, NA_real_), energy_region_s = region,
      nvml_energy_integrated_region_mj = ifelse(ran, power_w * region * 1000 / (1 + 0.004 * sin(run_order + attempt)), NA_real_),
      nvml_energy_integrated_instant_region_mj = ifelse(ran, power_w * region * 1000 / (1 + 0.002 * cos(run_order + attempt)), NA_real_),
      power_instant_max_mw = ifelse(ran, round(power_w * 1.15 * 1000), NA_real_),
      nvml_sm_clock_mean_mhz = ifelse(ran, 2445 - 2 * (power_w - 180), NA_real_),
      final_checksum = ifelse(ran, checksum_of(application, precision, workload_id, ifelse(stochastic, rounding_seed, "")), ""),
      rounding_seed, stochastic, accuracy = as.integer(accuracy),
      precision_storage = ifelse(ran, precision_storage, NA), precision_compute = ifelse(ran, precision_compute, NA),
      precision_accumulation = ifelse(ran, precision_accumulation, NA), precision_tile = ifelse(ran, precision_tile, NA),
      precision_model = ifelse(ran, precision_model, NA), storage_scaled = ifelse(ran, storage_scaled, NA),
      fp64_kind = ifelse(ran, fp64_kind, NA), rounding = ifelse(ran, rounding, NA), update_form = ifelse(ran, update_form, NA),
      kind)

  }
  runs <- bind_rows(rows)
  # Fidelidade nas linhas de acurácia que rodaram (todas as tentativas da linha do desenho levam as métricas).
  err <- strategies %>% select(application, precision, erro_base) %>%
    crossing(workloads %>% select(app2 = application, workload_id, z)) %>% filter(application == app2) %>% select(-app2)
  runs <- runs %>% left_join(err, by = c("application", "precision", "workload_id")) %>%
    mutate(sr_noise = ifelse(rounding %in% "stochastic",
                             exp(0.15 * qnorm(unit_hash(application, precision, workload_id, rounding_seed))), 1),
           e = erro_base * (1 + z) * sr_noise,
           acc_on = accuracy == 1 & status == "ok",
           acc_max_abs_error = ifelse(acc_on, ifelse(application == "hotspot3d", e, e * 0.01), NA_real_),
           acc_relative_l2_error = ifelse(acc_on, ifelse(application == "hotspot3d", e * 1e-3, e * 0.5), NA_real_),
           # A malha inteira inclui a borda, onde a referência tem valores ínfimos (DEC-046): no mínimo o do domínio.
           acc_max_abs_error_rel_running_plane_max_interior = ifelse(acc_on & application == "fletcher", e, NA_real_),
           acc_max_abs_error_rel_running_plane_max = ifelse(acc_on & application == "fletcher", pmax(e, 1), NA_real_),
           acc_n_compared = ifelse(acc_on, cells, NA_real_), acc_nonfinite_candidate = ifelse(acc_on, 0, NA_real_),
           acc_q_relative_l2_error = ifelse(acc_on & application == "fletcher", e * 0.6, NA_real_),
           acc_q_max_abs_error = ifelse(acc_on & application == "fletcher", e * 0.012, NA_real_),
           acc_q_max_abs_error_rel_running_plane_max_interior = ifelse(acc_on & application == "fletcher", e * 1.2, NA_real_),
           acc_q_max_abs_error_rel_running_plane_max = ifelse(acc_on & application == "fletcher", pmax(e * 1.2, 1), NA_real_),
           acc_q_n_compared = ifelse(acc_on & application == "fletcher", cells, NA_real_),
           output_nonfinite_count = ifelse(status == "ok", 0, NA_real_), output_saturated_count = ifelse(status == "ok", 0, NA_real_))
  if (!clean) {
    nf <- runs$acc_on & runs$application == "fletcher" & runs$precision == "bf16" & runs$workload_id %in% big$workload_id
    runs$acc_nonfinite_candidate[nf] <- 37
    runs$acc_relative_l2_error[nf] <- NaN
    runs$acc_max_abs_error_rel_running_plane_max[nf] <- Inf
    runs$acc_max_abs_error_rel_running_plane_max_interior[nf] <- Inf
    runs$output_nonfinite_count[nf] <- 37
    sat <- runs$acc_on & runs$application == "hotspot3d" & runs$precision == "fp16" & runs$z == 0.5
    runs$output_saturated_count[sat] <- 5
  }
  pass <- function(app, main, q, nonfinite) {
    v <- ifelse(app == "fletcher", pmax(main, q), main)
    ifelse(is.na(v) & !is.nan(v), NA, is.finite(v) & v <= SIM_LIMITS[app] & !(nonfinite %in% c(NA)) & nonfinite == 0)
  }
  main <- ifelse(runs$application == "fletcher", runs$acc_max_abs_error_rel_running_plane_max_interior, runs$acc_max_abs_error)
  runs <- runs %>% mutate(acc_nonfinite_reference = ifelse(acc_on, 0, NA_real_),
                          acc_q_nonfinite_reference = ifelse(acc_on & application == "fletcher", 0, NA_real_),
                          acc_q_nonfinite_candidate = ifelse(acc_on & application == "fletcher", 0, NA_real_),
                          acc_criterion_pass = ifelse(acc_on, pass(application, main, acc_q_max_abs_error_rel_running_plane_max_interior, acc_nonfinite_candidate), NA),
                          acc_criterion_metric = ifelse(acc_on, SIM_METRIC[application], NA_character_))
  # Evolução do erro: amostras a cada 1/10 dos passos nas linhas de acurácia (uma por linha do desenho e semente).
  evo_src <- runs %>% filter(acc_on, final_attempt) %>%
    transmute(node, campaign, trial_id, session, attempt, framework_attempt, application, precision,
              workload_id, rounding, rounding_seed, steps, e, nf = acc_nonfinite_candidate > 0)
  # Um campo no HotSpot3D (temperature) e dois no Fletcher (p e q, o q com erro 30% maior), como em evolution.csv.
  fields <- tibble(application = c("hotspot3d", "fletcher", "fletcher"), field = c("temperature", "p", "q"),
                   field_factor = c(1, 1, 1.3))
  evolution <- evo_src %>% inner_join(fields, by = "application", relationship = "many-to-many") %>%
    crossing(frac = seq_len(10) / 10) %>%
    mutate(step = steps * frac,
           alpha = ifelse(rounding %in% "stochastic", 0.5, 1),
           relative_l2_error = ifelse(nf & frac > 0.5, NaN, field_factor * e * 1e-3 * frac^alpha * exp(rnorm(n(), 0, 0.05))),
           max_abs_error = relative_l2_error * 1000,
           rounding_seed = ifelse(rounding %in% "stochastic", rounding_seed, "")) %>%
    select(node, campaign, trial_id, session, framework_attempt, attempt, application, precision,
           workload_id, rounding_seed, field, step, relative_l2_error, max_abs_error) %>%
    arrange(application, precision, workload_id, rounding_seed, field, step)
  truth <- true_ratios(mu)
  list(runs = runs, evolution = evolution, truth = truth, mu = mu,
       params = list(seed = seed, blocks = blocks, nodes = nodes, blocks_per_session = blocks_per_session, clean = clean,
                     region_s = region_s, sigma_block = sigma_block, sigma_session = sigma_session, sigma_resid = sigma_resid))
}

`%||%` <- function(a, b) if (is.null(a) || length(a) == 0) b else a

write_simulation <- function(sim, dir, contract_path) {
  dir.create(dir, recursive = TRUE, showWarnings = FALSE)
  ct <- read_csv(contract_path, col_types = cols(.default = col_character()), progress = FALSE)
  cols_runs <- ct$coluna[ct$arquivo == "runs_all"]
  # Como o csv do Python: booleanos True/False e texto vazio sem aspas.
  runs <- sim$runs %>% mutate(across(c(final_attempt, contaminated, valid, storage_scaled, acc_criterion_pass), py_bool),
                              across(where(is.character), ~ na_if(.x, "")))
  # Colunas opcionais do contrato que a simulação não gera ficam vazias, como numa campanha sem elas.
  planned <- sim$runs %>% group_by(node, campaign, trial_id) %>%
    mutate(attempts = as.integer(n())) %>% filter(final_attempt) %>% ungroup() %>%
    transmute(node, campaign, trial_id, run_order, replicate, application, precision, strategy_id, workload_id,
              accuracy = as.integer(accuracy), attempts, state = "accepted", status_final = status,
              reprohpc_status = case_when(status == "failed_final" ~ "invalid_terminal", status == "censored" ~ "censored", TRUE ~ "ok"))
  write_csv(planned, file.path(dir, "planned.csv"))
  jsonlite::write_json(list(problems = list()), file.path(dir, "consolidation.json"), auto_unbox = TRUE)
  for (col in setdiff(cols_runs, names(runs))) runs[[col]] <- NA
  write_csv(runs %>% select(all_of(cols_runs), framework_attempt), file.path(dir, "runs_all.csv"), na = "")
  write_csv(sim$evolution %>% mutate(rounding_seed = na_if(rounding_seed, "")), file.path(dir, "evolution_all.csv"), na = "")
  write_csv(sim$truth, file.path(dir, "verdade_razoes.csv"), na = "")
  write_csv(sim$runs %>% transmute(row_id = row_number(), node, application, precision, workload_id, replicate, attempt, kind),
            file.path(dir, "verdade_anomalias.csv"), na = "")
  jsonlite::write_json(sim$params, file.path(dir, "verdade.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA)
  invisible(dir)
}

main <- function() {
  args <- commandArgs(trailingOnly = TRUE)
  get <- function(flag, default) {
    i <- match(flag, args)
    if (is.na(i)) default else args[i + 1]
  }
  out <- get("--output", NA)
  if (is.na(out)) stop("falta --output", call. = FALSE)
  file_arg <- grep("^--file=", commandArgs(trailingOnly = FALSE), value = TRUE)
  here <- dirname(normalizePath(sub("^--file=", "", file_arg[1])))
  sim <- simulate_factorial(seed = as.integer(get("--seed", "1")), blocks = as.integer(get("--blocks", "6")),
                            nodes = strsplit(get("--nodes", "tupi5,grace1"), ",")[[1]],
                            blocks_per_session = as.integer(get("--blocks-per-session", "2")), clean = "--clean" %in% args,
                            region_s = as.numeric(get("--region-s", "2")))
  write_simulation(sim, out, file.path(here, "..", "..", "..", "analysis", "factorial", "columns.csv"))
  cat(sprintf("%d tentativas sintéticas em %s\n", nrow(sim$runs), out))
}

if (sys.nframe() == 0L) main()
