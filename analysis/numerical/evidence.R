# Derive exploratory products from the tables of verified, untimed trials.
invisible(suppressWarnings(Sys.setlocale("LC_CTYPE", "C.UTF-8")))
suppressPackageStartupMessages({
  library(dplyr)
  library(ggplot2)
  library(readr)
  library(tidyr)
})
source("analysis/theme.R")

args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 3L)
input <- args[[1L]]
output <- args[[2L]]
operation <- match.arg(args[[3L]], c("fields", "refinement", "profile"))
tables <- file.path(output, "tables")
figures <- file.path(output, "figures")
dir.create(tables, recursive = TRUE)
dir.create(figures)

read_input <- function(name) {
  path <- file.path(input, name)
  if (!file.exists(path)) return(tibble())
  header <- names(read_csv(path, n_max = 0L, show_col_types = FALSE))
  seed_columns <- intersect(c("seed", "rounding_seed"), header)
  seed_types <- setNames(rep(list(col_character()), length(seed_columns)), seed_columns)
  read_csv(path, col_types = do.call(cols, seed_types), show_col_types = FALSE, guess_max = Inf)
}

contrast_colours <- c("#0072B2", "#D55E00")
shape_pair <- c(16, 17)
evidence_theme <- theme_article() + theme(panel.grid.major.x = element_blank(), legend.title = element_text())

planned <- read_input("planned.csv")
if (nrow(planned)) {
  write_csv(count(planned, node, application, state, status_final, name = "ensaios"),
            file.path(tables, "cobertura.csv"))
}
receipts <- read_input("probe_receipts.csv")
if (nrow(receipts)) write_csv(receipts, file.path(tables, "recibos.csv"))

if (operation == "fields") {
  runs <- read_input("runs_all.csv")
  if (nrow(runs)) {
    usable <- runs$reprohpc_accepted & runs$status == "ok"
    passed <- if ("acc_criterion_pass" %in% names(runs)) {
      tolower(as.character(runs$acc_criterion_pass))
    } else rep(NA_character_, nrow(runs))
    count_or_missing <- function(column) {
      if (column %in% names(runs)) as.numeric(runs[[column]]) else rep(NA_real_, nrow(runs))
    }
    fletcher <- runs$application %in% "fletcher"
    reference_nonfinite <- count_or_missing("acc_nonfinite_reference")
    reference_q_nonfinite <- count_or_missing("acc_q_nonfinite_reference")
    compared <- if_else(fletcher, count_or_missing("acc_n_compared_interior"), count_or_missing("acc_n_compared"))
    compared_q <- count_or_missing("acc_q_n_compared_interior")
    nonfinite <- reference_nonfinite > 0 | (fletcher & reference_q_nonfinite > 0)
    supported <- reference_nonfinite == 0 & compared > 0 &
      (!fletcher | (reference_q_nonfinite == 0 & compared_q > 0))
    assessed <- runs |>
      mutate(adequacy_reason = case_when(
        !usable ~ "coleta indisponível",
        nonfinite ~ "referência não finita",
        !coalesce(supported, FALSE) ~ "suporte da referência indeterminado",
        passed %in% c("true", "1", "false", "0") ~ "critério histórico",
        TRUE ~ "comparação indisponível"),
        adequacy = case_when(
          adequacy_reason == "critério histórico" & passed %in% c("true", "1") ~ "atende DEC-046",
          adequacy_reason == "critério histórico" & passed %in% c("false", "0") ~ "fora da DEC-046",
          TRUE ~ "indeterminada"))
    summary <- assessed |>
      select(any_of(c("node", "application", "workload_id", "strategy_id", "implementation_id", "trial_id",
                      "rounding_seed", "status", "reprohpc_accepted", "reference_sha256", "reference_q_sha256",
                      "acc_max_abs_error", "acc_max_abs_error_rel_running_plane_max_interior",
                      "acc_q_max_abs_error_rel_running_plane_max_interior", "adequacy", "adequacy_reason")))
    write_csv(summary, file.path(tables, "adequacao.csv"))
    # V20 (A1 e C2): erro final contra os bits do formato lógico, por componente. O identificador da estratégia
    # (applications/integration/logical_formats.py) traz componente, E, M, códigos especiais, Δt² e SR. No cruzamento
    # da H3 do X1 (estado e coeficientes na mesma execução), E e M são os do estado, e coefficients_e e coefficients_m
    # os dos coeficientes. Os erros L2 relativos de p e q e o RMSE servem à quadratura da H3.
    if ("strategy_id" %in% names(assessed) && any(startsWith(assessed$strategy_id, "logical-"))) {
      column <- function(name) {
        if (name %in% names(assessed)) as.numeric(assessed[[name]]) else rep(NA_real_, nrow(assessed))
      }
      part <- function(pattern, index) {
        found <- regmatches(assessed$strategy_id, regexec(pattern, assessed$strategy_id))
        vapply(found, function(x) if (length(x)) x[[index + 1L]] else NA_character_, character(1))
      }
      single <- "^logical-(state|coefficients|increment)-e([0-9]+)m([0-9]+)(-fn|-finite)?(-dt2)?(-sr)?$"
      crossed <- "^logical-state-e([0-9]+)m([0-9]+)-coefficients-e([0-9]+)m([0-9]+)$"
      # V21 (DEC-095): o leapfrog incremental do C1 no Fletcher (exmyi), com o estado p ou o incremento de meio passo u
      # num formato lógico; a coluna formulation separa o C1 da formulação original de cada aplicação.
      incremental <- "^logical-c1-(state|increment)-e([0-9]+)m([0-9]+)(-sr)?$"
      grid <- assessed |>
        mutate(p_ratio = column("acc_max_abs_error_rel_running_plane_max_interior"),
               q_ratio = column("acc_q_max_abs_error_rel_running_plane_max_interior"),
               max_abs_k = column("acc_max_abs_error"), l2_p = column("acc_relative_l2_error_interior"),
               l2_q = column("acc_q_relative_l2_error_interior"), rmse = column("acc_rmse"),
               component = coalesce(part(single, 1L), part(incremental, 1L),
                                    if_else(is.na(part(crossed, 1L)), NA_character_, "cross")),
               e = as.integer(coalesce(part(single, 2L), part(incremental, 2L), part(crossed, 1L))),
               m = as.integer(coalesce(part(single, 3L), part(incremental, 3L), part(crossed, 2L))),
               formulation = if_else(startsWith(strategy_id, "logical-c1-"), "c1", "original"),
               rmse_interior = column("acc_rmse_interior"), rmse_q = column("acc_q_rmse_interior"),
               bias = if_else(application == "fletcher", column("acc_mean_signed_error_interior"),
                              column("acc_mean_signed_error")),
               bias_q = column("acc_q_mean_signed_error_interior"),
               # Razão de amplitude ‖c‖/‖r‖ e correlação com a referência: o L2 relativo se decompõe em
               # (A - 1)² + 2 A (1 - ρ). No Fletcher, no domínio físico; no HotSpot3D, na malha toda (V21).
               l2 = column("acc_relative_l2_error"),
               amplitude = if_else(application == "fletcher", column("acc_amplitude_ratio_interior"),
                                   column("acc_amplitude_ratio")),
               amplitude_q = column("acc_q_amplitude_ratio_interior"),
               correlation = if_else(application == "fletcher", column("acc_correlation_interior"),
                                     column("acc_correlation")),
               correlation_q = column("acc_q_correlation_interior"),
               coefficients_e = as.integer(part(crossed, 3L)), coefficients_m = as.integer(part(crossed, 4L)),
               specials = part(single, 4L), dt2 = part(single, 5L), sr = coalesce(part(single, 6L), part(incremental, 4L))) |>
        filter(startsWith(strategy_id, "logical-"), !is.na(component)) |>
        mutate(specials = case_when(specials %in% "-fn" ~ "FN", specials %in% "-finite" ~ "finito", TRUE ~ "IEEE"),
               dt2 = dt2 %in% "-dt2", rounding = if_else(sr %in% "-sr", "SR", "RN"), bits = 1L + e + m,
               error = if_else(application == "fletcher", pmax(p_ratio, q_ratio), max_abs_k),
               limit = if_else(application == "fletcher", 0.1, 0.001))
      # Diagnósticos do candidato (probe_tables.py). Nas escritas do estado (p e q, ou a temperatura): a maior fração
      # entre os campos de atualizações perdidas na escrita (estagnação) e de valores não nulos zerados, e as contagens
      # de escritas fora da faixa e não finitas. No HotSpot3D com formato de incremento, a conversão do próprio
      # incremento vem à parte: a fração de incrementos não nulos zerados e os incrementos fora da faixa do formato.
      diagnostics <- read_input("numerical_diagnostics.csv")
      if (nrow(diagnostics) && all(c("node", "trial_id") %in% names(grid))) {
        largest <- function(x) if (all(is.na(x))) NA_real_ else max(x, na.rm = TRUE)
        total <- function(x) if (all(is.na(x))) NA_real_ else sum(x, na.rm = TRUE)
        diagnostics <- diagnostics |>
          mutate(across(any_of(c("stores", "nonzero_update_rounded_away", "nonzero_rounded_to_zero",
                                 "out_of_range_before_store", "nonfinite_before_store", "saturated_count")),
                        as.numeric), node = as.character(node), trial_id = as.character(trial_id),
                 increment = startsWith(field, "increment"))  # HotSpot3D: increment; Fletcher C1: increment_p e _q
        per_trial <- diagnostics |>
          filter(!increment) |>
          group_by(node, trial_id) |>
          summarise(update_lost_fraction = largest(nonzero_update_rounded_away / stores),
                    rounded_to_zero_fraction = largest(nonzero_rounded_to_zero / stores),
                    out_of_range_stores = total(out_of_range_before_store),
                    nonfinite_stores = total(nonfinite_before_store),
                    saturated_final = largest(saturated_count), .groups = "drop") |>
          full_join(diagnostics |>
                      filter(increment) |>
                      group_by(node, trial_id) |>
                      summarise(increment_zeroed_fraction = largest(nonzero_rounded_to_zero / stores),
                                increment_out_of_range = total(out_of_range_before_store), .groups = "drop"),
                    by = c("node", "trial_id"))
        grid <- left_join(mutate(grid, node = as.character(node), trial_id = as.character(trial_id)), per_trial,
                          by = c("node", "trial_id"))
      }
      grid <- grid |>
        select(any_of(c("node", "application", "workload_id", "strategy_id", "implementation_id", "trial_id",
                        "formulation", "component", "e", "m", "coefficients_e", "coefficients_m", "specials", "dt2", "rounding", "bits",
                        "rounding_seed", "error", "limit", "l2_p", "l2_q", "rmse", "rmse_interior", "rmse_q", "bias",
                        "bias_q", "l2", "amplitude", "amplitude_q", "correlation", "correlation_q",
                        "adequacy", "adequacy_reason", "update_lost_fraction", "rounded_to_zero_fraction",
                        "out_of_range_stores", "nonfinite_stores", "saturated_final", "increment_zeroed_fraction",
                        "increment_out_of_range"))) |>
        arrange(application, formulation, component, rounding, e, m, coefficients_m)
      write_csv(grid, file.path(tables, "grade_em.csv"))
      components <- c(state = "Estado", coefficients = "Coeficientes", increment = "Incremento")
      exponent_colours <- c("2" = "#009E73", "3" = "#E69F00", "4" = "#56B4E9", "5" = "#0072B2", "6" = "#CC79A7",
                            "7" = "#F0E442", "8" = "#D55E00")
      for (app in unique(grid$application)) {
        data <- filter(grid, application == app, component != "cross", formulation == "original", is.finite(error),
                       error > 0) |>
          mutate(component = factor(component, levels = names(components)), e = factor(e))
        if (!nrow(data)) next
        plot <- ggplot(data, aes(m, error, colour = e, shape = rounding)) +
          geom_hline(aes(yintercept = limit), linetype = "dashed", linewidth = 0.3, colour = "grey40") +
          geom_line(aes(group = interaction(e, specials, dt2, rounding), linetype = rounding), linewidth = 0.3) +
          geom_point(size = 1.3) +
          facet_wrap(vars(component), labeller = labeller(component = components)) +
          scale_y_log10(labels = label_log()) + scale_x_continuous(breaks = seq(1, 23, 2)) +
          scale_colour_manual(values = exponent_colours) +
          labs(x = "Bits de mantissa (M)",
               y = if (app == "hotspot3d") "Erro absoluto máximo (K)" else "Razão por plano (maior de p e q)",
               colour = "Expoente (E)", shape = "Arredondamento", linetype = "Arredondamento") +
          evidence_theme
        save_figure(plot, paste0("grade-em-", app), FIG_W2, 3.0, dir = figures)
      }
    }
  }
  evolution <- read_input("evolution_all.csv")
  if (nrow(evolution)) {
    write_csv(evolution, file.path(tables, "trajetorias.csv"))
    # As trajetórias dos formatos lógicos ficam na tabela; a grade E/M as resume numa figura própria.
    shown <- evolution |>
      filter(!grepl("^exmy", implementation_id)) |>
      mutate(plotted_rmse = if_else(is.finite(rmse) & rmse > 0 &
                                    nonfinite_candidate == 0 & nonfinite_reference == 0, rmse, NA_real_))
    if (any(is.finite(shown$plotted_rmse))) {
      for (app in unique(shown$application)) {
        data <- filter(shown, application == app)
        if (!any(is.finite(data$plotted_rmse))) next
        rows <- ceiling(n_distinct(data$implementation_id, data$field) / 4)
        plot <- ggplot(data, aes(time_s, plotted_rmse, group = interaction(node, trial_id))) +
          geom_line(linewidth = 0.3, colour = contrast_colours[1], alpha = 0.7, na.rm = TRUE) +
          geom_point(size = 1, colour = contrast_colours[1], na.rm = TRUE) +
          scale_x_continuous(labels = num_br()) + scale_y_log10(labels = label_log()) +
          facet_wrap(vars(field, implementation_id), ncol = 4,
                     labeller = labeller(field = function(value) ifelse(value == "temperature", "Temperatura", value))) +
          labs(x = "Tempo físico (s)", y = if (app == "hotspot3d") "RMSE (K)" else "RMSE de amplitude") +
          evidence_theme
        save_figure(plot, paste0("trajetorias-", app), FIG_W2, max(2.1, rows * 1.15 + 0.65), dir = figures)
      }
    }
  }
  increments <- read_input("increment_samples.csv")
  if (nrow(increments)) {
    classified <- increments |>
      mutate(ratio = if_else(gap > 0, abs(increment) / gap, NA_real_),
             eligible = in_domain == 1 & is.finite(ratio) & increment != 0,
             add_lost = increment != 0 & sum == state,
             rn_lost = increment != 0 & rn == state,
             sr_lost = increment != 0 & sr == state,
             reaches_store = eligible & is.finite(sum) & sum != state,
             correct_store = case_when(grepl("sr$", implementation_id) ~ stored == sr,
                                       TRUE ~ stored == rn),
             interval = case_when(!eligible ~ "fora do contraste",
                                  ratio < 0.5 ~ "abaixo de meia distância",
                                  ratio == 0.5 ~ "empate",
                                  TRUE ~ "acima de meia distância")) |>
      group_by(node, workload_id, implementation_id, trial_id, seed, step, interval) |>
      summarise(celulas = n(), soma_perdida = sum(add_lost, na.rm = TRUE),
                escrita_rn_perdida = sum(rn_lost & !add_lost, na.rm = TRUE),
                escrita_sr_perdida = sum(sr_lost & !add_lost, na.rm = TRUE),
                rn_fracao = mean(rn_lost, na.rm = TRUE), sr_fracao = mean(sr_lost, na.rm = TRUE),
                rn_erro_medio_k = mean((rn - sum) * scale_k_per_unit, na.rm = TRUE),
                sr_erro_medio_k = mean((sr - sum) * scale_k_per_unit, na.rm = TRUE),
                chegam_escrita = sum(reaches_store, na.rm = TRUE),
                rn_erro_apos_soma_k = mean(((rn - sum) * scale_k_per_unit)[reaches_store], na.rm = TRUE),
                sr_erro_apos_soma_k = mean(((sr - sum) * scale_k_per_unit)[reaches_store], na.rm = TRUE),
                armazenamentos_divergentes = sum(!correct_store | is.na(correct_store)), .groups = "drop")
    write_csv(classified, file.path(tables, "incrementos.csv"))
    shown <- filter(classified, interval != "fora do contraste", armazenamentos_divergentes == 0) |>
      pivot_longer(c(rn_fracao, sr_fracao), names_to = "arredondamento", values_to = "fracao") |>
      mutate(interval = factor(interval, levels = c("abaixo de meia distância", "empate", "acima de meia distância"),
                               labels = c("< 0,5", "= 0,5", "> 0,5")),
             arredondamento = recode(arredondamento, rn_fracao = "RN", sr_fracao = "SR"))
    if (nrow(shown)) {
      plot <- ggplot(shown, aes(interval, fracao, colour = arredondamento, shape = arredondamento)) +
        geom_point(position = position_dodge(width = 0.35), size = 1.4, alpha = 0.75) +
        facet_wrap(vars(implementation_id, step), ncol = 4,
                   labeller = labeller(step = function(value) paste("Passo", value))) +
        scale_x_discrete(drop = FALSE) + scale_y_continuous(limits = c(0, 1), labels = label_percent(decimal.mark = ",")) +
        scale_colour_manual(values = contrast_colours) + scale_shape_manual(values = shape_pair) +
        labs(x = "Incremento / distância até o vizinho em unidades do estado", y = "Atualizações perdidas",
             colour = "Arredondamento", shape = "Arredondamento") + evidence_theme
      save_figure(plot, "incrementos", FIG_W2, 3.3, dir = figures)
    }
  }
}

if (operation == "refinement") {
  estimates <- read_input("refinement_estimates.csv")
  if (nrow(estimates)) {
    write_csv(estimates, file.path(tables, "estimativas.csv"))
    order_columns <- intersect(c("time_order", "space_order"), names(estimates))
    if (length(order_columns)) {
      orders <- pivot_longer(estimates, all_of(order_columns), names_to = "axis", values_to = "order") |>
        filter(is.finite(order))
      if (nrow(orders)) {
        orders <- mutate(orders, axis = recode(axis, time_order = "Tempo", space_order = "Espaço"))
        plot <- ggplot(orders, aes(field, order, colour = axis, shape = axis)) +
          geom_point(position = position_dodge(width = 0.38)) +
          facet_wrap(vars(application, workload_id), scales = "free_x") +
          scale_colour_manual(values = contrast_colours) + scale_shape_manual(values = shape_pair) +
          scale_y_continuous(labels = num_br()) + expand_limits(y = 0) +
          labs(x = "Campo", y = "Ordem observada", colour = "Refinamento", shape = "Refinamento") + evidence_theme
        save_figure(plot, "ordem", FIG_W2, 2.5, dir = figures)
      }
    }
  }
}

if (operation == "profile") {
  counters <- read_input("profile_counters.csv")
  if (nrow(counters)) {
    write_csv(counters, file.path(tables, "contadores.csv"))
    resources <- counters |>
      filter(metric %in% c("launch__registers_per_thread", "sm__warps_active.avg.pct_of_peak_sustained_active",
                           "sm__throughput.avg.pct_of_peak_sustained_elapsed",
                           "dram__throughput.avg.pct_of_peak_sustained_elapsed", "lts__t_sector_hit_rate.pct")) |>
      select(node, workload_id, implementation_id, trial_id, launch, cache, metric, value, unit, reason)
    if (nrow(resources)) write_csv(resources, file.path(tables, "recursos.csv"))
    traffic_metrics <- c(dram_read = "dram__bytes_read.sum", dram_write = "dram__bytes_write.sum",
                         l2 = "lts__t_bytes.sum")
    traffic <- counters |>
      filter(metric %in% traffic_metrics, unit %in% c("byte", "bytes", "B"), is.finite(point_steps), point_steps > 0) |>
      select(node, workload_id, trial_id, implementation_id, launch, cache, point_steps,
             app_device_bytes, l2_cache_bytes, metric, value) |>
      mutate(metric = names(traffic_metrics)[match(metric, traffic_metrics)]) |>
      pivot_wider(names_from = metric, values_from = value)
    if (nrow(traffic)) {
      for (metric in setdiff(names(traffic_metrics), names(traffic))) traffic[[metric]] <- NA_real_
      traffic <- traffic |>
        transmute(node, workload_id, trial_id, implementation_id, launch, cache,
                  buffers_sobre_l2 = if_else(l2_cache_bytes > 0, app_device_bytes / l2_cache_bytes, NA_real_),
                  DRAM = (dram_read + dram_write) / point_steps, L2 = l2 / point_steps) |>
        pivot_longer(c(DRAM, L2), names_to = "hierarquia", values_to = "bytes_por_ponto_passo")
      write_csv(traffic, file.path(tables, "trafego.csv"))
      shown <- filter(traffic, is.finite(bytes_por_ponto_passo))
      if (nrow(shown)) {
        controls_first <- c("fp32", "fp32mixed", "fp16s", "bf16s", "fp8e4m3s")
        implementations <- c(controls_first, sort(setdiff(shown$implementation_id, controls_first)))
        shown <- mutate(shown, implementation_id = factor(implementation_id, levels = implementations))
        plot <- ggplot(shown, aes(implementation_id, bytes_por_ponto_passo, colour = hierarquia, shape = hierarquia)) +
          geom_point(position = position_dodge(width = 0.42), alpha = 0.7) +
          facet_wrap(vars(node, workload_id, cache), ncol = 2) +
          scale_colour_manual(values = contrast_colours) + scale_shape_manual(values = shape_pair) +
          scale_y_continuous(labels = num_br(), limits = c(0, NA)) +
          labs(x = "Implementação", y = "Bytes por ponto-passo", colour = "Nível", shape = "Nível") +
          evidence_theme
        save_figure(plot, "trafego", FIG_W2, 3.3, dir = figures)
      }
    }
  }
}
