suppressPackageStartupMessages({
  library(dplyr)
  library(readr)
  library(ggplot2)
})
source("analysis/theme.R")
args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 2L)
output <- args[[2L]]
dir.create(output, recursive = TRUE, showWarnings = FALSE)
rows <- read_csv(file.path(args[[1L]], "timing.csv"), show_col_types = FALSE)
controls <- filter(rows, block_x == 32, block_y == 8) |>
  select(edge, precision, block, reference_s = kernel_s)
stopifnot(nrow(rows) == 72L, nrow(controls) == 12L, all(rows$region_s >= 0.4),
          all(is.finite(rows$kernel_s) & rows$kernel_s > 0))
ratios <- left_join(rows, controls, by = c("edge", "precision", "block"), relationship = "many-to-one") |>
  mutate(shape = factor(paste0(block_x, "×", block_y), levels = c("32×8", "16×16", "64×4", "16×8", "32×4", "64×2")),
         ratio = kernel_s / reference_s)
stopifnot(all(is.finite(ratios$ratio)), !anyNA(ratios$shape))
summary <- ratios |>
  group_by(edge, precision, shape) |>
  summarise(n = n(), median_ratio = median(ratio), min_ratio = min(ratio), max_ratio = max(ratio),
            loaded_samples = sum(loaded_samples), gfx_2400_samples = sum(gfx_2400_samples),
            memory_mhz = paste(sort(unique(na.omit(memory_mhz))), collapse = " / "),
            event_samples = sum(event_samples), .groups = "drop")
write_csv(ratios, file.path(output, "razoes.csv"))
write_csv(summary, file.path(output, "resumo.csv"))
figure <- ggplot(summary, aes(median_ratio, shape, colour = precision, shape = precision)) +
  geom_vline(xintercept = 1, linewidth = 0.3, colour = "grey60", linetype = "dashed") +
  geom_linerange(aes(xmin = min_ratio, xmax = max_ratio), position = position_dodge(width = 0.45), linewidth = 0.4) +
  geom_point(position = position_dodge(width = 0.45), size = 1.5) +
  facet_wrap(vars(edge), labeller = labeller(edge = function(x) paste0(x, "³ pontos físicos"))) +
  scale_colour_manual(values = c(fp32 = "#0072B2", fp64 = "#D55E00"), labels = c("FP32", "FP64")) +
  scale_shape_manual(values = c(fp32 = 16, fp64 = 17), labels = c("FP32", "FP64")) +
  scale_x_continuous(labels = num_br()) +
  labs(x = "Razão de tempo do kernel em relação ao bloco 32×8", y = "Dimensões do bloco") +
  theme_article()
save_figure(figure, "dimensoes-bloco-fletcher", FIG_W2, 2.65, dir = output)
