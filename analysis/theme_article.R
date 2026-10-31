# Estilo das figuras para artigo (LaTeX): sem título nem subtítulo (o texto fica no \caption), fonte e corpo
# consistentes com o documento, paleta segura para daltonismo (Okabe–Ito) e vírgula decimal. Cada figura é
# gravada em PDF vetorial (fontes embutidas, para \includegraphics) e PNG de 300 dpi (visualização), com nome
# de arquivo que descreve o conteúdo.
#
# Fonte: TeX Gyre Heros (clone livre da Helvetica, padrão de figuras em periódicos). Para casar com o texto do
# documento: STENCIL_FIG_FONT="Latin Modern Roman" (LaTeX padrão) ou "TeX Gyre Termes" (Times).
suppressPackageStartupMessages({
  library(ggplot2)
  library(scales)
})

FIG_FONT <- Sys.getenv("STENCIL_FIG_FONT", "TeX Gyre Heros")
FIG_BASE_PT <- 8                 # corpo dos rótulos na escala 1:1 (largura da coluna)
FIG_W1 <- 3.5                    # largura de uma coluna (pol.; IEEE/ACM ~ 8,9 cm)
FIG_W2 <- 7.16                   # largura de duas colunas (pol.; ~ 18,2 cm)

theme_article <- function(base_size = FIG_BASE_PT, base_family = FIG_FONT) {
  theme_bw(base_size = base_size, base_family = base_family) +
    theme(
      text = element_text(colour = "black"),
      axis.text = element_text(colour = "black", size = rel(0.9)),
      axis.ticks = element_line(colour = "black", linewidth = 0.3),
      axis.ticks.length = unit(2, "pt"),
      panel.border = element_rect(colour = "black", fill = NA, linewidth = 0.4),
      panel.grid.major = element_line(colour = "grey90", linewidth = 0.25),
      panel.grid.minor = element_blank(),
      strip.background = element_blank(),
      strip.text = element_text(size = rel(0.95), margin = margin(1, 0, 2, 0)),
      legend.position = "top",
      legend.title = element_blank(),
      legend.text = element_text(size = rel(0.9)),
      legend.key.size = unit(9, "pt"),
      legend.margin = margin(0, 0, 0, 0),
      legend.box.spacing = unit(2, "pt"),
      plot.title = element_blank(),
      plot.subtitle = element_blank(),
      plot.caption = element_blank(),
      plot.margin = margin(2, 5, 2, 2)
    )
}

# Uma cor e um símbolo fixos por formato em todas as figuras; formatos futuros já reservados.
PRECISION_LABELS <- c(fp64 = "FP64", fp32 = "FP32", fp16 = "FP16", bf16 = "BF16", fp8 = "FP8")
PRECISION_COLOURS <- setNames(c("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00"), PRECISION_LABELS)
PRECISION_SHAPES <- setNames(c(16, 17, 15, 18, 4), PRECISION_LABELS)
precision_label <- function(x) factor(unname(PRECISION_LABELS[as.character(x)]), levels = unname(PRECISION_LABELS))
scale_colour_precision <- function(...) scale_colour_manual(values = PRECISION_COLOURS, ...)
scale_shape_precision <- function(...) scale_shape_manual(values = PRECISION_SHAPES, ...)

# Eixo logarítmico com rótulos só nas potências de 10 (10^k) e marcas menores em 2..9 × 10^k.
breaks_pow10 <- function(lims) 10^seq(floor(log10(min(lims))), ceiling(log10(max(lims))))
log_ticks <- function(sides = "l") {
  # A espessura chama-se `linewidth` nas versões novas do ggplot2 e `size` nas anteriores.
  width <- if ("linewidth" %in% names(formals(annotation_logticks))) list(linewidth = 0.25) else list(size = 0.25)
  do.call(annotation_logticks, c(list(sides = sides, outside = FALSE, short = unit(1.2, "pt"),
                                      mid = unit(2, "pt"), long = unit(2.8, "pt")), width))
}

# Rótulos numéricos em português (vírgula decimal, ponto de milhar, sinal de menos tipográfico).
num_br <- function(...) label_number(decimal.mark = ",", big.mark = ".", style_negative = "minus", ...)
fmt_br <- function(x, digits = 2) formatC(x, format = "f", digits = digits, decimal.mark = ",", big.mark = ".")

# "hs3d-512x512x8-s20000" -> "512×512×8, 20.000 passos"
workload_label <- function(id) {
  ok <- grepl("\\d+x\\d+x\\d+-s\\d+$", id)
  dims <- sub("^.*?(\\d+)x(\\d+)x(\\d+)-s\\d+$", "\\1×\\2×\\3", id, perl = TRUE)
  steps <- suppressWarnings(as.numeric(sub("^.*-s(\\d+)$", "\\1", id)))
  ifelse(ok, paste0(dims, ", ", format(steps, big.mark = ".", decimal.mark = ",", trim = TRUE), " passos"),
         NA_character_)
}

# Grava a figura em <dir>/<nome>.pdf (cairo, fontes embutidas) e .png (300 dpi); devolve o PNG. Os símbolos
# de plotmath (ex.: o sinal de menos em 10^-5) usam a mesma família do texto, e não uma fonte de símbolos.
save_figure <- function(plot, name, width, height, dir = getOption("stencil.fig_dir")) {
  dir.create(dir, recursive = TRUE, showWarnings = FALSE)
  symbols <- grDevices::cairoSymbolFont(FIG_FONT, usePUA = FALSE)
  ggsave(file.path(dir, paste0(name, ".pdf")), plot, width = width, height = height, units = "in",
         device = cairo_pdf, symbolfamily = symbols)
  png <- file.path(dir, paste0(name, ".png"))
  ggsave(png, plot, width = width, height = height, units = "in", dpi = 300, device = "png", type = "cairo",
         symbolfamily = symbols)
  png
}
