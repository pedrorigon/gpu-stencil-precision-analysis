invisible(suppressWarnings(Sys.setlocale("LC_CTYPE", "C.UTF-8")))
suppressPackageStartupMessages({
  library(dplyr)
  library(purrr)
  library(readr)
})
source("analysis/theme.R")

paths <- commandArgs(trailingOnly = TRUE)
stopifnot(length(paths) == 2, file.exists(file.path(paths[1], "MANIFEST.sha256")))
raw <- paths[1]
out <- paths[2]
design <- read_csv(file.path(raw, "design.csv"), show_col_types = FALSE)
stopifnot(nrow(design) == 72L)
results <- map_dfr(seq_len(nrow(design)), function(i) {
  x <- design[i, ]
  launch <- paste(x$block_x, x$block_y, sep = "×")
  id <- sprintf("timing-%d-%d-%s-%dx%d", x$block, x$edge, x$precision, x$block_x, x$block_y)
  r <- jsonlite::read_json(file.path(raw, id, "result.json"))
  stopifnot(r$status == "ok", r$config$steps == 32L, r$config$precision == x$precision)
  mutate(x, launch = launch, kernel_ms = r$timing$kernel_time_per_sim_s * 1000,
         recorded_s = r$timing$kernel_region_total_s, repetitions = r$timing$repetitions,
         capped = r$timing$repetitions_capped)
})
stopifnot(all(is.finite(results$kernel_ms)), all(results$kernel_ms > 0))
report <- results |>
  mutate(ratio_64x4 = kernel_ms / kernel_ms[launch == "64×4"], .by = c(block, edge, precision))
write_csv(report, file.path(out, "ensaios.csv"))
summary <- summarise(report, n = n(), time_ms = median(kernel_ms), ratio = median(ratio_64x4),
                     min = min(ratio_64x4), max = max(ratio_64x4), capped = sum(capped),
                     .by = c(edge, precision, launch)) |>
  arrange(edge, precision, ratio)
write_csv(summary, file.path(out, "resumo.csv"))
report$launch <- factor(report$launch, c("32×4", "64×2", "128×1", "32×8", "64×4", "128×2"))
p <- ggplot(report, aes(launch, ratio_64x4)) +
  geom_hline(yintercept = 1, linetype = 2, linewidth = 0.35, colour = "grey35") +
  geom_point(position = position_jitter(width = 0.11, height = 0, seed = 8671), alpha = 0.7, size = 1.25) +
  facet_grid(precision ~ edge, labeller = labeller(edge = function(size) paste(size, size, 16, sep = " × "))) +
  scale_y_log10(labels = num_br()) +
  labs(x = "Bloco de threads", y = "Razão de tempo em relação a 64 × 4") +
  theme_article() + theme(panel.grid.major.x = element_blank())
save_figure(p, "dimensoes-bloco-hotspot", FIG_W2, 3.2, dir = out)
