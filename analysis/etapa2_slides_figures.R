#!/usr/bin/env Rscript
# Gráficos da apresentação da Etapa 2 (Fase 2): leem só as tabelas geradas pelo caderno (results/etapa2/tables/) e o conjunto
# consolidado (data/tupi5/). Mostram menos elementos que as figuras do relatório, para serem lidos em projeção: as demais
# estratégias ficam em cinza, ou entram só nas figuras completas do relatório. Paleta e fundo do template dos slides.
#
# Uso: Rscript analysis/etapa2_slides_figures.R [saída]   (padrão: results/etapa2_slides/figures)
invisible(Sys.setlocale("LC_CTYPE", "C.UTF-8"))
suppressPackageStartupMessages({
  library(dplyr); library(tidyr); library(readr); library(ggplot2); library(patchwork); library(ggrepel); library(stringr)
})
args <- commandArgs(trailingOnly = TRUE)
OUT <- if (length(args)) args[1] else "results/etapa2_slides/figures"
TAB <- "results/etapa2/tables"
dir.create(OUT, recursive = TRUE, showWarnings = FALSE)
source("analysis/theme_article.R")

FONT <- "Liberation Sans"
INK <- "#212121"; MUTED <- "#4C4C4C"; GRID <- "#E8E8E8"; FADE <- "#BDBDBD"
RED <- "#800000"; BLUE <- "#0A6F9C"; ORANGE <- "#C46C00"; PURPLE <- "#5E3C99"
GROUP_COL <- setNames(c(RED, BLUE, ORANGE, PURPLE), STRATEGY_GROUPS)
num <- function(x, d = 2) unname(mapply(function(v, k) if (is.na(v)) NA_character_ else formatC(v, format = "f", digits = k, decimal.mark = ",", big.mark = "."), x, d))
int <- function(x) formatC(x, format = "d", big.mark = ".", decimal.mark = ",")
sci10 <- function(x) parse(text = sprintf("10^%d", round(log10(x))))
grid_lab <- function(n) sprintf("%d×%d×%d", n, n, n)
read_tab <- function(name) read_csv(file.path(TAB, paste0(name, ".csv")), show_col_types = FALSE)
APP_LEVELS <- c("HotSpot3D", "Fletcher")
app_factor <- function(a) factor(if_else(a == "hotspot3d", "HotSpot3D", "Fletcher"), levels = APP_LEVELS)
save_png <- function(p, name, w, h) ggsave(file.path(OUT, paste0(name, ".png")), p, width = w, height = h, units = "in", dpi = 220, bg = "white", device = "png", type = "cairo")
theme_slide <- function(size = 12) {
  theme_minimal(base_size = size, base_family = FONT) +
    theme(text = element_text(colour = INK), axis.text = element_text(colour = MUTED), panel.grid.minor = element_blank(),
          panel.grid.major = element_line(colour = GRID, linewidth = 0.35), strip.text = element_text(face = "bold", size = rel(1.08), colour = INK, margin = margin(0, 0, 4, 0)),
          legend.position = "top", legend.title = element_blank(), legend.margin = margin(0, 0, 0, 0), legend.box.margin = margin(0, 0, -6, 0),
          legend.key.size = unit(11, "pt"), axis.title = element_text(colour = MUTED, size = rel(0.95)), plot.margin = margin(4, 8, 4, 4), panel.spacing = unit(14, "pt"),
          plot.title = element_text(size = rel(1), face = "bold", colour = INK, margin = margin(0, 0, 4, 0)))
}

# ---------------- slide: tempo absoluto e speedup ----------------
perf <- read_tab("speedup_all_strategies_two_domains") %>% filter(col == "a")
SEL_TIME <- list(hotspot3d = c("fp64", "oz64", "fp32", "q32d", "fp16s", "fp16dsr", "q8dsr", "fp8e4m3s"), fletcher = c("fp64", "dw32", "fp32", "q32", "fp16s", "fp8e4m3s", "q8sr", "fp5e2m2z"))
tt <- perf %>% filter((application == "hotspot3d" & precision %in% SEL_TIME$hotspot3d) | (application == "fletcher" & precision %in% SEL_TIME$fletcher)) %>%
  mutate(app = app_factor(application), group = factor(group, levels = STRATEGY_GROUPS), label = paste0(num(total, if_else(application == "hotspot3d", 3, 2)), " s    ", num(ratio, 2), "×"))
tt_plot <- function(a) {
  d <- tt %>% filter(app == a) %>% arrange(total) %>% mutate(name = factor(name, levels = name))
  ggplot(d, aes(total, name)) + geom_col(aes(fill = group), width = 0.68, show.legend = TRUE) + geom_text(aes(label = label), hjust = -0.04, size = 3.7, family = FONT, colour = INK) +
    scale_x_continuous(expand = expansion(mult = c(0, 0.62))) + scale_fill_manual(values = GROUP_COL, drop = FALSE, name = NULL) + labs(x = NULL, y = NULL, title = sprintf("%s, malha 248×248×248", a)) +
    theme_slide() + theme(axis.text.x = element_blank(), panel.grid = element_blank(), axis.line.y = element_line(colour = FADE, linewidth = 0.4), axis.text.y = element_text(colour = INK))
}
save_png((tt_plot("HotSpot3D") | (tt_plot("Fletcher") + guides(fill = "none"))) + plot_layout(guides = "collect") & theme(legend.position = "top"), "time_and_speedup_248", 9.3, 3.75)

# ---------------- slide: gargalo ----------------
bw <- read_tab("performance_all_strategies_two_domains") %>% mutate(app = app_factor(application), group = factor(group, levels = STRATEGY_GROUPS), row = sprintf("%s, %d³", app, n_dom))
PEAK <- as.numeric(str_match(paste(readLines("results/etapa2/numbers.tex"), collapse = "\n"), "\\\\NumDramPeak\\}\\{([0-9.]+)\\}")[, 2])
row_levels <- rev(c("HotSpot3D, 248³", "HotSpot3D, 984³", "Fletcher, 248³", "Fletcher, 536³"))
bw <- bw %>% mutate(row = factor(plot_text(row), levels = plot_text(row_levels)))
marks <- bw %>% filter(precision %in% c("fp64", "fp32"))
p_bw <- ggplot(bw, aes(bw, row)) + geom_vline(xintercept = PEAK, linetype = "22", linewidth = 0.55, colour = INK) +
  geom_point(aes(colour = group), size = 2, alpha = 0.6, position = position_jitter(height = 0.2, width = 0, seed = 3)) +
  geom_point(data = marks, aes(fill = group), shape = 21, size = 3.8, colour = "white", stroke = 0.7, show.legend = FALSE) +
  geom_text_repel(data = marks, aes(label = name), direction = "x", nudge_y = 0.34, size = 3.5, family = FONT, fontface = "bold", colour = INK, min.segment.length = 0, segment.size = 0.2, segment.colour = MUTED, box.padding = 0.25, seed = 9) +
  annotate("text", x = PEAK, y = 4.62, label = sprintf("pico da DRAM: %s GB/s", int(PEAK)), hjust = 1.03, vjust = 0, size = 3.6, family = FONT, colour = INK) +
  scale_colour_manual(values = GROUP_COL, drop = FALSE, name = NULL) + scale_fill_manual(values = GROUP_COL, drop = FALSE, guide = "none") +
  scale_x_continuous(limits = c(0, 1090), breaks = seq(0, 1000, 250), labels = int, expand = expansion(mult = c(0.01, 0.01))) + scale_y_discrete(expand = expansion(add = c(0.5, 0.75))) +
  guides(colour = guide_legend(override.aes = list(size = 3, alpha = 1), nrow = 1)) + labs(x = "Banda efetiva nos kernels (GB/s)", y = NULL) + theme_slide() + theme(axis.text.y = element_text(colour = INK), panel.grid.major.y = element_blank())
save_png(p_bw, "effective_bandwidth_vs_peak", 5.9, 3.95)

# ---------------- slide: escalabilidade e memória ----------------
hm <- read_tab("scaling_heatmap_all_strategies") %>% mutate(app = app_factor(application))
HL <- c("fp64", "fp32", "fp8e4m3s")
HL_NAME <- c(fp64 = "FP64", fp32 = "FP32", fp8e4m3s = "E4M3 + Arm")
HL_COL <- c(fp64 = RED, fp32 = BLUE, fp8e4m3s = ORANGE)
hm_h <- hm %>% filter(precision %in% HL)
ends <- hm_h %>% group_by(app, precision) %>% slice_max(n, n = 1) %>% ungroup()
p_gs <- ggplot(hm, aes(n, gs, group = precision)) + geom_line(colour = FADE, linewidth = 0.25, alpha = 0.55) +
  geom_line(data = hm_h, aes(colour = precision), linewidth = 1) + geom_text_repel(data = ends, aes(label = HL_NAME[precision], colour = precision), direction = "y", hjust = 0, nudge_x = 12, xlim = c(NA, Inf), size = 3.4, family = FONT, fontface = "bold", segment.size = 0.15, min.segment.length = 0, box.padding = 0.12, seed = 3) +
  facet_wrap(~ app, scales = "free", ncol = 1) + scale_colour_manual(values = HL_COL, guide = "none") + scale_y_log10(labels = function(x) num(x, ifelse(!is.na(x) & x < 10, 1, 0))) + coord_cartesian(clip = "off") +
  scale_x_continuous(expand = expansion(mult = c(0.02, 0.28)), breaks = function(l) if (l[2] > 800) c(120, 500, 984) else c(120, 300, 536)) + labs(x = "N (malha N×N×N)", y = "Vazão nos kernels (GAtualizações/s)") + theme_slide(11)
sh <- hm %>% group_by(app, n) %>% summarise(med = median(share), lo = min(share), hi = max(share), .groups = "drop")
sh_end <- sh %>% group_by(app) %>% slice_max(n, n = 1) %>% ungroup()
APP_COL <- c(HotSpot3D = BLUE, Fletcher = RED)
p_sh <- ggplot(sh, aes(n, med, colour = app, fill = app)) + geom_ribbon(aes(ymin = lo, ymax = hi), alpha = 0.14, colour = NA) + geom_line(linewidth = 1) +
  geom_text(data = sh_end, aes(label = sprintf("%s: %s%%", app, num(med, 0))), hjust = 1, vjust = -0.75, size = 3.4, family = FONT, fontface = "bold") +
  scale_colour_manual(values = APP_COL, guide = "none") + scale_fill_manual(values = APP_COL, guide = "none") + scale_y_continuous(labels = function(x) paste0(x, "%")) + scale_x_continuous(breaks = c(120, 500, 984)) +
  labs(x = "N (malha N×N×N)", y = NULL, title = "Cópias host-GPU no tempo total") + theme_slide(11)
cap <- read_tab("capacity_by_strategy") %>% mutate(app = app_factor(application))
cp <- cap %>% filter((application == "hotspot3d" & precision %in% c("fp64", "fp32", "fp16s", "fp8e4m3s")) | (application == "fletcher" & precision %in% c("fp64", "fp32", "fp16s", "fp8e4m3s", "bf16"))) %>%
  mutate(group = factor(group, levels = STRATEGY_GROUPS), name2 = if_else(application == "fletcher" & precision == "bf16", "BF16", name), key = paste(app, name2)) %>% arrange(app, n_series) %>% mutate(key = factor(key, levels = rev(key)))
p_cap <- ggplot(cp, aes(n_series, key)) + geom_col(aes(fill = group), width = 0.72) + geom_text(aes(label = paste0(int(n_series), "³")), hjust = -0.1, size = 3.3, family = FONT, colour = INK) +
  facet_grid(app ~ ., scales = "free_y", space = "free_y", switch = "y") + scale_y_discrete(labels = function(x) sub("^(HotSpot3D|Fletcher) ", "", x)) + scale_x_continuous(expand = expansion(mult = c(0, 0.24))) + scale_fill_manual(values = GROUP_COL, guide = "none") +
  labs(x = NULL, y = NULL, title = "Maior malha que cabe na GPU") + theme_slide(11) + theme(axis.text.x = element_blank(), panel.grid = element_blank(), axis.text.y = element_text(colour = INK, size = rel(0.92)), strip.placement = "outside", strip.text.y.left = element_text(angle = 0, size = rel(0.85), hjust = 1), panel.spacing = unit(4, "pt"))
save_png(wrap_plots(A = p_gs, B = p_sh, C = p_cap, design = "AB\nAC", widths = c(1.2, 1)), "scaling_copies_capacity", 9.3, 3.85)

# ---------------- slide: acurácia ----------------
lad <- read_tab("error_ladder_248") %>% filter(!is.na(l2), l2 > 0) %>% mutate(app = app_factor(application), group = factor(group, levels = STRATEGY_GROUPS), name = strategy_name(precision))
lim <- read_tab("error_limits_by_workload") %>% filter(workload_id == "fl-tti-c248-a16-t0.5") %>% pull(limit_rel_l2)
lab_e <- lad %>% filter((application == "hotspot3d" & precision %in% c("oz64", "q32d", "fp32", "q8dsr", "fp8e4m3s")) | (application == "fletcher" & precision %in% c("dw32", "fp32", "fp16s", "fp8e4m3s", "bf16")))
lad <- lad %>% mutate(app = factor(app, levels = APP_LEVELS)); lab_e <- lab_e %>% mutate(app = factor(app, levels = APP_LEVELS))
p_err <- ggplot(lad, aes(l2, 0)) + geom_vline(data = tibble(app = factor("Fletcher", levels = APP_LEVELS), v = lim), aes(xintercept = v), linetype = "22", linewidth = 0.55, colour = INK) +
  geom_point(aes(colour = group), size = 2.1, alpha = 0.7, position = position_jitter(height = 0.18, width = 0, seed = 2)) +
  geom_point(data = lab_e, aes(fill = group), shape = 21, colour = "white", stroke = 0.6, size = 3.4) +
  geom_text_repel(data = lab_e, aes(label = name), size = 3.25, family = FONT, colour = INK, direction = "x", nudge_y = 0.62, min.segment.length = 0, segment.size = 0.2, segment.colour = MUTED, force = 2, max.overlaps = Inf, seed = 4, box.padding = 0.15) +
  geom_text(data = tibble(app = factor("Fletcher", levels = APP_LEVELS), v = lim, y = -0.72), aes(v, y, label = sprintf("limite de discretização: %se-02", num(lim * 100, 1))), hjust = -0.03, size = 3.1, family = FONT, colour = INK) +
  facet_wrap(~ app, ncol = 1) + scale_x_log10(breaks = 10^seq(-15, 5, 5), labels = sci10, expand = expansion(mult = 0.04)) + scale_y_continuous(limits = c(-0.95, 1.05), breaks = NULL) + scale_colour_manual(values = GROUP_COL, drop = FALSE, name = NULL) + scale_fill_manual(values = GROUP_COL, drop = FALSE, guide = "none") +
  guides(colour = guide_legend(override.aes = list(size = 3, alpha = 1), nrow = 1)) + labs(x = "Erro L2 relativo ao FP64, malha 248×248×248 (escala log)", y = NULL) + theme_slide(11.5) + theme(strip.text = element_text(hjust = 0))
save_png(p_err, "error_by_strategy_248", 6.0, 3.95)

# ---------------- slide: evolução do erro ----------------
ev <- read_tab("error_over_time") %>% mutate(app = app_factor(application), name = strategy_name(precision))
EV_SEL <- list(hotspot3d = c("fp32", "fp16s", "fp16d", "fp16dsr", "oz64"), fletcher = c("dw32", "fp32", "fp16s", "fp16ssr", "fp8e4m3s"))
ev_s <- ev %>% filter((application == "hotspot3d" & precision %in% EV_SEL$hotspot3d) | (application == "fletcher" & precision %in% EV_SEL$fletcher)) %>% mutate(group = factor(strategy_group(precision), levels = STRATEGY_GROUPS))
ev_end <- ev_s %>% group_by(app, name) %>% slice_max(frac, n = 1) %>% ungroup()
p_ev <- ggplot(ev_s, aes(frac, l2, group = precision, colour = group)) + geom_line(linewidth = 0.85) +
  geom_text_repel(data = ev_end, aes(label = name), size = 3.1, family = FONT, direction = "y", hjust = 0, xlim = c(103, NA), segment.size = 0.2, segment.colour = FADE, min.segment.length = 0, box.padding = 0.05, seed = 1, show.legend = FALSE, colour = INK) +
  facet_wrap(~ app, nrow = 1) + scale_y_log10(breaks = 10^seq(-14, 2, 4), labels = sci10) + scale_x_continuous(breaks = c(0, 50, 100), labels = function(x) paste0(x, "%"), limits = c(0, 178), expand = expansion(mult = c(0.01, 0))) +
  scale_colour_manual(values = GROUP_COL, drop = FALSE, guide = "none") + coord_cartesian(clip = "off") + labs(x = "Progresso da simulação", y = "Erro L2 relativo ao FP64") + theme_slide() + theme(panel.grid.major.x = element_blank())
save_png(p_ev, "error_over_time_selected", 6.25, 3.95)

# ---------------- slide: compromisso ----------------
fr <- read_tab("tradeoff_all_strategies_248") %>% mutate(app = app_factor(application), group = factor(group, levels = STRATEGY_GROUPS), name = strategy_name(precision)) %>% arrange(app, l2)
fr_on <- fr %>% filter(front)
p_fr <- ggplot(fr, aes(l2, ratio)) + geom_vline(data = tibble(app = factor("Fletcher", levels = APP_LEVELS), v = lim), aes(xintercept = v), linetype = "22", linewidth = 0.5, colour = MUTED) +
  geom_text(data = tibble(app = factor("Fletcher", levels = APP_LEVELS), v = lim, y = 1.25), aes(v, y, label = "limite de\ndiscretização"), hjust = -0.06, size = 3, family = FONT, colour = MUTED, lineheight = 0.9) + geom_point(colour = FADE, size = 2) +
  geom_step(data = fr_on, aes(group = app), direction = "vh", colour = INK, linewidth = 0.35, linetype = "22") + geom_point(data = fr_on, aes(fill = group), shape = 21, colour = "white", stroke = 0.6, size = 3.6) +
  geom_text_repel(data = fr_on, aes(label = name), size = 3.1, family = FONT, colour = INK, min.segment.length = 0, segment.size = 0.2, segment.colour = MUTED, box.padding = 0.3, point.padding = 0.2, max.overlaps = Inf, seed = 7) +
  facet_wrap(~ app, scales = "free_x") + scale_x_log10(breaks = 10^seq(-15, 5, 5), labels = sci10) + scale_y_log10(breaks = c(1, 2, 4, 8, 12), labels = function(x) paste0(num(x, 0), "×")) +
  scale_fill_manual(values = GROUP_COL, drop = FALSE, name = NULL) + guides(fill = guide_legend(override.aes = list(size = 3.6), nrow = 1)) + labs(x = "Erro L2 relativo ao FP64, malha 248×248×248 (escala log)", y = "Speedup sobre o FP64") + theme_slide()
save_png(p_fr, "tradeoff_frontier_248", 9.3, 3.55)

# ---------------- slide: repetibilidade ----------------
rp <- read_tab("repeatability_statistics_248") %>% mutate(app = factor(as.character(app), levels = APP_LEVELS), group = factor(group, levels = STRATEGY_GROUPS))
med <- rp %>% group_by(app) %>% summarise(m = median(cv_pct), .groups = "drop")
p_cv <- ggplot(rp, aes(cv_pct, app)) + geom_point(aes(colour = group), size = 2.3, alpha = 0.75, position = position_jitter(height = 0.16, width = 0, seed = 5)) +
  geom_segment(data = med, aes(x = m, xend = m, y = as.numeric(app) - 0.33, yend = as.numeric(app) + 0.33), linewidth = 1, colour = INK) +
  geom_text(data = med, aes(x = m, y = as.numeric(app) + 0.42, label = paste0("mediana ", num(m, 2), "%")), size = 3.5, family = FONT, fontface = "bold", colour = INK, hjust = 0) +
  scale_x_continuous(labels = function(x) paste0(num(x, 2), "%"), limits = c(0, 0.25), expand = expansion(mult = c(0.01, 0.03))) + scale_colour_manual(values = GROUP_COL, drop = FALSE, name = NULL) + scale_y_discrete(expand = expansion(add = c(0.45, 0.7))) +
  guides(colour = guide_legend(override.aes = list(size = 3, alpha = 1), nrow = 2)) + labs(x = "Coeficiente de variação do tempo de kernels, 20 execuções", y = NULL, title = "Todas as estratégias em 248×248×248") + theme_slide() + theme(panel.grid.major.y = element_blank(), axis.text.y = element_text(colour = INK))
ex <- read_csv("data/tupi5/execucoes.csv", show_col_types = FALSE, guess_max = 20000) %>% filter(experiment == "reference", precision == "fp8e5m2s", workload_id == "hs3d-512x512x8-s20000") %>% mutate(ms = kernel_region_s * 1000)
p_bi <- ggplot(ex, aes(ms)) + geom_histogram(bins = 14, fill = FADE, colour = "white", linewidth = 0.3) + geom_rug(colour = RED, length = unit(7, "pt"), linewidth = 0.6) +
  scale_x_continuous(labels = function(x) num(x, 1)) + labs(x = "Tempo de kernels (ms), 20 execuções", y = "Execuções", title = "E5M2 + Arm em 512×512×8: duas populações") + theme_slide() + theme(panel.grid.major.x = element_blank())
save_png(p_cv | p_bi, "repeatability_and_bimodal_cell", 9.3, 3.1)

# ---------------- slide: estratégias ----------------
cat_tab <- read_tab("strategy_catalog") %>% rename(app = `Aplicação`, id = Identificador, format = Formato, form = `Tipo de atualização`, bits = `Faixa de bits`)
FORMS <- c("sem sufixo", "SR", "Acum FP32", "Meio BF16", "Arm", "Arm + SR", "Arm + Meio BF16", "Inc", "Inc + SR", "Esc", "Esc + SR", "Emu")
FORMATS <- c("FP64", "FP32", "Q32", "BF16", "FP16", "Q16", "Q12", "E5M2", "E4M3", "Q8", "E3M3", "E3M2", "E2M3", "E3M1", "E2M2", "E2M1", "Q6", "Q5", "Q4")
mt <- cat_tab %>% mutate(app = factor(app, levels = APP_LEVELS), format = factor(format, levels = rev(FORMATS)), form = factor(form, levels = FORMS), group = factor(strategy_group(id), levels = STRATEGY_GROUPS))
p_mt <- ggplot(mt, aes(form, format, fill = group)) + geom_tile(colour = "white", linewidth = 1) + facet_grid(. ~ app, scales = "free_x", space = "free_x") + scale_fill_manual(values = GROUP_COL, drop = FALSE, name = NULL) +
  scale_x_discrete(position = "top", guide = guide_axis(angle = 55)) + labs(x = NULL, y = NULL) + theme_slide(10.5) + theme(panel.grid.major = element_line(colour = "#F0F0F0", linewidth = 0.3), axis.text = element_text(colour = INK), legend.position = "bottom", strip.placement = "outside", axis.text.y = element_text(size = rel(0.9)))
save_png(p_mt, "strategies_matrix", 5.5, 4.25)

# ---------------- slide: projeto experimental ----------------
ds <- read_csv("data/tupi5/desenho.csv", show_col_types = FALSE, guess_max = 20000)
STATE_COL <- c(executada = BLUE, pendente = ORANGE, `recusada por memória` = RED)
small <- function(d, title, xlab) {
  ggplot(d, aes(x, y, fill = state)) + geom_tile(colour = "white", linewidth = 0.2) + scale_fill_manual(values = STATE_COL, drop = FALSE, name = NULL, guide = "none") + labs(title = title, x = xlab, y = NULL) +
    theme_slide(10.5) + theme(axis.text = element_blank(), panel.grid = element_blank(), plot.title = element_text(size = rel(1.05), hjust = 0.5), axis.title.x = element_text(size = rel(0.92), colour = INK))
}
agg <- function(d) d %>% group_by(x, y) %>% summarise(state = case_when(any(state == "executada") ~ "executada", any(state == "pendente") ~ "pendente", any(state == "recusada por memória") ~ "recusada por memória", TRUE ~ NA_character_), .groups = "drop") %>% filter(!is.na(state)) %>% mutate(state = factor(state, levels = names(STATE_COL)))
e1 <- ds %>% filter(experiment == "reference") %>% transmute(x = workload_id, y = paste(application, precision), state) %>% agg()
e2 <- ds %>% filter(experiment == "scaling") %>% mutate(n = as.numeric(str_match(workload_id, "-c(\\d+)")[, 2])) %>% filter(!is.na(n), n <= if_else(application == "hotspot3d", 984, 536)) %>% transmute(x = sprintf("%s %04d", application, n), y = paste(application, precision), state) %>% agg()
e3 <- ds %>% filter(experiment == "variability") %>% transmute(x = application, y = paste(application, precision), state) %>% agg()
p_ds <- (small(e1, "E1", "4 cargas") | small(e2, "E2", "28 + 14 domínios") | small(e3, "E3", "248³")) + plot_layout(widths = c(0.34, 1, 0.16))
save_png(p_ds, "design_grids", 6.0, 2.55)

cat("figuras em", OUT, "\n")
