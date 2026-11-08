#!/usr/bin/env Rscript
# Histogramas de desempenho por estratégia (DEC-029) — Fase 2: a distribuição da vazão entre as replicações, para cada
# estratégia e workload de uma ou mais campanhas (runs.csv). Tentativas contaminadas ou com falha ficam fora, como em
# analysis/precision_tradeoff.Rmd: vale a primeira tentativa válida de cada linha do desenho. Nenhum outlier é excluído.
#
# Uso: Rscript analysis/performance_histograms.R --campaign data/raw/<id> --out results/<id> [--min-replicates 5]
suppressPackageStartupMessages({
  library(dplyr)
  library(readr)
  library(tidyr)
})
args <- commandArgs(trailingOnly = TRUE)
opt <- function(name, default = NULL) {
  i <- match(name, args)
  if (is.na(i)) default else args[i + 1]
}
script_dir <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE))))
source(file.path(script_dir, "theme_article.R"))
campaign <- opt("--campaign")
out <- opt("--out")
min_replicates <- as.integer(opt("--min-replicates", "5"))
if (is.null(campaign) || is.null(out)) stop("uso: --campaign <dir> --out <dir>")
options(stencil.fig_dir = file.path(out, "figures"))
dir.create(file.path(out, "tables"), recursive = TRUE, showWarnings = FALSE)

runs <- read_csv(file.path(campaign, "runs.csv"), show_col_types = FALSE, guess_max = 1e5)
valid <- runs %>%
  mutate(contaminated = as.character(contaminated) %in% c("TRUE", "True", "true", "1")) %>%
  filter(status == "ok", !contaminated) %>%
  group_by(run_order) %>% slice_min(attempt, n = 1, with_ties = FALSE) %>% ungroup() %>%
  mutate(kernel_gsamples = cell_updates / kernel_region_s / 1e9, total_gsamples = cell_updates / time_total_s / 1e9)

distribution <- valid %>%
  pivot_longer(c(kernel_gsamples, total_gsamples), names_to = "metric", values_to = "value") %>%
  group_by(application, workload_id, precision, metric) %>%
  summarise(n = n(), median = median(value), mean = mean(value), sd = sd(value), cv_pct = 100 * sd(value) / mean(value),
            q1 = quantile(value, 0.25), q3 = quantile(value, 0.75), min = min(value), max = max(value),
            ci95_half = if (n() > 1) qt(0.975, n() - 1) * sd(value) / sqrt(n()) else NA_real_, .groups = "drop")
write_csv(distribution, file.path(out, "tables", "performance_distribution_by_strategy.csv"))

draw <- function(d, metric_name, axis_title, file_stem) {
  stats <- distribution %>% filter(workload_id == d$workload_id[1], metric == metric_name, precision %in% d$precision) %>%
    mutate(precision = factor(precision, levels = levels(d$precision)),
           label = gsub("\\.", ",", sprintf("n = %d\nCV = %.2f%%", n, cv_pct)))
  per_row <- 6
  rows <- ceiling(nlevels(d$precision) / per_row)
  fig <- ggplot(d, aes(x = .data[[metric_name]], fill = strategy_group(as.character(precision)))) +
    geom_histogram(bins = 8, colour = "white", linewidth = 0.15) +
    geom_vline(data = stats, aes(xintercept = median), linewidth = 0.3, colour = "black") +
    geom_label(data = stats, aes(x = Inf, y = Inf, label = label), inherit.aes = FALSE, hjust = 1, vjust = 1, fill = "white",
               label.size = 0, label.padding = unit(1.2, "pt"), size = 1.9, lineheight = 0.9, family = FIG_FONT) +
    facet_wrap(~precision, scales = "free", ncol = per_row) +
    scale_fill_manual(values = STRATEGY_GROUP_COLOURS, drop = FALSE) +
    scale_x_continuous(n.breaks = 3, labels = label_number(decimal.mark = ",", big.mark = ".")) +
    scale_y_continuous(n.breaks = 3, expand = expansion(mult = c(0, 0.45))) +
    labs(x = axis_title, y = "Execuções") +
    theme_article() +
    theme(axis.text = element_text(size = rel(0.72)), strip.text = element_text(size = rel(0.82)),
          panel.spacing = unit(3, "pt"), panel.grid.major = element_blank())
  save_figure(fig, file_stem, FIG_W2, 0.85 + 0.92 * rows)
}

for (w in unique(valid$workload_id)) {
  d <- valid %>% filter(workload_id == w) %>% add_count(precision, name = "n_rep") %>% filter(n_rep >= min_replicates)
  if (!nrow(d)) {
    message("sem replicações suficientes em ", w)
    next
  }
  d <- d %>% mutate(precision = factor(precision, levels = strategy_order(precision)))
  stem <- gsub("[^A-Za-z0-9]+", "_", w)
  print(draw(d, "kernel_gsamples", "Vazão na região de kernels (GSamples/s)",
             paste0("performance_histogram_kernel_throughput_by_strategy_", stem)))
  print(draw(d, "total_gsamples", "Vazão no tempo total (GSamples/s)",
             paste0("performance_histogram_total_throughput_by_strategy_", stem)))
}
