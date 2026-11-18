#!/usr/bin/env Rscript
# Figuras da propagação e da variação de precisão por estratégia (DEC-029) — Fase 2, a partir das amostras gravadas pelo
# solver (applications/shared/stencil/run_propagation.py):
#   1. campo p no plano xz pela fonte, num instante, para todas as estratégias;
#   2. |p - p_FP64| no mesmo plano e instante, em escala logarítmica comum;
#   3. histograma de log10 |p - p_FP64| nos pontos do volume amostrado, no instante final: a variação do erro por estratégia;
#   4. erro relativo L2 ao longo do tempo (tabela de analysis/render_propagation.py, se existir).
#
# Uso: Rscript analysis/propagation_figures.R --campaign data/raw/<id> --out results/<id> [--time 0.40] [--strategies a,b,c]
suppressPackageStartupMessages({
  library(dplyr)
  library(readr)
  library(jsonlite)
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
time_s <- as.numeric(opt("--time", "0.40"))
if (is.null(campaign) || is.null(out)) stop("uso: --campaign <dir> --out <dir>")
options(stencil.fig_dir = file.path(out, "figures"))
dir.create(file.path(out, "tables"), recursive = TRUE, showWarnings = FALSE)

meta <- fromJSON(file.path(campaign, "campaign.json"))
runs <- read_csv(file.path(campaign, "runs.csv"), show_col_types = FALSE) %>% filter(status == "ok")
reference <- meta$reference
selection <- opt("--strategies")  # opcional: lista separada por vírgulas, na ordem dos painéis (use outro --out)
ids <- if (is.null(selection)) strategy_order(runs$precision) else intersect(strsplit(selection, ",")[[1]], runs$precision)
workload <- meta$workload$workload_id
stem <- gsub("[^A-Za-z0-9]+", "_", workload)

manifest <- function(id) fromJSON(file.path(campaign, id, "states", "manifest.json"))
# Valor de cada código de um formato (E, M), como em src/common/lowbit_float.hpp.
minifloat_table <- function(e_bits, m_bits, specials) {
  code <- 0:(2^(1 + e_bits + m_bits) - 1)
  sign <- ifelse(code %/% 2^(e_bits + m_bits) == 1, -1, 1)
  exponent <- (code %/% 2^m_bits) %% 2^e_bits
  mantissa <- code %% 2^m_bits
  bias <- 2^(e_bits - 1) - 1
  value <- ifelse(exponent == 0, mantissa * 2^(1 - bias - m_bits), (1 + mantissa / 2^m_bits) * 2^(exponent - bias))
  full <- exponent == 2^e_bits - 1
  value <- if (specials == "ieee") ifelse(full, ifelse(mantissa == 0, Inf, NaN), value) else ifelse(full & mantissa == 2^m_bits - 1, NaN, value)
  sign * value
}
NATIVE_FORMATS <- list(f16 = list(size = 2L, table = minifloat_table(5, 10, "ieee")), bf16 = list(size = 2L, table = minifloat_table(8, 7, "ieee")),
                       e4m3 = list(size = 1L, table = minifloat_table(4, 3, "fn")), e5m2 = list(size = 1L, table = minifloat_table(5, 2, "ieee")))
read_values <- function(path, dtype, n) {
  if (dtype %in% c("f32", "f64")) return(readBin(path, what = numeric(), n = n, size = if (dtype == "f64") 8L else 4L, endian = "little"))
  fmt <- NATIVE_FORMATS[[dtype]]
  fmt$table[readBin(path, what = integer(), n = n, size = fmt$size, signed = FALSE, endian = "little") + 1L]
}
read_sample <- function(id, step) {
  m <- manifest(id)
  planes <- m$nx * m$ny + m$nx * m$nz + m$ny * m$nz
  total <- planes + m$mx * m$my * m$mz
  path <- file.path(campaign, id, "states", sprintf("step_%08d.bin", step))
  a <- read_values(path, m$dtype, total)
  if (length(a) != total) stop("tamanho inesperado: ", path)
  xy_end <- m$nx * m$ny
  xz_end <- xy_end + m$nx * m$nz
  list(xz = matrix(a[(xy_end + 1):xz_end], nrow = m$nx, ncol = m$nz), volume = a[(planes + 1):total], m = m)
}

ref_manifest <- manifest(reference)
steps <- ref_manifest$steps
step <- steps[which.min(abs(steps * ref_manifest$dt - time_s))]
final_step <- max(steps)
t_label <- sub("\\.", ",", sprintf("%.2f", step * ref_manifest$dt))
stride <- 2L  # um a cada dois pontos em cada eixo nas figuras: o painel é pequeno e o PDF fica leve

plane_rows <- function(mat, id, value_name) {
  keep_x <- seq(1, nrow(mat), by = stride)
  keep_z <- seq(1, ncol(mat), by = stride)
  sub <- mat[keep_x, keep_z, drop = FALSE]
  d <- expand.grid(x = keep_x, z = keep_z)
  d[[value_name]] <- as.vector(sub)
  d$precision <- id
  d
}

ref_sample <- read_sample(reference, step)
ref_final <- read_sample(reference, final_step)
value_rows <- list()
diff_rows <- list()
hist_rows <- list()
breaks <- seq(-20, 4, by = 0.5)
for (id in ids) {
  s <- read_sample(id, step)
  value_rows[[id]] <- plane_rows(s$xz, id, "p")
  diff_rows[[id]] <- plane_rows(s$xz - ref_sample$xz, id, "delta")
  f <- read_sample(id, final_step)
  delta <- abs(f$volume - ref_final$volume)
  nonfinite <- sum(!is.finite(delta))
  exact <- sum(delta == 0, na.rm = TRUE)
  log_delta <- log10(delta[is.finite(delta) & delta > 0])
  clipped <- pmin(pmax(log_delta, min(breaks) + 1e-9), max(breaks) - 1e-9)
  h <- hist(clipped, breaks = breaks, plot = FALSE)
  hist_rows[[id]] <- tibble(precision = id, bin_low = head(breaks, -1), bin_high = tail(breaks, -1), count = h$counts,
                            points = length(delta), exact_points = exact, nonfinite_points = nonfinite,
                            reference_l2 = sqrt(sum(ref_final$volume^2)), l2_error = sqrt(sum(delta[is.finite(delta)]^2)))
  message(id, ": máx |delta| no volume final = ", if (length(log_delta)) signif(10^max(log_delta), 3) else 0)
}
hist_table <- bind_rows(hist_rows) %>% mutate(fraction = count / points, relative_l2_error = l2_error / reference_l2)
write_csv(hist_table, file.path(out, "tables", "pointwise_error_histogram_by_strategy.csv"))

levels_order <- ids
per_row <- if (is.null(selection)) 7 else length(ids)
rows <- ceiling(length(ids) / per_row)
panel_height <- FIG_W2 / per_row
strategy_factor <- function(x) factor(x, levels = levels_order)
base_plane <- list(
  coord_fixed(expand = FALSE),
  facet_wrap(~precision, ncol = per_row),
  labs(x = NULL, y = NULL),
  theme_article(),
  theme(axis.text = element_blank(), axis.ticks = element_blank(), panel.grid = element_blank(),
        panel.spacing = unit(1.5, "pt"), strip.text = element_text(size = rel(0.72)),
        legend.position = "top", legend.title = element_text(size = rel(0.85)),
        legend.key.width = unit(32, "pt"), legend.key.height = unit(6, "pt")))

values <- bind_rows(value_rows) %>% mutate(precision = strategy_factor(precision))
ref_values <- values$p[values$precision == reference]
linear <- 0.05 * quantile(abs(ref_values[ref_values != 0]), 0.99, names = FALSE)
vmax <- max(abs(ref_values))
to_u <- function(v) asinh(v / linear) / asinh(vmax / linear)
from_u <- function(u) linear * sinh(u * asinh(vmax / linear))
ticks <- c(-1, -0.5, 0, 0.5, 1)
fig_values <- ggplot(values, aes(x, z, fill = pmax(pmin(to_u(p), 1), -1))) +
  geom_raster() +
  scale_fill_gradientn(colours = c("#053061", "#2166ac", "#92c5de", "#f7f7f7", "#f4a582", "#b2182b", "#67001f"),
                       limits = c(-1, 1), breaks = ticks, labels = function(u) gsub("\\.", ",", sprintf("%.1e", from_u(u))),
                       na.value = "#ff00ff", name = "p",
                       guide = guide_colourbar(title.position = "top", title.hjust = 0.5)) +
  base_plane
print(save_figure(fig_values, sprintf("propagation_field_xz_plane_by_strategy_%s_t%s", stem, sub(",", "_", t_label)),
                  FIG_W2, 0.7 + panel_height * rows))

deltas <- bind_rows(diff_rows) %>% mutate(precision = strategy_factor(precision),
                                          log_delta = ifelse(is.finite(delta), log10(pmax(abs(delta), 1e-300)), NA_real_))
fig_delta <- ggplot(deltas, aes(x, z, fill = pmax(pmin(log_delta, 1), -14))) +
  geom_raster() +
  scale_fill_gradientn(colours = c("#000004", "#3b0f70", "#8c2981", "#de4968", "#fe9f6d", "#fcfdbf"),
                       limits = c(-14, 1), breaks = c(-14, -11, -8, -5, -2, 1),
                       labels = function(x) parse(text = paste0("10^", x)), na.value = "#ff00ff",
                       name = expression("|" * p - p[FP64] * "|"),
                       guide = guide_colourbar(title.position = "top", title.hjust = 0.5)) +
  base_plane
print(save_figure(fig_delta, sprintf("propagation_difference_xz_plane_by_strategy_%s_t%s", stem, sub(",", "_", t_label)),
                  FIG_W2, 0.7 + panel_height * rows))

hist_plot <- hist_table %>% filter(precision != reference) %>%
  mutate(precision = factor(precision, levels = setdiff(levels_order, reference)), group = strategy_group(as.character(precision)))
hist_labels <- hist_plot %>% group_by(precision) %>%
  summarise(exact = first(exact_points) / first(points), rel = first(relative_l2_error), .groups = "drop") %>%
  mutate(label = gsub("\\.", ",", sprintf("L2 %.1e", rel)))
per_row_h <- 6
rows_h <- ceiling(nlevels(hist_plot$precision) / per_row_h)
fig_hist <- ggplot(hist_plot, aes(x = (bin_low + bin_high) / 2, y = fraction, fill = group)) +
  geom_col(width = 0.5) +
  geom_text(data = hist_labels, aes(x = Inf, y = Inf, label = label), inherit.aes = FALSE, hjust = 1.05, vjust = 1.3,
            size = 1.9, family = FIG_FONT) +
  facet_wrap(~precision, ncol = per_row_h) +
  scale_fill_manual(values = STRATEGY_GROUP_COLOURS, drop = FALSE) +
  scale_x_continuous(breaks = seq(-16, 0, by = 8), labels = function(x) parse(text = paste0("10^", x))) +
  scale_y_continuous(n.breaks = 3, expand = expansion(mult = c(0, 0.3)), labels = function(y) gsub("\\.", ",", format(y))) +
  labs(x = expression("|" * p - p[FP64] * "|" ~ "por ponto, no instante final"), y = "Fração dos pontos") +
  theme_article() +
  theme(axis.text = element_text(size = rel(0.72)), strip.text = element_text(size = rel(0.82)),
        panel.spacing = unit(3, "pt"), panel.grid.major = element_blank())
print(save_figure(fig_hist, sprintf("pointwise_error_histogram_by_strategy_%s", stem), FIG_W2, 0.85 + 0.92 * rows_h))

err_path <- file.path(out, "tables", "propagation_error_by_step.csv")
if (file.exists(err_path)) {
  err <- read_csv(err_path, show_col_types = FALSE) %>% filter(precision != reference, relative_l2_error > 0) %>%
    mutate(precision = factor(precision, levels = setdiff(levels_order, reference)), group = strategy_group(as.character(precision)))
  fig_err <- ggplot(err, aes(t_s, relative_l2_error, group = precision, colour = group)) +
    geom_line(linewidth = 0.35, alpha = 0.85) +
    scale_y_log10(breaks = breaks_pow10, labels = label_log()) +
    scale_colour_manual(values = STRATEGY_GROUP_COLOURS, drop = FALSE) +
    labs(x = "Tempo simulado (s)", y = "Erro relativo L2 em relação ao FP64") +
    theme_article()
  print(save_figure(fig_err, sprintf("relative_l2_error_over_time_by_strategy_%s", stem), FIG_W1, 2.6))
}

# Opcional (--grouped): as mesmas figuras do plano, com todas as estratégias organizadas por faixa de bits, nomes
# padronizados (strategy_name) e legendas por extenso. Usa patchwork para empilhar as faixas.
if (!is.null(opt("--grouped"))) {
  group_figure <- function(df, fill_scale, legend_title) {
    groups <- BIT_GROUPS[BIT_GROUPS %in% as.character(bit_group(levels_order))]
    plots <- list(); heights <- c()
    for (g in groups) {
      ids_g <- levels_order[as.character(bit_group(levels_order)) == g]
      wrap_name <- function(x) ifelse(lengths(regmatches(x, gregexpr(" \\+ ", x))) >= 2, sub("^(.*) \\+ ", "\\1\n+ ", x), sub(" \\+ Emu ", " + Emu\n", x))  # nomes longos em duas linhas
      d <- df %>% filter(as.character(precision) %in% ids_g) %>% mutate(name = factor(wrap_name(strategy_name(as.character(precision))), levels = wrap_name(strategy_name(ids_g))))
      if (!nrow(d)) next
      k <- length(ids_g); per_row_g <- 9
      p <- ggplot(d, aes(x, z, fill = fillv)) + geom_raster() + fill_scale + coord_fixed(expand = FALSE) +
        facet_wrap(~ name, ncol = per_row_g) + labs(x = NULL, y = g, fill = legend_title) + theme_article() +
        theme(axis.text = element_blank(), axis.ticks = element_blank(), panel.grid = element_blank(), panel.spacing = unit(1.5, "pt"),
              strip.text = element_text(size = rel(0.68), margin = margin(1, 0, 1, 0)), strip.clip = "off", axis.title.y = element_text(size = rel(0.8)), legend.position = "top",
              legend.title = element_text(size = rel(0.85)), legend.key.width = unit(40, "pt"), legend.key.height = unit(6, "pt"))
      if (k < per_row_g) p <- patchwork::wrap_plots(p, patchwork::plot_spacer(), widths = c(k, per_row_g - k))
      plots[[g]] <- p; heights <- c(heights, ceiling(k / per_row_g))
    }
    patchwork::wrap_plots(plots, ncol = 1, heights = heights, guides = "collect") & theme(legend.position = "top")
  }
  vals_g <- values %>% mutate(fillv = pmax(pmin(to_u(p), 1), -1))
  fill_v <- scale_fill_gradientn(colours = c("#053061", "#2166ac", "#92c5de", "#f7f7f7", "#f4a582", "#b2182b", "#67001f"), limits = c(-1, 1), breaks = ticks,
                                 labels = function(u) gsub("\\.", ",", sprintf("%.1e", from_u(u))), na.value = "#ff00ff",
                                 guide = guide_colourbar(title.position = "top", title.hjust = 0.5))
  rows_total <- sum(ceiling(table(as.character(bit_group(levels_order))) / 9))
  print(save_figure(group_figure(vals_g, fill_v, "Pressão da onda no plano xz pela fonte (unidades do solver)"),
                    sprintf("propagation_field_grouped_%s_t%s", stem, sub(",", "_", t_label)), FIG_W2, 0.9 + (FIG_W2 / 9) * rows_total))
  dels_g <- deltas %>% mutate(fillv = pmax(pmin(log_delta, 1), -14))
  fill_d <- scale_fill_gradientn(colours = c("#000004", "#3b0f70", "#8c2981", "#de4968", "#fe9f6d", "#fcfdbf"), limits = c(-14, 1), breaks = c(-14, -11, -8, -5, -2, 1),
                                 labels = function(x) parse(text = paste0("10^", x)), na.value = "#ff00ff", guide = guide_colourbar(title.position = "top", title.hjust = 0.5))
  print(save_figure(group_figure(dels_g, fill_d, "Diferença absoluta em relação ao FP64 (mesmo plano e instante)"),
                    sprintf("propagation_difference_grouped_%s_t%s", stem, sub(",", "_", t_label)), FIG_W2, 0.9 + (FIG_W2 / 9) * rows_total))
}
