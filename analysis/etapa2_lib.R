# Funções do caderno da Etapa 2 (analysis/etapa2_analise.ipynb): leitura das campanhas, seleção das tentativas válidas,
# estatísticas e gravação de tabelas, figuras e macros para o LaTeX. Fase 2 da metodologia (docs/03): parte só dos dados
# brutos gravados pelo executor, sem edição manual. Nenhum valor é excluído automaticamente.
suppressPackageStartupMessages({
  library(dplyr)
  library(tidyr)
  library(readr)
  library(purrr)
  library(stringr)
  library(tibble)
  library(ggplot2)
  library(scales)
  library(jsonlite)
})

`%||%` <- function(a, b) if (is.null(a) || length(a) == 0) b else a
ROOT <- normalizePath(Sys.getenv("STENCIL_ROOT", ".."))
OUT <- file.path(ROOT, "results", "etapa2")
options(stencil.fig_dir = file.path(OUT, "figures"))
source(file.path(ROOT, "analysis", "theme_article.R"))
FIG_W2 <- 6.53  # largura do texto do pré-relatório (16,6 cm): as figuras entram em escala 1:1, sem reduzir os rótulos
for (d in c("figures", "tables")) dir.create(file.path(OUT, d), recursive = TRUE, showWarnings = FALSE)
# O caderno chama clean_outputs() no início: apaga figuras e tabelas antigas, menos a tabela derivada do clock de memória,
# que substitui as amostras NVML quando elas não estão disponíveis (pacote de entrega).
clean_outputs <- function() {
  old <- list.files(file.path(OUT, c("figures", "tables")), full.names = TRUE)
  keep <- c(file.path(OUT, "tables", "observed_memory_clock.csv"), grep("/propagation_[^/]*$", old, value = TRUE))  # sem os quadros do solver, não há como refazê-las
  unlink(setdiff(old, keep))
  invisible(length(setdiff(old, keep)))
}

# Campanhas consideradas. As pastas de continuação existem só depois da decisão DEC-030.
RAW <- file.path(ROOT, "data", "raw")
CAMPAIGNS <- list(
  study_4090 = "precision_study_tupi5_20261108T151205Z",
  limits_4090 = "error_limits_tupi5_20261108T174523Z",
  limits_sweep = "error_limits_tupi5_20261108T185634Z",
  c1 = "precision_cubic_24564mib_tupi5_20261108T190405Z",
  c1_cont = "precision_cubic_24564mib_cont_tupi5_20261108T221831Z",
  c2 = "precision_cubic_fletcher_ext_tupi5_20261108T194246Z",
  c2_cont = "precision_cubic_fletcher_ext_cont_tupi5_20261108T221831Z",
  histogram = "precision_histogram_c248_tupi5_20261108T221831Z",
  propagation = "propagation_tupi5_20261108T194246Z")
GRID_LIMIT <- c(hotspot3d = 984, fletcher = 536)  # maior N em que todas as estratégias cabem (DEC-030)

NUMERIC_PATTERN <- "(_s|_bytes|_pct|_c|_mhz|_mw|_ms|_launches|_count|_cell|_update|_bits|_mem_clock_mhz)$"
parse_runs <- function(raw) {
  numeric_cols <- c("run_order", "attempt", "replicate", "design_row", "nx", "ny", "nz", "sx", "sy", "sz", "steps", "cells", "cell_updates",
                    "updated_points_per_step", "exit_code", "nvml_n_samples_in_region", "nvml_compute_procs_max_in_region",
                    "output_min", "output_max", "output_mean", "source_run_order", "accuracy", "grid_n",
                    grep(NUMERIC_PATTERN, names(raw), value = TRUE), grep("^acc_", names(raw), value = TRUE))
  numeric_cols <- setdiff(unique(numeric_cols), c("acc_bitwise_equal", "acc_ulp_percentiles_exact", "acc_error", "runner_wall_s_txt"))
  truthy <- function(x) x %in% c("True", "TRUE", "true")
  raw %>% mutate(across(any_of(numeric_cols), ~ suppressWarnings(as.numeric(.x))),
                 across(any_of(c("contaminated", "sm_clock_as_expected", "common_grid")), truthy))
}
read_runs <- function(id) {
  path <- file.path(RAW, id, "runs.csv")
  if (!file.exists(path)) return(tibble())
  parse_runs(read_csv(path, col_types = cols(.default = "c"), guess_max = 1e5)) %>% mutate(source_campaign = id)
}
# Conjunto consolidado dos experimentos no tupi5 (analysis/consolidate_tupi5.R): a única entrada do caderno.
TUPI5 <- file.path(ROOT, "data", "tupi5")
load_tupi5 <- function() {
  chr <- function(f) read_csv(file.path(TUPI5, f), col_types = cols(.default = "c"), progress = FALSE)
  num <- function(f) read_csv(file.path(TUPI5, f), show_col_types = FALSE, progress = FALSE)
  list(execucoes = parse_runs(chr("execucoes.csv")), tentativas = parse_runs(chr("tentativas.csv")), desenho = chr("desenho.csv"),
       limites = num("limites_erro.csv"), evolucao = num("erro_evolucao_hotspot3d.csv"), propagacao = num("propagacao_erro.csv"),
       quantis = num("erro_por_ponto_quantis.csv"), clock = num("clock_memoria_observado.csv"))
}
EXPERIMENT_NAMES <- c(reference = "Caracterização em cargas de referência", scaling = "Escalabilidade com o tamanho do domínio",
                      variability = "Repetibilidade entre execuções")
# Estratégias-chave: as mesmas cores em todo o documento (no máximo seis curvas por gráfico).
KEY <- tribble(~application, ~precision, ~key,
  "hotspot3d", "fp64", "FP64", "hotspot3d", "oz64", "FP64 emulado", "hotspot3d", "fp32", "FP32",
  "hotspot3d", "fp16s", "FP16 (armaz.)", "hotspot3d", "bf16s", "BF16 (armaz.)", "hotspot3d", "fp8e4m3s", "FP8 E4M3 (armaz.)",
  "fletcher", "fp64", "FP64", "fletcher", "dw32", "FP64 emulado", "fletcher", "fp32", "FP32",
  "fletcher", "fp16s", "FP16 (armaz.)", "fletcher", "bf16s", "BF16 (armaz.)", "fletcher", "fp8e4m3s", "FP8 E4M3 (armaz.)")
KEY_COLOURS <- c("FP64" = "#000000", "FP64 emulado" = "#0072B2", "FP32" = "#D55E00", "FP16 (armaz.)" = "#009E73",
                 "BF16 (armaz.)" = "#CC79A7", "FP8 E4M3 (armaz.)" = "#E69F00")
with_key <- function(d) d %>% inner_join(KEY, by = c("application", "precision")) %>% mutate(key = factor(key, levels = names(KEY_COLOURS)))

# Primeira tentativa válida de cada linha do desenho, como em analysis/precision_tradeoff.Rmd.
valid_runs <- function(runs) {
  if (!nrow(runs)) return(runs)
  runs %>% filter(status == "ok", !contaminated) %>%
    group_by(source_campaign, run_order) %>% slice_min(attempt, n = 1, with_ties = FALSE) %>% ungroup()
}

ci_half <- function(x) {
  x <- x[!is.na(x)]
  if (length(x) < 2) return(NA_real_)
  qt(0.975, length(x) - 1) * sd(x) / sqrt(length(x))
}
tukey_flags <- function(x) {  # Etapa 1, slide 13: detecção pelo IQR. Os valores marcados são contados, não removidos.
  q <- quantile(x, c(0.25, 0.75), na.rm = TRUE)
  x < q[1] - 1.5 * diff(q) | x > q[2] + 1.5 * diff(q)
}
# Razão de médias com IC 95% pelo método delta na escala log e graus de liberdade de Welch-Satterthwaite (docs/05 §2.5).
ratio_ci <- function(m0, s0, n0, m1, s1, n1, level = 0.95) {
  v0 <- s0^2 / (n0 * m0^2)
  v1 <- s1^2 / (n1 * m1^2)
  df <- (v0 + v1)^2 / (v0^2 / (n0 - 1) + v1^2 / (n1 - 1))
  half <- qt(1 - (1 - level) / 2, df) * sqrt(v0 + v1)
  tibble(ratio = m0 / m1, lo = exp(log(m0 / m1) - half), hi = exp(log(m0 / m1) + half))
}

# Rótulos dos workloads (malhas cúbicas e estudo principal).
grid_size <- function(workload_id) as.numeric(str_match(workload_id, "(?:fl-tti|hs3d)-c(\\d+)")[, 2])
short_workload <- function(id) {
  case_when(
    id == "hs3d-512x512x8-s20000" ~ "512×512×8, 20.000 passos",
    id == "hs3d-1024x1024x32-s2000" ~ "1024×1024×32, 2.000 passos",
    id == "fl-tti-244-a16-t0.5" ~ "TTI 244³, 0,5 s",
    id == "fl-tti-344-a16-t0.3" ~ "TTI 344³, 0,3 s",
    !is.na(grid_size(id)) ~ paste0(grid_size(id), "³"),
    TRUE ~ id)
}
APP_LABELS <- c(hotspot3d = "HotSpot3D", fletcher = "Fletcher")
app_label <- function(x) factor(unname(APP_LABELS[as.character(x)]), levels = unname(APP_LABELS))

# Pares com e sem sorteio: o id sem o sufixo "sr" é a mesma estratégia com arredondamento ao mais próximo.
rn_partner <- function(id) ifelse(str_detect(id, "sr$"), str_remove(id, "sr$"), NA_character_)

# Exibição no caderno e gravação para o LaTeX.
plot_size <- function(width, height, res = 110) options(repr.plot.width = width, repr.plot.height = height, repr.plot.res = res)
show_fig <- function(plot, name, width = FIG_W2, height = 3.2) {
  save_figure(plot, name, width, height)
  plot_size(width, height)
  print(plot)
  invisible(name)
}
show_table <- function(df, n = 60, digits = 3) {
  IRdisplay::display_html(paste(as.character(knitr::kable(utils::head(df, n), format = "html", digits = digits)), collapse = "\n"))
  if (nrow(df) > n) IRdisplay::display_markdown(sprintf("*Mostrando %d de %d linhas; a tabela completa está em `results/etapa2/tables/`.*", n, nrow(df)))
  invisible(df)
}
# Mostra um PNG reduzido, para o caderno não crescer.
show_png_small <- function(path, width = 900) {
  small <- tempfile(fileext = ".png")
  code <- sprintf("from PIL import Image; im = Image.open(%s); r = %d / im.width; im.resize((%d, int(im.height * r))).convert('RGB').quantize(128).save(%s, optimize=True)",
                  shQuote(path, "cmd"), width, width, shQuote(small, "cmd"))
  ok <- system2("python3", c("-c", shQuote(code)), stdout = FALSE, stderr = FALSE) == 0 && file.exists(small)
  IRdisplay::display_png(file = if (ok) small else path)
}
save_csv <- function(df, name) {
  write_csv(df, file.path(OUT, "tables", paste0(name, ".csv")))
  invisible(df)
}
say <- function(...) IRdisplay::display_markdown(paste0(...))

# Formatação em português.
fmt_num <- function(x, digits = 2) formatC(x, format = "f", digits = digits, decimal.mark = ",", big.mark = ".")
fmt_int <- function(x) formatC(round(x), format = "d", big.mark = ".", decimal.mark = ",")
plural <- function(k, one, many) paste(fmt_int(k), if (k == 1) one else many)
fmt_sci <- function(x, digits = 1) {
  ifelse(is.na(x), "--", ifelse(x == 0, "0", sub("\\.", ",", formatC(x, format = "e", digits = digits))))
}

# Macros para o LaTeX: \NumNome no pré-relatório vem sempre dos dados.
MACROS <- new.env()
macro <- function(name, value) {
  if (!grepl("^[A-Za-z]+$", name)) stop("macro inválida: ", name)
  assign(name, as.character(value), envir = MACROS)
  invisible(value)
}
write_macros <- function() {
  keys <- sort(ls(MACROS))
  vals <- vapply(keys, function(k) { v <- get(k, envir = MACROS); if (length(v) != 1 || is.na(v)) "--" else v }, "")
  empty <- keys[vals == "--"]
  if (length(empty)) warning("macros sem valor: ", paste(empty, collapse = ", "))
  lines <- sprintf("\\newcommand{\\Num%s}{%s}", keys, vals)
  writeLines(c("% Gerado por analysis/etapa2_analise.ipynb; não editar.", lines), file.path(OUT, "numbers.tex"))
  length(keys)
}
latex_escape <- function(x) {
  x <- gsub("\\\\", "\\\\textbackslash{}", x)
  x <- gsub("([%&_#$])", "\\\\\\1", x)
  x <- gsub("³", "\\\\textthreesuperior{}", x)
  # Símbolos usados nas tabelas que o LaTeX com inputenc não aceita diretamente.
  map <- c("−" = "$-$", "‖" = "$\\|$", "₂" = "$_2$", "µ" = "\\textmu{}", "≥" = "$\\geq$", "≤" = "$\\leq$", "→" = "$\\rightarrow$", "±" = "$\\pm$")
  for (k in names(map)) x <- gsub(k, map[[k]], x, fixed = TRUE)
  x
}
write_latex_table <- function(df, name, caption, label, align = NULL, size = "\\footnotesize", longtable = FALSE) {
  align <- align %||% paste0("l", strrep("r", ncol(df) - 1))
  head_line <- paste(latex_escape(names(df)), collapse = " & ")
  body <- apply(df, 1, function(r) paste(latex_escape(ifelse(is.na(r), "--", as.character(r))), collapse = " & "))
  body <- paste0(trimws(body), " \\\\")
  lines <- if (longtable) {
    c(size, sprintf("\\begin{longtable}{%s}", align),
      sprintf("\\caption{%s}\\label{%s}\\\\", caption, label), "\\toprule", paste0(head_line, " \\\\"), "\\midrule", "\\endfirsthead",
      "\\toprule", paste0(head_line, " \\\\"), "\\midrule", "\\endhead", "\\bottomrule", "\\endfoot", body, "\\end{longtable}", "\\normalsize")
  } else {
    c("\\begin{table}[htbp]", "\\centering", size, sprintf("\\caption{%s}\\label{%s}", caption, label),
      sprintf("\\begin{tabular}{%s}", align), "\\toprule", paste0(head_line, " \\\\"), "\\midrule", body, "\\bottomrule", "\\end{tabular}", "\\end{table}")
  }
  writeLines(lines, file.path(OUT, "tables", paste0(name, ".tex")))
  invisible(df)
}

# ---- Acréscimos da revisão da Etapa 2 -------------------------------------------------------------------------------------

# Parte dos metadados de desenho foi gravada com os bytes UTF-8 escritos como texto ("<c3><a7>") ou com codificação
# dupla (UTF-8 relido como Latin-1); a função desfaz as duas coisas.
fix_text <- function(x) {
  if (is.null(x) || !length(x)) return(NA_character_)
  x <- as.character(unlist(x))
  esc <- !is.na(x) & grepl("<[0-9a-f]{2}>", x)
  if (any(esc)) x[esc] <- vapply(x[esc], function(s) {
    m <- gregexpr("(<[0-9a-f]{2}>)+", s)
    regmatches(s, m) <- lapply(regmatches(s, m), function(v) vapply(v, function(run) {
      hex <- regmatches(run, gregexpr("[0-9a-f]{2}", run))[[1]]
      r <- rawToChar(as.raw(strtoi(hex, 16L))); Encoding(r) <- "UTF-8"; r
    }, ""))
    s
  }, "", USE.NAMES = FALSE)
  bad <- !is.na(x) & grepl("Ã", x)
  if (any(bad)) {
    y <- iconv(x[bad], "UTF-8", "latin1")
    Encoding(y) <- "UTF-8"
    x[bad] <- ifelse(is.na(y), x[bad], y)
  }
  x
}
read_meta <- function(id) {
  f <- file.path(RAW, id, "campaign.json")
  if (file.exists(f)) fromJSON(f, simplifyVector = FALSE) else NULL
}
design_meta <- function(id) {
  f <- Sys.glob(file.path(RAW, id, "inputs", "*.meta.json"))
  if (length(f)) fromJSON(f[1], simplifyVector = FALSE) else NULL
}
design_rows <- function(id) {
  meta <- read_meta(id)
  if (is.null(meta)) return(tibble())
  f <- file.path(RAW, id, "inputs", basename(meta$design_file))
  if (!file.exists(f)) return(tibble())
  read_csv(f, col_types = cols(.default = "c"), progress = FALSE) %>%
    mutate(across(any_of(c("run_order", "replicate", "design_row", "accuracy", "source_run_order")), as.numeric))
}

# Clock de memória observado nas amostras NVML. As amostras por execução não vão no pacote de entrega; por isso o valor
# calculado fica numa tabela derivada, que o caderno lê quando as amostras não estão disponíveis.
observed_mem_clock <- function(id, runs_df, max_runs = 40) {
  cache <- file.path(OUT, "tables", "observed_memory_clock.csv")
  old <- if (file.exists(cache)) read_csv(cache, show_col_types = FALSE, col_types = cols(campaign = "c")) else tibble(campaign = character())
  dirs <- runs_df %>% filter(status == "ok") %>% pull(run_dir) %>% head(max_runs)
  files <- file.path(RAW, id, dirs, "nvml_samples.csv")
  files <- files[file.exists(files)]
  if (!length(files)) return(old %>% filter(campaign == id))
  s <- map_dfr(files, ~ read_csv(.x, show_col_types = FALSE, comment = "#", col_select = c("util_gpu_pct", "mem_clock_mhz")))
  busy <- s %>% filter(util_gpu_pct >= 99)
  row <- tibble(campaign = id, runs_read = length(files), samples = nrow(busy), mem_clock_median_mhz = median(busy$mem_clock_mhz),
                share_at_median = mean(busy$mem_clock_mhz == median(busy$mem_clock_mhz)),
                mem_clock_min_mhz = min(busy$mem_clock_mhz), mem_clock_max_mhz = max(busy$mem_clock_mhz))
  write_csv(bind_rows(old %>% filter(campaign != id), row), cache)
  row
}
# Banda de pico da DRAM no clock observado: duas transferências por ciclo do clock informado pela NVML, vezes a largura do
# barramento. Confere com as especificações públicas das duas GPUs usadas (RTX 4090 e RTX 3070), mas é um teto teórico.
dram_peak_gbs <- function(mem_clock_mhz, bus_bits) 2 * mem_clock_mhz * 1e6 * bus_bits / 8 / 1e9

# Estratégias destacadas nas figuras de linhas (no máximo seis curvas coloridas; as demais ficam em cinza, como contexto).
HIGHLIGHT <- list(hotspot3d = c("fp64", "oz64", "fp32", "fp16s", "bf16s", "fp8e4m3s"),
                  fletcher = c("fp64", "dw32", "fp32", "fp16s", "bf16s", "fp8e4m3s"))
HIGHLIGHT_COLOURS <- c(fp64 = "#000000", oz64 = "#0072B2", dw32 = "#0072B2", fp32 = "#D55E00", fp16s = "#009E73", bf16s = "#CC79A7", fp8e4m3s = "#E69F00")
is_highlight <- function(application, precision) mapply(function(a, p) p %in% HIGHLIGHT[[a]], as.character(application), as.character(precision))

# Rótulo direto no fim de cada curva (aula 13: rótulos no lugar de legendas).
geom_end_label <- function(data, mapping, size = 2, nudge = 0.04, ...) {
  if (requireNamespace("ggrepel", quietly = TRUE)) {
    ggrepel::geom_text_repel(data = data, mapping = mapping, size = size, family = FIG_FONT, direction = "y", hjust = 0, nudge_x = nudge,
                             segment.size = 0.15, segment.colour = "grey60", min.segment.length = 0, box.padding = 0.08, max.overlaps = Inf, seed = 1, ...)
  } else {
    geom_text(data = data, mapping = mapping, size = size, family = FIG_FONT, hjust = 0, nudge_x = nudge, check_overlap = TRUE, ...)
  }
}
geom_point_label <- function(data, mapping, size = 1.9, ...) {
  if (requireNamespace("ggrepel", quietly = TRUE)) {
    ggrepel::geom_text_repel(data = data, mapping = mapping, size = size, family = FIG_FONT, segment.size = 0.15, segment.colour = "grey60",
                             min.segment.length = 0, box.padding = 0.15, max.overlaps = Inf, seed = 1, ...)
  } else geom_text(data = data, mapping = mapping, size = size, family = FIG_FONT, vjust = -0.7, check_overlap = TRUE, ...)
}

# Escalas com vírgula decimal.
lab_num <- function(accuracy = NULL) label_number(decimal.mark = ",", big.mark = ".", accuracy = accuracy)
lab_pow10 <- trans_format("log10", math_format(10^.x))
scale_x_log_pow <- function(...) scale_x_log10(breaks = breaks_log(n = 6), labels = lab_pow10, ...)
scale_y_log_pow <- function(...) scale_y_log10(breaks = breaks_log(n = 6), labels = lab_pow10, ...)
scale_x_log_num <- function(accuracy = NULL, ...) scale_x_log10(breaks = breaks_log(n = 6), labels = lab_num(accuracy), ...)
scale_y_log_num <- function(accuracy = NULL, ...) scale_y_log10(breaks = breaks_log(n = 6), labels = lab_num(accuracy), ...)
fmt_pct <- function(x, digits = 1) paste0(fmt_num(100 * x, digits), "%")
fmt_range <- function(a, b, digits = 2, f = fmt_num) if (isTRUE(all.equal(a, b))) f(a, digits) else paste(f(a, digits), "a", f(b, digits))
first_or_na <- function(x) if (length(x)) x[1] else NA
macro_value <- function(name) get(name, envir = MACROS)
