# V21 (triagem do X2, DEC-095): perda das atualizações contra |δ|/gap, viés, RMS e razão SR/RN por posição da
# quantização, ao longo do tempo, e o número de sementes que o X2 precisaria para resolver cada medida. Com o plano
# confirmatório do X2 (stencil-placement-plan/1, DEC-097), também os vereditos registrados da H1 e da H2.
#
#   Rscript analysis/numerical/placement.R NATIVE_DIRECTORY EVIDENCE_DIRECTORY ANALYSIS_PLAN.json OUTPUT_DIRECTORY
#
# NATIVE_DIRECTORY traz as tabelas da consolidação (runs_all.csv, update_gap.csv, evolution_all.csv), e
# EVIDENCE_DIRECTORY, a saída do evidence.R (tables/grade_em.csv). As posições vêm do plano: no Fletcher, a escrita do
# leapfrog original e, no C1, a escrita de p e o incremento de meio passo u; no HotSpot3D, a escrita da temperatura e
# o incremento δ. A triagem é exploratória: descreve e dimensiona, sem veredito de hipótese. O X2 testa, nas cargas
# confirmatórias do plano:
#   H1 (HotSpot3D): sob RN, o erro é dominado pelo viés (|viés| >= bias_dominance do RMS), salvo no regime de
#   estagnação (fração de atualizações perdidas com RN >= stagnation_lost_fraction), o caso extremo; e o IC do viés
#   SR, relativo ao RMS do RN, fica dentro de ±sr_bias_band.
#   H2 (Fletcher): o IC de log2(RMS SR / RMS RN) fica dentro de band_log2, por posição, M e campo.
# Veredito por célula: confirma, contraria (critério falho ou IC todo fora), inconclusiva (IC atravessa a faixa) ou
# indeterminada (sementes insuficientes). Por posição: confirma quando mais da metade das células confirma e nenhuma
# contraria; contraria quando mais da metade contraria; inconclusiva no resto.
invisible(suppressWarnings(Sys.setlocale("LC_CTYPE", "C.UTF-8")))
suppressPackageStartupMessages({
  library(dplyr)
  library(ggplot2)
  library(jsonlite)
  library(readr)
  library(tidyr)
})
source("analysis/theme.R")

args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 4L)
native <- args[[1L]]
evidence <- args[[2L]]
plan <- fromJSON(args[[3L]], simplifyVector = FALSE)
stopifnot(plan$schema %in% c("stencil-placement-triage/1", "stencil-placement-plan/1"))
confirmatory <- identical(plan$schema, "stencil-placement-plan/1")
output <- args[[4L]]
tables <- file.path(output, "tables")
figures <- file.path(output, "figures")
dir.create(tables, recursive = TRUE)
dir.create(figures)

read_table <- function(path) {
  if (!file.exists(path)) return(tibble())
  read_csv(path, col_types = cols(.default = col_character()), na = c("", "NA"), show_col_types = FALSE)
}
number <- function(x) suppressWarnings(as.numeric(x))
`%||%` <- function(a, b) if (is.null(a)) b else a
level <- plan$sizing$confidence
t_half <- function(sd, n) if_else(n >= 2L, qt(1 - (1 - level) / 2, pmax(n - 1L, 1L)) * sd / sqrt(n), NA_real_)
theme_v21 <- theme_article() + theme(legend.title = element_text())
FIELDS <- c(p = "p", q = "q", temperature = "temperatura")
FIELD_COLOURS <- c(p = "#0072B2", q = "#E69F00", temperature = "#D55E00")

positions <- bind_rows(lapply(plan$positions, function(p) {
  tibble(application = p$application, position = p$id, position_label = p$label, formulation = p$formulation,
         component = p$component, fields = list(unlist(p$fields)))
}))
position_levels <- positions$position_label

# ---- Grade: uma linha por ensaio, com a posição do plano ---------------------------------------------------------
grid <- read_table(file.path(evidence, "tables", "grade_em.csv")) |>
  mutate(across(any_of(c("e", "m", "error", "rmse", "rmse_interior", "rmse_q", "bias", "bias_q", "l2_p", "l2_q", "l2",
                         "amplitude", "amplitude_q", "correlation", "correlation_q")), number)) |>
  inner_join(select(positions, -fields), by = c("application", "formulation", "component"))
stopifnot(nrow(grid) > 0)
for (name in c("rmse", "rmse_interior", "rmse_q", "bias", "bias_q", "l2_p", "l2_q", "l2", "amplitude", "amplitude_q",
                "correlation", "correlation_q")) if (!name %in% names(grid)) grid[[name]] <- NA_real_

# Controle de determinismo: uma linha RN repetida em outro bloco tem de reproduzir erro, RMS e viés da primeira. A
# repetição não entra como observação: cada célula RN conta uma vez, e cada célula SR uma vez por semente.
same <- function(x) length(unique(x)) <= 1L
repeats <- grid |>
  filter(rounding == "RN") |>
  group_by(application, workload_id, strategy_id) |>
  filter(n() > 1L) |>
  summarise(repetitions = n(), trials = paste(sort(trial_id), collapse = " "),
            identical = same(error) & same(rmse) & same(rmse_interior) & same(bias) & same(bias_q),
            .groups = "drop")
write_csv(repeats, file.path(tables, "determinismo.csv"))
grid <- grid |>
  arrange(trial_id) |>
  distinct(application, workload_id, strategy_id,
           seed_key = if_else(rounding == "SR", as.character(rounding_seed), "RN"), .keep_all = TRUE) |>
  select(-seed_key)
trials <- select(grid, node, trial_id, application, workload_id, strategy_id, position, position_label, e, m,
                 rounding, rounding_seed)
# Liga uma tabela nativa (perdas, evolução) aos ensaios da grade pelo nó e pelo ensaio; as colunas de identidade vêm
# da grade, para não duplicar.
attach_trials <- function(data) {
  keys <- intersect(c("node", "trial_id"), names(data))
  stopifnot("trial_id" %in% keys)
  data |>
    select(-any_of(setdiff(names(trials), keys))) |>
    inner_join(trials, by = keys)
}

# ---- Medidas por campo contra a referência FP64 ------------------------------------------------------------------
# RMS, L2 relativo, viés (erro com sinal médio), erro de amplitude A - 1 (A = ‖c‖/‖r‖) e descorrelação 1 - ρ, com
# L2² = (A - 1)² + 2 A (1 - ρ). Numa onda, o viés com sinal se anula por simetria, e a amplitude mede o amortecimento
# ou o ganho. No Fletcher, no domínio físico (interior), em p e q; no HotSpot3D, na malha toda.
measures <- bind_rows(
  grid |> filter(application == "fletcher") |> mutate(field = "p", rms = rmse_interior, rel = l2_p),
  grid |> filter(application == "fletcher") |>
    mutate(field = "q", rms = rmse_q, rel = l2_q, bias = bias_q, amplitude = amplitude_q, correlation = correlation_q),
  grid |> filter(application == "hotspot3d") |> mutate(field = "temperature", rms = rmse, rel = l2)) |>
  mutate(amplitude_error = amplitude - 1, decorrelation = 1 - correlation) |>
  select(application, workload_id, position, position_label, e, m, rounding, rounding_seed, trial_id, strategy_id,
         field, error, rms, rel, bias, amplitude_error, decorrelation)
write_csv(arrange(measures, application, position, e, m, rounding, field, rounding_seed),
          file.path(tables, "medidas.csv"))

# ---- Resumo por célula: SR entre as sementes contra o RN da mesma posição e formato -----------------------------
rn <- measures |>
  filter(rounding == "RN") |>
  select(application, workload_id, position, e, m, field, rms_rn = rms, bias_rn = bias, error_rn = error, rel_rn = rel,
         amplitude_rn = amplitude_error, decorrelation_rn = decorrelation)
summary <- measures |>
  filter(rounding == "SR") |>
  left_join(rn, by = c("application", "workload_id", "position", "e", "m", "field")) |>
  mutate(log2_ratio = log2(rms / rms_rn)) |>
  group_by(application, workload_id, position, position_label, e, m, field) |>
  summarise(seeds = n(), rms_rn = first(rms_rn), bias_rn = first(bias_rn), error_rn = first(error_rn),
            rel_rn = first(rel_rn), amplitude_rn = first(amplitude_rn), decorrelation_rn = first(decorrelation_rn),
            amplitude_sr = mean(amplitude_error), amplitude_sd = sd(amplitude_error),
            decorrelation_sr = mean(decorrelation),
            rms_sr = mean(rms), rms_sd = sd(rms), bias_sr = mean(bias), bias_sd = sd(bias),
            error_sr = mean(error), log2_ratio_sd = sd(log2_ratio[is.finite(log2_ratio)]),
            log2_ratio = mean(log2_ratio[is.finite(log2_ratio)]), .groups = "drop") |>
  mutate(bias_half = t_half(bias_sd, seeds), bias_low = bias_sr - bias_half, bias_high = bias_sr + bias_half,
         bias_includes_zero = bias_low <= 0 & bias_high >= 0, bias_ratio = bias_sr / bias_rn,
         amplitude_half = t_half(amplitude_sd, seeds), amplitude_low = amplitude_sr - amplitude_half,
         amplitude_high = amplitude_sr + amplitude_half,
         amplitude_includes_zero = amplitude_low <= 0 & amplitude_high >= 0,
         ratio_half = t_half(log2_ratio_sd, seeds), ratio_low = log2_ratio - ratio_half,
         ratio_high = log2_ratio + ratio_half) |>
  arrange(application, position, e, m, field)
write_csv(summary, file.path(tables, "resumo_sementes.csv"))

# ---- Dimensionamento: sementes para a meia-largura do IC de cada alvo ---------------------------------------------
# Razão log2(RMS_SR / RMS_RN): meias-larguras absolutas em log2. Viés SR: meias-larguras relativas ao RMS do RN da
# mesma célula. n é o menor número de sementes com t(n - 1) * sd / sqrt(n) <= meia-largura (até 1000).
seeds_needed <- function(sd, half) {
  mapply(function(s, h) {
    if (!is.finite(s) || !is.finite(h) || h <= 0) return(NA_integer_)
    if (s == 0) return(2L)
    for (n in 2:1000) if (qt(1 - (1 - level) / 2, n - 1) * s / sqrt(n) <= h) return(n)
    NA_integer_
  }, sd, half)
}
sizing <- bind_rows(
  bind_rows(lapply(unlist(plan$sizing$log2_ratio_halfwidths), function(h) {
    summary |> transmute(application, workload_id, position, position_label, e, m, field,
                         target = "log2 RMS SR/RN", halfwidth = h, sd = log2_ratio_sd, seeds_triage = seeds,
                         seeds_needed = seeds_needed(log2_ratio_sd, h))
  })),
  bind_rows(lapply(unlist(plan$sizing$bias_relative_halfwidths), function(r) {
    summary |> transmute(application, workload_id, position, position_label, e, m, field,
                         target = "viés SR / RMS RN", halfwidth = r, sd = bias_sd / rms_rn, seeds_triage = seeds,
                         seeds_needed = seeds_needed(bias_sd, r * rms_rn))
  })),
  # Amplitude: meias-larguras relativas ao L2 relativo do RN da mesma célula.
  bind_rows(lapply(unlist(plan$sizing$bias_relative_halfwidths), function(r) {
    summary |> transmute(application, workload_id, position, position_label, e, m, field,
                         target = "amplitude SR / L2 RN", halfwidth = r, sd = amplitude_sd / rel_rn, seeds_triage = seeds,
                         seeds_needed = seeds_needed(amplitude_sd, r * rel_rn))
  })))
write_csv(sizing, file.path(tables, "dimensionamento.csv"))

# ---- Perdas contra |δ|/gap -----------------------------------------------------------------------------------------
gap <- read_table(file.path(native, "update_gap.csv"))
checks <- list()
if (nrow(gap)) {
  # gap_all guarda todos os campos de cada ensaio (o regime da H1 lê a temperatura também na posição de incremento);
  # gap fica com os campos da posição.
  gap_all <- gap |>
    mutate(across(c(band, log2_low, log2_high, attempts, lost, saturated, predicted_lost_nearest,
                    expected_lost_stochastic), number)) |>
    attach_trials()
  gap <- gap_all |>
    inner_join(select(positions, position, fields), by = "position") |>
    filter(mapply(function(f, allowed) f %in% allowed, field, fields)) |>
    select(-fields)
  sigmas <- plan$sr_tolerance_sigmas
  losses <- gap |>
    group_by(application, workload_id, position, position_label, strategy_id, e, m, rounding, rounding_seed, trial_id,
             field) |>
    # As somas por faixa vêm antes dos totais: dentro do summarise, attempts e lost passam a ser os totais.
    summarise(attempts_below_half = sum(attempts[!is.na(log2_high) & log2_high <= -1]),
              lost_below_half = sum(lost[!is.na(log2_high) & log2_high <= -1]),
              lost_from_one = sum(lost[!is.na(log2_low) & log2_low >= 0]),
              attempts = sum(attempts), lost = sum(lost),
              saturated = first(saturated), predicted_nearest = first(predicted_lost_nearest),
              expected_stochastic = first(expected_lost_stochastic), .groups = "drop") |>
    mutate(lost_fraction = lost / attempts, predicted_nearest_fraction = predicted_nearest / attempts,
           expected_stochastic_fraction = expected_stochastic / attempts,
           z_stochastic = (lost - expected_stochastic) / sqrt(pmax(expected_stochastic, 1)),
           consistent = if_else(rounding == "RN",
                                lost_below_half == attempts_below_half & lost_from_one == 0 &
                                  predicted_nearest == attempts_below_half,
                                lost_from_one == 0 & abs(lost - expected_stochastic) <=
                                  sigmas * sqrt(pmax(expected_stochastic, 1)) + sigmas)) |>
    arrange(application, position, e, m, rounding, rounding_seed, field)
  write_csv(losses, file.path(tables, "perdas.csv"))
  checks$histogram <- losses |>
    group_by(application, check = if_else(rounding == "RN", "RN: perde tudo abaixo de 1/2 e nada a partir de 1",
                                          "SR: perdas dentro da tolerância da esperança")) |>
    summarise(rows = n(), passed = sum(consistent, na.rm = TRUE), .groups = "drop")

  midpoint <- function(low, high) case_when(is.na(low) ~ high - 0.5, is.na(high) ~ low + 0.5, TRUE ~ (low + high) / 2)
  curve <- gap |>
    group_by(application, position, position_label, e, m, rounding, band, log2_low, log2_high) |>
    summarise(attempts = sum(attempts), lost = sum(lost), .groups = "drop") |>
    mutate(log2_mid = midpoint(log2_low, log2_high), lost_fraction = if_else(attempts > 0, lost / attempts, NA_real_))
  write_csv(curve, file.path(tables, "curva_perda.csv"))
  shown <- filter(curve, attempts > 0)
  if (nrow(shown)) {
    theory <- bind_rows(tibble(x = c(-13, -1, -1, 5), y = c(1, 1, 0, 0), rounding = "RN"),
                        tibble(x = seq(-13, 0, by = 0.05), rounding = "SR") |> mutate(y = 1 - 2^x),
                        tibble(x = c(0, 5), y = 0, rounding = "SR"))
    plot <- ggplot(shown, aes(log2_mid, lost_fraction, colour = rounding)) +
      geom_line(data = theory, aes(x, y, colour = rounding), linetype = "dashed", linewidth = 0.3) +
      geom_point(aes(size = attempts), alpha = 0.6) +
      facet_wrap(vars(factor(position_label, levels = position_levels)), ncol = 3) +
      scale_size(range = c(0.6, 2.5), guide = "none") +
      scale_x_continuous(breaks = seq(-12, 4, 4)) + scale_y_continuous(labels = num_br(), limits = c(0, 1)) +
      scale_colour_manual(values = c(RN = "#D55E00", SR = "#0072B2")) +
      labs(x = "log2(|δ|/gap)", y = "Fração perdida", colour = "Arredondamento") +
      theme_v21
    save_figure(plot, "curva-perda", FIG_W2, 3.6, dir = figures)
  }
}

# ---- Evolução ao longo da simulação (horizonte) -----------------------------------------------------------------
evolution <- read_table(file.path(native, "evolution_all.csv"))
if (nrow(evolution) && all(c("step", "rmse") %in% names(evolution))) {
  if (!"mean_signed_error" %in% names(evolution)) evolution$mean_signed_error <- NA_character_
  evolution <- evolution |>
    mutate(step = number(step), time_s = number(time_s), rmse = number(rmse), bias = number(mean_signed_error)) |>
    attach_trials()
  base <- evolution |>
    filter(rounding == "RN") |>
    select(application, workload_id, position, e, m, field, step, rmse_rn = rmse, bias_rn = bias)
  trend <- evolution |>
    filter(rounding == "SR") |>
    left_join(base, by = c("application", "workload_id", "position", "e", "m", "field", "step")) |>
    group_by(application, workload_id, position, position_label, e, m, field, step, time_s) |>
    summarise(seeds = n(), rmse_rn = first(rmse_rn), bias_rn = first(bias_rn), rmse_sr = mean(rmse),
              bias_sr = mean(bias), log2_ratio = mean(log2(rmse / rmse_rn)[is.finite(log2(rmse / rmse_rn))]),
              .groups = "drop") |>
    group_by(application, workload_id, position, e, m, field) |>
    mutate(time_fraction = time_s / max(time_s)) |>
    ungroup() |>
    arrange(application, position, e, m, field, step)
  write_csv(trend, file.path(tables, "evolucao.csv"))
  shown <- filter(trend, is.finite(log2_ratio))
  if (nrow(shown)) {
    plot <- ggplot(shown, aes(time_fraction, log2_ratio, colour = factor(m), group = interaction(m, field))) +
      geom_hline(yintercept = 0, linewidth = 0.3, colour = "grey40") +
      geom_hline(yintercept = plan$noise_ratio_log2, linetype = "dashed", linewidth = 0.3, colour = "grey40") +
      geom_line(aes(linetype = field), linewidth = 0.35) + geom_point(size = 0.8) +
      facet_wrap(vars(factor(position_label, levels = position_levels)), ncol = 3) +
      scale_x_continuous(labels = num_br()) + scale_y_continuous(labels = num_br()) +
      scale_linetype_discrete(labels = FIELDS) +
      labs(x = "Fração do horizonte", y = "log2(RMS SR / RMS RN)", colour = "M", linetype = "Campo") +
      theme_v21
    save_figure(plot, "evolucao-razao", FIG_W2, 3.6, dir = figures)
  }
}

# ---- H1 e H2 (X2, plano confirmatório) ------------------------------------------------------------------------------
position_verdict <- function(cells) {
  cells |>
    group_by(application, workload_id, position, position_label) |>
    summarise(cells = n(), confirma = sum(verdict == "confirma"), contraria = sum(verdict == "contraria"),
              inconclusiva = sum(verdict == "inconclusiva"), indeterminada = sum(verdict == "indeterminada"),
              .groups = "drop") |>
    mutate(verdict = case_when(contraria > cells / 2 ~ "contraria",
                               confirma > cells / 2 & contraria == 0 ~ "confirma",
                               TRUE ~ "inconclusiva"))
}
if (confirmatory) {
  role <- function(application, workload) {
    wanted <- vapply(application, function(a) plan$workloads$confirmatory[[a]] %||% NA_character_, character(1))
    if_else(workload == wanted, "confirmatória", "descritiva")
  }
  h1 <- plan$h1
  # Regime pelo campo registrado (temperatura) da linha RN da célula, em qualquer posição (pré-registro do X2).
  lost_rn <- if (exists("gap_all")) {
    gap_all |>
      filter(rounding == "RN", field %in% unlist(h1$fields)) |>
      group_by(application, workload_id, position, e, m) |>
      summarise(lost_fraction_rn = sum(lost) / sum(attempts), .groups = "drop")
  } else tibble(application = character(), workload_id = character(), position = character(), e = numeric(),
                m = numeric(), lost_fraction_rn = numeric())
  band <- h1$sr_bias_band
  h1_cells <- summary |>
    filter(application == h1$application, position %in% unlist(h1$positions), field %in% unlist(h1$fields)) |>
    left_join(lost_rn, by = c("application", "workload_id", "position", "e", "m")) |>
    mutate(role = role(application, workload_id),
           regime = if_else(coalesce(lost_fraction_rn, 0) >= h1$stagnation_lost_fraction, "estagnação", "viés"),
           bias_fraction_rn = bias_rn / rms_rn, sr_low = bias_low / rms_rn, sr_high = bias_high / rms_rn,
           rn_part = case_when(regime == "estagnação" ~ "não se aplica",
                               abs(bias_fraction_rn) >= h1$bias_dominance ~ "atende", TRUE ~ "não atende"),
           sr_part = case_when(is.na(sr_low) | is.na(sr_high) | seeds < h1$minimum_seeds ~ "indeterminada",
                               sr_low >= -band & sr_high <= band ~ "atende",
                               sr_high < -band | sr_low > band ~ "não atende",
                               TRUE ~ "inconclusiva"),
           verdict = case_when(sr_part == "indeterminada" | is.na(bias_fraction_rn) ~ "indeterminada",
                               rn_part == "não atende" | sr_part == "não atende" ~ "contraria",
                               sr_part == "inconclusiva" ~ "inconclusiva",
                               TRUE ~ "confirma")) |>
    select(application, workload_id, role, position, position_label, e, m, field, seeds, lost_fraction_rn, regime,
           rms_rn, bias_rn, bias_fraction_rn, rn_part, bias_sr, sr_low, sr_high, sr_part, verdict) |>
    arrange(workload_id, position, e, m)
  write_csv(h1_cells, file.path(tables, "h1_celulas.csv"))
  write_csv(position_verdict(h1_cells) |> mutate(role = role(application, workload_id)),
            file.path(tables, "h1_resumo.csv"))

  h2 <- plan$h2
  limits <- unlist(h2$band_log2)
  second_half <- if (exists("trend")) {
    trend |>
      filter(time_fraction >= 0.5) |>
      group_by(application, workload_id, position, e, m, field) |>
      summarise(log2_ratio_second_half = mean(log2_ratio[is.finite(log2_ratio)]), .groups = "drop")
  } else tibble(application = character(), workload_id = character(), position = character(), e = numeric(),
                m = numeric(), field = character(), log2_ratio_second_half = numeric())
  h2_cells <- summary |>
    filter(application == h2$application, position %in% unlist(h2$positions), field %in% unlist(h2$fields)) |>
    left_join(second_half, by = c("application", "workload_id", "position", "e", "m", "field")) |>
    mutate(role = role(application, workload_id),
           verdict = case_when(is.na(ratio_low) | is.na(ratio_high) | seeds < h2$minimum_seeds ~ "indeterminada",
                               ratio_low >= limits[[1L]] & ratio_high <= limits[[2L]] ~ "confirma",
                               ratio_high < limits[[1L]] | ratio_low > limits[[2L]] ~ "contraria",
                               TRUE ~ "inconclusiva"),
           sr_improves = !is.na(ratio_high) & ratio_high < 0) |>
    select(application, workload_id, role, position, position_label, e, m, field, seeds, log2_ratio, ratio_low,
           ratio_high, log2_ratio_second_half, sr_improves, verdict) |>
    arrange(workload_id, position, e, m, field)
  write_csv(h2_cells, file.path(tables, "h2_celulas.csv"))
  write_csv(position_verdict(h2_cells) |> mutate(role = role(application, workload_id)),
            file.path(tables, "h2_resumo.csv"))
}

# ---- Figuras do resumo ----------------------------------------------------------------------------------------------
points <- measures |> filter(is.finite(rms), rms > 0)
if (nrow(points)) {
  plot <- ggplot(points, aes(m, rms, colour = rounding, shape = field)) +
    geom_point(size = 1.1, alpha = 0.7) +
    facet_wrap(vars(factor(position_label, levels = position_levels)), ncol = 3, scales = "free_y") +
    scale_y_log10(labels = label_log()) + scale_x_continuous(breaks = seq(1, 23, 2)) +
    scale_colour_manual(values = c(RN = "#D55E00", SR = "#0072B2")) + scale_shape_discrete(labels = FIELDS) +
    labs(x = "Bits de mantissa (M)", y = "RMS do erro final", colour = "Arredondamento", shape = "Campo") +
    theme_v21
  save_figure(plot, "rms-final", FIG_W2, 3.6, dir = figures)
}
ratios <- summary |> filter(is.finite(log2_ratio))
if (nrow(ratios)) {
  plot <- ggplot(ratios, aes(m, log2_ratio, colour = field)) +
    geom_hline(yintercept = 0, linewidth = 0.3, colour = "grey40") +
    geom_hline(yintercept = plan$noise_ratio_log2, linetype = "dashed", linewidth = 0.3, colour = "grey40") +
    { if (confirmatory) annotate("rect", xmin = -Inf, xmax = Inf, ymin = unlist(plan$h2$band_log2)[[1L]],
                                 ymax = unlist(plan$h2$band_log2)[[2L]], alpha = 0.08, fill = "#009E73") } +
    geom_pointrange(aes(ymin = ratio_low, ymax = ratio_high), size = 0.15, linewidth = 0.35,
                    position = position_dodge(width = 0.6)) +
    facet_wrap(vars(factor(position_label, levels = position_levels)), ncol = 3) +
    scale_x_continuous(breaks = seq(1, 23, 2)) + scale_y_continuous(labels = num_br()) +
    scale_colour_manual(values = FIELD_COLOURS, labels = FIELDS) +
    labs(x = "Bits de mantissa (M)", y = "log2(RMS SR / RMS RN)", colour = "Campo") +
    theme_v21
  save_figure(plot, "razao-sr-rn", FIG_W2, 3.6, dir = figures)
  plot <- ggplot(summary |> filter(is.finite(bias_sr), is.finite(rms_rn), rms_rn > 0),
                 aes(m, bias_sr / rms_rn, colour = field)) +
    geom_hline(yintercept = 0, linewidth = 0.3, colour = "grey40") +
    { if (confirmatory) annotate("rect", xmin = -Inf, xmax = Inf, ymin = -plan$h1$sr_bias_band,
                                 ymax = plan$h1$sr_bias_band, alpha = 0.08, fill = "#009E73") } +
    geom_point(aes(y = bias_rn / rms_rn), shape = 4, size = 1.4) +
    geom_pointrange(aes(ymin = bias_low / rms_rn, ymax = bias_high / rms_rn), size = 0.15, linewidth = 0.35,
                    position = position_dodge(width = 0.6)) +
    facet_wrap(vars(factor(position_label, levels = position_levels)), ncol = 3) +
    scale_x_continuous(breaks = seq(1, 23, 2)) + scale_y_continuous(labels = num_br()) +
    scale_colour_manual(values = FIELD_COLOURS, labels = FIELDS) +
    labs(x = "Bits de mantissa (M)", y = "Viés / RMS do RN (x: RN; barra: SR)", colour = "Campo") +
    theme_v21
  save_figure(plot, "vies", FIG_W2, 3.6, dir = figures)
  shown <- summary |> filter(is.finite(amplitude_sr))
  if (nrow(shown)) {
    plot <- ggplot(shown, aes(m, amplitude_sr, colour = field)) +
      geom_hline(yintercept = 0, linewidth = 0.3, colour = "grey40") +
      geom_point(aes(y = amplitude_rn), shape = 4, size = 1.4) +
      geom_pointrange(aes(ymin = amplitude_low, ymax = amplitude_high), size = 0.15, linewidth = 0.35,
                      position = position_dodge(width = 0.6)) +
      facet_wrap(vars(factor(position_label, levels = position_levels)), ncol = 3, scales = "free_y") +
      scale_x_continuous(breaks = seq(1, 23, 2)) + scale_y_continuous(labels = num_br()) +
      scale_colour_manual(values = FIELD_COLOURS, labels = FIELDS) +
      labs(x = "Bits de mantissa (M)", y = "Erro de amplitude A - 1 (x: RN; barra: SR)", colour = "Campo") +
      theme_v21
    save_figure(plot, "amplitude", FIG_W2, 3.6, dir = figures)
  }
}

# ---- Controles e verificações ---------------------------------------------------------------------------------------
runs <- read_table(file.path(native, "runs_all.csv"))
controls <- tibble()
if (nrow(runs) && "strategy_id" %in% names(runs)) {
  wanted <- unlist(lapply(plan$controls, function(c) c$strategy_id))
  controls <- runs |>
    filter(strategy_id %in% wanted) |>
    transmute(application, workload_id, strategy_id, trial_id,
              l2 = number(acc_relative_l2_error), l2_q = number(if ("acc_q_relative_l2_error" %in% names(runs))
                                                                   acc_q_relative_l2_error else NA),
              max_abs = number(acc_max_abs_error), rms = number(acc_rmse)) |>
    arrange(application, strategy_id)
  write_csv(controls, file.path(tables, "controles.csv"))
  for (c in plan$controls) {
    if (is.null(c$max_relative_l2)) next
    found <- filter(controls, strategy_id == c$strategy_id, application == c$application)
    worst <- suppressWarnings(max(c(found$l2, found$l2_q), na.rm = TRUE))
    ok <- nrow(found) > 0 && is.finite(worst) && worst <= c$max_relative_l2
    checks[[paste(c$application, c$strategy_id)]] <- tibble(application = c$application, check = c$check,
                                                             rows = nrow(found), passed = as.integer(ok))
  }
}
checks$determinism <- tibble(application = if (nrow(repeats)) repeats$application else character(),
                             check = "repetição RN idêntica", rows = 1L,
                             passed = as.integer(if (nrow(repeats)) repeats$identical else logical()))
write_csv(bind_rows(checks), file.path(tables, "verificacoes.csv"))
