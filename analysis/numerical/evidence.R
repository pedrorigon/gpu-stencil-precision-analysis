# Derive exploratory products from the tables of verified, untimed trials.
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

save_figure <- function(name, plot) {
  ggsave(file.path(figures, name), plot, width = 8, height = 5, dpi = 180)
}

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
    summary <- runs |>
      mutate(adequacy = case_when(
        usable & passed %in% c("true", "1") ~ "atende DEC-046",
        usable & passed %in% c("false", "0") ~ "fora da DEC-046",
        TRUE ~ "indeterminada"
      )) |>
      select(any_of(c("node", "application", "workload_id", "strategy_id", "implementation_id", "trial_id",
                      "rounding_seed", "status", "reprohpc_accepted", "reference_sha256", "reference_q_sha256",
                      "acc_max_abs_error", "acc_max_abs_error_rel_running_plane_max_interior",
                      "acc_q_max_abs_error_rel_running_plane_max_interior", "adequacy")))
    write_csv(summary, file.path(tables, "adequacao.csv"))
  }
  evolution <- read_input("evolution_all.csv")
  if (nrow(evolution)) {
    write_csv(evolution, file.path(tables, "trajetorias.csv"))
    shown <- filter(evolution, is.finite(rmse), rmse > 0, nonfinite_candidate == 0, nonfinite_reference == 0)
    if (nrow(shown)) {
      save_figure("trajetorias.png", ggplot(shown, aes(time_s, rmse, colour = implementation_id,
                                                        group = interaction(node, trial_id))) +
        geom_line() + geom_point(size = 0.8) + scale_y_log10() +
        facet_wrap(vars(application, field), scales = "free") +
        labs(x = "Tempo físico (s)", y = "RMSE das amostras", colour = "Implementação",
             caption = "Zero e amostras não finitas constam na tabela de trajetórias.") + theme_article())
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
                armazenamentos_divergentes = sum(!correct_store | is.na(correct_store)), .groups = "drop")
    write_csv(classified, file.path(tables, "incrementos.csv"))
    shown <- filter(classified, interval != "fora do contraste", armazenamentos_divergentes == 0) |>
      pivot_longer(c(rn_fracao, sr_fracao), names_to = "arredondamento", values_to = "fracao")
    if (nrow(shown)) {
      save_figure("incrementos.png", ggplot(shown, aes(interval, fracao, colour = arredondamento)) +
        geom_point(position = position_dodge(width = 0.35), alpha = 0.65) + facet_wrap(vars(implementation_id, step)) +
        scale_y_continuous(labels = scales::label_percent()) +
        labs(x = "Distância direcional", y = "Fração de atualizações perdidas", colour = "Observação pareada") +
        theme_article() + theme(axis.text.x = element_text(angle = 25, hjust = 1)))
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
        save_figure("ordem.png", ggplot(orders, aes(field, order, colour = axis)) +
          geom_point() + facet_wrap(vars(application, workload_id), scales = "free_x") +
          labs(x = "Campo", y = "Ordem observada", colour = "Refinamento") + theme_article())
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
        save_figure("trafego.png", ggplot(shown, aes(implementation_id, bytes_por_ponto_passo, colour = hierarquia)) +
          geom_point(position = position_dodge(width = 0.4), alpha = 0.65) +
          facet_wrap(vars(node, workload_id, cache)) +
          labs(x = "Implementação", y = "Bytes por ponto-passo útil", colour = "Nível de memória",
               caption = "Cada ponto representa um lançamento com replay. A tabela traz a razão entre buffers e L2.") +
          theme_article())
      }
    }
  }
}
