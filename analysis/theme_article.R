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
FIG_W2 <- as.numeric(Sys.getenv("STENCIL_FIG_W2", "7.16"))  # largura de duas colunas (pol.; ~ 18,2 cm), ou a do texto do documento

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

# Estratégias de precisão (DEC-004; ids do HotSpot3D e do Fletcher): rótulo, formato de armazenamento e classe
# (armazenamento = cálculo = acumulação; acumulação FP32; só o armazenamento reduzido, cálculo e acumulação FP32).
# Em todas as figuras, a cor identifica o formato de armazenamento e o símbolo, a classe.
STRATEGIES <- data.frame(
  id = c("fp64", "fp32", "fp16", "fp16a32", "fp16s", "bf16", "bf16a32", "bf16s", "fp8e4m3s", "fp8e5m2s"),
  label = c("FP64", "FP32", "FP16", "FP16 + acum. FP32", "FP16 arm. + FP32", "BF16", "BF16 + acum. FP32",
            "BF16 arm. + FP32", "E4M3 arm. + FP32", "E5M2 arm. + FP32"),
  storage = c("FP64", "FP32", "FP16", "FP16", "FP16", "BF16", "BF16", "BF16", "FP8 E4M3", "FP8 E5M2"),
  kind = c("uniforme", "uniforme", "uniforme", "acumulação FP32", "armazenamento", "uniforme", "acumulação FP32",
           "armazenamento", "armazenamento", "armazenamento"),
  stringsAsFactors = FALSE)
STORAGE_COLOURS <- c("FP64" = "#0072B2", "FP32" = "#D55E00", "FP16" = "#009E73", "BF16" = "#CC79A7",
                     "FP8 E4M3" = "#E69F00", "FP8 E5M2" = "#56B4E9")  # Okabe–Ito
KIND_SHAPES <- c("uniforme" = 21, "acumulação FP32" = 22, "armazenamento" = 24)  # símbolos com preenchimento
KIND_SHAPES_SOLID <- c("uniforme" = 16, "acumulação FP32" = 15, "armazenamento" = 17)
PRECISION_LABELS <- setNames(STRATEGIES$label, STRATEGIES$id)
PRECISION_COLOURS <- setNames(unname(STORAGE_COLOURS[STRATEGIES$storage]), STRATEGIES$label)
PRECISION_SHAPES <- setNames(unname(KIND_SHAPES_SOLID[STRATEGIES$kind]), STRATEGIES$label)
precision_label <- function(x) factor(unname(PRECISION_LABELS[as.character(x)]), levels = unname(PRECISION_LABELS))
storage_of <- function(x) factor(STRATEGIES$storage[match(as.character(x), STRATEGIES$id)], levels = names(STORAGE_COLOURS))
kind_of <- function(x) factor(STRATEGIES$kind[match(as.character(x), STRATEGIES$id)], levels = names(KIND_SHAPES))
scale_colour_precision <- function(...) scale_colour_manual(values = PRECISION_COLOURS, ...)
scale_shape_precision <- function(...) scale_shape_manual(values = PRECISION_SHAPES, ...)

# Motivos de limitação de clock da NVML (nvmlClocksEventReasons, máscara de bits; nvml.h).
CLOCK_EVENT_REASONS <- c(
  "0x1" = "GPU ociosa", "0x2" = "clock de aplicação ou travado", "0x4" = "limite de potência (SW)",
  "0x8" = "desaceleração de hardware", "0x10" = "sync boost", "0x20" = "limite térmico (SW)",
  "0x40" = "limite térmico (HW)", "0x80" = "freio de potência (HW)", "0x100" = "clock de vídeo")
decode_clock_reasons <- function(mask) {
  vapply(mask, function(m) {
    if (is.na(m)) return(NA_character_)
    bits <- strtoi(sub("^0x", "", names(CLOCK_EVENT_REASONS)), 16L)
    on <- bitwAnd(as.integer(m), bits) != 0
    if (!any(on)) "nenhum" else paste(CLOCK_EVENT_REASONS[on], collapse = "; ")
  }, character(1))
}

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

# "hs3d-512x512x8-s20000" -> "512×512×8, 20.000 passos"; "fl-tti-244-a16-t0.5" -> "TTI 244³, 0,5 s"; outros: o id
workload_label <- function(id) {
  hs <- grepl("\\d+x\\d+x\\d+-s\\d+$", id)
  dims <- sub("^.*?(\\d+)x(\\d+)x(\\d+)-s\\d+$", "\\1×\\2×\\3", id, perl = TRUE)
  steps <- suppressWarnings(as.numeric(sub("^.*-s(\\d+)$", "\\1", id)))
  fl <- grepl("^fl-tti-\\d+-a\\d+-t[0-9.]+(-snap)?$", id)
  fl_txt <- sub("^fl-tti-(\\d+)-a\\d+-t([0-9.]+)(-snap)?$", "TTI \\1³, \\2 s", id)
  fl_txt <- ifelse(grepl("-snap$", id), paste0(fl_txt, ", cópias do original"), fl_txt)
  ifelse(hs, paste0(dims, ", ", format(steps, big.mark = ".", decimal.mark = ",", trim = TRUE), " passos"),
         ifelse(fl, sub("\\.", ",", fl_txt), id))  # fora do padrão do catálogo: o próprio id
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

# Grupos das estratégias da varredura (DEC-028), pelos bits do armazenamento: para as figuras com todas as estratégias, em
# que STRATEGIES (só as dez primeiras) não basta. FP64 emulado fica com o FP64 nativo.
STRATEGY_GROUPS <- c("FP64 e emulações", "32 bits", "16 a 8 bits", "menos de 8 bits")
STRATEGY_GROUP_COLOURS <- setNames(c("#0072B2", "#D55E00", "#009E73", "#E69F00"), STRATEGY_GROUPS)
strategy_group <- function(id) {
  factor(ifelse(id %in% c("fp64", "oz64", "dw32"), STRATEGY_GROUPS[1],
                ifelse(grepl("^(fp32|q32)", id), STRATEGY_GROUPS[2],
                       ifelse(grepl("^(fp16|bf16|q16|q12|fp8|q8)", id), STRATEGY_GROUPS[3], STRATEGY_GROUPS[4]))),
         levels = STRATEGY_GROUPS)
}
# Ordem das estratégias nas figuras: por grupo e, dentro do grupo, FP com sorteio logo depois da versão sem sorteio.
strategy_order <- function(ids) {
  ids <- unique(as.character(ids))
  ids[order(as.integer(strategy_group(ids)), ids != "fp64", ids)]
}

# Nome padronizado das estratégias: <formato> + <tipo>, por exemplo "FP16 + Arm", "E4M3 + Esc + SR", "FP64 + Emu (Ozaki)".
# Arm: só armazenamento reduzido; Inc: forma de incremento; Esc: escala estática; SR: arredondamento estocástico;
# Acum FP32: acumulação em FP32; Meio BF16: parâmetros do meio em BF16; Emu: FP64 emulado sem instruções FP64.
SPECIAL_NAMES <- c(fp64 = "FP64", oz64 = "FP64 + Emu (Ozaki)", dw32 = "FP64 + Emu (2×FP32)")
strategy_name <- function(id) {
  unname(vapply(as.character(id), function(original) {
    if (is.na(original)) return(NA_character_)
    if (original %in% names(SPECIAL_NAMES)) return(SPECIAL_NAMES[[original]])
    x <- original
    sr <- grepl("sr$", x); x <- sub("sr$", "", x)
    med <- grepl("mbf16$", x); x <- sub("mbf16$", "", x)
    acc <- grepl("a32$", x); x <- sub("a32$", "", x)
    m <- regmatches(x, regexec("^(fp[0-9]+(e[0-9]+m[0-9]+)?|bf16|q[0-9]+)([sdz]?)$", x))[[1]]
    # Sem padrão conhecido, o identificador inteiro: sem o sufixo, i16q12sr viraria i16q12 e as duas se juntariam.
    if (!length(m)) return(original)
    base <- m[2]; suf <- m[4]
    fname <- if (nzchar(m[3])) toupper(m[3]) else toupper(base)
    parts <- c(fname, switch(suf, s = "Arm", d = "Inc", z = "Esc", NULL), if (acc) "Acum FP32", if (med) "Meio BF16", if (sr) "SR")
    paste(parts, collapse = " + ")
  }, ""))
}
strategy_factor <- function(ids) { lv <- strategy_order(ids); factor(strategy_name(ids), levels = unique(strategy_name(lv))) }
# O glifo ³ é minúsculo nesta fonte e alguns leitores de PDF não o desenham: nos gráficos, escrever a malha por extenso.
plot_text <- function(x) gsub("(\\d+)³", "\\1×\\1×\\1", x)
# Grupos de bits do formato de armazenamento, usados nos painéis por faixa de precisão.
BIT_GROUPS <- c("64 e 32 bits", "16 a 8 bits", "menos de 8 bits")
bit_group <- function(id) {
  id <- as.character(id)
  factor(ifelse(grepl("^(fp64|oz64|dw32|fp32|q32)", id), BIT_GROUPS[1],
                ifelse(grepl("^(fp16|bf16|q16|q12|fp8|q8)", id), BIT_GROUPS[2], BIT_GROUPS[3])), levels = BIT_GROUPS)
}
