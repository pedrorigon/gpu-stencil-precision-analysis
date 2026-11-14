#!/usr/bin/env Rscript
# Validação das estratégias (DEC-045), Fase 2: gráficos a partir dos CSVs de analysis/strategy_validation.py, com o
# theme_article.R (sem título: o nome do arquivo descreve o conteúdo). Grava em <SAÍDA>/figuras/, em PDF e PNG:
#   tempo-kernel-por-estrategia-<aplicação>       execuções válidas e mediana de cada estratégia (tempo de kernel por
#                                                 simulação), cor por nó;
#   histograma-tempo-execucoes-<aplicação>-<nó>   as execuções de cada estratégia, em % da mediana delas;
#   histograma-tempo-repeticoes-<aplicação>-<nó>  as repetições internas de todas as execuções, em % da mediana delas;
#   evolucao-erro-<aplicação>                     erro L2 relativo contra o FP64 ao longo do tempo, uma linha por execução
#                                                 com acurácia (no Fletcher, p contínuo e q tracejado).
# Nenhum ponto é excluído além das tentativas inválidas, que o script em Python já separa.
# Uso: Rscript analysis/strategy_validation_figures.R <SAÍDA>
suppressPackageStartupMessages({
  library(dplyr)
  library(readr)
})
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 1) stop("uso: Rscript analysis/strategy_validation_figures.R <SAÍDA>")
out <- normalizePath(args[1])
script_dir <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE))))
source(file.path(script_dir, "theme_article.R"))
options(stencil.fig_dir = file.path(out, "figuras"))

NODE_COLOURS <- c("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9")
is_true <- function(x) as.character(x) %in% c("TRUE", "True", "true", "1")
read <- function(name) read_csv(file.path(out, name), show_col_types = FALSE, guess_max = 1e6,
                                col_types = cols(node = col_character(), precision = col_character(), replicate = col_integer()))
runs <- read("execucoes.csv") %>% filter(is_true(valid), !is.na(kernel_time_per_sim_s))
reps <- read("repeticoes.csv")
evolution <- read("evolucao.csv")
nodes <- sort(unique(runs$node))
node_colours <- setNames(NODE_COLOURS[seq_along(nodes)], nodes)
apps <- sort(unique(runs$application))
slug <- function(x) gsub("[^A-Za-z0-9]+", "-", x)
log_labels <- function(x) parse(text = sprintf("10^%d", as.integer(round(log10(x)))))
# Tempos: rótulos comuns (vírgula decimal) em vários pontos de cada década, porque os de uma aplicação podem caber numa só.
time_labels <- function(x) format(signif(x, 3), decimal.mark = ",", scientific = FALSE, trim = TRUE, drop0trailing = TRUE)
integer_breaks <- function(lim) { b <- pretty(c(0, lim[2]), n = 3); b[b == round(b)] }
# Borda dos rótulos: `linewidth` a partir do ggplot2 3.5.0 (shell Nix), `label.size` antes (R do sistema).
label_border <- if (packageVersion("ggplot2") >= "3.5.0") list(linewidth = 0) else list(label.size = 0)

# Estratégias da aplicação, da mais rápida (em cima) para a mais lenta, pela mediana de todas as execuções válidas.
strategy_levels <- function(d) {
  ord <- d %>% group_by(precision) %>% summarise(m = median(kernel_time_per_sim_s), .groups = "drop") %>% arrange(desc(m))
  unique(strategy_name(ord$precision))
}

time_figure <- function(app) {
  d <- runs %>% filter(application == app)
  d <- d %>% mutate(estrategia = factor(strategy_name(precision), levels = strategy_levels(d)))
  med <- d %>% group_by(node, estrategia) %>% summarise(m = median(kernel_time_per_sim_s), .groups = "drop")
  fig <- ggplot(d, aes(kernel_time_per_sim_s, estrategia, colour = node)) +
    geom_point(position = position_jitter(width = 0, height = 0.18, seed = 1), size = 0.55, alpha = 0.55, shape = 16) +
    geom_point(data = med, aes(m, estrategia), shape = 124, size = 2.6) +
    scale_x_log10(breaks = breaks_log(n = 7), labels = time_labels) + log_ticks("b") +
    scale_colour_manual(values = node_colours) +
    labs(x = "Tempo de kernel por simulação (s)", y = NULL) +
    theme_article() + theme(axis.text.y = element_text(size = rel(0.7)))
  save_figure(fig, sprintf("tempo-kernel-por-estrategia-%s", app), FIG_W2, 0.7 + 0.115 * nlevels(d$estrategia))
}

# Histogramas em % da mediana de cada estratégia: a forma da distribuição, comparável entre estratégias de tempos muito
# diferentes. n e CV no canto de cada painel.
histogram_figure <- function(d, value, bins, stem) {
  d <- d %>% group_by(precision) %>% mutate(desvio = 100 * (.data[[value]] / median(.data[[value]]) - 1)) %>% ungroup() %>%
    mutate(estrategia = factor(strategy_name(precision), levels = unique(strategy_name(strategy_order(precision)))))
  stats <- d %>% group_by(estrategia) %>%
    summarise(rotulo = gsub("\\.", ",", sprintf("n = %d\nCV = %.2f%%", n(), 100 * sd(.data[[value]]) / mean(.data[[value]]))),
              .groups = "drop")
  per_row <- 8
  fig <- ggplot(d, aes(desvio, fill = strategy_group(as.character(precision)))) +
    geom_histogram(bins = bins, colour = "white", linewidth = 0.1) +
    geom_vline(xintercept = 0, linewidth = 0.25) +
    do.call(geom_label, c(list(data = stats, mapping = aes(x = Inf, y = Inf, label = rotulo), inherit.aes = FALSE, hjust = 1,
                               vjust = 1, fill = "white", label.padding = unit(1, "pt"), size = 1.5, lineheight = 0.85,
                               family = FIG_FONT), label_border)) +
    facet_wrap(~estrategia, scales = "free", ncol = per_row) +
    scale_fill_manual(values = STRATEGY_GROUP_COLOURS, drop = FALSE) +
    scale_x_continuous(n.breaks = 3, labels = num_br(accuracy = 0.01)) +
    scale_y_continuous(breaks = integer_breaks, expand = expansion(mult = c(0, 0.5))) +
    labs(x = "Desvio em relação à mediana da estratégia (%)", y = "Contagem") +
    theme_article() +
    theme(axis.text = element_text(size = rel(0.6)), strip.text = element_text(size = rel(0.62)),
          panel.spacing = unit(2, "pt"), panel.grid.major = element_blank())
  save_figure(fig, stem, FIG_W2, 0.8 + 0.8 * ceiling(nlevels(d$estrategia) / per_row))
}

# No máximo `n` potências de dez rotuladas: com 20 décadas no eixo, uma a cada quatro (as outras só têm linha de grade).
pow10_breaks <- function(lims, n = 6) {
  b <- breaks_pow10(lims)
  b[seq(1, length(b), by = ceiling(length(b) / n))]
}

evolution_figure <- function(app) {
  d <- evolution %>% filter(application == app, relative_l2_error > 0) %>%
    mutate(estrategia = factor(strategy_name(precision), levels = unique(strategy_name(strategy_order(precision)))),
           serie = paste(node, replicate, field))
  if (!nrow(d)) return(invisible(NULL))
  fig <- ggplot(d, aes(time_s, relative_l2_error, colour = node, linetype = field, group = serie)) +
    geom_line(linewidth = 0.25, alpha = 0.8) +
    facet_wrap(~estrategia, ncol = 8) +
    scale_x_continuous(n.breaks = 3, labels = num_br()) +
    scale_y_log10(breaks = pow10_breaks, minor_breaks = breaks_pow10, labels = log_labels) +
    scale_colour_manual(values = node_colours) +
    scale_linetype_manual(values = c(p = "solid", q = "22", temperature = "solid"), guide = if (app == "fletcher") "legend" else "none") +
    labs(x = "Tempo simulado (s)", y = "Erro L2 relativo contra o FP64") +
    theme_article() +
    theme(axis.text = element_text(size = rel(0.55)), strip.text = element_text(size = rel(0.62)),
          panel.spacing = unit(2, "pt"))
  save_figure(fig, sprintf("evolucao-erro-%s", app), FIG_W2, 0.9 + 0.8 * ceiling(nlevels(droplevels(d$estrategia)) / 8))
}

for (app in apps) {
  time_figure(app)
  for (n in nodes) {
    d <- runs %>% filter(application == app, node == n)
    if (nrow(d)) histogram_figure(d, "kernel_time_per_sim_s", 10, sprintf("histograma-tempo-execucoes-%s-%s", app, slug(n)))
    r <- reps %>% filter(application == app, node == n)
    if (nrow(r)) histogram_figure(r, "kernel_s", 30, sprintf("histograma-tempo-repeticoes-%s-%s", app, slug(n)))
  }
  evolution_figure(app)
}
cat(sprintf("figuras em %s\n", file.path(out, "figuras")))
