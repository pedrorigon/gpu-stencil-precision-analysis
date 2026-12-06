# X1 (fronteiras de adequação): testes da H4 e da H3 a partir da tabela grade_em da análise de evidências.
#
#   Rscript analysis/numerical/boundaries.R GRADE_EM.csv ANALYSIS_PLAN.json OUTPUT_DIRECTORY
#
# H4: em cada série registrada (aplicação, componente, expoente, arredondamento, janela de M) e carga, a inclinação de
# log2(erro final) contra M, sem os pontos marcados pelos diagnósticos. Linhas RN: mínimos quadrados, IC dos resíduos.
# Linhas SR: uma inclinação por semente, IC t entre as sementes. A H4 se confirma quando o IC fica dentro da faixa,
# é contrariada quando o IC fica todo fora, e fica inconclusiva no resto.
# H3: em cada célula do cruzamento do Fletcher, a razão entre o erro L2 relativo observado com estado e coeficientes
# reduzidos e a quadratura dos erros de cada componente sozinho, por campo (p e q). A H3 é contrariada quando mais da
# metade das células fica fora da faixa ou quando a razão tem tendência sistemática na grade.
# As cargas confirmatórias e descritivas vêm do plano (DEC-094).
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
stopifnot(length(args) == 3L)
grid <- read_csv(args[[1L]], col_types = cols(rounding_seed = col_character(), .default = col_guess()),
                 show_col_types = FALSE, guess_max = Inf)
plan <- fromJSON(args[[2L]], simplifyVector = FALSE)
stopifnot(identical(plan$schema, "stencil-boundaries-plan/1"))
output <- args[[3L]]
tables <- file.path(output, "tables")
figures <- file.path(output, "figures")
dir.create(tables, recursive = TRUE)
dir.create(figures)

`%||%` <- function(a, b) if (is.null(a)) b else a
role_of <- function(application, workload) {
  confirmatory <- vapply(application, function(a) plan$workloads$confirmatory[[a]] %||% NA_character_, character(1))
  descriptive <- vapply(application, function(a) plan$workloads$descriptive[[a]] %||% NA_character_, character(1))
  case_when(workload == confirmatory ~ "confirmatória", workload == descriptive ~ "descritiva", TRUE ~ NA_character_)
}
number <- function(x) suppressWarnings(as.numeric(x))
grid <- grid |>
  mutate(across(any_of(c("error", "l2_p", "l2_q", "update_lost_fraction", "increment_zeroed_fraction",
                         "out_of_range_stores", "nonfinite_stores", "saturated_final", "increment_out_of_range")),
                number),
         role = role_of(application, workload_id))
for (name in c("update_lost_fraction", "increment_zeroed_fraction", "out_of_range_stores", "nonfinite_stores",
               "saturated_final", "increment_out_of_range", "l2_p", "l2_q", "coefficients_e", "coefficients_m")) {
  if (!name %in% names(grid)) grid[[name]] <- NA_real_
}
if (!"trial_id" %in% names(grid)) grid$trial_id <- NA_character_

# Controle de determinismo: uma linha RN repetida em outro bloco tem de reproduzir os erros da primeira. A repetição é
# um controle, não uma observação a mais: cada célula RN entra uma vez nos ajustes (a do primeiro ensaio), e as SR uma
# vez por semente.
same <- function(x) length(unique(x)) <= 1L
repeats <- grid |>
  filter(rounding == "RN") |>
  group_by(application, workload_id, strategy_id) |>
  filter(n() > 1L) |>
  summarise(repetitions = n(), trials = paste(sort(trial_id), collapse = " "),
            identical = same(error) & same(l2_p) & same(l2_q), .groups = "drop")
write_csv(repeats, file.path(tables, "determinismo.csv"))
grid <- grid |>
  arrange(trial_id) |>
  distinct(application, workload_id, strategy_id,
           seed_key = if_else(rounding == "SR", as.character(rounding_seed), "RN"), .keep_all = TRUE) |>
  select(-seed_key)

APPLICATIONS <- c(fletcher = "Fletcher", hotspot3d = "HotSpot3D")
COMPONENTS <- c(state = "estado", coefficients = "coeficientes", increment = "incremento")

# ---- H4 ------------------------------------------------------------------------------------------------------------
h4 <- plan$h4
band <- unlist(h4$band)
level <- h4$confidence
excl <- h4$exclusions
controls <- grid |>
  filter(component == "state", e == 8, m == 23, rounding == "RN") |>
  group_by(application, workload_id) |>
  summarise(floor_error = min(error), .groups = "drop")
series_rows <- bind_rows(lapply(seq_along(h4$series), function(i) {
  s <- h4$series[[i]]
  window <- unlist(s$m)
  grid |>
    filter(application == s$application, component == s$component, e == s$e, rounding == s$rounding,
           specials == "IEEE", m >= window[[1L]], m <= window[[2L]], !is.na(role)) |>
    mutate(series = i, series_label = sprintf("%s · %s · E%d · %s", APPLICATIONS[[s$application]],
                                              COMPONENTS[[s$component]], s$e, s$rounding))
}))
points <- series_rows |>
  left_join(controls, by = c("application", "workload_id")) |>
  mutate(exclusion = case_when(
    isTRUE(excl$nonfinite) & (!is.finite(error) | error <= 0 | coalesce(nonfinite_stores, 0) > 0) ~ "não finito",
    isTRUE(excl$saturation) & (coalesce(out_of_range_stores, 0) > 0 | coalesce(saturated_final, 0) > 0 |
                                 coalesce(increment_out_of_range, 0) > 0) ~ "saturação",
    rounding == "RN" & (coalesce(update_lost_fraction, 0) >= excl$stagnation_rn_fraction |
                          coalesce(increment_zeroed_fraction, 0) >= excl$stagnation_rn_fraction) ~ "estagnação",
    !is.na(floor_error) & error <= excl$floor_factor * floor_error ~ "piso do FP32",
    TRUE ~ NA_character_),
    included = is.na(exclusion), log2_error = log2(error))
write_csv(points |>
            select(application, workload_id, role, series, series_label, component, e, m, rounding, rounding_seed,
                   strategy_id, error, log2_error, floor_error, update_lost_fraction, increment_zeroed_fraction,
                   included, exclusion) |>
            arrange(series, workload_id, m, rounding_seed),
          file.path(tables, "h4_pontos.csv"))

# Mínimos quadrados de y contra m, com o erro padrão da inclinação pelos resíduos (n - 2 graus de liberdade).
fit_slope <- function(m, y) {
  if (length(m) < 2L || length(unique(m)) < 2L) return(c(slope = NA_real_, intercept = NA_real_, se = NA_real_))
  centred <- m - mean(m)
  slope <- sum(centred * (y - mean(y))) / sum(centred^2)
  intercept <- mean(y) - slope * mean(m)
  residuals <- y - intercept - slope * m
  se <- if (length(m) > 2L) sqrt(sum(residuals^2) / (length(m) - 2L) / sum(centred^2)) else NA_real_
  c(slope = slope, intercept = intercept, se = se)
}
verdict <- function(low, high) {
  case_when(is.na(low) | is.na(high) ~ "indeterminada",
            low >= band[[1L]] & high <= band[[2L]] ~ "confirma",
            high < band[[1L]] | low > band[[2L]] ~ "contraria",
            TRUE ~ "inconclusiva")
}
slopes <- points |>
  filter(included) |>
  group_by(series, series_label, application, component, e, rounding, workload_id, role) |>
  group_modify(function(data, key) {
    if (key$rounding == "SR") {
      per_seed <- data |>
        group_by(rounding_seed) |>
        filter(n() >= h4$minimum_points) |>
        summarise(slope = fit_slope(m, log2_error)[["slope"]], intercept = fit_slope(m, log2_error)[["intercept"]],
                  .groups = "drop")
      k <- nrow(per_seed)
      if (k < h4$minimum_seeds) {
        return(tibble(points = nrow(data), seeds = k, slope = NA_real_, intercept = NA_real_, low = NA_real_,
                      high = NA_real_))
      }
      half <- qt(1 - (1 - level) / 2, k - 1L) * sd(per_seed$slope) / sqrt(k)
      tibble(points = nrow(data), seeds = k, slope = mean(per_seed$slope), intercept = mean(per_seed$intercept),
             low = mean(per_seed$slope) - half, high = mean(per_seed$slope) + half)
    } else {
      if (nrow(data) < h4$minimum_points) {
        return(tibble(points = nrow(data), seeds = 1L, slope = NA_real_, intercept = NA_real_, low = NA_real_,
                      high = NA_real_))
      }
      fitted <- fit_slope(data$m, data$log2_error)
      half <- qt(1 - (1 - level) / 2, nrow(data) - 2L) * fitted[["se"]]
      tibble(points = nrow(data), seeds = 1L, slope = fitted[["slope"]], intercept = fitted[["intercept"]],
             low = fitted[["slope"]] - half, high = fitted[["slope"]] + half)
    }
  }) |>
  ungroup() |>
  mutate(band_low = band[[1L]], band_high = band[[2L]], verdict = verdict(low, high)) |>
  arrange(series, role, workload_id)
write_csv(slopes, file.path(tables, "h4_inclinacoes.csv"))

# ---- H3 ------------------------------------------------------------------------------------------------------------
h3 <- plan$h3
state_window <- unlist(h3$state_m)
coefficient_window <- unlist(h3$coefficients_m)
fields <- unlist(h3$fields)
fletcher <- filter(grid, application == h3$application, !is.na(role))
cells <- fletcher |> filter(component == "cross", e == h3$e, coefficients_e == h3$e,
                            m >= state_window[[1L]], m <= state_window[[2L]],
                            coefficients_m >= coefficient_window[[1L]], coefficients_m <= coefficient_window[[2L]])
state_only <- fletcher |> filter(component == "state", e == h3$e, rounding == "RN", specials == "IEEE")
coefficients_only <- fletcher |> filter(component == "coefficients", e == h3$e, !dt2)
quadrature <- bind_rows(lapply(fields, function(f) {
  cells |>
    transmute(workload_id, role, field = f, state_m = m, coefficients_m, observed = .data[[f]]) |>
    left_join(transmute(state_only, workload_id, state_m = m, state_error = .data[[f]]),
              by = c("workload_id", "state_m")) |>
    left_join(transmute(coefficients_only, workload_id, coefficients_m = m, coefficient_error = .data[[f]]),
              by = c("workload_id", "coefficients_m"))
})) |>
  mutate(predicted = sqrt(state_error^2 + coefficient_error^2), ratio = observed / predicted,
         log2_ratio = log2(ratio), outside = abs(log2_ratio) > h3$band_log2) |>
  arrange(workload_id, field, state_m, coefficients_m)
write_csv(quadrature, file.path(tables, "h3_celulas.csv"))

state_centre <- mean(state_window)
coefficient_centre <- mean(coefficient_window)
summary_h3 <- quadrature |>
  filter(is.finite(log2_ratio)) |>
  group_by(workload_id, role, field) |>
  group_modify(function(data, key) {
    base <- tibble(cells = nrow(data), median_log2 = median(data$log2_ratio),
                   q1_log2 = unname(quantile(data$log2_ratio, 0.25)), q3_log2 = unname(quantile(data$log2_ratio, 0.75)),
                   outside_fraction = mean(data$outside))
    if (nrow(data) < h3$minimum_cells) {
      return(mutate(base, trend_state = NA_real_, trend_state_low = NA_real_, trend_state_high = NA_real_,
                    trend_coefficients = NA_real_, trend_coefficients_low = NA_real_,
                    trend_coefficients_high = NA_real_, trend_span = NA_real_, systematic = NA))
    }
    model <- lm(log2_ratio ~ I(state_m - state_centre) + I(coefficients_m - coefficient_centre), data = data)
    intervals <- confint(model, level = level)
    b <- unname(coef(model))
    span <- abs(b[[2L]]) * diff(state_window) + abs(b[[3L]]) * diff(coefficient_window)
    excludes_zero <- function(row) intervals[row, 1L] > 0 | intervals[row, 2L] < 0
    mutate(base, trend_state = b[[2L]], trend_state_low = intervals[2L, 1L], trend_state_high = intervals[2L, 2L],
           trend_coefficients = b[[3L]], trend_coefficients_low = intervals[3L, 1L],
           trend_coefficients_high = intervals[3L, 2L], trend_span = span,
           systematic = span > h3$trend_span_log2 & (excludes_zero(2L) | excludes_zero(3L)))
  }) |>
  ungroup() |>
  mutate(verdict = case_when(cells < h3$minimum_cells | is.na(systematic) ~ "indeterminada",
                             outside_fraction > h3$majority | systematic ~ "contraria",
                             TRUE ~ "confirma"))
overall <- summary_h3 |>
  group_by(workload_id, role) |>
  summarise(field = "p e q", cells = sum(cells),
            verdict = case_when(any(verdict == "contraria") ~ "contraria",
                                all(verdict == "confirma") ~ "confirma", TRUE ~ "indeterminada"), .groups = "drop")
write_csv(bind_rows(summary_h3, overall) |> arrange(role, workload_id, field), file.path(tables, "h3_resumo.csv"))

# ---- Figuras ---------------------------------------------------------------------------------------------------------
role_colours <- c("confirmatória" = "#0072B2", "descritiva" = "#E69F00")
theme_x1 <- theme_article() + theme(legend.title = element_text())
if (nrow(points)) {
  lines <- slopes |> filter(is.finite(slope)) |>
    left_join(points |> group_by(series, workload_id) |> summarise(m_low = min(m), m_high = max(m), .groups = "drop"),
              by = c("series", "workload_id")) |>
    crossing(end = c("low", "high")) |>
    mutate(m = if_else(end == "low", m_low, m_high), log2_error = intercept + slope * m)
  plot <- ggplot(points, aes(m, log2_error, colour = role)) +
    geom_point(aes(shape = included), size = 1.2) +
    geom_line(data = lines, aes(group = interaction(series, workload_id)), linewidth = 0.4) +
    facet_wrap(vars(series_label), scales = "free") +
    scale_shape_manual(values = c("TRUE" = 16, "FALSE" = 4), labels = c("TRUE" = "no ajuste", "FALSE" = "excluído")) +
    scale_colour_manual(values = role_colours) +
    scale_x_continuous(breaks = scales::breaks_width(1)) + scale_y_continuous(labels = num_br()) +
    labs(x = "Bits de mantissa (M)", y = "log2(erro final)", colour = "Carga", shape = "Ponto") +
    theme_x1
  save_figure(plot, "h4-inclinacoes", FIG_W2, 4.2, dir = figures)
}
if (nrow(quadrature)) {
  plot <- ggplot(quadrature, aes(state_m, coefficients_m, fill = log2_ratio)) +
    geom_tile(colour = "white", linewidth = 0.3) +
    geom_text(aes(label = fmt_br(round(log2_ratio, 2) + 0, 2)), size = 2.2) +
    facet_grid(rows = vars(c(l2_p = "p", l2_q = "q")[field]), cols = vars(paste(workload_id, "·", role))) +
    scale_fill_gradient2(low = "#2166AC", mid = "#F7F7F7", high = "#B2182B", midpoint = 0, limits = c(-1, 1),
                         breaks = c(-1, -0.5, 0, 0.5, 1), labels = num_br(accuracy = 0.1), oob = scales::squish) +
    guides(fill = guide_colourbar(barwidth = grid::unit(4, "cm"))) +
    scale_x_continuous(breaks = seq(state_window[[1L]], state_window[[2L]])) +
    scale_y_continuous(breaks = seq(coefficient_window[[1L]], coefficient_window[[2L]])) +
    labs(x = "M do estado", y = "M dos coeficientes", fill = "log2(razão)") +
    theme_x1
  save_figure(plot, "h3-quadratura", FIG_W2, 4.0, dir = figures)
}
