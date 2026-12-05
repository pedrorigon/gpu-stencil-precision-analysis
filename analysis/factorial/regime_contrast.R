#!/usr/bin/env Rscript
# Rscript analysis/factorial/regime_contrast.R --budget DIR --fixed DIR --plan PLAN --output DIR
#
# Contraste entre regimes da análise secundária do X6 (DEC-081, DEC-091; pré-registro §9). DIR é a saída da análise
# fatorial (o diretório com tables/t1_razoes_tempo.csv) do X6 sob o orçamento de potência (--budget) e da secundária sob
# a trava fixa (--fixed). Para cada nó, aplicação, carga, estratégia e referência presente nos dois, o contraste é o log
# da razão sob o orçamento menos o log da razão sob a trava fixa, com erro-padrão combinado sqrt(ep1^2 + ep2^2) dos dois
# ajustes independentes. O IC usa o t com os graus de liberdade de Welch-Satterthwaite e o nível secondary.ci do plano
# da secundária. A análise é descritiva: não há teste nem classificação. Pares presentes num só regime ficam na tabela,
# sem contraste, com o motivo.

suppressPackageStartupMessages({
  library(dplyr)
  library(jsonlite)
  library(readr)
})

KEY <- c("node", "application", "workload_id", "precision", "referencia")
COLUMNS <- c(KEY, "razao", "log_razao", "ep_log", "gl", "modelo")

read_ratios <- function(directory) {
  path <- file.path(directory, "tables", "t1_razoes_tempo.csv")
  if (!file.exists(path)) stop("Tabela de razões ausente: ", path)
  ratios <- read_csv(path, col_types = cols(.default = col_character()))
  missing <- setdiff(COLUMNS, names(ratios))
  if (length(missing)) stop(path, ": colunas ausentes: ", paste(missing, collapse = ", "))
  if (anyDuplicated(ratios[KEY])) stop(path, ": razões repetidas para a mesma chave")
  ratios %>% select(all_of(COLUMNS)) %>%
    mutate(across(c(razao, log_razao, ep_log, gl), as.numeric))
}

regime_contrast <- function(budget, fixed, level) {
  if (!is.numeric(level) || length(level) != 1L || !(level > 0 && level < 1)) stop("Nível de IC inválido: ", level)
  joined <- full_join(budget, fixed, by = KEY, suffix = c("_orcamento", "_trava"))
  joined %>%
    mutate(
      motivo = case_when(
        is.na(log_razao_orcamento) ~ "sem_razao_no_orcamento",
        is.na(log_razao_trava) ~ "sem_razao_na_trava",
        !is.finite(ep_log_orcamento) | !is.finite(ep_log_trava) | ep_log_orcamento < 0 | ep_log_trava < 0 ~ "sem_erro_padrao",
        !is.finite(gl_orcamento) | !is.finite(gl_trava) | gl_orcamento <= 0 | gl_trava <= 0 ~ "sem_graus_de_liberdade",
        TRUE ~ ""),
      valido = motivo == "",
      log_contraste = ifelse(valido, log_razao_orcamento - log_razao_trava, NA_real_),
      ep_log = ifelse(valido, sqrt(ep_log_orcamento^2 + ep_log_trava^2), NA_real_),
      # Welch-Satterthwaite; com ep_log = 0 nos dois, o contraste é exato e o IC degenera no ponto.
      gl = ifelse(valido & ep_log > 0,
                  ep_log^4 / (ep_log_orcamento^4 / gl_orcamento + ep_log_trava^4 / gl_trava), NA_real_),
      quantil = ifelse(valido & ep_log > 0, qt(1 - (1 - level) / 2, gl), 0),
      razao_regimes = exp(log_contraste),
      ic_inf = exp(log_contraste - quantil * ep_log),
      ic_sup = exp(log_contraste + quantil * ep_log),
      nivel_ic = level) %>%
    select(all_of(KEY), razao_orcamento, razao_trava, razao_regimes, ic_inf, ic_sup, nivel_ic, log_contraste, ep_log,
           gl, modelo_orcamento, modelo_trava, motivo) %>%
    arrange(across(all_of(KEY)))
}

main <- function() {
  args <- commandArgs(trailingOnly = TRUE)
  required <- c("--budget", "--fixed", "--plan", "--output")
  if (length(args) != 2L * length(required)) stop("Informe --budget --fixed --plan e --output")
  values <- setNames(args[seq(2L, length(args), 2L)], args[seq(1L, length(args), 2L)])
  if (!setequal(names(values), required)) stop("Informe --budget --fixed --plan e --output")
  plan <- fromJSON(values[["--plan"]], simplifyVector = TRUE)
  if (is.null(plan$secondary) || !identical(plan$secondary$regime, "fixed_clock")) {
    stop("O plano não descreve a análise secundária com trava fixa (secondary.regime = fixed_clock)")
  }
  result <- regime_contrast(read_ratios(values[["--budget"]]), read_ratios(values[["--fixed"]]), plan$secondary$ci)
  dir.create(values[["--output"]], recursive = TRUE, showWarnings = FALSE)
  write_csv(result, file.path(values[["--output"]], "contraste_regimes.csv"), na = "")
  inputs <- c(orcamento = file.path(values[["--budget"]], "tables", "t1_razoes_tempo.csv"),
              trava = file.path(values[["--fixed"]], "tables", "t1_razoes_tempo.csv"), plano = values[["--plan"]])
  digests <- vapply(inputs, function(path) strsplit(system2("sha256sum", shQuote(path), stdout = TRUE), " ")[[1]][1],
                    character(1))
  # Só o papel, o nome e o SHA-256: caminhos absolutos mudariam a saída conforme o diretório de trabalho.
  write_json(lapply(names(inputs), function(name) list(papel = name, arquivo = basename(inputs[[name]]),
                                                       sha256 = digests[[name]])),
             file.path(values[["--output"]], "contraste_regimes.inputs.json"), auto_unbox = TRUE, pretty = TRUE)
  cat(sprintf("Contraste entre regimes: %d pares, %d com contraste\n", nrow(result), sum(result$motivo == "")))
}

if (sys.nframe() == 0L) main()
